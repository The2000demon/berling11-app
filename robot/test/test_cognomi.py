"""Cognomi coi nomi completi di football-data (base statistiche vere): omonimi e nomi di tre parole.
Listone finto in una cartella temporanea. Uso: python robot/test/test_cognomi.py"""
import datetime as dt, json, os, sys, tempfile
QUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(QUI))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
import aggiorna as A  # noqa: E402
import statistiche as S  # noqa: E402

GIOC = [('Luis Henrique', 'C', 'inter'), ('Valentín Fernández', 'D', 'como'), ('Tiago Gabriel', 'D', 'lecce'),
        ('Juan David Cabal', 'D', 'juventus'), ('Pierre Kalulu Kyatengwa', 'D', 'juventus'), ('David Neres', 'A', 'napoli'),
        ('Donyell Malen', 'A', 'roma'), ('Marcus Thuram', 'A', 'inter'), ('Mateus Fernandes', 'C', 'lazio'), ('Sebastiano Esposito', 'A', 'cagliari'), ('Pio Esposito', 'A', 'inter'),
        ('Rafael Marín', 'D', 'napoli'), ('Keïta Baldé', 'A', 'monza'), ('Khéphren Thuram-Ulien', 'C', 'juventus'), ('Lorenzo Lucca', 'A', 'napoli'), ('Giovanni Di Lorenzo', 'D', 'napoli')]
nomi = [g[0] for g in GIOC]
CG = S.alias_cognomi(nomi, True, {g[0]: A.CODE[g[2]] for g in GIOC})
rows = []
for i, (n, r, c) in enumerate(GIOC):
    x = [10000000 + i, n, r, A.CODE[c]] + [0] * (len(S.PCOLS) - 5) + [CG[n]]
    rows.append(x)
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, 'data'))
json.dump({'cols': S.PCOLS, 'p': rows, 'np': sorted(S.nomi_propri(nomi)), 'nx': sorted(A.nc_escl()), 'ni': sorted(A.INIZIO), 'pa': sorted(S.PARTICELLE)}, open(os.path.join(tmp, 'data', 'seriea_giocatori.json'), 'w'))
A.SRC = tmp
err = 0


def check(cond, msg):
    global err
    if not cond:
        err += 1
        print('SBAGLIATO', msg)


# forme: alias solo se indicano un giocatore solo e non sono il nome proprio di nessuno
check(CG['Juan David Cabal'].split('|')[:2] == ['David Cabal', 'Cabal'], CG['Juan David Cabal'])
check('Kalulu' in CG['Pierre Kalulu Kyatengwa'].split('|'), CG['Pierre Kalulu Kyatengwa'])
check(CG['Giovanni Di Lorenzo'].split('|')[0] == 'Di Lorenzo' and 'Lorenzo' not in CG['Giovanni Di Lorenzo'].split('|'), CG['Giovanni Di Lorenzo'])
check('Thuram' in CG['Khéphren Thuram-Ulien'].split('|') and CG['Marcus Thuram'].split('|')[0] == 'Thuram', CG['Khéphren Thuram-Ulien'])
check('David' not in S.alias_cognomi(['Juan David Cabal'], True)['Juan David Cabal'].split('|'), 'alias David senza un David nel listone')
check(A.surname('Donyell Malen') == 'Malen' and A.forme('Juan David Cabal')[:2] == ['David Cabal', 'Cabal'], 'surname/forme %s' % A.forme('Juan David Cabal'))

CASI = [  # (titolo, atteso: None oppure (nome nel listone, squadra, stato))
    ('Luiz Henrique, trattativa con la Roma', None),
    ('Roberto Fernandez verso il Milan?', None),
    ('Gabriel Sara, trattativa con la Roma', None),
    ('Gabriel Sara verso il Napoli: trattativa', None),  # titolo corto: non è "tutto maiuscole"
    ('Bryan Fernandes verso il Napoli', None),
    ('Napoli, Sebastiano Esposito sempre più vicino: trattativa', ('Sebastiano Esposito', 'napoli', 'trattativa')),
    ('Pio Esposito verso la Roma?', ('Pio Esposito', 'roma', 'voce')),
    ('Khephren Thuram a un passo dal Napoli', ('Khéphren Thuram-Ulien', 'napoli', 'trattativa')),
    ('Marcus Thuram a un passo dal Napoli', ('Marcus Thuram', 'napoli', 'trattativa')),
    ('Sampdoria, ufficiale il rinnovo di Lorenzo Insigne fino al 2028', None),
    ('Rafa Marín verso il Milan?', ('Rafael Marín', 'milan', 'voce')),
    ('Riecco Thuram: il Napoli ci prova, trattativa', None),
    ('Tiago Gabriel piace al Milan', ('Tiago Gabriel', 'milan', 'voce')),
    ('Luis Henrique verso il Milan?', ('Luis Henrique', 'milan', 'voce')),
    ('Cabal verso il Milan?', ('Juan David Cabal', 'milan', 'voce')),
    ('Kalulu a un passo dal Milan', ('Pierre Kalulu Kyatengwa', 'milan', 'trattativa')),
    ('Di Lorenzo piace alla Juventus', ('Giovanni Di Lorenzo', 'juventus', 'voce')),
]
for t, att in CASI:
    r = A.mercato_assegna('Calciomercato: ' + t, rows)
    got = None if not r else (r[0][1], r[1], r[2])
    check(got == att, '%s atteso %s | %s' % (got, att, t))

# omonimo fuori listone già nel Radiomercato (Balde del Barcellona): serve il nome proprio o il club
r = A.mercato_assegna('Dalla Spagna: il Napoli offre 18 milioni per Balde', rows, (), {'balde'})
check(r is None, 'Balde del Barcellona dato a Keïta Baldé: %s' % (r and r[0][1]))
r = A.mercato_assegna('Calciomercato: Keita Balde verso il Torino?', rows, (), {'balde'})
check(r is not None and r[0][1] == 'Keïta Baldé', 'Keita Balde col nome proprio: %s' % (r and r[0][1]))

