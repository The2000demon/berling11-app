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
    # giocatore nominato solo come riferimento o squadra che non lo vuole (Jordi 28/12, Douvikas)
    ('Calciomercato Como, caccia al vice-Douvikas: l\u2019idea è Zirkzee in prestito dallo United', None),
    ('Calciomercato Bologna, spunta Shpendi del Cesena: 12 gol in Serie B per il dopo Dovbyk', None),
    ('Calciomercato Roma, caccia al nuovo Malen in Premier League: Gittens in pole, intrecci con lo United', None),
    ("Napoli, idea Yilmaz per gennaio: l'ala del Galatasaray sarebbe l'alternativa se parte Lang", None),
    ('CALCIOMERCATO | Dorgu, è sfida tra Roma e Juventus. E nella corsa al danese spunta il fattore Dybala', None),
    ("Calciomercato Torino: Aboukhlal verso l'addio, piace Barbieri della Cremonese", None),
    ("Sondaggio per Ndour, la clausola del PSG complica l'affare", None),
    ('Sassuolo, sirene arabe puntano Bakola: Pronta l\u2019offerta che potrebbe portare il francese alla corte dell\u2019ex Inter', None),
    ('Fiorentina, Pongracic torna in gruppo: obiettivo Lazio', None),
    ("VIDEO - Natale da stakanovista: Wesley non si ferma a Trigoria, nel mirino c'è il Frosinone", None),
    ('Allenatore Lecce, Bonucci a un passo dalla panchina, ma serve il sì di Mancini', None),
    ('Salernitana, Piccoli avvia l\u2019escrow: Wise senza offerta ufficiale', None),
    ('Inter, spunta il retroscena sull\u2019addio di Lukaku: la cessione non era nei piani', None),
    ('Tuttosport - Comuzzo, il Toro vuole il riscatto. Contatti con la Fiorentina', ('Comuzzo', 'resta', 'trattativa')),
    ('Maldini e il riscatto del Cagliari: cifre e condizioni con l\u2019Atalanta', ('Maldini', 'resta', 'trattativa')),
    ("Calciomercato Roma: l'Inter ha proposto Luis Henrique. Il brasiliano non interessa ai giallorossi", ('Luis Henrique', 'roma', 'smentita')),
    ("Calciomercato Roma - L'Inter offre nuovamente Luis Henrique, ma il brasiliano non interessa alla Roma", ('Luis Henrique', 'roma', 'smentita')),
    # da non perdere: stesse parole, ma qui la squadra lo vuole davvero
    ("Milan, Nkunku ti fa ricco! Al Lipsia è tornato bomber, i tedeschi pensano al riscatto", None),
    ("Lucca a un passo dal Genoa, svelata la formula dell'operazione col Napoli", ('Lucca', 'genoa', 'trattativa')),
    ("Aurelio può già salutare il Cagliari! La Sampdoria del suo ex allenatore D'Angelo l'ha messo nel mirino", ('Aurelio', 'Sampdoria', 'voce')),
    ('Napoli su Esposito per gennaio: Tuttosport vede il Sassuolo al riscatto da 11 milioni', ('Esposito', 'napoli', 'voce')),
    ("CDS - Mercato, l'Al-Hilal prepara un'offerta per Bakola del Sassuolo", ('Bakola', 'Al Hilal', 'trattativa')),
]
# omonimi fuori listone già nel Radiomercato salvato (come fa mercato())
RM0 = json.load(open(os.path.join(ROOT, 'src', 'data', 'g17.json'), encoding='utf-8')).get('radiomercato') or []
fuori = {A.nrm(str(x.get('chi') or '')).split(' ')[-1] for x in RM0 if x.get('fid') is None and x.get('chi') and ',' not in x['chi']} - {''}
fuori |= {'balde'}  # i titoli salvati sono del 22/12, quando la voce di Balde del Barcellona era nel Radiomercato (poi scaduta)
err = 0
for t, att in CASI:
    r = A.mercato_assegna(t, rows, escl, fuori)
    got = None if not r else (r[0][1], r[1], r[2])
    ok = (got is None) if att is None else (got is not None and (got[0].startswith(att[0]) or A.nrm(A.surname(got[0])).startswith(A.nrm(att[0]))) and got[1:] == att[1:])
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
if r:
    err += 1; print('SBAGLIATO: sfumata con una fonte sola va tolta, non mostrata come voce', r)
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

