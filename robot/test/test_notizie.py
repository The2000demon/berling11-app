"""Prova del classificatore notizie: titoli veri (18-28/12/2026) con l'etichetta giusta scritta a mano.
Controlla anche che robot (Python) e pagina (JS, src/template.html) diano lo stesso risultato.
Uso: python robot/test/test_notizie.py   (esce con errore se c'è un errore nuovo, non segnato "noto" in titoli_notizie.json, o se JS e Python differiscono)"""
import json, os, subprocess, sys
QUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(QUI))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
import aggiorna as A  # noqa: E402

T = json.load(open(os.path.join(QUI, 'titoli_notizie.json'), encoding='utf-8'))
sa = A.seriea_cognomi()
gioc = []
for x in T:
    if x['giocatore'] not in {g[0] for g in gioc}:
        cn, club = x['giocatore'].split('|')
        gioc.append((x['giocatore'], cn, club))
py = [dict(A.news_assegna(x['titolo'], gioc, sa)).get(x['giocatore']) for x in T]
# errori già noti ("noto": esito sbagliato di oggi) non bloccano: blocca solo un errore nuovo o un noto che cambia
err = [(x, r) for x, r in zip(T, py) if r != x['atteso']]
nuovi = [(x, r) for x, r in err if 'noto' not in x or x['noto'] != r]
for x, r in err:
    print('%s %-22s %-5s (giusto %s) | %s' % ('SBAGLIATO' if (x, r) in nuovi else 'noto     ', x['giocatore'], r, x['atteso'], x['titolo'][:90]))
print('errori: %d su %d (nuovi %d)' % (len(err), len(T), len(nuovi)))
js = subprocess.run(['node', os.path.join(QUI, 'test_notizie.js')], capture_output=True, text=True)
diff = 0
if js.returncode == 0:
    J = json.loads(js.stdout)
    diff = sum(1 for r, j in zip(py, J) if r != j)
    print('differenze JS/Python: %d' % diff)
else:
    print('test JS non eseguito:', js.stderr[:200])
# notizie salvate rilette: fonte falsa tolta, si ricontano le fonti e il titolo diventa quello buono
A.log = lambda *a: None
ora = A.now().isoformat(timespec='minutes')
pr = {'raimondo|frosinone': {'k': 'out', 'k0': 'out', 'nf': 2, 's': 'a', 'd': ora,
      't': 'Bologna, Raimondo può tornare a gennaio: possibile stop anticipato al prestito',
      'f': [['a', 'Bologna, Raimondo può tornare a gennaio: possibile stop anticipato al prestito'], ['b', 'Frosinone, lesione per Raimondo: out un mese']]}}
o = A.notizie({'giocatori': [{'nome': 'Raimondo', 'club': 'frosinone'}]}, items=[], prima=pr)[0].get('raimondo|frosinone') or {}
rilettura = o.get('k') == 'dub' and o.get('nf') == 1 and o.get('s') == 'b'
print('rilettura notizie salvate:', 'ok' if rilettura else 'SBAGLIATA %s' % o)
sys.exit(1 if nuovi or diff or not rilettura else 0)
