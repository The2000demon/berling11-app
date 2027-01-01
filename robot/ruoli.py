"""Ruoli da controllare (colonna 'ri' del listone).

football-data.org dà solo Goalkeeper/Defence/Midfield/Offence: tutte le ali finiscono in A, i quinti in D. Nessuna fonte
libera ha i ruoli del fantacalcio (sono una scelta editoriale di chi fa il listone) e, provato il 1/1/2027, una regola
automatica con le posizioni di Wikidata ne sbagliava circa la metà (Neres, Lang, Nzola in C). Quindi il ruolo resta
quello di football-data e il robot SEGNA come incerti i giocatori su cui le due fonti non sono d'accordo:
l'utente lo mette come nella sua lega dalla schermata della rosa (localStorage b11ruoli, ctx.js).

Fonte: Wikidata (CC0), UNA interrogazione SPARQL a query.wikidata.org per data di nascita (le richieste una per una
a www.wikidata.org vanno in 429). Cache in src/data/ruoli_wd.json {id listone: [posizioni]}, riletta ogni 7 giorni.
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from statistiche import LETTERE  # noqa: E402

SPARQL = 'https://query.wikidata.org/sparql'
UA = 'FantaBussola-robot/1.0 (https://github.com/The2000demon/berling11-app)'
RINNOVA = 7 * 86400
ATT = {'attaccante', 'punta centrale', 'centravanti', 'seconda punta', 'punta'}
DIF = {'difensore', 'difensore centrale', 'terzino', 'terzino destro', 'terzino sinistro', 'libero', 'terzino fluidificante'}
MED = {'centrocampista', 'centrocampista centrale', 'mezzala', 'trequartista', 'mediano', 'regista', 'ala', 'ala destra',
       'ala sinistra', 'centrocampista esterno', 'esterno', 'centrocampista offensivo', 'centrocampista difensivo'}


def parole(s):
    s = ''.join(LETTERE.get(c, c) for c in str(s or ''))
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9 ]', ' ', s.lower()).split()


def incerto(r, pos):
    """True se Wikidata non conferma il ruolo di football-data (le due fonti non sono d'accordo)."""
    P = {p.lower() for p in pos or []}
    if not P or r == 'P':
        return False
    if r == 'A':  # ala, trequartista o centrocampista per Wikidata: nel fantacalcio può essere C (Zaccagni, Zaniolo, Pedro)
        return bool(P & MED)
    if r == 'C':  # attaccante per Wikidata: può essere A
        return bool(P & ATT)
    if r == 'D':  # per Wikidata non è un difensore (quinti, esterni): può essere C
        return not (P & DIF)
    return False


def abbina(righe, nascite, W):
    """{id listone: [posizioni]}: stessa data di nascita e una parola del nome in comune (se più d'uno, quello con più parole in comune, almeno 2)."""
    per_data = {}
    for x in W:
        per_data.setdefault(x['dob'][:10], []).append(x)
    out = {}
    for r in righe:
        dob = nascite.get(str(r[0]))
        if not dob:
            continue
        t = set(parole(r[1]))
        c = [x for x in per_data.get(dob, []) if t & {w for s in [x.get('pLabel', '')] + x.get('alts', '').split('|') for w in parole(s) if len(w) > 2}]
        if len(c) > 1:
            m = max(len(t & set(parole(x.get('pLabel')))) for x in c)  # vince chi ha più parole del nome in comune
            c = [x for x in c if len(t & set(parole(x.get('pLabel')))) == m] if m >= min(2, len(t)) else c
        if len(c) == 1:  # gemelli o omonimi nati lo stesso giorno: niente (meglio nessun dato che uno sbagliato)
            out[str(r[0])] = [p for p in (c[0].get('pos') or '').split('|') if p]
    return out


def _sparql(date):
    vals = ' '.join('"%sT00:00:00Z"^^xsd:dateTime' % d for d in date)
    q = '''SELECT ?p ?pLabel ?dob (GROUP_CONCAT(DISTINCT ?posL;separator="|") AS ?pos) (GROUP_CONCAT(DISTINCT ?alt;separator="|") AS ?alts) WHERE {
 VALUES ?dob { %s }
 ?p wdt:P569 ?dob ; wdt:P106 wd:Q937857 .
 OPTIONAL { ?p wdt:P413 ?po . ?po rdfs:label ?posL FILTER(lang(?posL)="it") }
 OPTIONAL { ?p skos:altLabel ?alt FILTER(lang(?alt) in ("it","en")) }
 SERVICE wikibase:label { bd:serviceParam wikibase:language "it,en". }
} GROUP BY ?p ?pLabel ?dob''' % vals
    req = urllib.request.Request(SPARQL, data=urllib.parse.urlencode({'query': q}).encode(),
                                 headers={'User-Agent': UA, 'Accept': 'application/sparql-results+json'})
    b = json.load(urllib.request.urlopen(req, timeout=120))['results']['bindings']
    return [{k: v['value'] for k, v in x.items()} for x in b]


def aggiorna(cache_p, righe, prof, stato, log=print, sparql=_sparql, adesso=None):
    """Rilegge le posizioni da Wikidata ogni 7 giorni (stato['ruoli'] = ora dell'ultima lettura). Ritorna la cache."""
    adesso = adesso or time.time()
    cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
    nascite = {k: v[0] for k, v in (prof or {}).items() if v and v[0]}
    mancano = [r for r in righe if str(r[0]) not in cache and str(r[0]) in nascite]
    if adesso - stato.get('ruoli', 0) < RINNOVA and not (mancano and adesso - stato.get('ruoli', 0) > 86400):
        return cache
    date = sorted({nascite[str(r[0])] for r in righe if str(r[0]) in nascite})
    W = []
    try:
        for i in range(0, len(date), 120):
            W += sparql(date[i:i + 120])
            time.sleep(2)
    except Exception as e:  # Wikidata giù: resta la cache di prima, si riprova al prossimo giro
        log('ruoli: Wikidata non letto, riprovo:', str(e)[:120])
        return cache
    nuova = abbina(righe, nascite, W)
    if nuova:
        cache = nuova
        stato['ruoli'] = int(adesso)
        json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        log('ruoli: posizioni Wikidata per %d giocatori su %d' % (len(cache), len(righe)))
    return cache


def segna(listone, cache):
    """Aggiunge in fondo al listone la colonna 'ri' (1 = ruolo da controllare). Le altre colonne non cambiano."""
    if 'ri' not in listone['cols']:
        listone['cols'] = listone['cols'] + ['ri']
    i = listone['cols'].index('ri')
    for r in listone['p']:
        v = 1 if incerto(r[2], cache.get(str(r[0]))) else 0
        if len(r) > i:
            r[i] = v
        else:
            r.append(v)
    return listone
