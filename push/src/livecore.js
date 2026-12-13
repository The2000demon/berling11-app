// Logica del live: confronta i dati ESPN con quanto già visto e produce i testi delle notifiche.
// È la traduzione fedele di LiveCore.java (APK) e LiveCore.cs (app PC): stessi testi, stesse regole.
// Se cambi qualcosa qui, cambialo anche lì (e viceversa).

const BIG = new Set(['golFatto', 'rigoreSegnato', 'rigoreSbagliato', 'rigoreAssegnato', 'autogol', 'espulso', 'infortunio']);
const LBL = { golFatto: 'GOL', rigoreSegnato: 'RIGORE', rigoreSbagliato: 'RIGORE SBAGLIATO', rigoreAssegnato: 'RIGORE PROCURATO',
  autogol: 'AUTOGOL', espulso: 'ESPULSO', infortunio: 'INFORTUNIO', ammonito: 'AMMONITO', assist: 'ASSIST' };

const str = (v, d = '') => (v === undefined || v === null ? d : String(v));
const obj = v => (v && typeof v === 'object' && !Array.isArray(v) ? v : null);
const arr = v => (Array.isArray(v) ? v : null);

export function nrm(s) {
  if (s === undefined || s === null) return '';
  return String(s).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ').trim();
}

export class Note {
  constructor(key, text, big) { this.key = key; this.text = text; this.big = big;
    this.tipo = this.min = this.disp = this.chi = this.sc = this.label = null; this.extra = ''; this.rich = false; this.update = false; }
  compose() { this.text = this.min + "' " + this.label + ': ' + this.chi + this.extra + ' · ' + this.sc; }
  /** Cambia solo se cambiano tipo di gol o assist (non il punteggio): serve per aggiornare la notifica. */
  detailKey() { return this.key + '|d|' + this.label + this.extra; }
}

function mkPlayer(n, club, tag, team) {
  const x = { n, club, tag, team: team || '' };
  const mm = /^(.*?)\s+([A-Z][a-z]{0,2})\.$/.exec(n);
  if (mm) { x.s = nrm(mm[1]); x.i = nrm(mm[2]); } else { x.s = nrm(n); x.i = ''; }
  return x;
}

export function clubOf(teamText, m) {
  const s = nrm(teamText); if (s.includes(m.casa)) return m.casa; if (s.includes(m.trasf)) return m.trasf; return null;
}
const teamText = t => str(t.displayName) + ' ' + str(t.shortDisplayName) + ' ' + str(t.name);
const clockMin = (x, k) => (obj(x[k]) ? str(x[k].displayValue).split("'").join('') : '');

/** Trova l'evento ESPN di una partita nello scoreboard. */
export function eventFor(sb, m) {
  const ev = arr(sb && sb.events); if (!ev) return null;
  for (const e of ev) {
    const cs = e.competitions[0].competitors; let a = false, b = false;
    for (const c of cs) { const cl = clubOf(teamText(c.team), m); if (m.casa === cl) a = true; if (m.trasf === cl) b = true; }
    if (a && b) return e;
  }
  return null;
}
/** "UDINESE 1-0 FROSINONE" */
export function score(e, m) {
  let h = '0', a = '0';
  for (const c of e.competitions[0].competitors) { if (str(c.homeAway) === 'home') h = str(c.score, '0'); else a = str(c.score, '0'); }
  return (m.casa + ' ' + h + '-' + a + ' ' + m.trasf).toUpperCase();
}
export const state = e => str(e.status.type.state);
export const clock = e => str(e.status.displayClock);

