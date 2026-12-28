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
        ('Donyell Malen', 'A', 'roma'), ('Lorenzo Lucca', 'A', 'napoli'), ('Giovanni Di Lorenzo', 'D', 'napoli')]
nomi = [g[0] for g in GIOC]
CG = S.alias_cognomi(nomi, True)
rows = []
for i, (n, r, c) in enumerate(GIOC):
    x = [10000000 + i, n, r, A.CODE[c]] + [0] * (len(S.PCOLS) - 5) + [CG[n]]
    rows.append(x)
tmp = tempfile.mkdtemp()
os.makedirs(os.path.join(tmp, 'data'))
json.dump({'cols': S.PCOLS, 'p': rows}, open(os.path.join(tmp, 'data', 'seriea_giocatori.json'), 'w'))
A.SRC = tmp
err = 0


def check(cond, msg):
    global err
    if not cond:
        err += 1
        print('SBAGLIATO', msg)


# forme: alias solo se indicano un giocatore solo e non sono il nome proprio di nessuno
check(CG['Juan David Cabal'].split('|') == ['David Cabal', 'Cabal'], CG['Juan David Cabal'])
check('Kalulu' in CG['Pierre Kalulu Kyatengwa'].split('|'), CG['Pierre Kalulu Kyatengwa'])
check(CG['Giovanni Di Lorenzo'] == 'Di Lorenzo', CG['Giovanni Di Lorenzo'])
check(A.surname('Donyell Malen') == 'Malen' and A.forme('Juan David Cabal') == ['David Cabal', 'Cabal'], 'surname/forme')

CASI = [  # (titolo, atteso: None oppure (nome nel listone, squadra, stato))
    ('Luiz Henrique, trattativa con la Roma', None),
    ('Roberto Fernandez verso il Milan?', None),
    ('Gabriel Sara, trattativa con la Roma', None),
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

# infortuni: gli alias portano alla stessa chiave del giocatore (con una fonte sola resta "a rischio": regola delle 2 fonti)
d = {'giocatori': [], 'lega': {}}
ora = A.now()
it = [{'t': 'Juventus, Cabal infortunato: lesione muscolare', 's': 'x', 'd': ora - dt.timedelta(hours=3), 'l': ''},
      {'t': 'Juventus, stop per Kalulu: lesione al flessore', 's': 'y', 'd': ora - dt.timedelta(hours=2), 'l': ''}]
NI = A.notizie(d, items=it, tutti={'p': rows})
NI = NI[0] if isinstance(NI, tuple) else NI
check((NI.get('david cabal|juventus') or {}).get('k0') in ('out', 'dub'), 'Cabal %s' % NI)
check((NI.get('kalulu kyatengwa|juventus') or {}).get('k0') == 'out', 'Kalulu %s' % NI)
print('test_cognomi: %d errori' % err)
sys.exit(1 if err else 0)
