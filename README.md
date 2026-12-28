# berling11-app

Dati e aggiornamenti per l'app FantaBussola (prima FantaAI): ognuno sceglie la sua rosa e l'app consiglia formazione, scambi e asta dalle statistiche vere delle partite.

- `index.html`: la pagina dell'app
- `app.json`: partite della giornata, per le notifiche live
- `live/gNN.json`: risultati, notizie su infortuni e highlights della giornata
- `FantaAI.apk` e `apk.json`: ultima versione dell'app; l'app propone da sola l'aggiornamento
- `FantaAI.exe` e `exe.json`: app per PC Windows (si installa da sola, si aggiorna da sola); sorgente in `src/app-pc/`
- `scarica.html`: pagina di download per gli amici (Windows e Android)
- `src/`: sorgenti della pagina e dati della giornata
- `robot/` e `.github/workflows/aggiorna-dati.yml`: robot che ogni 15 minuti aggiorna rose, marcatori, orari, risultati,
  classifica (football-data.org; calendario da openfootball), notizie e mercato (Google News) e highlights, e cambia giornata da solo.

Nessun dato di Fantacalcio.it o Leghe. Nessuna password né chiave: sono segreti di GitHub (MANIFEST_KEY, FOOTBALLDATA_KEY).
Football data provided by the Football-Data.org API.