/** Tipo di gol dalle parole di ESPN/Opta. null = non si sa (resta "GOL"). */
export function kind(type, text) {
  const t = (str(type) + ' ' + str(text)).toLowerCase();
  if (t.includes('bicycle') || t.includes('overhead') || t.includes('acrobatic')) return 'ROVESCIATA';
  if (t.includes('penalty')) return 'RIGORE';
  if (t.includes('free kick') || t.includes('free-kick')) return 'PUNIZIONE';
  if (t.includes('header')) return 'COLPO DI TESTA';
  if (t.includes('very close range')) return 'TAP-IN';
  if (t.includes('volley')) return 'AL VOLO';
  if (t.includes('curl')) return 'TIRO A GIRO';
  if (t.includes('chip') || t.includes('lob')) return 'PALLONETTO';
  if (t.includes('outside the box') || t.includes('long range') || t.includes('35 yards')) return 'TIRO DA FUORI';
  if (t.includes('left footed')) return 'SINISTRO';
  if (t.includes('right footed')) return 'DESTRO';
  return null;
}
/** Come è nata l'azione (dal testo Opta). */
export function situation(text) {
  const t = str(text).toLowerCase();
  if (t.includes('following a corner')) return 'da angolo';
  if (t.includes('fast break')) return 'in contropiede';
  if (t.includes('with a cross')) return 'su cross';
  if (t.includes('through ball')) return 'su filtrante';
  if (t.includes('headed pass')) return 'su sponda di testa';
  if (t.includes('set piece')) return 'da palla inattiva';
  return null;
}
const isGoal = n => n.tipo === 'golFatto' || n.tipo === 'rigoreSegnato';
export function hasPending(pend, m) { for (const k of Object.keys(pend)) if (k.startsWith(m.id + '|')) return true; return false; }

const ASS = /Assisted by ([^.]+?)(?: with | following |\.|$)/;
const INJ_SUB = /Substitution, (.+?)\. .+? replaces (.+?) because of an injury/;
const INJ = /because of an injury (.+?) \((.+?)\)/;
const PEN = /^Penalty (.+?)\. (.+?) draws a foul in the penalty area/;

function parseCtx(ctx) {
  if (!ctx) return null; if (typeof ctx === 'object') return ctx;
  try { return JSON.parse(ctx); } catch (e) { return null; }
}

export class LiveCore {
  constructor() { this.players = []; this.matches = []; this.mia = ''; this.opp = ''; this.coaches = {}; }

  /** a = app.json; ctx = squadra scelta nell'app ({team, opp, p:[[nome, club, tag]]}), come B11Native.setCtx dell'APK. */
  static fromJson(a, ctx) {
    const c = new LiveCore(); c.mia = str(a.mia); c.opp = str(a.opp);
    for (const o of arr(a.partite) || []) c.matches.push({ id: str(o.id), casa: str(o.casa), trasf: str(o.trasf), ko: +o.ko });
    const al = obj(a.allenatori); if (al) for (const k of Object.keys(al)) { const v = str(al[k]).trim(); if (v) c.coaches[k] = v; }
    for (const o of arr(a.players) || []) c.players.push(mkPlayer(str(o[0]), str(o[1]), str(o[2]), str(o[3])));
    const x = parseCtx(ctx); const cp = x ? arr(x.p) : null;
    if (cp && cp.length > 0 && cp.length <= 80) {
      const seen = new Set();
      for (const o of cp) { if (!arr(o) || o.length < 3) continue; const t = str(o[2]); if (t !== 'mine' && t !== 'opp') continue; seen.add(str(o[0]) + '|' + str(o[1])); }
      c.players = c.players.filter(q => !seen.has(q.n + '|' + q.club));
      for (const q of c.players) if (q.tag === 'mine' || q.tag === 'opp') q.tag = q.team === '' ? 'lega' : q.team;
      for (const o of cp) { if (!arr(o) || o.length < 3) continue; const t = str(o[2]); if (t !== 'mine' && t !== 'opp') continue;
        c.players.push(mkPlayer(str(o[0]), str(o[1]), t, t === 'mine' ? str(x.team) : str(x.opp))); }
      c.mia = x.team !== undefined ? str(x.team) : c.mia; c.opp = str(x.opp);
    }
    return c;
  }

