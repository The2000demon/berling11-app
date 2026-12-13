# Notifiche per iPhone (e browser): il "mittente" su Cloudflare

L'app Android e quella per PC controllano le partite da sole. Un iPhone invece non può farlo con una web app:
le notifiche devono arrivare da un server. Questo server è un piccolo programma gratuito su **Cloudflare Workers**
che ogni minuto, solo durante le partite, legge ESPN come fa l'APK e manda le notifiche con gli **stessi testi**.

- Il codice è in questa cartella: `src/livecore.js` è la copia fedele di `LiveCore.java` / `LiveCore.cs`.
  **Se cambi i testi delle notifiche in una delle app, cambiali anche qui.**
- Le chiavi delle notifiche (VAPID) le crea il mittente da solo la prima volta e le tiene nella sua memoria
  (un Durable Object con SQLite, gratuito). Non c'è nessuna password da copiare o da mettere su GitHub.
- Cosa salva: per ogni telefono iscritto l'indirizzo anonimo delle notifiche e la squadra seguita (con avversario).

## Da fare una volta sola (Jordi, circa 10 minuti)

1. Vai su https://dash.cloudflare.com/sign-up e crea un account gratuito (basta una email).
2. Nel menu a sinistra apri **Workers e Pages** (in inglese "Workers & Pages") → **Crea** → **Importa un repository** ("Import a repository").
3. Collega GitHub e scegli il repository **berling11-app**.
4. Nelle impostazioni di build:
   - **Nome progetto**: `fantaai-push`
   - **Directory principale** (root directory): `push`
   - **Comando di deploy**: lascia `npx wrangler deploy`
   - in **Impostazioni avanzate → Percorsi di build da osservare** (build watch paths) scrivi `push/*`,
     così non ricompila ogni volta che il robot aggiorna i dati.
5. Premi **Distribuisci** (Deploy). Alla fine Cloudflare mostra un indirizzo tipo
   `https://fantaai-push.TUONOME.workers.dev`. **Mandalo a Claude**: va scritto nella pagina (`var PUSH` in `src/template.html`).
6. Controllo: aprendo quell'indirizzo nel browser vedi `{"ok":true,"iscritti":0,...}`.

Da lì in poi si aggiorna da solo a ogni modifica della cartella `push/` sulla repo.

## Limiti del piano gratuito
Ogni giro manda al massimo 40 notifiche e, se ne restano, continua un secondo dopo. Massimo 300 telefoni iscritti.
Lo stato si vede aprendo l'indirizzo del mittente (iscritti, ultimo giro, eventuale errore).
