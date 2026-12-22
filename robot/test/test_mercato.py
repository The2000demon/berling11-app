"""Prova del Radiomercato del robot (mercato_assegna): titoli veri con giocatore, squadra interessata e stato attesi,
più le cronache di partita che NON devono diventare trasferimenti. Uso: python robot/test/test_mercato.py"""
import json, os, sys
QUI = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(QUI))
sys.path.insert(0, os.path.join(ROOT, 'robot'))
import aggiorna as A  # noqa: E402

rows = json.load(open(os.path.join(ROOT, 'src', 'data', 'seriea_giocatori.json'), encoding='utf-8'))['p']
escl = {'amorim', 'gasperini', 'allegri', 'chivu'}
CASI = [  # (titolo, atteso: None oppure (cognome nel listone, squadra, stato))
    ('Gasperini annuncia: "Malen gioca col Cagliari"', None),
    ('Formazione ufficiale Milan: Rabiot sfida la Juventus', None),
    ('Malen firma il gol vittoria contro il Cagliari', None),
    ('Inter, arriva la Lazio: Zaccagni in dubbio', None),
    ('Verso Lecce-Como: Kean arriva dalla panchina', None),
    ('Dalla Spagna: "Il Napoli offre 18 milioni per Balde". Ma Romano smentisce la notizia', None),
    ('Mercato Milan, Amorim ritrova un suo pupillo? Spunta Harry Amass: lo United apre', None),
    ('Beto a un passo dal Torino', ('Beto', 'torino', 'trattativa')),
    ('Dovbyk apre al ritorno in Liga: il Valencia in pole', ('Dovbyk', 'Valencia', 'trattativa')),
    ('Napoli, attesa la prima offerta ufficiale del Besiktas per Rrahmani', ('Rrahmani', 'Besiktas', 'voce')),
    ('Calciomercato Napoli, Rrahmani verso il Milan?', ('Rrahmani', 'milan', 'voce')),
    ("Volpato, il bomber 2010 dell'Under 17 piace al Verona", None),
    ('Pista smentita, Sebastiano Esposito non è in lista Juventus', ('Esposito', 'juventus', 'smentita')),
    ("Si raffredda la pista Dodô-Atletico Madrid 'dopo giorni di trattative'", ('Dod', 'Atletico Madrid', 'sfumata')),
    ('Inter, regalo di Natale: trovato l\'accordo per il rinnovo di Calhanoglu, i dettagli', ('Calhanoglu', 'rinnovo', 'rinnovo')),
    ('Roma, pronto il rinnovo per Malen: ingaggio da 4,5 milioni. Lo United resta alla finestra', ('Malen', 'rinnovo', 'rinnovo')),
    ('Lucca verso l\u2019addio in prestito: sondaggio della Real Sociedad', ('Lucca', 'Real Sociedad', 'voce')),
    ('Napoli-Thorstvedt, è fatta: "Si prova ad anticipare il suo arrivo già a gennaio"', ('Thorstvedt', 'napoli', 'trattativa')),
    ('Scalvini nel mirino del Milan, ma la clausola blocca i piani', ('Scalvini', 'milan', 'voce')),
    # revisione radiomercato v1
    ('Cessione società: nuovo stop nella trattativa Iervolino-Piccoli', None),
    ('Moretto: "Roberto Fernandez piace al Milan ma ad oggi mi fermerei ad un semplice sondaggio"', None),
    ('STAMPA NAZIONALE – “Di Gennaro, il Catania non punta sul rinnovo”', None),
    ('TS – Incubo Fiorentina! Zona retrocessione a un passo | il Bologna rimonta e ne fa tre rosso per Oulai', None),
    ('SOCIAL. Wesley rinuncia alle vacanze e si allena a Trigoria. Obiettivo Frosinone', None),
    ('Calciomercato Serie B, le trattative di gennaio: Sampdoria su Cutrone, il Pisa valuta la pista svedese in panchina', None),
    ('Juve pazza di Woltemade: il Newcastle chiede 50 milioni', None),
    ('Calciomercato Juventus, Lloyd Kelly non è incedibile: addio possibile già a gennaio', None),
    ('Dybala non è più intoccabile: rinnovo Roma in salita', None),
    ('Mercato Fiorentina, la situazione Fagioli: senza rinnovo addio probabile', None),
    ('Milan, decisione presa: Tomori non è più sul mercato. Ma il rinnovo del contratto è un rebus', None),
    ('Mandas, il futuro della porta della Lazio tra rinnovo e voci di mercato', None),
    ('Calciomercato Fiorentina, Dodô e l’ipotesi del rinnovo breve', None),
    ('Napoli su Cacciamani: possibile offerta, ma il Torino non vorrebbe cederlo a gennaio', ('Cacciamani', 'napoli', 'voce')),
    ("Thorstvedt, c'è l'accordo col Napoli: gennaio o luglio?", ('Thorstvedt', 'napoli', 'trattativa')),
    ('Mercato Roma, lo United su Malen: servono 95 milioni', ('Malen', 'Manchester United', 'voce')),
    ('Lucca verso il Genoa: prestito secco dal Napoli fino a giugno', ('Lucca', 'genoa', 'trattativa')),
    # revisione radiomercato v2
    ('Kessié-Juventus, trattativa saltata', ('Kessi', 'juventus', 'sfumata')),
    ('Calciomercato Juventus, Kessié: salta tutto, trattativa interrotta', ('Kessi', 'juventus', 'sfumata')),
    ("L'Atalanta respinge l'offerta della Juventus per Kessié", ('Kessi', 'juventus', 'sfumata')),
    ("Kessié, rinnovo saltato con l'Atalanta: accordo mancato", None),
    ('Cacciamani-Napoli? Il Torino non lo cede a gennaio, salvo offerte fuori mercato', ('Cacciamani', 'napoli', 'voce')),
    ('CALCIOMERCATO | Luis Henrique torna di moda per la Roma: contatti mai interrotti', ('Luis Henrique', 'roma', 'trattativa')),
    ("André-Napoli, cosa manca. No a Thorstvedt: l'identikit del secondo obiettivo di Manna", ('Thorstvedt', 'napoli', 'voce')),  # ambiguo: al massimo voce, mai sfumata
]
err = 0
for t, att in CASI:
    r = A.mercato_assegna(t, rows, escl)
    got = None if not r else (r[0][1], r[1], r[2])
    ok = (got is None) if att is None else (got is not None and got[0].startswith(att[0]) and got[1:] == att[1:])
    if not ok:
        err += 1
        print('SBAGLIATO', got, 'atteso', att, '|', t[:80])