# (revisione fonti v1) 1. anche le voci auto già salvate passano dalla regola
n_extra += 1
r = caso('vecchia', [], [{'chi': 'Lucca', 'club': 'napoli', 'verso': 'genoa', 'stato': 'trattativa', 'testo': 'x', 'fid': 1, 'auto': True,
                          'f': [['a', 'Lucca-Genoa, trattativa avanzata', 'trattativa', ora.isoformat(timespec='minutes')]],
                          'iso': ora.isoformat(timespec='minutes'), 'data': ora.strftime('%d/%m')}])
if not r or r[0]['stato'] != 'voce':
    err += 1; print('SBAGLIATO: voce auto salvata con una fonte resta trattativa', r)
# 2. tante voci nuove non cancellano le 2 fonti della trattativa
n_extra += 1
r = caso('t2', [('Lucca-Genoa, trattativa avanzata col Napoli sul prestito', 'a', 30), ("Lucca, accordo vicino tra Genoa e Napoli per l'attaccante", 'b', 29)]
         + [('Il Genoa vuole Lucca, idea numero %d per gennaio' % i, 's%d' % i, 20 - i) for i in range(9)])
g = [x for x in r if x['verso'] == 'genoa']
if not g or g[0]['stato'] != 'trattativa':
    err += 1; print('SBAGLIATO: le voci nuove hanno cancellato le fonti della trattativa', [(x['stato'], x['nf']) for x in g])
# 4. sfumata + smentita da due siti si sommano
n_extra += 1
r = caso('neg', [('Lucca-Genoa, trattativa avanzata col Napoli sul prestito', 'a', 30), ("Lucca, accordo vicino tra Genoa e Napoli per l'attaccante", 'b', 29),
                 ('Lucca-Genoa, salta tutto: il Napoli non trova l accordo', 'c', 5), ('Il Napoli smentisce: nessuna trattativa col Genoa per Lucca', 'd', 4)])
g = [x for x in r if x['verso'] == 'genoa']
if not g or g[0]['stato'] not in ('sfumata', 'smentita'):
    err += 1; print('SBAGLIATO: sfumata + smentita non sommate', [(x['stato'], x['nf']) for x in g])
# 5. negazioni a mano con una fonte: tolte, non voce (Tresoldi, Retegui)
n_extra += 1
r = caso('negman', [], [{'chi': 'Retegui', 'club': 'atalanta', 'verso': 'Juventus', 'stato': 'smentita', 'testo': 'x', 'data': ora.strftime('%d/%m')}])
if r:
    err += 1; print('SBAGLIATO: smentita a mano con una fonte mostrata', r)
# minori: "UFFICIALE: ..." letto
n_extra += 1
res = A.mercato_assegna('UFFICIALE: Lucca al Genoa', rows, escl)
if not res or res[1] != 'genoa':
    err += 1; print('SBAGLIATO: UFFICIALE: Lucca al Genoa', res)
if A.N_UFF.search(A.nrm("Roma, si attende l'esito degli esami per Dybala")):
    err += 1; print('SBAGLIATO: esito atteso conta come conferma')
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
# 3. infortunio confermato + un solo "recuperato": resta fuori
n_extra += 1
pr0 = {'x|roma': {'k': 'out', 'k0': 'out', 'nf': 2, 't': 'Dybala ko, lesione', 's': 'a', 'd': ora.isoformat(), 'f': [['a', 'Dybala ko, lesione'], ['b', 'Roma, lesione per Dybala: un mese']]}}
if nt([('c', 'Dybala recuperato, sarà convocato', 'ok')], prima=pr0)['k'] != 'out':
    err += 1; print('SBAGLIATO: infortunio confermato annullato da un solo recuperato')
