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

API = 'https://www.wikidata.org/w/api.php'
UA = 'FantaBussola-robot/1.0 (https://github.com/The2000demon/berling11-app)'
CALCIATORE = 'Q937857'
RINNOVA, RIPROVA, MAXL = 30 * 86400, 7 * 86400, 25
POS_IT = {'Goalkeeper': 'Portiere', 'Centre-Back': 'Difensore centrale', 'Left-Back': 'Terzino sinistro',
          'Right-Back': 'Terzino destro', 'Defence': 'Difensore', 'Defensive Midfield': 'Mediano',
          'Central Midfield': 'Centrocampista centrale', 'Attacking Midfield': 'Trequartista',
          'Left Midfield': 'Esterno sinistro', 'Right Midfield': 'Esterno destro', 'Midfield': 'Centrocampista',
          'Left Winger': 'Ala sinistra', 'Right Winger': 'Ala destra', 'Centre-Forward': 'Centravanti',
          'Second Striker': 'Seconda punta', 'Offence': 'Attaccante'}
PIEDE = {'Q3029952': 'sinistro', 'Q789447': 'sinistro', 'Q3039938': 'destro', 'Q14625297': 'destro',
         'Q2352357': 'ambidestro', 'Q15620420': 'ambidestro'}


def nrm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9 ]+', ' ', s).strip()


def _get(params):
    q = urllib.parse.urlencode(dict(params, format='json', formatversion=2))
    r = urllib.request.Request(API + '?' + q, headers={'User-Agent': UA})
    with urllib.request.urlopen(r, timeout=20) as f:
        return json.load(f)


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
    cog = nrm(nome).split()[-1] if nrm(nome) else ''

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
    ok = [e for e in calc if any(club in nrm(lab.get(_qid(c), '')).split() or nrm(club) in nrm(lab.get(_qid(c), ''))
                                 for c in _claims(e, 'P54'))]
    return (ok[0] if len(ok) == 1 else None), lab


def etichette(ids, get):
    out = {}
    ids = list(ids)
    for i in range(0, len(ids), 50):
        E = get({'action': 'wbgetentities', 'ids': '|'.join(ids[i:i + 50]), 'props': 'labels', 'languages': 'it|en'}).get('entities') or {}
        for k, e in E.items():
            L = e.get('labels') or {}
            out[k] = ((L.get('it') or L.get('en') or {}).get('value')) or ''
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
    pie = next((PIEDE[_qid(c)] for c in _claims(e, 'P552') if _qid(c) in PIEDE), None)
    if pie:
        P['piede'] = pie
    pos = [_qid(c) for c in _claims(e, 'P413') if _qid(c)][:2]
    naz = [_qid(c) for c in (_claims(e, 'P1532') or _claims(e, 'P27')) if _qid(c)][:1]
    prem = [(_anno(c), _qid(c)) for c in _claims(e, 'P166') if _qid(c)]
    serve = {q for q in pos + naz + [q for _, q in prem] if q not in (lab or {})}
    lab = dict(lab or {}, **(etichette(serve, get) if serve else {}))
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
    return P


def obiettivi(d, Lst):
    """Giocatori del Radiomercato: (chiave, nome completo, club in cui cercarlo, id del listone)."""
    righe = {r[0]: r for r in (Lst or {}).get('p') or []}
    out, visti = [], set()
    for x in d.get('radiomercato') or []:
        fid = x.get('fid')
        r = righe.get(fid)
        nome = r[1] if r else str(x.get('chi') or '').strip()
        club = x.get('club') or ''
        if not nome or ',' in nome or ' e ' in nome:
            continue
        k = 'f%s' % fid if r else 'n:%s|%s' % (nrm(nome).split()[-1], club)
        # per cercarlo su Wikidata: il club attuale o, per chi rientra dal prestito, quello che lo riprende
        verso = str(x.get('verso') or '')
        cerca_in = club or (verso if re.fullmatch(r'[a-z]+', verso) and verso not in ('resta', 'rinnovo', 'estero') else '')
        if k not in visti:
            visti.add(k)
            out.append((k, nome, cerca_in, fid if r else None))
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
        t = P.get('t', 0)
        if letti < MAXL and adesso - t > (RINNOVA if P.get('wd') else RIPROVA):
            letti += 1
            try:
                e, lab = cerca(nome, club, P.get('nasc'), get)
                if e:
                    W = da_wikidata(e, get, lab)
                    if P.get('nasc') and W.get('nasc') != P['nasc']:
                        W.pop('nasc', None)
                    P.update(W)
                P['t'] = int(adesso)
            except Exception as ex:
                log('profilo %s non letto: %s' % (nome, str(ex)[:120]))
        nuovi[k] = P  # l'età la calcola la pagina dalla data di nascita, così resta giusta senza riscrivere i dati
    d['profili'] = nuovi
    if letti:
        log('profili letti da Wikidata:', letti)
    return letti
