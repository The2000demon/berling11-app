// Mittente delle notifiche web di FantaAI (iPhone "Aggiungi a Home", Chrome, Edge, Firefox).
// Gira gratis su Cloudflare Workers. Ogni minuto, solo se c'è una partita in corso, legge ESPN come l'APK
// e manda gol, assist, rigori, espulsioni e infortuni con gli stessi testi di LiveCore.java / LiveCore.cs.
// Le chiavi VAPID le crea da solo la prima volta e le tiene nella sua memoria: nessuna password da copiare.
// Indirizzi: GET /vapid · POST /sub {sub, ctx} · POST /unsub {endpoint} · GET / (stato)

import { DurableObject } from 'cloudflare:workers';
import { Hub } from './hub.js';

const ORIGINS = /^(https:\/\/the2000demon\.github\.io|http:\/\/localhost(:\d+)?)$/;
function cors(req) {
  const o = req.headers.get('Origin') || '';
  return ORIGINS.test(o) ? { 'Access-Control-Allow-Origin': o, 'Access-Control-Allow-Methods': 'GET,POST,OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type', 'Access-Control-Max-Age': '86400', Vary: 'Origin' } : { Vary: 'Origin' };
}

export class Mittente extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    const sql = ctx.storage.sql;
    this.hub = new Hub({ exec: (q, ...b) => sql.exec(q, ...b) }, fn => ctx.storage.transactionSync(fn), ms => ctx.storage.setAlarm(ms), { base: env.BASE_URL, espn: env.ESPN_URL });
    this.hits = new Map(); // iscrizioni per indirizzo IP nell'ultima ora (contro gli abusi)
  }
  async tick() { return this.hub.tick(); }
  async alarm() { await this.hub.drain(); }
  async api(path, method, body, ip) {
    if (path === '/vapid') return [200, { key: (await this.hub.vapid()).pub }];
    if (path === '/' && method === 'GET') return [200, this.hub.status()];
    if (method !== 'POST' || (path !== '/sub' && path !== '/unsub')) return [404, { ok: false }];
    const h = Math.floor(Date.now() / 3600000), k = ip + '|' + h, n = (this.hits.get(k) || 0) + 1;
    if (this.hits.size > 5000) this.hits.clear(); this.hits.set(k, n);
    if (n > 30) return [429, { ok: false, err: 'troppe richieste' }];
    return path === '/sub' ? this.hub.subscribe(body) : this.hub.unsubscribe(body);
  }
}

const hub = env => env.MITTENTE.get(env.MITTENTE.idFromName('fantaai'));

export default {
  async fetch(req, env) {
    const c = cors(req), url = new URL(req.url);
    if (req.method === 'OPTIONS') return new Response(null, { headers: c });
    let body = null; if (req.method === 'POST') { try { body = JSON.parse((await req.text()).slice(0, 30000)); } catch (e) { body = null; } }
    try {
      const [st, o] = await hub(env).api(url.pathname, req.method, body, req.headers.get('CF-Connecting-IP') || '');
      return new Response(JSON.stringify(o), { status: st, headers: { 'Content-Type': 'application/json', ...c } });
    } catch (e) { return new Response(JSON.stringify({ ok: false, err: String(e) }), { status: 500, headers: { 'Content-Type': 'application/json', ...c } }); }
  },
  scheduled(ev, env, ctx) { ctx.waitUntil(hub(env).tick()); },
};