# una voce debole non cancella una trattativa; voci a mano unite al giocatore del robot (fid)
import datetime as dt  # noqa: E402
A.log = lambda *a: None
L = {'p': rows}
ora = A.now()
d = {'radiomercato': [{'chi': 'Lucca', 'club': 'napoli', 'verso': 'Genoa', 'stato': 'voce', 'testo': 'x', 'data': ora.strftime('%d/%m')}]}
it = [{'t': 'Gazzetta dello Sport – Lucca, accordo a un passo tra Genoa e Napoli', 's': 'x', 'd': ora - dt.timedelta(hours=5), 'l': ''},
      {'t': 'Lucca-Genoa, trattativa avanzata: si tratta col Napoli sul prestito', 's': 'y', 'd': ora - dt.timedelta(hours=4), 'l': ''},
      {'t': 'Il Genoa vuole Lucca in prestito, interessa la formula', 's': 'x', 'd': ora - dt.timedelta(hours=1), 'l': ''}]
A.mercato(d, L, items=it)
au = [x for x in d['radiomercato'] if x.get('auto') and x['verso'] == 'genoa']
man = [x for x in d['radiomercato'] if not x.get('auto')]
if not au or au[0]['stato'] != 'trattativa':
    err += 1; print('SBAGLIATO: la voce debole ha cancellato la trattativa', au)
if not man or man[0].get('fid') != au[0].get('fid'):
    err += 1; print('SBAGLIATO: voce a mano senza fid del robot', man)
# trattativa da una sola fonte (o due siti con lo stesso articolo) = solo voce
d2 = {'radiomercato': []}
it2 = [{'t': "Calciomercato Roma, il Fenerbahçe punta Castro: primi contatti con l'agente", 's': 'sito1', 'd': ora - dt.timedelta(hours=3), 'l': ''},
       {'t': "Calciomercato Roma: il Fenerbahçe punta Castro, primi contatti con l'agente", 's': 'sito2', 'd': ora - dt.timedelta(hours=2), 'l': ''}]
A.mercato(d2, L, items=it2)
if not d2['radiomercato'] or d2['radiomercato'][0]['stato'] != 'voce':
    err += 1; print('SBAGLIATO: trattativa senza seconda fonte indipendente', d2['radiomercato'])
