"""Ruoli da controllare: confronto football-data / Wikidata e abbinamento per data di nascita. Nessuna rete."""
import os, sys, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import ruoli

err = 0
def ok(c, m):
    global err
    if not c:
        err += 1; print('ERRORE', m)

ok(ruoli.incerto('A', ['centrocampista']), 'Zaccagni A ma centrocampista = incerto')
ok(ruoli.incerto('A', ['attaccante', 'centrocampista']), 'Zaniolo A e centrocampista = incerto')
ok(ruoli.incerto('A', ['trequartista', 'ala sinistra']), 'Pedro A trequartista/ala = incerto')
ok(not ruoli.incerto('A', ['attaccante']), 'centravanti A = sicuro')
ok(not ruoli.incerto('A', []), 'senza dati Wikidata = niente segno')
ok(ruoli.incerto('C', ['attaccante']), 'C ma attaccante = incerto')
ok(not ruoli.incerto('C', ['mezzala']), 'C mezzala = sicuro')
ok(ruoli.incerto('D', ['centrocampista']), 'D ma centrocampista (quinto) = incerto')
ok(not ruoli.incerto('D', ['terzino', 'centrocampista']), 'D terzino = sicuro')
ok(not ruoli.incerto('P', ['attaccante']), 'portiere mai incerto')

righe = [[1, 'Mattia Zaccagni', 'A', 'LAZ'], [2, 'Anouar El Azzouzi', 'C', 'X'], [3, 'Kaiki', 'D', 'CRE'], [4, 'Pedro Gonçalves', 'A', 'FIO'], [5, 'Kenan Yıldız', 'A', 'JUV']]
nasc = {'1': '1995-06-16', '2': '2001-05-29', '3': '2002-03-08', '4': '1998-06-28', '5': '2005-05-04'}
W = [{'dob': '1995-06-16T00:00:00Z', 'pLabel': 'Mattia Zaccagni', 'pos': 'centrocampista'},
     {'dob': '1995-06-16T00:00:00Z', 'pLabel': 'Mario Rossi', 'pos': 'portiere'},
     {'dob': '2001-05-29T00:00:00Z', 'pLabel': 'Anouar El Azzouzi', 'pos': 'centrocampista'},
     {'dob': '2001-05-29T00:00:00Z', 'pLabel': 'Oussama El Azzouzi', 'pos': 'centrocampista'},
     {'dob': '1998-06-28T00:00:00Z', 'pLabel': 'Pedro Gonçalves', 'alts': 'Pote', 'pos': 'trequartista|ala sinistra'},
     {'dob': '2005-05-04T00:00:00Z', 'pLabel': 'Kenan Yildiz', 'pos': 'ala'}, {'dob': '2005-05-04T00:00:00Z', 'pLabel': 'Kenan Rossi', 'pos': 'portiere'}]
A = ruoli.abbina(righe, nasc, W)
ok(A.get('1') == ['centrocampista'], 'Zaccagni abbinato per data e nome: %s' % A.get('1'))
ok(A.get('2') == ['centrocampista'], 'gemelli El Azzouzi: il nome intero decide')
ok('3' not in A, 'nessuno su Wikidata = niente')
ok(A.get('4') == ['trequartista', 'ala sinistra'], 'Pedro: lettere speciali')
ok(A.get('5') == ['ala'], 'Yıldız: ı come i, vince il cognome')

L = {'cols': ['fid', 'nome', 'r', 'sq'], 'p': [list(r) for r in righe]}
ruoli.segna(L, A)
ok(L['cols'][-1] == 'ri' and [r[-1] for r in L['p']] == [1, 0, 0, 1, 1], 'colonna ri in fondo: %s' % [r[-1] for r in L['p']])
ruoli.segna(L, A)
ok(len(L['cols']) == 5 and all(len(r) == 5 for r in L['p']), 'segna due volte non aggiunge colonne')
ok([r[2] for r in L['p']] == ['A', 'C', 'D', 'A', 'A'], 'il ruolo di football-data non cambia')

# cache: Wikidata giù = resta quella di prima
with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, 'c.json'); json.dump({'1': ['ala']}, open(p, 'w'))
    def giu(_):
        raise OSError('rete')
    st = {}
    c = ruoli.aggiorna(p, righe, {k: [v] for k, v in nasc.items()}, st, log=lambda *a: None, sparql=giu, adesso=10 ** 9)
    ok(c == {'1': ['ala']} and 'ruoli' not in st, 'Wikidata giù: cache vecchia, riprova')
    c = ruoli.aggiorna(p, righe, {k: [v] for k, v in nasc.items()}, st, log=lambda *a: None, sparql=lambda date: W, adesso=10 ** 9)
    ok(c.get('4') and st.get('ruoli') == 10 ** 9, 'lettura riuscita salva cache e ora')
    c2 = ruoli.aggiorna(p, righe, {k: [v] for k, v in nasc.items()}, st, log=lambda *a: None, sparql=giu, adesso=10 ** 9 + 3600)
    ok(c2 == c, 'entro 7 giorni non rilegge')

print('test_ruoli: errori', err)
sys.exit(1 if err else 0)
