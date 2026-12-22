# berling11-app

Dati e aggiornamenti per l'app FantaBussola (prima FantaAI) (fantacalcio, lega Zio Ricky Enjoyers).

- `index.html`: la pagina dell'app
- `app.json`: partite della giornata e giocatori, per le notifiche live
- `live/gNN.json`: formazioni lette da Leghe, risultati e highlights della giornata
- `FantaAI.apk` e `apk.json`: ultima versione dell'app; l'app propone da sola l'aggiornamento
- `FantaAI.exe` e `exe.json`: app per PC Windows (si installa da sola, si aggiorna da sola); sorgente in `src/app-pc/`
- `scarica.html`: pagina di download per gli amici (Windows e Android)
- `src/`: sorgenti della pagina e dati della giornata
- `robot/` e `.github/workflows/aggiorna-dati.yml`: robot che ogni 15 minuti aggiorna probabili, orari, risultati,
  classifica e highlights (Shorts) da fonti pubbliche e cambia giornata da solo. Leghe resta manuale.

Contiene solo dati della lega. Nessuna password: la chiave di firma è un segreto di GitHub (MANIFEST_KEY).