def caso(nome, its, prima=None):
    dd = {'radiomercato': prima or []}
    A.mercato(dd, L, items=[{'t': t, 's': s_, 'd': ora - dt.timedelta(hours=h), 'l': ''} for t, s_, h in its])
    return dd['radiomercato']
n_extra = 0
# nf conta solo le fonti che confermano lo stato mostrato
n_extra += 1
r = caso('nf', [('Lucca-Genoa, trattativa avanzata col Napoli sul prestito', 'a', 6), ("Lucca, accordo vicino tra Genoa e Napoli per l'attaccante", 'b', 5),
               ('Il Genoa vuole Lucca, interessa anche al Pisa?', 'c', 4), ('Il Genoa vuole Lucca in prestito, interessa la formula', 'd', 3)])
g = [x for x in r if x['verso'] == 'genoa']
if not g or g[0]['stato'] != 'trattativa' or g[0]['nf'] != 2:
    err += 1; print('SBAGLIATO: fonti contate per la trattativa', [(x['stato'], x['nf']) for x in g])
# sfumata/smentita/rinnovo/ufficiale con una fonte sola = solo voce, per tutti gli stati
n_extra += 1
r = caso('sf', [('Lucca-Genoa, salta tutto: il Napoli non trova l accordo', 'a', 2)])
if not r or r[0]['stato'] != 'voce':
    err += 1; print('SBAGLIATO: sfumata con una fonte sola', r)
# voci scritte a mano: con una fonte sola diventano voce (Varela 7/12)
n_extra += 1
r = caso('man', [], [{'chi': 'Varela', 'club': 'monza', 'verso': 'Inter, Napoli, Juventus', 'stato': 'trattativa', 'testo': 'x', 'data': ora.strftime('%d/%m')}])
if not r or r[0]['stato'] != 'voce':
    err += 1; print('SBAGLIATO: voce a mano senza seconda fonte', r)
# la seconda conferma arriva dopo 3 giorni: le fonti già contate restano salvate nella voce
n_extra += 1
r = caso('p1', [('Lucca-Genoa, trattativa avanzata col Napoli sul prestito', 'a', 80)])
r = caso('p2', [("Lucca, accordo vicino tra Genoa e Napoli per l'attaccante", 'b', 2)], r)
g = [x for x in r if x['verso'] == 'genoa']
if not g or g[0]['stato'] != 'trattativa':
    err += 1; print('SBAGLIATO: conferma arrivata giorni dopo', [(x['stato'], x.get('nf')) for x in g])
# sito ufficiale del club = conferma
n_extra += 1
r = caso('uff', [('Lucca-Genoa, trattativa avanzata col Napoli sul prestito', 'Genoa CFC', 2)])
if not r or r[0]['stato'] != 'trattativa':
    err += 1; print('SBAGLIATO: sito ufficiale del club', r)

# NOTIZIE: infortuni e squalifiche certi solo con 2 fonti, fonte ufficiale o probabili
def nt(storia, prima=None, ind=()):
    u = {}
    for sito, tit, k in storia:
        u['x|roma'] = {'k': k, 't': tit, 's': sito, 'd': ora.isoformat()}
    A.news_conferma(u, {'x|roma': storia}, prima or {}, set(ind))
    return u['x|roma']
NOT = [
    ([('a', 'Roma, Dybala si ferma: lesione', 'out')], 'dub'),
    ([('a', 'Roma, Dybala si ferma: lesione', 'out'), ('b', 'Dybala ko, salta il Napoli: i tempi di recupero', 'out')], 'out'),
    ([('a', 'Giudice sportivo: squalificato Dybala', 'out')], 'out'),
    ([('a', 'Roma, Dybala si ferma: lesione', 'out'), ('c', 'Dybala recuperato, sarà convocato', 'ok')], 'dub'),
    ([('c', 'Dybala recuperato, sarà convocato', 'ok')], 'ok'),
]
for st_, att in NOT:
    n_extra += 1
    if nt(st_)['k'] != att:
        err += 1; print('SBAGLIATO notizie', st_, nt(st_)['k'], 'atteso', att)
n_extra += 1
if nt([('a', 'Roma, Dybala si ferma: lesione', 'out')], ind=['x|roma'])['k'] != 'out':
    err += 1; print('SBAGLIATO: infortunio confermato dalle probabili')
print('mercato: errori %d su %d' % (err, len(CASI) + 3 + n_extra))
sys.exit(1 if err else 0)
