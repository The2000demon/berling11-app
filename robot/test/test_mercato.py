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
    ('Napoli, attesa la prima offerta ufficiale del Besiktas per Rrahmani', ('Rrahmani', 'Besiktas', 'trattativa')),
    ('Pista smentita, Sebastiano Esposito non è in lista Juventus', ('Esposito', 'juventus', 'smentita')),
    ("Si raffredda la pista Dodô-Atletico Madrid 'dopo giorni di trattative'", ('Dod', 'Atletico Madrid', 'sfumata')),
    ('Inter, regalo di Natale: trovato l\'accordo per il rinnovo di Calhanoglu, i dettagli', ('Calhanoglu', 'rinnovo', 'rinnovo')),
    ('Roma, pronto il rinnovo per Malen: ingaggio da 4,5 milioni. Lo United resta alla finestra', ('Malen', 'rinnovo', 'rinnovo')),
    ('Lucca verso l\u2019addio in prestito: sondaggio della Real Sociedad', ('Lucca', 'Real Sociedad', 'voce')),
    ('Napoli-Thorstvedt, è fatta: "Si prova ad anticipare il suo arrivo già a gennaio"', ('Thorstvedt', 'napoli', 'trattativa')),
    ('Scalvini nel mirino del Milan, ma la clausola blocca i piani', ('Scalvini', 'milan', 'voce')),
]
err = 0
for t, att in CASI:
    r = A.mercato_assegna(t, rows, escl)
    got = None if not r else (r[0][1], r[1], r[2])
    ok = (got is None) if att is None else (got is not None and got[0].startswith(att[0]) and got[1:] == att[1:])
    if not ok:
        err += 1
        print('SBAGLIATO', got, 'atteso', att, '|', t[:80])
print('mercato: errori %d su %d' % (err, len(CASI)))
sys.exit(1 if err else 0)
