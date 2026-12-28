"""Profili del Radiomercato: abbinamento Wikidata sicuro (data di nascita o club), campi, cache. Nessuna rete."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import profili


def cl(p, v, rank='normal', qual=None):
    c = {'rank': rank, 'mainsnak': {'datavalue': {'value': v}}}
    if qual:
        c['qualifiers'] = qual
    return c


def q(i):
    return {'id': i}


def t(s):
    return {'time': '+%sT00:00:00Z' % s}


E = {
    # Emanuele Rao, Napoli: il giusto
    'Q1': {'id': 'Q1', 'labels': {'it': {'value': 'Emanuele Rao'}}, 'claims': {'P106': [cl('', q('Q937857'))], 'P569': [cl('', t('2006-02-01'))],
                                  'P2048': [cl('', {'amount': '+1.78', 'unit': 'http://www.wikidata.org/entity/Q11573'})],
                                  'P8006': [cl('', q('Q3039938'))], 'P413': [cl('', q('Q201330'))], 'P27': [cl('', q('Q38'))],
                                  'P54': [cl('', q('Q2641')), cl('', q('Q3456'))],
                                  'P166': [cl('', q('Q500'), qual={'P585': [{'datavalue': {'value': t('2024-01-01')}}]}),
                                           cl('', q('Q501'), qual={'P585': [{'datavalue': {'value': t('2025-01-01')}}]}),
                                           cl('', q('Q502'), rank='deprecated')]}},
    # omonimo calciatore, altra data e altro club
    'Q2': {'id': 'Q2', 'labels': {'en': {'value': 'Emanuele Rao'}}, 'claims': {'P106': [cl('', q('Q937857'))], 'P569': [cl('', t('1990-05-05'))], 'P54': [cl('', q('Q9'))]}},
    # omonimo non calciatore
    'Q3': {'id': 'Q3', 'labels': {'it': {'value': 'Emanuele Rao'}}, 'claims': {'P106': [cl('', q('Q36180'))]}},
}
EN = {'Q3039938': 'right-footedness', 'Q789447': 'left-handedness'}
LAB = {'Q201330': 'ala', 'Q38': 'Italia', 'Q2641': 'Società Sportiva Calcio Napoli', 'Q3456': 'Pisa Sporting Club',
       'Q9': 'Cosenza Calcio', 'Q500': 'Premio giovani', 'Q501': 'Golden Boy', 'Q502': 'Premio tolto'}
CHIAMATE = []


def get(p):
    CHIAMATE.append(p)
    if p['action'] == 'wbsearchentities':
        return {'search': [{'id': i} for i in ('Q2', 'Q3', 'Q1')]}
    ids = p['ids'].split('|')
    if p['props'] == 'labels':
        return {'entities': {i: {'labels': dict({'it': {'value': LAB[i]}} if i in LAB else {}, **({'en': {'value': EN[i]}} if i in EN else {}))}
                             for i in ids if i in LAB or i in EN}}
    return {'entities': {i: E[i] for i in ids if i in E}}


def main():
    err = 0

    def ok(c, msg):
        nonlocal err
        if not c:
            err += 1
            print('ERRORE:', msg)

    # 1) con la data di nascita di football-data: solo l'entità con la stessa data
    e, _ = profili.cerca('Emanuele Rao', 'napoli', '2006-02-01', get)
    ok(e and e['id'] == 'Q1', 'data di nascita: scelto %s' % (e and e['id']))
    # 2) senza data: club tra le squadre
    e, lab = profili.cerca('Emanuele Rao', 'napoli', None, get)
    ok(e and e['id'] == 'Q1', 'club: scelto %s' % (e and e['id']))
    # 3) data che non coincide con nessuno (e tutti hanno una data): niente profilo
    e, _ = profili.cerca('Emanuele Rao', 'napoli', '2001-01-01', get)
    ok(e is None, 'data sbagliata deve dare nessun profilo')
    # 4) club che nessuno ha: niente profilo
    e, _ = profili.cerca('Emanuele Rao', 'lecce', None, get)
    ok(e is None, 'club sconosciuto deve dare nessun profilo')
    # 5) campi
    P = profili.da_wikidata(E['Q1'], get)
    ok(P.get('alt') == 178 and P.get('piede') == 'destro' and P.get('ruoli') == ['ala'] and P.get('naz_wd') == 'Italia', 'campi: %s' % P)
    ok(P.get('premi') == [[2025, 'Golden Boy'], [2024, 'Premio giovani']], 'premi (recenti prima, niente deprecati): %s' % P.get('premi'))
    # 5b) la mano (P552 mancino di mano) non è il piede
    e2 = dict(E['Q1'], claims=dict(E['Q1']['claims']))
    e2['claims'].pop('P8006')
    e2['claims']['P552'] = [cl('', q('Q789447'))]
    ok('piede' not in profili.da_wikidata(e2, get), 'mano scambiata per piede')
    # 5c) parole intere: "Internazionale Milano" non è il Milan; l'Inter sì
    E['Q4'] = {'id': 'Q4', 'labels': {'it': {'value': 'Marco Ghezzi'}}, 'claims': {'P106': [cl('', q('Q937857'))], 'P54': [cl('', q('Q631'))]}}
    LAB['Q631'] = 'Football Club Internazionale Milano'
    def get4(p):
        if p['action'] == 'wbsearchentities':
            return {'search': [{'id': 'Q4'}]}
        return get(p)
    ok(profili.cerca('Marco Ghezzi', 'milan', None, get4)[0] is None, 'Inter scambiata per Milan')
    ok((profili.cerca('Marco Ghezzi', 'inter', None, get4)[0] or {}).get('id') == 'Q4', 'Inter non riconosciuta')
    # 5d) chiavi e nomi come la pagina
    ok(profili.chiave({'chi': 'Esposito Se.', 'club': 'sassuolo'}) == 'n:esposito|sassuolo', 'chiave con iniziale')
    ok(profili.chiave({'chi': 'Rasmus Højlund', 'club': 'napoli'}) == 'n:hojlund|napoli', 'chiave ø come la pagina: %s' % profili.chiave({'chi': 'Rasmus Højlund', 'club': 'napoli'}))
    ok(profili.nome_intero('Rao', 'Calciomercato Napoli, Emanuele Rao torna dal prestito') == 'Emanuele Rao', 'nome intero dal titolo')
    ok(profili.nome_intero('Rao', 'Calciomercato Napoli, Rao torna dal prestito') == 'Rao', 'niente nome inventato')
    # 5e) straniero senza club: si cerca nel club da cui viene, non in quello interessato
    ob = profili.obiettivi({'radiomercato': [{'chi': 'Balde', 'club': None, 'da': 'Barcellona', 'verso': 'roma', 'stato': 'voce'}]}, {'p': []})
    ok(ob[0][2] == 'barcellona', 'straniero cercato in %s' % ob[0][2])
    # 6) aggiorna: listone + football-data, chiave per id; nuovo fuori listone con chiave per cognome; cache
    Lst = {'p': [[10000123, 'Emanuele Rao', 'A', 'NAP']]}
    d = {'radiomercato': [{'chi': 'Rao', 'club': 'napoli', 'fid': 10000123, 'stato': 'rientro'},
                          {'chi': 'Rao', 'club': 'napoli', 'fid': 10000123, 'stato': 'voce'},
                          {'chi': 'Mario Bianchi', 'club': 'napoli', 'fid': None, 'nuovo': True},
                          {'chi': 'Rossi e Verdi', 'club': 'inter'},
                          {'chi': 'Emanuele Rao', 'club': None, 'fid': None, 'nuovo': True, 'stato': 'rientro', 'verso': 'napoli'}]}
    S = {'prof': {'10000123': ['2006-02-01', 'Left Winger', 'Italy']}}
    n = profili.aggiorna(d, Lst, S, log=lambda *a: None, get=get, adesso=1_800_000_000)
    pr = d['profili']
    ok(set(pr) == {'f10000123', 'n:bianchi|napoli', 'n:rao|'}, 'chiavi: %s' % sorted(pr))
    ok(pr['n:rao|'].get('wd') == 'Q1', 'rientro senza club: cercato nel club che lo riprende: %s' % pr['n:rao|'])
    ok(pr['f10000123'].get('pos') == 'Ala sinistra' and pr['f10000123'].get('wd') == 'Q1' and pr['f10000123'].get('naz') == 'Italy', 'profilo Rao: %s' % pr['f10000123'])
    ok('wd' not in pr['n:bianchi|napoli'] and pr['n:bianchi|napoli'].get('t'), 'Bianchi non trovato ma segnato: %s' % pr['n:bianchi|napoli'])
    ok(n == 3, 'letture: %d' % n)
    CHIAMATE.clear()
    n = profili.aggiorna(d, Lst, S, log=lambda *a: None, get=get, adesso=1_800_000_000 + 86400)
    ok(n == 0 and not CHIAMATE, 'il giorno dopo non rilegge (cache)')
    n = profili.aggiorna(d, Lst, S, log=lambda *a: None, get=get, adesso=1_800_000_000 + 8 * 86400)
    ok(n == 1, 'dopo 7 giorni riprova solo chi non era stato trovato: %d' % n)
    # 7) errore di rete: nessun crash, profilo football-data resta
    NR = []
    def rotto(p):
        NR.append(1)
        raise OSError('rete')
    d2 = {'radiomercato': d['radiomercato'][:1] + [{'chi': 'Altro Tizio', 'club': 'inter'}, {'chi': 'Terzo Caio', 'club': 'roma'}]}
    profili.aggiorna(d2, Lst, S, log=lambda *a: None, get=rotto, adesso=1_800_000_000)
    ok(d2['profili']['f10000123'].get('nasc') == '2006-02-01', 'rete rotta: tiene i dati di football-data')
    ok(len(NR) == 1, 'rete rotta: si ferma al primo errore (%d tentativi)' % len(NR))
    # 7b) dato strano (non di rete): si segna e si passa al successivo
    def strano(p):
        if p['action'] == 'wbsearchentities' and p['search'] == 'Primo Strano':
            raise KeyError('amount')
        return get(p)
    d3 = {'radiomercato': [{'chi': 'Primo Strano', 'club': 'inter'}, {'chi': 'Emanuele Rao', 'club': 'napoli'}]}
    for g in range(3):
        profili.aggiorna(d3, {'p': []}, {}, log=lambda *a: None, get=strano, adesso=1_800_000_000 + g * 900)
    ok(d3['profili']['n:strano|inter'].get('t') and d3['profili']['n:rao|napoli'].get('wd') == 'Q1', 'dato strano blocca gli altri: %s' % d3['profili'])
    # 7c) club di più parole e nomi stranieri
    LAB['Q8'] = 'Real Madrid Club de Fútbol'
    LAB['Q7'] = 'Futbol Club Barcelona'
    E['Q5'] = {'id': 'Q5', 'labels': {'it': {'value': 'Mario Balde'}}, 'claims': {'P106': [cl('', q('Q937857'))], 'P54': [cl('', q('Q7')), cl('', q('Q8'))]}}
    def get5(p):
        if p['action'] == 'wbsearchentities':
            return {'search': [{'id': 'Q5'}]}
        return get(p)
    ok((profili.cerca('Mario Balde', 'barcellona', None, get5)[0] or {}).get('id') == 'Q5', 'Barcellona/Barcelona')
    ok((profili.cerca('Mario Balde', 'Real Madrid', None, get5)[0] or {}).get('id') == 'Q5', 'Real Madrid')
    ok(profili.cerca('Mario Balde', 'madrid atletico', None, get5)[0] is None, 'parole fuori ordine')
    # 8) chi esce dal Radiomercato esce dai profili
    d['radiomercato'] = d['radiomercato'][2:3]  # solo Bianchi
    profili.aggiorna(d, Lst, S, log=lambda *a: None, get=get, adesso=1_800_000_000 + 9 * 86400)
    ok(set(d['profili']) == {'n:bianchi|napoli'}, 'pulizia: %s' % sorted(d['profili']))
    print('test_profili: %d errori' % err)
    return err


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
