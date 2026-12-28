"""Profilo dei giocatori del Radiomercato: età, tipo di giocatore (posizione, piede, altezza), nazionalità, premi.

L'età la calcola la pagina dalla data di nascita.

Fonti (solo quelle che permettono l'uso in un'app):
- football-data.org, già letto da statistiche.py (S['prof'] = {id: [nascita, posizione, nazionalità]});
- Wikidata (dati CC0, riuso libero): piede, altezza, posizioni, premi; nascita se manca da football-data.

Risultato in d['profili'] = {chiave: {...}} con chiave 'f<id del listone>' oppure 'n:<cognome>|<club>' per chi non è
nel listone. Ogni profilo si rilegge ogni 30 giorni (chi non si trova ogni 7). Al massimo MAXL letture per giro,
così il robot resta veloce: gli altri arrivano ai giri dopo.
"""
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from statistiche import LETTERE  # noqa: E402  stesse lettere speciali del robot e della pagina

API = 'https://www.wikidata.org/w/api.php'
UA = 'FantaBussola-robot/1.0 (https://github.com/The2000demon/berling11-app)'
CALCIATORE = 'Q937857'
RINNOVA, RIPROVA, MAXL = 30 * 86400, 7 * 86400, 25
VERSIONE = 2  # alzarla quando cambia cosa si legge: i profili già salvati si rileggono subito
# nazionalità di football-data (la nazionale per cui gioca) in italiano; se manca vale quella di Wikidata
NAZ_IT = {'Italy': 'Italia', 'Albania': 'Albania', 'Kosovo': 'Kosovo', 'Argentina': 'Argentina', 'Brazil': 'Brasile',
          'Uruguay': 'Uruguay', 'Colombia': 'Colombia', 'Chile': 'Cile', 'Paraguay': 'Paraguay', 'Ecuador': 'Ecuador',
          'Venezuela': 'Venezuela', 'Peru': 'Perù', 'Mexico': 'Messico', 'United States': 'Stati Uniti', 'USA': 'Stati Uniti',
          'Canada': 'Canada', 'Spain': 'Spagna', 'Portugal': 'Portogallo', 'France': 'Francia', 'Germany': 'Germania',
          'Netherlands': 'Paesi Bassi', 'Belgium': 'Belgio', 'England': 'Inghilterra', 'Scotland': 'Scozia',
          'Wales': 'Galles', 'Northern Ireland': 'Irlanda del Nord', 'Republic of Ireland': 'Irlanda', 'Ireland': 'Irlanda',
          'Switzerland': 'Svizzera', 'Austria': 'Austria', 'Denmark': 'Danimarca', 'Sweden': 'Svezia', 'Norway': 'Norvegia',
          'Finland': 'Finlandia', 'Iceland': 'Islanda', 'Poland': 'Polonia', 'Czech Republic': 'Repubblica Ceca',
          'Czechia': 'Repubblica Ceca', 'Slovakia': 'Slovacchia', 'Slovenia': 'Slovenia', 'Croatia': 'Croazia',
          'Serbia': 'Serbia', 'Bosnia and Herzegovina': 'Bosnia ed Erzegovina', 'Bosnia-Herzegovina': 'Bosnia ed Erzegovina',
          'Montenegro': 'Montenegro', 'North Macedonia': 'Macedonia del Nord', 'Greece': 'Grecia', 'Turkey': 'Turchia',
          'Türkiye': 'Turchia', 'Romania': 'Romania', 'Bulgaria': 'Bulgaria', 'Hungary': 'Ungheria', 'Ukraine': 'Ucraina',
          'Russia': 'Russia', 'Georgia': 'Georgia', 'Armenia': 'Armenia', 'Israel': 'Israele', 'Morocco': 'Marocco',
          'Algeria': 'Algeria', 'Tunisia': 'Tunisia', 'Egypt': 'Egitto', 'Nigeria': 'Nigeria', 'Ghana': 'Ghana',
          'Senegal': 'Senegal', 'Ivory Coast': "Costa d'Avorio", "Côte d'Ivoire": "Costa d'Avorio", 'Cameroon': 'Camerun',
          'Mali': 'Mali', 'Guinea': 'Guinea', 'Gambia': 'Gambia', 'Gabon': 'Gabon', 'Congo DR': 'RD del Congo',
          'DR Congo': 'RD del Congo', 'Angola': 'Angola', 'Burkina Faso': 'Burkina Faso', 'Cape Verde': 'Capo Verde',
          'Equatorial Guinea': 'Guinea Equatoriale', 'Japan': 'Giappone', 'Korea Republic': 'Corea del Sud',
          'South Korea': 'Corea del Sud', 'Australia': 'Australia', 'Uzbekistan': 'Uzbekistan', 'Iran': 'Iran',
          'Costa Rica': 'Costa Rica', 'Panama': 'Panamá', 'Jamaica': 'Giamaica', 'Luxembourg': 'Lussemburgo',
          'Lithuania': 'Lituania', 'Latvia': 'Lettonia', 'Estonia': 'Estonia', 'Malta': 'Malta', 'Cyprus': 'Cipro'}
