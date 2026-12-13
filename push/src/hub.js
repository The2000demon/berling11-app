// Cuore del mittente: iscrizioni, memoria del live e coda di invio, tutto in un unico Durable Object (SQLite).
// Un solo posto e una sola esecuzione alla volta: niente doppioni dovuti a letture vecchie o a richieste in contemporanea.
// Ogni "gruppo" = una squadra seguita (stesso ctx): si comporta come un telefono Android con l'APK (stessa memoria seen/init).

import { LiveCore, eventFor, score, state as evState, hasPending } from './livecore.js';
import { newVapid, send } from './webpush.js';

export const BASE = 'https://raw.githubusercontent.com/The2000demon/berling11-app/main/';
export const ESPN = 'https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/';
const SUBJECT = 'https://the2000demon.github.io/berling11-app/';
const PRE = 5 * 60000, WIN = 150 * 60000; // come Scheduler.java
const MAX_SUBS = 300, BATCH = 40;          // 40 invii per esecuzione (limite richieste esterne), il resto subito dopo
const PUSH_HOSTS = /^(web\.push\.apple\.com|[a-z0-9.-]+\.push\.apple\.com|fcm\.googleapis\.com|android\.googleapis\.com|updates\.push\.services\.mozilla\.com|push\.services\.mozilla\.com|[a-z0-9.-]+\.notify\.windows\.com)$/;
const GONE = new Set([400, 403, 404, 410]); // abbonamento scaduto o non più valido: lo tolgo

const S = v => (typeof v === 'string' ? v : '');
const ymd = ms => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(ms)).replace(/-/g, '');
async function sha(s) {
  const h = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(h)].slice(0, 12).map(b => b.toString(16).padStart(2, '0')).join('');
}

/** Squadra scelta (formato di B11Native.setCtx), ricostruita solo con testi: niente oggetti strani da fuori. */
export function cleanCtx(c) {
  let x; try { x = typeof c === 'string' && c && c.length < 20000 ? JSON.parse(c) : null; } catch (e) { x = null; }
  if (!x || typeof x !== 'object' || !Array.isArray(x.p)) return '';
  const p = x.p.filter(o => Array.isArray(o) && typeof o[0] === 'string' && typeof o[1] === 'string' && (o[2] === 'mine' || o[2] === 'opp'))
    .slice(0, 80).map(o => [o[0].slice(0, 60), o[1].slice(0, 30), o[2]]);
  if (!p.length) return '';
  return JSON.stringify({ team: S(x.team).slice(0, 80), opp: S(x.opp).slice(0, 80), p });
}
export function validSub(s) {
  try { const u = new URL(s.endpoint); return u.protocol === 'https:' && PUSH_HOSTS.test(u.hostname) && s.endpoint.length < 1000 && s.keys
    && typeof s.keys.p256dh === 'string' && s.keys.p256dh.length < 200 && typeof s.keys.auth === 'string' && s.keys.auth.length < 100; }
  catch (e) { return false; }
}
/** Titolo e testo come l'APK: "FantaAI · 34' GOL" / "Lautaro (INTER) (tuo) · INTER 1-0 MILAN". */
function payload(core, n) {
  const mine = n.text.includes('(tuo)') || (core.opp !== '' && n.text.includes('(' + core.opp + ')'));
  const head = n.text.split(':')[0];
  return { title: mine ? 'FantaAI · ' + head : head, body: n.text.substring(n.text.indexOf(':') + 1).trim(), tag: n.key, upd: n.update };
}

export class Hub {
  /** sql: API SQL del Durable Object (exec → cursore con toArray/one); tx: transazione; alarm(ms): richiama drain(). */
  constructor(sql, tx, alarm, opt = {}) {
    this.sql = sql; this.tx = tx; this.alarm = alarm; this.base = opt.base || BASE; this.espn = opt.espn || ESPN; this.vapidC = null;
    sql.exec('CREATE TABLE IF NOT EXISTS subs (id TEXT PRIMARY KEY, s TEXT NOT NULL, c TEXT NOT NULL, g TEXT NOT NULL, t INTEGER NOT NULL)');
    sql.exec('CREATE TABLE IF NOT EXISTS seen (k TEXT PRIMARY KEY)');
    sql.exec('CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)');
    sql.exec('CREATE TABLE IF NOT EXISTS outbox (n INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL, data TEXT NOT NULL)');
  }
  q(s, ...b) { return this.sql.exec(s, ...b).toArray(); }
  meta(k) { const r = this.q('SELECT v FROM meta WHERE k=?', k)[0]; return r ? JSON.parse(r.v) : null; }
  setMeta(k, v) { this.sql.exec('INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)', k, JSON.stringify(v)); }
  async vapid() {
    if (this.vapidC) return this.vapidC;
    let v = this.meta('vapid'); if (!v) { v = await newVapid(); this.setMeta('vapid', v); }
    return (this.vapidC = v);
  }
  count() { return this.q('SELECT COUNT(*) AS n FROM subs')[0].n; }

