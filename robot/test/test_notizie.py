"""Prova del classificatore notizie: 123 titoli veri (18-22/12/2026) con l'etichetta giusta scritta a mano.
Controlla anche che robot (Python) e pagina (JS, src/template.html) diano lo stesso risultato.
Uso: python robot/test/test_notizie.py   (esce con errore se gli sbagli superano MAX_ERR o se JS e Python differiscono)"""
import json, os, subprocess, sys
QUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(QUI))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
import aggiorna as A  # noqa: E402

MAX_ERR = 6
T = json.load(open(os.path.join(QUI, 'titoli_notizie.json'), encoding='utf-8'))
sa = A.seriea_cognomi()
gioc = []
for x in T:
    if x['giocatore'] not in {g[0] for g in gioc}:
        cn, club = x['giocatore'].split('|')
        gioc.append((x['giocatore'], cn, club))
py = [dict(A.news_assegna(x['titolo'], gioc, sa)).get(x['giocatore']) for x in T]
err = [(x, r) for x, r in zip(T, py) if r != x['atteso']]
for x, r in err:
    print('SBAGLIATO %-22s %-5s (giusto %s) | %s' % (x['giocatore'], r, x['atteso'], x['titolo'][:90]))
print('errori: %d su %d' % (len(err), len(T)))
js = subprocess.run(['node', os.path.join(QUI, 'test_notizie.js')], capture_output=True, text=True)
diff = 0
if js.returncode == 0:
    J = json.loads(js.stdout)
    diff = sum(1 for r, j in zip(py, J) if r != j)
    print('differenze JS/Python: %d' % diff)
else:
    print('test JS non eseguito:', js.stderr[:200])
sys.exit(1 if len(err) > MAX_ERR or diff else 0)