# infortuni: gli alias portano alla stessa chiave del giocatore; omonimi e cognomi col trattino decisi da nome e club
d = {'giocatori': [], 'lega': {}}
ora = A.now()
TIT = [('Juventus, Cabal infortunato: lesione muscolare', 'x'), ('Juventus, stop per Kalulu: lesione al flessore', 'y'),
       ('Roma, Luiz Henrique out: lesione', 'x'), ('Luiz Henrique, lesione: Roma in ansia', 'y'),
       ('Juventus, Thuram out', 'x'), ('Khephren Thuram, lesione', 'y'),
       ('Inter, Bryan Henrique out', 'x'), ('Bryan Henrique, lesione', 'y'),
       ('Lecce, l\u2019infortunio di Tiago Gabriel', 'x'), ('Lecce, si ferma Tiago Gabriel: lesione', 'y')]
it = [{'t': t, 's': f, 'd': ora - dt.timedelta(hours=6 - i), 'l': ''} for i, (t, f) in enumerate(TIT)]
NI = A.notizie(d, items=it, tutti={'p': rows})
NI = NI[0] if isinstance(NI, tuple) else NI
check((NI.get('david cabal|juventus') or {}).get('k0') in ('out', 'dub'), 'Cabal %s' % NI.keys())
check((NI.get('kalulu kyatengwa|juventus') or {}).get('k0') == 'out', 'Kalulu %s' % NI.keys())
check('henrique|inter' not in NI, 'Luiz Henrique della Roma messo a Luis Henrique: %s' % NI.get('henrique|inter'))
check('thuram|inter' not in NI, 'Khephren messo a Marcus Thuram: %s' % NI.get('thuram|inter'))
check('henrique|inter' not in NI, 'Bryan Henrique messo a Luis Henrique')
check((NI.get('gabriel|lecce') or {}).get('nf') == 2, 'apostrofo tipografico: %s' % NI.get('gabriel|lecce'))
check((NI.get('thuram|juventus') or {}).get('k') == 'out', 'Khephren Thuram %s' % NI.get('thuram|juventus'))

# stesso esito nella pagina (newsAssegna) e nel robot (news_assegna), titolo per titolo
import subprocess  # noqa: E402
gioc = [(A.nrm(A.surname(g[0])) + '|' + g[2], A.nrm(f), g[2], g[0]) for g in GIOC for f in A.forme(g[0]) if len(A.nrm(f)) >= 4]
TT = [t for t, _ in TIT] + ['Il Mister Vuole Lucca, lesione', 'Gabriel Sara infortunato', 'Tiago Gabriel infortunato', 'Bomber Lucca, lesione',
      'Sampdoria, lesione per Lorenzo Insigne', 'Napoli, lesione per Di Lorenzo', 'Rafa Marín infortunato', 'Pio Esposito infortunato, Inter in ansia']
py = [sorted(A.news_assegna(t, gioc, A.seriea_cognomi())) for t in TT]
js = json.loads(subprocess.run(['node', os.path.join(QUI, 'test_cognomi.js'), tmp, json.dumps(gioc), json.dumps(TT)],
                               capture_output=True, text=True, check=True).stdout)
check(any(k == 'lucca|napoli' for k, _ in py[TT.index('Il Mister Vuole Lucca, lesione')]), 'titolo tutto maiuscole: %s' % py[TT.index('Il Mister Vuole Lucca, lesione')])
ri = lambda t: [x[0] for x in py[TT.index(t)]]
check(ri('Bomber Lucca, lesione') == ['lucca|napoli'], 'Bomber Lucca %s' % ri('Bomber Lucca, lesione'))
check(ri('Sampdoria, lesione per Lorenzo Insigne') == [], 'Lorenzo Insigne preso per Di Lorenzo')
check(ri('Napoli, lesione per Di Lorenzo') == ['di lorenzo|napoli'], 'Di Lorenzo %s' % ri('Napoli, lesione per Di Lorenzo'))
check(ri('Rafa Marín infortunato') == ['marin|napoli'], 'Rafa Marin %s' % ri('Rafa Marín infortunato'))
for t, a, b in zip(TT, py, js):
    check([list(x) for x in a] == sorted(b), 'JS/Python diversi: %s | py %s js %s' % (t, a, b))
# voci già salvate con una fonte che parla di un altro: la fonte si toglie, e la voce se resta senza fonti
A.log = lambda *a: None
iso = ora.isoformat(timespec='minutes')
d = {'radiomercato': [
    {'chi': 'Di Lorenzo', 'club': 'napoli', 'verso': 'rinnovo', 'stato': 'voce', 'testo': 'x', 'iso': iso, 'auto': True, 'nf': 1,
     'f': [['x', 'Sampdoria, ufficiale il rinnovo di Lorenzo Insigne fino al 2028', 'rinnovo', iso, '']]},
    {'chi': 'Lucca', 'club': 'napoli', 'verso': 'Real Sociedad', 'stato': 'voce', 'testo': 'Lucca, sondaggio della Real Sociedad', 'iso': iso, 'auto': True, 'nf': 1,
     'f': [['x', 'Lucca, sondaggio della Real Sociedad', 'voce', iso, '']]}]}
A.mercato(d, {'p': rows}, items=[])
check([x['chi'] for x in d['radiomercato']] == ['Lucca'], 'pulizia voci salvate: %s' % d['radiomercato'])
print('test_cognomi: %d errori' % err)
sys.exit(1 if err else 0)