n_extra += 1
if nt([('a', 'Dybala ko, lesione', 'out'), ('b', 'Roma, lesione per Dybala: salta il Napoli', 'out'), ('c', 'Dybala in dubbio per il Napoli', 'dub')])['k'] != 'out':
    err += 1; print('SBAGLIATO: out confermato poi "in dubbio" da un sito')

# rientri dal prestito (richiesta Jordi): anche chi non è nel listone (Emanuele Rao dal Pisa, Serie B)
cl = {A.nrm(A.surname(r_[1])).split(' ')[-1] for r_ in rows}
for t, att in [("Napoli, pronto il rientro di Rao: torna dal prestito, la situazione", ('Rao', 'napoli', 'rientro')),
               ("Rao torna al Napoli: sarà interrotto in anticipo il prestito al Pisa", ('Rao', 'napoli', 'rientro')),
               ("Napoli, Rao rientra dal prestito al Pisa: Allegri pronto ad accoglierlo", ('Rao', 'napoli', 'rientro')),
               ("Il Napoli vuole richiamare Rao dal prestito al Pisa", ('Rao', 'napoli', 'voce')),
               ("Okoli verso il ritorno in Italia: sondaggio del Parma", None),
               ("Lazio, Gigot verso il rientro dopo la lesione", None),
               ("Roma, Totti torna alla base", None),
               ("Calciomercato Napoli News | Un giovane torna alla base, Lucca verso il Genoa (oggi)", None),
               ("Lazio, Castellanos torna in gruppo dopo l'infortunio", None)]:
    n_extra += 1
    if A.rientro_fuori(t, cl) != att:
        err += 1; print('SBAGLIATO rientro', A.rientro_fuori(t, cl), 'atteso', att, '|', t)
# rientri di giocatori del listone: direzione giusta, niente infortuni, domande = voce
for t, att in [("Milan, Musah rientra dal prestito all'Atalanta", None),  # nel listone è già del Milan: niente movimento, mai "all'Atalanta"
               ("Genoa, Lucca rientra dal prestito al Napoli", ('genoa', 'rientro')),
               ("Milan, Musah torna dal prestito: l'Atalanta non lo riscatta", None),
               ("Mercato Milan, Gabbia verso il rientro contro la Roma", None),
               ("Lucca torna alla base? Il Genoa ci prova", 'voce')]:
    n_extra += 1
    res = A.mercato_assegna(t, rows, escl)
    got = res[1:] if res and att != 'voce' else (res[2] if res else None)
    if att == 'voce':
        ok = res is None or res[2] == 'voce'
    else:
        ok = got == att
    if not ok:
        err += 1; print('SBAGLIATO rientro listone', res and res[1:], 'atteso', att, '|', t)
# la voce "nuovo" si ricollega al listone quando il giocatore ci entra
n_extra += 1
nap = next(r_ for r_ in rows if r_[3] == 'NAP')
r = caso('relink', [], [{'chi': nap[1], 'verso': 'napoli', 'stato': 'rientro', 'testo': 'x', 'fid': None, 'nuovo': True, 'auto': True, 'nf': 2,
                         'f': [['a', 'x prestito', 'rientro', ora.isoformat(timespec='minutes')], ['b', 'y prestito altro', 'rientro', ora.isoformat(timespec='minutes')]],
                         'iso': ora.isoformat(timespec='minutes'), 'data': ora.strftime('%d/%m')}])
if not r or r[0].get('fid') != nap[0] or r[0].get('nuovo'):
    err += 1; print('SBAGLIATO: rientro non ricollegato al listone', r)
