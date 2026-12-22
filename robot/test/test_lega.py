"""Prova: con Leghe non leggibile la giornata di lega si chiude lo stesso, con le formazioni probabili (prob_xi),
e la classifica resta coerente (punti = 3V + N, giornate uguali per tutti). Uso: python robot/test/test_lega.py"""
import copy, json, os, sys
QUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(QUI))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
import aggiorna as A  # noqa: E402
A.log = lambda *a: None
d = json.load(open(os.path.join(ROOT, 'src', 'data', 'g16.json'), encoding='utf-8'))
live = json.load(open(os.path.join(ROOT, 'live', 'g16.json'), encoding='utf-8'))
err = []
for s in d['lega']['squadre']:
    f = A.prob_xi(d, s['nome'])
    if not f or len(f['tit']) != 11 or sum(1 for x in f['tit'] if x[0] == 'P') != 1:
        err.append('formazione probabile non valida: ' + s['nome'])
c = copy.deepcopy(d)
c['lega']['classifica'] = [dict(x, g=c['lega']['giornata_lega'] - 1) for x in c['lega']['classifica']]
if not A.chiudi_giornata_lega(c, live):
    err.append('giornata non chiusa')
else:
    cl = c['lega']['classifica']
    if len({x['g'] for x in cl}) != 1 or any(x['pt'] != 3 * x['v'] + x['n'] for x in cl):
        err.append('classifica incoerente')
    if c['lega']['giornata_lega'] not in c['lega']['stimate']:
        err.append('giornata non segnata come stimata')
for e in err:
    print('SBAGLIATO', e)
print('lega: errori %d' % len(err))
sys.exit(1 if err else 0)
