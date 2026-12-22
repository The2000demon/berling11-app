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
# notizia uscita dopo il calcio d'inizio: non cambia la formazione probabile
c2 = copy.deepcopy(d)
t0 = A.prob_xi(c2, c2['lega']['squadre'][0]['nome'])
x = t0['tit'][1]
m = next(m for m in c2['partite'] if x[2] in (m['casa'], m['trasf']))
ko = A.parse_ko(m['ko'])
ko = ko if ko.tzinfo else ko.replace(tzinfo=A.dt.timezone(A.dt.timedelta(hours=1)))
c2['news_inf'] = {A.nrm(A.surname(x[1])) + '|' + x[2]: {'k': 'out', 't': 'infortunato', 'd': (ko + A.dt.timedelta(hours=2)).isoformat()}}
if x not in A.prob_xi(c2, c2['lega']['squadre'][0]['nome'])['tit']:
    err.append('notizia dopo la partita usata per la formazione probabile')
c2['news_inf'] = {A.nrm(A.surname(x[1])) + '|' + x[2]: {'k': 'out', 't': 'infortunato', 'd': (ko - A.dt.timedelta(hours=20)).isoformat()}}
if x in A.prob_xi(c2, c2['lega']['squadre'][0]['nome'])['tit']:
    err.append('notizia prima della partita ignorata')
# schede: gol e rigori sbagliati uguali al listone
Ls = json.load(open(os.path.join(ROOT, 'src', 'data', 'seriea_giocatori.json'), encoding='utf-8'))
c3 = copy.deepcopy(d)
A.schede_da_listone(c3, Ls)
C = Ls['cols']; by = {str(r[0]): r for r in Ls['p']}
for fid, k in c3['lega']['schede'].items():
    r = by.get(str(fid))
    if r and (k.get('gol') != r[C.index('gol')] or k.get('rs') != max(0, r[C.index('rigt')] - r[C.index('rig')])):
        err.append('scheda %s: gol o rigori sbagliati diversi dal listone' % fid); break
for e in err:
    print('SBAGLIATO', e)
print('lega: errori %d' % len(err))
sys.exit(1 if err else 0)