n_extra += 1
r = caso('rao', [("Napoli, pronto il rientro di Rao: torna dal prestito, la situazione", 'Fantacalcio', 5),
                 ("Rao torna al Napoli: sarà interrotto in anticipo il prestito al Pisa", 'Gianluca Di Marzio', 4)])
g = [x for x in r if x.get('nuovo')]
if not g or g[0]['stato'] != 'rientro' or g[0]['verso'] != 'napoli':
    err += 1; print('SBAGLIATO: rientro di Rao con 2 fonti', r)
n_extra += 1
r = caso('rao1', [("Napoli, pronto il rientro di Rao: torna dal prestito, la situazione", 'Fantacalcio', 5)])
if r and r[0]['stato'] != 'voce':
    err += 1; print('SBAGLIATO: rientro con una fonte sola', r)
# notizie in contrasto (richiesta Jordi 28/12): classificazione delle frenate/smentite e stato "dubbio"
for t, att in [('Provstgaard-Inter, Romano: nessuna trattativa in corso', 'smentita'),
               ("Romano fa chiarezza su Provstgaard: «Non c'è assolutamente trattativa»", 'smentita'),
               ('Vlasic piace allo Zenit, ma Petrachi frena la trattativa', 'sfumata'),
               ('Raimondo Bologna ritorno gennaio: Moretto raffredda la pista', 'sfumata'),
               ('Cutrone-Sampdoria più lontani: D’Angelo chiude la trattativa?', 'sfumata'),
               ('Stankovic piace a Palladino ma l’Inter non apre', 'sfumata'),
               ('Napoli, Cerchione rivela: "Esposito è il primo obiettivo, la pista non è sfumata"', 'voce'),
               ('Juventus, Bernasconi resta un obiettivo complicato', 'voce'),
               ('Lang era stato proposto ai giallorossi ma non è un obiettivo', 'smentita'),
               ('Calciomercato Roma, il punto prima del via: il Chelsea frena su Koné', 'sfumata'),
               ('La Roma si allontana, Dovbyk al Valencia', None),
               ('Il Milan frena la concorrenza e chiude per Scamacca', None),
               ('Juve, pista calda dopo il muro del Napoli', 'voce'),
               ("Non c'è niente di più vicino: Lucca al Genoa", None)]:
    got = A.mercato_stato(A.nrm(t))
    if got != att:
        err += 1; print('SBAGLIATO stato', got, 'atteso', att, '|', t)
rr = A.riclassifica([('s1', 'Rao torna al Napoli: interrotto il prestito al Pisa', 'rientro', '2026-12-24T10:00')])
if rr[0][2] != 'rientro':
    err += 1; print('SBAGLIATO: riclassifica ha cambiato un rientro', rr)
F = [('s1', 'Napoli, trattativa per Thorstvedt', 'trattativa', '2026-12-24T10:00'),
     ('s2', 'Thorstvedt, il Napoli accelera: trattativa avviata', 'trattativa', '2026-12-26T10:00'),
     ('s3', 'Frenata per Thorstvedt', 'sfumata', '2026-12-27T10:00')]
r = A.mercato_stato_certo(F)
if not r or r[0] != 'dubbio' or r[2][0] != 's3':
    err += 1; print('SBAGLIATO: trattativa smentita dopo deve essere in dubbio', r)
r = A.mercato_stato_certo([F[2]] + [(a, b, c, '2026-12-28T10:00') for a, b, c, _ in F[:2]])
if not r or r[0] != 'trattativa':
    err += 1; print('SBAGLIATO: frenata superata da 2 conferme dopo', r)
r = A.mercato_stato_certo([('s1', 'Inter, idea Anguissa', 'voce', '2026-12-26T10:00'), ('s2', 'Anguissa: nessuna trattativa', 'smentita', '2026-12-28T10:00')])
if not r or r[0] != 'dubbio':
    err += 1; print('SBAGLIATO: voce smentita dopo deve essere in dubbio', r)