  find(disp, club) {
    if (disp === null || disp === undefined) return null; const d = ' ' + nrm(disp) + ' ';
    for (const x of this.players) { if (club !== null && club !== undefined && x.club !== club) continue;
      if (x.s !== '' && d.includes(' ' + x.s + ' ') && (x.i === '' || d.trim().startsWith(x.i))) return x; }
    return null;
  }

  relevant(m) {
    for (const x of this.players) if ((x.tag === 'mine' || x.tag === 'opp') && (x.club === m.casa || x.club === m.trasf)) return true;
    return false;
  }

  who(p) { return p === null ? '' : p.tag === 'mine' ? ' (tuo)' : p.tag === 'opp' ? ' (' + this.opp + ')' : ' (' + p.tag + ')'; }

  mk(m, tipo, min, disp, club, sc) {
    if (disp !== null && disp !== undefined && disp.trim() === '') disp = null;
    if (disp === undefined) disp = null; if (club === undefined) club = null;
    const p = disp === null ? null : (club !== null ? this.find(disp, club) : (this.find(disp, m.casa) || this.find(disp, m.trasf)));
    if (club === null && p !== null) club = p.club;
    const mine = p !== null && (p.tag === 'mine' || p.tag === 'opp');
    if (!mine && !BIG.has(tipo)) return null;
    const chi = p !== null ? p.n : (disp !== null ? disp : (tipo === 'espulso' || tipo === 'ammonito'
      ? (club !== null && this.coaches[club] ? this.coaches[club] + ', allenatore' : 'allenatore') : 'giocatore non indicato'));
    const n = new Note(m.id + '|' + tipo + '|' + min + '|' + nrm(disp), '', BIG.has(tipo));
    n.tipo = tipo; n.min = min; n.disp = disp; n.sc = sc; n.label = LBL[tipo];
    n.chi = chi + (club !== null ? ' (' + club.toUpperCase() + ')' : '') + this.who(p); n.compose(); return n;
  }

  /** Eventi dallo scoreboard (gol, rigori, autogol, cartellini). */
  fromScoreboard(e, m) {
    const out = []; const sc = score(e, m); const comp = e.competitions[0]; const tid = {};
    for (const c of comp.competitors) tid[str(c.team.id)] = clubOf(teamText(c.team), m);
    for (const x of arr(comp.details) || []) {
      const tx = str(obj(x.type) ? x.type.text : '').toLowerCase();
      const min = clockMin(x, 'clock');
      const ath = arr(x.athletesInvolved); let disp = ath && ath.length > 0 ? str(ath[0].displayName) : null;
      let club = obj(x.team) ? (tid[str(x.team.id)] ?? null) : null;
      let tipo = null;
      if (x.ownGoal === true) { tipo = 'autogol'; club = null; }
      else if (x.penaltyKick === true && x.scoringPlay === true) tipo = 'rigoreSegnato';
      else if (x.penaltyKick === true || (tx.includes('penalty') && (tx.includes('miss') || tx.includes('saved')))) tipo = 'rigoreSbagliato';
      else if (x.scoringPlay === true) tipo = 'golFatto';
      else if (x.redCard === true) tipo = 'espulso';
      else if (x.yellowCard === true) tipo = 'ammonito';
      if (tipo === null) continue; const n = this.mk(m, tipo, min, disp, club, sc);
      if (n !== null && tipo === 'golFatto') { const kd = kind(str(x.type && x.type.text), ''); if (kd !== null) { n.label = kd; n.compose(); } }
      if (n !== null) out.push(n);
    }
    return out;
  }

