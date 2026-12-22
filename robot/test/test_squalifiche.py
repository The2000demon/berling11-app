"""Prova: una squalifica conta solo se la notizia è uscita DOPO la partita precedente del club (d['ko_prec']),
anche con turni infrasettimanali o soste. Gli infortuni non sono toccati da questa regola.
Uso: python robot/test/test_squalifiche.py"""
import datetime as dt, os, sys
QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(QUI)), 'robot'))
import aggiorna as A  # noqa: E402

A.seriea_cognomi = lambda: set()
ora = A.now()
iso = lambda giorni, ore=0: (ora - dt.timedelta(days=giorni, hours=ore)).isoformat(timespec='minutes')
d = {'ko_prec': {
    'inter': iso(5),        # giornata del weekend scorso
    'milan': iso(1),        # turno infrasettimanale: ha giocato ieri
    'roma': iso(14),        # dopo una sosta
}}
prima = {
    'rossi|inter': {'k': 'out', 't': 'Inter, Rossi squalificato: salta la prossima', 's': 'x', 'd': iso(6)},       # prima della partita: già scontata
    'bianchi|inter': {'k': 'out', 't': 'Giudice sportivo: Bianchi fermato un turno', 's': 'x', 'd': iso(3)},        # dopo: conta
    'verdi|milan': {'k': 'out', 't': 'Milan, Verdi squalificato per un turno', 's': 'x', 'd': iso(3)},              # prima del turno di ieri: scontata
    'neri|milan': {'k': 'out', 't': 'Neri espulso, squalifica di una giornata', 's': 'x', 'd': iso(0, 12)},         # dopo ieri: conta
    'gialli|roma': {'k': 'out', 't': 'Roma, Gialli squalificato', 's': 'x', 'd': iso(6)},                           # dopo la sosta: conta
    'blu|inter': {'k': 'out', 't': 'Inter, Blu infortunato: lesione', 's': 'x', 'd': iso(6)},                       # infortunio: resta
    'viola|lazio': {'k': 'out', 't': 'Lazio, Viola squalificato', 's': 'x', 'd': iso(6)},                           # club senza orario: resta
}
atteso = {'rossi|inter': False, 'bianchi|inter': True, 'verdi|milan': False, 'neri|milan': True,
          'gialli|roma': True, 'blu|inter': True, 'viola|lazio': True}
out, _ = A.notizie(d, items=[], prima=prima)
err = [k for k, v in atteso.items() if (k in out) != v]
for k in err:
    print('SBAGLIATO', k, 'atteso', 'tenuto' if atteso[k] else 'tolto')
# ko_prec al cambio giornata: orari in UTC per club
kp = A.ko_prec({'partite': [{'casa': 'inter', 'trasf': 'milan', 'ko': '2026-12-23T20:45:00+01:00'}, {'casa': 'roma', 'trasf': 'lazio', 'ko': '2026-12-23T18:30'}]})
if kp != {'inter': '2026-12-23T19:45+00:00', 'milan': '2026-12-23T19:45+00:00', 'roma': '2026-12-23T17:30+00:00', 'lazio': '2026-12-23T17:30+00:00'}:
    print('SBAGLIATO ko_prec', kp); err.append('ko_prec')
print('squalifiche: errori %d su %d' % (len(err), len(atteso) + 1))
sys.exit(1 if err else 0)