POS_IT = {'Goalkeeper': 'Portiere', 'Centre-Back': 'Difensore centrale', 'Left-Back': 'Terzino sinistro',
          'Right-Back': 'Terzino destro', 'Defence': 'Difensore', 'Defensive Midfield': 'Mediano',
          'Central Midfield': 'Centrocampista centrale', 'Attacking Midfield': 'Trequartista',
          'Left Midfield': 'Esterno sinistro', 'Right Midfield': 'Esterno destro', 'Midfield': 'Centrocampista',
          'Left Winger': 'Ala sinistra', 'Right Winger': 'Ala destra', 'Centre-Forward': 'Centravanti',
          'Second Striker': 'Seconda punta', 'Offence': 'Attaccante'}


def nrm(s):
    """Come nrmN della pagina: accenti via, il resto (ø, ł...) diventa spazio. Così le chiavi coincidono."""
    s = ''.join(c for c in unicodedata.normalize('NFD', str(s or '').translate(LETTERE)) if not unicodedata.combining(c)).lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def cognome(nome):
    """Ultima parola del cognome, senza l'iniziale finale ("Esposito Se." -> esposito, come surnameOf nella pagina)."""
    w = nrm(re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', str(nome or '').strip())).split()
    return w[-1] if w else ''


# nome della squadra su Wikidata -> chiave club, a parole intere ("Internazionale Milano" non è il Milan)
CLUB_WD = {'inter': 'internazionale', 'barcellona': 'barcelona', 'lipsia': 'leipzig', 'rb lipsia': 'leipzig',
           'siviglia': 'sevilla',
           'bayern monaco': 'bayern', 'atletico madrid': 'atletico'}


def _get(params):
    q = urllib.parse.urlencode(dict(params, format='json', formatversion=2))
    r = urllib.request.Request(API + '?' + q, headers={'User-Agent': UA})
    with urllib.request.urlopen(r, timeout=20) as f:
        try:
            return json.load(f)
        except ValueError as e:  # risposta non JSON = Wikidata in difficoltà: conta come errore di rete
            raise OSError('risposta non valida da Wikidata: %s' % e)


def _val(c):
    return ((c.get('mainsnak') or {}).get('datavalue') or {}).get('value')


def _claims(e, p):
    """Valori di una proprietà, senza quelli deprecati; i 'preferiti' prima."""
    L = [c for c in (e.get('claims') or {}).get(p) or [] if c.get('rank') != 'deprecated' and _val(c) is not None]
    return sorted(L, key=lambda c: c.get('rank') != 'preferred')


def _qid(c):
    v = _val(c)
    return v.get('id') if isinstance(v, dict) else None


def _data(c):
    v = _val(c)
    m = re.match(r'[+]?(\d{4})-(\d\d)-(\d\d)', (v or {}).get('time', '')) if isinstance(v, dict) else None
    return '%s-%s-%s' % m.groups() if m and m.group(2) != '00' else None


def _anno(c):
    for q in ((c.get('qualifiers') or {}).get('P585') or []):
        t = ((q.get('datavalue') or {}).get('value') or {}).get('time', '')
        if re.match(r'[+]?\d{4}', t):
            return int(t.lstrip('+')[:4])
    return None


def cerca(nome, club, nasc, get):
    """Entità Wikidata del calciatore: stesso nome, mestiere calciatore; se football-data dà la data di nascita
    deve coincidere, altrimenti deve aver giocato nel club. Nessun dubbio = nessun profilo (meglio niente che sbagliato)."""
    ids = [x['id'] for x in (get({'action': 'wbsearchentities', 'search': nome, 'language': 'it', 'type': 'item',
                                  'limit': 7}).get('search') or [])]
    if not ids:
        return None, {}
    E = get({'action': 'wbgetentities', 'ids': '|'.join(ids), 'props': 'claims|labels', 'languages': 'it|en'}).get('entities') or {}
    cog = cognome(nome)

    def nome_ok(e):  # il cognome deve stare nel nome dell'entità (la ricerca trova anche alias e descrizioni)
        return any(cog in nrm(v.get('value')).split() for v in (e.get('labels') or {}).values())
    calc = [E[i] for i in ids if i in E and nome_ok(E[i]) and any(_qid(c) == CALCIATORE for c in _claims(E[i], 'P106'))]
    if nasc:
        ok = [e for e in calc if any(_data(c) == nasc for c in _claims(e, 'P569'))]
        if len(ok) == 1:
            return ok[0], {}
        # data diversa = un altro giocatore; resta solo chi su Wikidata non ha la data
        calc = [e for e in calc if not ok and not any(_data(c) for c in _claims(e, 'P569'))]
    if not club or not calc:
        return None, {}
    # il club deve comparire tra le squadre (P54), letto dai nomi delle squadre
    tid = sorted({_qid(c) for e in calc for c in _claims(e, 'P54') if _qid(c)})
    lab = etichette(tid, get) if tid else {}
    fr = nrm(CLUB_WD.get(nrm(club), club)).split()

    def ha(nome_sq):  # le parole del club, di seguito e intere, nel nome della squadra ("real madrid", "rb leipzig")
        w = nrm(nome_sq).split()
        return any(w[i:i + len(fr)] == fr for i in range(len(w)))
    ok = [e for e in calc if fr and any(ha(lab.get(_qid(c), '')) for c in _claims(e, 'P54'))]
    return (ok[0] if len(ok) == 1 else None), lab


def etichette(ids, get, lingua='it'):
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        E = get({'action': 'wbgetentities', 'ids': '|'.join(ids[i:i + 50]), 'props': 'labels', 'languages': 'it|en'}).get('entities') or {}
        for k, e in E.items():
            L = e.get('labels') or {}
            out[k] = ((L.get(lingua) or L.get('en') or L.get('it') or {}).get('value')) or ''
    return out


def da_wikidata(e, get, lab=None):
    """Campi del profilo da un'entità: piede, altezza (cm), posizioni, nazionalità, premi [(anno, nome)], nascita."""
    P = {}
    nasc = next((_data(c) for c in _claims(e, 'P569') if _data(c)), None)
    if nasc:
        P['nasc'] = nasc
    for c in _claims(e, 'P2048'):
        v = _val(c)
        try:
            a = float(v['amount'])
        except (TypeError, KeyError, ValueError):
            continue
        cm = a * 100 if v.get('unit', '').endswith('Q11573') else a if v.get('unit', '').endswith('Q174728') else None
        if cm and 140 <= cm <= 215:
            P['alt'] = int(round(cm))
            break
    pos = [_qid(c) for c in _claims(e, 'P413') if _qid(c)][:2]
    naz = [_qid(c) for c in (_claims(e, 'P1532') or _claims(e, 'P27')) if _qid(c)][:1]
    prem = [(_anno(c), _qid(c)) for c in _claims(e, 'P166') if _qid(c)]
    # piede: P8006 (piede preferito) o, nei dati vecchi, P552; vale solo se il valore parla di piede (non della mano)
    pv = [_qid(c) for p in ('P8006', 'P552') for c in _claims(e, p) if _qid(c)]
    serve = {q for q in pos + naz + [q for _, q in prem] if q not in (lab or {})}
    lab = dict(lab or {}, **(etichette(serve, get) if serve else {}))
    if pv:
        en = etichette(pv, get, 'en')
        for q in pv:
            t = nrm(en.get(q))
            if 'foot' in t:
                P['piede'] = 'sinistro' if 'left' in t else 'destro' if 'right' in t else 'ambidestro' if 'both' in t or 'ambi' in t else None
                if P['piede']:
                    break
                P.pop('piede')
    if pos:
        P['ruoli'] = [lab[q] for q in pos if lab.get(q)]
    if naz and lab.get(naz[0]):
        P['naz_wd'] = lab[naz[0]]
    if prem:
        # i più recenti prima, al massimo 5; senza anno in fondo
        prem = sorted(((a, lab.get(q)) for a, q in prem if lab.get(q)), key=lambda x: -(x[0] or 0))
        visti, P['premi'] = set(), []
        for a, n in prem:
            if n not in visti and len(P['premi']) < 5:
                visti.add(n)
                P['premi'].append([a, n])
    P['wd'] = e.get('id')
    for k in ('P8006', 'P552', 'P166'):
        if _claims(e, k):
            DIAG.append(k)
    if pv and not P.get('piede'):  # per capire al giro vero perché il piede non si riconosce
        DIAG.append('%s piede non riconosciuto: %s' % (e.get('id'), en))
    return P


DIAG = []


def nome_intero(chi, testo):
    """Nome e cognome dal titolo se la voce ha solo il cognome ("Rao" + "...Emanuele Rao torna..." -> Emanuele Rao)."""
    cg = re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', str(chi or '').strip())
    if ' ' in cg or not cg:
        return cg
    m = re.search(r'\b([A-ZÀ-Þ][a-zà-ÿ]{2,})\s+' + re.escape(cg) + r'\b', str(testo or ''))
    if m and nrm(m.group(1)) not in NON_NOMI:
        return m.group(1) + ' ' + cg
    return cg


NON_NOMI = {'calciomercato', 'mercato', 'napoli', 'inter', 'milan', 'juventus', 'juve', 'roma', 'lazio', 'atalanta',
            'fiorentina', 'bologna', 'torino', 'genoa', 'cagliari', 'lecce', 'udinese', 'verona', 'parma', 'como',
            'cremonese', 'sassuolo', 'pisa', 'monza', 'venezia', 'empoli', 'frosinone', 'colpo', 'ufficiale', 'idea',
            'per', 'con', 'dal', 'del', 'della', 'anche', 'ecco', 'tutto', 'non', 'ora', 'il', 'la', 'lo', 'su'}


def chiave(x):
    """Chiave del profilo, uguale a profKey della pagina: id del listone se la voce ce l'ha, sennò cognome|club."""
    return 'f%s' % x['fid'] if x.get('fid') is not None else 'n:%s|%s' % (cognome(x.get('chi')), x.get('club') or '')


def obiettivi(d, Lst):
    """Giocatori del Radiomercato: (chiave, nome da cercare, club in cui cercarlo, id del listone o None)."""
    righe = {r[0]: r for r in (Lst or {}).get('p') or []}
    out, visti = [], set()
    for x in d.get('radiomercato') or []:
        chi = str(x.get('chi') or '').strip()
        if not chi or ',' in chi or ' e ' in chi:
            continue
        r = righe.get(x.get('fid'))
        nome = r[1] if r else nome_intero(chi, x.get('testo'))
        # club in cui cercarlo: il suo; chi rientra dal prestito, quello che lo riprende; uno straniero, quello da cui
        # viene (mai la squadra interessata: un omonimo che ci ha giocato passerebbe per lui)
        verso = str(x.get('verso') or '')
        club = x.get('club') or (verso if x.get('stato') == 'rientro' else nrm(x.get('da')) if x.get('da') else '')
        k = chiave(x)
        if k not in visti:
            visti.add(k)
            out.append((k, nome, club, r[0] if r else None))
    return out


def aggiorna(d, Lst, S, log=print, get=_get, adesso=None):
    """Aggiorna d['profili'] per i giocatori del Radiomercato. Ritorna quanti profili ha letto."""
    adesso = adesso or time.time()
    vecchi = d.get('profili') or {}
    prof_fd = (S or {}).get('prof') or {}
    nuovi, letti = {}, 0
    for k, nome, club, fid in obiettivi(d, Lst):
        P = dict(vecchi.get(k) or {})
        fd = prof_fd.get(str(fid)) if fid is not None else None
        if fd:
            P.update({kk: v for kk, v in zip(('nasc', 'pos', 'naz'), fd) if v})
            if P.get('pos') in POS_IT:
                P['pos'] = POS_IT[P['pos']]
            if P.get('naz') in NAZ_IT:
                P['naz_it'] = NAZ_IT[P['naz']]
        if fid is not None:
            P['lf'] = fid  # riga del listone per le statistiche
        t = P.get('t', 0)
        if letti < MAXL and (P.get('v') != VERSIONE or adesso - t > (RINNOVA if P.get('wd') else RIPROVA)):
            letti += 1
            try:
                e, lab = cerca(nome, club, P.get('nasc'), get)
                if e:
                    W = da_wikidata(e, get, lab)
                    if P.get('nasc') and W.get('nasc') != P['nasc']:
                        W.pop('nasc', None)
                    P.update(W)
                P['t'], P['v'] = int(adesso), VERSIONE
            except OSError as ex:  # rete o Wikidata giù (anche risposta non JSON, vedi _get): riprova al prossimo giro
                log('profilo %s non letto, Wikidata riprova al prossimo giro: %s' % (nome, str(ex)[:120]))
                letti = MAXL  # niente altri tentativi in questo giro
            except Exception as ex:  # dato strano di questo giocatore: lo segno e passo al successivo
                log('profilo %s scartato: %s %s' % (nome, type(ex).__name__, str(ex)[:120]))
                P['t'] = int(adesso)
        nuovi[k] = P  # l'età la calcola la pagina dalla data di nascita, così resta giusta senza riscrivere i dati
    d['profili'] = nuovi
    if letti:
        conta = lambda c: sum(1 for P in nuovi.values() if P.get(c))
        log('profili letti da Wikidata: %d (in tutto con Wikidata %d, piede %d, altezza %d, premi %d)' % (
            letti, conta('wd'), conta('piede'), conta('alt'), conta('premi')))
        log('profili, proprietà trovate su Wikidata: %s' % {k: DIAG.count(k) for k in ('P8006', 'P552', 'P166')},
            '|', '; '.join(x for x in DIAG if ' ' in x)[:600])
    DIAG.clear()
    return letti