  /** Iscrizione dal telefono. Nuova: la salvo solo se la notifica di prova arriva al servizio push. */
  async subscribe(b) {
    if (!b || !validSub(b.sub)) return [400, { ok: false, err: 'sub' }];
    const s = { endpoint: b.sub.endpoint, keys: { p256dh: b.sub.keys.p256dh, auth: b.sub.keys.auth } };
    const c = cleanCtx(b.ctx), g = c ? await sha(c) : 'base', id = await sha(s.endpoint), js = JSON.stringify(s), now = Date.now();
    const old = this.q('SELECT s, c, t FROM subs WHERE id=?', id)[0];
    if (old) {
      if (old.s === js && old.c === c && now - old.t < 6 * 864e5) return [200, { ok: true }];
      this.sql.exec('UPDATE subs SET s=?, c=?, g=?, t=? WHERE id=?', js, c, g, now, id); return [200, { ok: true }];
    }
    if (this.count() >= MAX_SUBS) return [429, { ok: false, err: 'pieno' }];
    const st = await send(s, { title: 'FantaAI', body: 'Notifiche attive: ti avviso durante le partite.', tag: 'b11-ok' }, await this.vapid(), SUBJECT).catch(() => 0);
    if (st < 200 || st > 299) return [400, { ok: false, err: 'prova', st }];
    this.sql.exec('INSERT OR REPLACE INTO subs (id, s, c, g, t) VALUES (?, ?, ?, ?, ?)', id, js, c, g, now);
    return [200, { ok: true }];
  }
  async unsubscribe(b) { this.sql.exec('DELETE FROM subs WHERE id=?', await sha(S(b && b.endpoint))); return [200, { ok: true }]; }
  status() { const st = this.meta('state') || {}; return { ok: true, iscritti: this.count(), giornata: st.g || null, ultimo_giro: st.last || null, errore: st.err || null }; }

  async getJSON(url) {
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0 (FantaAI)' } });
    if (!r.ok) throw new Error(url.split('?')[0] + ' ' + r.status);
    return r.json();
  }

