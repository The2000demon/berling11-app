/* FantaBussola web (iPhone "Aggiungi a Home", Chrome, Edge): funziona anche senza rete e riceve le notifiche.
   La pagina si prende fresca quando c'è rete; se la rete non risponde entro 3 secondi (o manca) si apre l'ultima copia salvata,
   e intanto quella nuova si salva per la volta dopo. I dati live (.json) non passano da qui: li legge la pagina. */
const C = 'fantaai-v1';
self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil(caches.open(C).then(c => c.addAll(['./', 'icone/icon-192.png']).catch(() => {}))); });
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k !== C) await caches.delete(k);
  await self.clients.claim();
})()));
self.addEventListener('fetch', e => {
  const r = e.request; if (r.method !== 'GET' || r.mode !== 'navigate') return;
  const u = new URL(r.url); const scope = new URL(self.registration.scope);
  if (u.origin !== location.origin || !(u.pathname === scope.pathname || u.pathname === scope.pathname + 'index.html')) return; // solo la pagina dell'app
  const net = fetch(r, { cache: 'no-cache' }).then(n => { if (n.ok) { const k = n.clone(); e.waitUntil(caches.open(C).then(c => c.put('./', k))); } return n; });
  e.waitUntil(net.catch(() => {}));
  e.respondWith((async () => {
    const old = await caches.match('./');
    if (!old) return net;
    const t = new Promise(res => setTimeout(() => res(null), 3000));
    try { return (await Promise.race([net, t])) || old; } catch (x) { return old; }
  })());
});
/* Notifiche dal mittente (cartella push/ della repo): stesso testo dell'app Android e PC.
   Lo stesso evento (tag) aggiorna la notifica già arrivata senza suonare (tipo di gol e assist arrivati dopo).
   Se l'avevi già chiusa ricompare senza suono: iPhone e Chrome vogliono sempre una notifica visibile per ogni messaggio. */
self.addEventListener('push', e => {
  let d = {}; try { d = e.data ? e.data.json() : {}; } catch (x) { d = { body: e.data && e.data.text() }; }
  e.waitUntil((async () => {
    const open = d.tag ? (await self.registration.getNotifications({ tag: d.tag })).length > 0 : false;
    await self.registration.showNotification(d.title || 'FantaBussola', {
      body: d.body || '', tag: d.tag || undefined, icon: 'icone/icon-192.png', data: { url: './#live' }, renotify: false, silent: !!d.upd && !open });
  })());
});
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil((async () => {
    const all = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    for (const w of all) { if ('focus' in w) { await w.focus(); w.postMessage({ go: 'live' }); return; } }
    await self.clients.openWindow(e.notification.data.url);
  })());
});