  /** Assist, infortuni e rigori procurati dal summary. */
  fromSummary(s, m, sc) {
    const out = []; const tid = {};
    for (const c of s.header.competitions[0].competitors) tid[str(c.team.id)] = clubOf(teamText(c.team), m);
    for (const x of arr(s.keyEvents) || []) {
      if (x.scoringPlay !== true) continue; const a = ASS.exec(str(x.text)); if (!a) continue;
      const min = clockMin(x, 'clock');
      const club = obj(x.team) ? (tid[str(x.team.id)] ?? null) : null;
      const n = this.mk(m, 'assist', min, a[1].trim(), club, sc); if (n !== null) out.push(n);
    }
    for (const x of arr(s.commentary) || []) {
      const tx = str(x.text); const min = clockMin(x, 'time'); let r, n = null;
      if ((r = INJ_SUB.exec(tx))) n = this.mk(m, 'infortunio', '', r[2].trim(), clubOf(r[1], m), sc);
      else if ((r = INJ.exec(tx))) n = this.mk(m, 'infortunio', '', r[1].trim(), clubOf(r[2], m), sc);
      else if ((r = PEN.exec(tx))) n = this.mk(m, 'rigoreAssegnato', min, r[2].trim(), clubOf(r[1], m), sc);
      if (n !== null) { if (n.key.includes('|infortunio|')) n.text = (min === '' ? '' : min + "' ") + n.text.substring(2); out.push(n); }
    }
    return out;
  }

  /**
   * Prepara le notifiche da mandare (come ready() di LiveCore.java). Il gol parte subito; tipo di gol e assist
   * (dal riepilogo, sum può essere null) vanno nella STESSA notifica: se arrivano dopo, la nota torna con update=true.
   * pend = gol mandati senza dettagli {key: ms}; seen = Set delle chiavi già mandate (non viene modificato).
   */
  ready(all, sum, m, now, pend, seen) {
    const covered = new Set(); const ke = sum ? arr(sum.keyEvents) : null; const tid = {};
    if (sum) try { for (const c of sum.header.competitions[0].competitors) tid[str(c.team.id)] = clubOf(teamText(c.team), m); } catch (e) {}
    for (const n of all) { if (!isGoal(n) || ke === null) continue;
      let sur = nrm(n.disp === null ? '' : n.disp); const sp = sur.lastIndexOf(' '); if (sp >= 0) sur = sur.substring(sp + 1);
      for (const x of ke) { if (!obj(x) || x.scoringPlay !== true || clockMin(x, 'clock') !== n.min) continue;
        const tx = str(x.text); if (sur !== '' && !(' ' + nrm(tx) + ' ').includes(' ' + sur + ' ')) continue;
        const kd = n.tipo === 'rigoreSegnato' ? 'RIGORE' : kind(obj(x.type) ? str(x.type.text) : '', tx); if (kd !== null) n.label = kd;
        const sit = n.tipo === 'rigoreSegnato' ? null : situation(tx); if (sit !== null) n.label += ' ' + sit;
        const a = ASS.exec(tx);
        if (a) { const ad = a[1].trim(); const club = obj(x.team) ? (tid[str(x.team.id)] ?? null) : null;
          const p = club !== null ? this.find(ad, club) : (this.find(ad, m.casa) || this.find(ad, m.trasf));
          n.extra = ' · assist ' + (p !== null ? p.n : ad) + this.who(p); covered.add(m.id + '|assist|' + n.min + '|' + nrm(ad)); }
        n.rich = true; n.compose(); break; } }
    const notes = all.filter(n => !seen.has(n.key) || (isGoal(n) && n.rich && !seen.has(n.detailKey())));
    for (const k of Object.keys(pend)) { if (!k.startsWith(m.id + '|')) continue;
      const there = notes.some(n => n.key === k); if (!there || now - pend[k] > 600000) delete pend[k]; }
    const out = [];
    for (const n of notes) {
      if (n.tipo === 'assist' && covered.has(n.key)) continue;
      if (seen.has(n.key)) { n.update = true; delete pend[n.key]; out.push(n); continue; }
      if (isGoal(n) && !n.rich) { if (!(n.key in pend)) pend[n.key] = now; } else delete pend[n.key];
      out.push(n);
    }
    return out;
  }
}