  /** Un giro (ogni minuto): come il ciclo di LiveService.java, per ogni squadra seguita. */
  async tick() {
    const app = await this.getJSON(this.base + 'app.json?t=' + Math.floor(Date.now() / 60000)); const now = Date.now();
    const base = LiveCore.fromJson(app, '');
    const inWin = base.matches.filter(m => now >= m.ko - PRE && now <= m.ko + WIN);
    if (!inWin.length) return this.drain();
    let st = this.meta('state') || {};
    if (st.g !== app.giornata) { st = { g: app.giornata }; this.sql.exec('DELETE FROM seen'); }
    st = { g: st.g, done: st.done || [], sig: st.sig || {}, sumAt: st.sumAt || {}, pend: st.pend || {}, last: st.last, err: st.err };
    const done = new Set(st.done); const act = inWin.filter(m => !done.has(m.id));
    if (!act.length) return this.drain();
    const seen = new Set(this.q('SELECT k FROM seen').map(r => r.k));
    // Gruppi = squadre seguite; ogni gruppo ha la sua memoria (prefisso g|), come un telefono.
    const groups = [{ g: '_', core: base, ids: [] }];
    const byG = {};
    for (const r of this.q('SELECT id, c, g FROM subs')) { (byG[r.g] = byG[r.g] || { c: r.c, ids: [] }).ids.push(r.id); }
    for (const [g, x] of Object.entries(byG)) { try { groups.push({ g, core: LiveCore.fromJson(app, x.c), ids: x.ids }); } catch (e) {} }
    const add = new Set(), out = []; let err = null; const sbs = {};
    try {
      for (const m of act) { const d = ymd(m.ko); if (!sbs[d]) sbs[d] = await this.getJSON(this.espn + 'scoreboard?dates=' + d); }
      for (const m of act) {
        const e = eventFor(sbs[ymd(m.ko)], m); if (!e) continue;
        const es = evState(e); if (es === 'pre') continue; const sc = score(e, m);
        const sg = es + '|' + sc + '|' + base.fromScoreboard(e, m).length; const last = st.sumAt[m.id];
        let sum = null;
        const fresh = groups.some(G => !seen.has(G.g + '|init|' + m.id)); // squadra nuova: serve il riepilogo completo subito (come l'APK al primo giro)
        if (fresh || sg !== st.sig[m.id] || !last || now - last > 5 * 60000 || es === 'post' || hasPending(st.pend, m)) {
          st.sig[m.id] = sg; st.sumAt[m.id] = now;
          try { sum = await this.getJSON(this.espn + 'summary?event=' + e.id); } catch (x) {}
        }
        for (const G of groups) {
          try {
            const has = { has: k => seen.has(G.g + '|' + k) };
            const first = !has.has('init|' + m.id) && now > m.ko + 10 * 60000; // gruppo nuovo a partita già iniziata: niente raffica
            let notes = G.core.fromScoreboard(e, m); if (sum) notes = notes.concat(G.core.fromSummary(sum, m, sc));
            notes = G.core.ready(notes, sum, m, now, G.g === '_' ? st.pend : { ...st.pend }, has);
            for (const n of notes) { if (!n.update && has.has(n.key)) continue;
              add.add(G.g + '|' + n.key); if (n.rich || first) add.add(G.g + '|' + n.detailKey());
              if (first) continue; const p = payload(G.core, n); for (const id of G.ids) out.push([id, p]); }
            if (es === 'post' && G.ids.length && G.core.relevant(m) && !has.has('fine|' + m.id)) { add.add(G.g + '|fine|' + m.id); for (const id of G.ids) out.push([id, { title: 'Finale', body: sc, tag: m.id + '|fine' }]); }
            add.add(G.g + '|init|' + m.id);
          } catch (x) { err = 'gruppo ' + G.g + ': ' + String(x && x.message || x).slice(0, 120); }
        }
        if (es === 'post') done.add(m.id);
      }
    } catch (x) { err = String(x && x.message || x).slice(0, 200); }
    st.done = [...done];
    const changed = add.size || out.length || err !== (st.err || null) || JSON.stringify(st) !== JSON.stringify(this.meta('state') || {});
    if (changed) {
      st.err = err; st.last = new Date(now).toISOString();
      // Memoria e coda salvate insieme PRIMA di inviare: se l'invio si interrompe non riparte una raffica di doppioni.
      this.tx(() => {
        for (const k of add) this.sql.exec('INSERT OR IGNORE INTO seen (k) VALUES (?)', k);
        for (const [id, p] of out) this.sql.exec('INSERT INTO outbox (id, data) VALUES (?, ?)', id, JSON.stringify(p));
        this.setMeta('state', st);
      });
    }
    return this.drain();
  }

  /** Manda fino a 40 notifiche dalla coda; se ne restano, si richiama da solo tra un secondo. */
  async drain() {
    const rows = this.q('SELECT n, id, data FROM outbox ORDER BY n LIMIT ?', BATCH); if (!rows.length) return 0;
    this.sql.exec('DELETE FROM outbox WHERE n <= ?', rows[rows.length - 1].n); // tolgo prima: meglio una persa che una doppia
    const V = await this.vapid(); const subs = {};
    for (const r of this.q('SELECT id, s FROM subs')) subs[r.id] = JSON.parse(r.s);
    let sent = 0;
    for (const r of rows) {
      if (!subs[r.id]) continue;
      const code = await send(subs[r.id], JSON.parse(r.data), V, SUBJECT).catch(() => 0);
      if (GONE.has(code)) { this.sql.exec('DELETE FROM subs WHERE id=?', r.id); delete subs[r.id]; } else if (code >= 200 && code < 300) sent++;
    }
    if (this.q('SELECT n FROM outbox LIMIT 1').length) await this.alarm(Date.now() + 1000);
    return sent;
  }
}