r = A.mercato_stato_certo([('Juventus', 'Ufficiale: X alla Juventus', 'ufficiale', '2026-12-26T10:00'), ('s2', 'X, nessuna trattativa', 'smentita', '2026-12-28T10:00')])
if not r or r[0] != 'ufficiale':
    err += 1; print('SBAGLIATO: l ufficiale non va in dubbio', r)
# voci sbagliate già salvate: al giro dopo spariscono (non aspettano 3 settimane)
iso = ora.isoformat(timespec='minutes')
d = {'radiomercato': [
    {'chi': 'Anastasios Douvikas', 'club': 'como', 'verso': 'Manchester United', 'stato': 'voce', 'auto': True, 'iso': iso,
     'testo': 'Calciomercato Como, caccia al vice-Douvikas', 'f': [['s1', 'Calciomercato Como, caccia al vice-Douvikas: l\u2019idea è Zirkzee in prestito dallo United', 'voce', iso, '']]},
    {'chi': 'Noa Lang', 'club': 'napoli', 'verso': 'Galatasaray', 'stato': 'voce', 'auto': True, 'iso': iso, 'testo': 'x',
     'f': [['s1', "Napoli, idea Yilmaz per gennaio: l'ala del Galatasaray sarebbe l'alternativa se parte Lang", 'voce', iso, ''],
           ['s2', "Napoli, Lang non è sul mercato: il Galatasaray ci pensa", 'voce', iso, '']]}]}
A.mercato(d, L, items=[])
vv = {x['chi']: x for x in d['radiomercato']}
if 'Anastasios Douvikas' in vv or 'Noa Lang' not in vv or len(vv['Noa Lang']['f']) != 1:
    err += 1; print('SBAGLIATO: ripasso delle voci salvate', [(x['chi'], len(x.get('f') or [])) for x in d['radiomercato']])
# stessa squadra scritta in modi diversi: una voce sola con le fonti unite (Jordi 1/1, PSG / Paris Saint-Germain)
for a_, b_ in (('Paris Saint-Germain', 'PSG'), ('Paris Saint Germain', 'PSG'), ('Napoli', 'napoli'), ('Juve', 'juventus'), ('Bayern Monaco', 'Bayern'),
               ('Man Utd', 'Manchester United'), ('Al-Hilal', 'Al Hilal'), ('PSG', 'PSG'), ('estero', 'estero'), ('rinnovo', 'rinnovo')):
    if A.club_canon(a_) != b_:
        err += 1; print('SBAGLIATO club_canon', a_, A.club_canon(a_))
d = {'radiomercato': [
    {'chi': 'Kenan Yıldız', 'club': 'juventus', 'verso': 'PSG', 'stato': 'voce', 'auto': True, 'iso': iso, 'testo': 'x',
     'f': [['s1', 'Yildiz-Psg, contatto: ecco la richiesta', 'voce', iso, '']]},
    {'chi': 'Kenan Yıldız', 'club': 'juventus', 'verso': 'Paris Saint-Germain', 'stato': 'voce', 'auto': True, 'iso': iso, 'testo': 'y',
     'f': [['s2', "Yildiz, in arrivo l'offerta del Paris Saint Germain", 'voce', iso, '']]}]}
A.mercato(d, L, items=[])
if len(d['radiomercato']) != 1 or d['radiomercato'][0]['verso'] != 'PSG' or len(d['radiomercato'][0]['f']) != 2:
    err += 1; print('SBAGLIATO: PSG e Paris Saint-Germain non unite', [(x['verso'], len(x['f'])) for x in d['radiomercato']])
n_extra += 2
n_extra += 1
print('mercato: errori %d su %d' % (err, len(CASI) + 3 + n_extra))
sys.exit(1 if err else 0)
