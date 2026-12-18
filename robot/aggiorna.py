"""Robot dati FantaAI: aggiorna da solo la giornata senza login.

Gira su GitHub Actions (vedi .github/workflows/aggiorna-dati.yml) dalla radice della repo:
    python robot/aggiorna.py            # aggiorna, ricostruisce, firma
    python robot/aggiorna.py --prova    # mostra cosa cambierebbe, non scrive niente

Fonti (tutte pubbliche, senza account):
  - Fantacalcio.it probabili formazioni: giornata in corso, titolari/panchina/ballottaggi/infortunati con %
  - Fantacalcio.it calendario: orari, risultati finali, classifica Serie A (ESPN come riserva)
  - YouTube (feed RSS del canale Sky Sport): video highlights standard delle partite finite
Leghe Fantacalcio: solo se ci sono i segreti LEGHE_USER/LEGHE_PASS (account di Jordi), a giornata iniziata
legge le formazioni di tutte le squadre della lega (robot/leghe.py). Senza segreti resta tutto come prima.

Cosa scrive:
  - src/data/gNN.json  (giornata, partite, probabilità dei tuoi giocatori, lega.probabili, classifica)
  - live/gNN.json      (risultati finali e highlights: file piccolo, aggiornato a ogni giro)
  - index.html + app.json (solo se cambiano i dati della giornata, al massimo una volta ogni ora,
                           subito se inizia una nuova giornata)
  - manifest.json + manifest.sig (firma con la chiave nel segreto MANIFEST_KEY)
Ogni passo è protetto: se una fonte non risponde o cambia forma, quella parte viene saltata e il resto va avanti.
"""
import copy, datetime as dt, glob, json, os, re, subprocess, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leghe  # noqa: E402  formazioni della lega da Leghe (solo con i segreti LEGHE_USER/LEGHE_PASS)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
PROVA = '--prova' in sys.argv
TZ = dt.timezone(dt.timedelta(hours=1))  # ora italiana (solare); ESPN dà UTC, convertiamo sotto
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
      'Accept-Language': 'it-IT,it;q=0.9'}
CLUBS = ['atalanta', 'bologna', 'cagliari', 'como', 'fiorentina', 'frosinone', 'genoa', 'inter', 'juventus', 'lazio',
         'lecce', 'milan', 'monza', 'napoli', 'parma', 'roma', 'sassuolo', 'torino', 'udinese', 'venezia',
         'verona', 'empoli', 'pisa', 'cremonese', 'salernitana', 'spezia', 'sampdoria', 'palermo', 'bari', 'pescara']
LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a)
    LOG.append(s)
    print(s, flush=True)


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def nrm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def club_of(name):
    s = ' ' + nrm(name) + ' '
    if 'internazionale' in s or ' inter ' in s:
        return 'inter'
    if 'hellas' in s:
        return 'verona'
    for c in CLUBS:
        if ' ' + c + ' ' in s or (c == 'milan' and ' ac milan ' in s):
            return c
    return None


def now():
    return dt.datetime.now(dt.timezone.utc)


def it_time(t):
    """datetime UTC -> stringa ISO con l'ora italiana corretta (CET/CEST)."""
    y = t.year
    # ultima domenica di marzo e di ottobre alle 01:00 UTC
    def last_sun(m):
        d = dt.datetime(y, m, 31, 1, tzinfo=dt.timezone.utc)
        return d - dt.timedelta(days=(d.weekday() + 1) % 7)
    off = 2 if last_sun(3) <= t < last_sun(10) else 1
    return t.astimezone(dt.timezone(dt.timedelta(hours=off))).isoformat(timespec='seconds')


def parse_ko(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00'))


# ---------------------------------------------------------------- Fantacalcio.it probabili
def probabili():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(get('https://www.fantacalcio.it/probabili-formazioni-serie-a'), 'html.parser')
    out = {'giornata': None, 'partite': [], 'giocatori': {}}
    for li in soup.select('#match-menu li.match'):
        mw = li.select_one('.matchweek')
        if mw and mw.get_text(strip=True).isdigit():
            out['giornata'] = int(mw.get_text(strip=True))
    for m in soup.select('li.match-item[data-match-hash]'):
        h = m['data-match-hash']
        teams = [a['href'].rstrip('/').split('/')[-1] for a in m.select('label.team-home a.team-link, label.team-away a.team-link')]
        if len(teams) < 2:
            continue
        casa, trasf = teams[0], teams[1]
        rec = {'id': h, 'casa': casa, 'trasf': trasf, 'n_tit': 0}
        cards = m.select('div.team-card')

        def put(a, **kw):
            mm = re.search(r'/serie-a/squadre/([a-z0-9-]+)/[^/]+/(\d+)', a.get('href', ''))
            if not mm:
                return
            fid = int(mm.group(2))
            g = out['giocatori'].setdefault(fid, {'fid': fid, 'club': mm.group(1), 'nome': a.get_text(' ', strip=True), 'match': h})
            for k, v in kw.items():
                if v is not None and k not in g:
                    g[k] = v

        for c in cards:
            for kind in ('starters', 'reserves'):
                for it in c.select('ul.player-list.%s li.player-item' % kind):
                    a = it.select_one('a.player-link')
                    pv = it.select_one('.progress-value')
                    pct = int(re.sub(r'\D', '', pv.get_text()) or 0) if pv else None
                    if a:
                        put(a, lista='s' if kind == 'starters' else 'r', pct=pct)
                        if kind == 'starters':
                            rec['n_tit'] += 1
        for it in m.select('ul.ballot-list li'):
            a = it.select_one('a.player-link')
            pc = it.select_one('.percentage')
            if a and pc:
                put(a, bal=int(re.sub(r'\D', '', pc.get_text()) or 0))
        for cls, st in (('injured-list', 'out'), ('suspendeds-list', 'squal'), ('doubts-list', 'dub')):
            for it in m.select('ul.%s li' % cls):
                a = it.select_one('a.player-link')
                d = it.select_one('.description')
                if a:
                    put(a, flag=st, desc=d.get_text(' ', strip=True) if d else None)
        out['partite'].append(rec)
    log('probabili: giornata', out['giornata'], '-', len(out['partite']), 'partite,', len(out['giocatori']), 'giocatori')
    return out


# ---------------------------------------------------------------- Fantacalcio.it calendario (orari, risultati, classifica)
def it_to_utc(day, hm):
    """'2026-12-18' + '18:30' (ora italiana) -> datetime UTC."""
    loc = dt.datetime.fromisoformat(day + 'T' + hm)
    for off in (1, 2):
        t = (loc - dt.timedelta(hours=off)).replace(tzinfo=dt.timezone.utc)
        if it_time(t)[11:16] == hm:
            return t
    return (loc - dt.timedelta(hours=1)).replace(tzinfo=dt.timezone.utc)


def fc_calendario(n):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(get('https://www.fantacalcio.it/serie-a/calendario/%d' % n), 'html.parser')
    ev = []
    for p in soup.select('.match-list .match-pill'):
        mw = p.select_one('.matchweek')
        if not mw or mw.get_text(strip=True) != str(n):
            continue
        t = [a['href'].rstrip('/').split('/')[-1] for a in p.select('a.team-link')]
        sd, hr = p.select_one('[itemprop=startDate]'), p.select_one('.hours')
        if len(t) < 2 or not sd or not hr or sd.get('content', '').startswith('1970'):
            continue
        st = int(p.get('data-match-status') or 0)
        sh, sa = p.select_one('.score-home'), p.select_one('.score-away')
        ev.append({'casa': t[0], 'trasf': t[1], 'ko': it_to_utc(sd['content'], hr.get_text(strip=True)),
                   'stato': 'post' if st == 4 else 'in' if st else 'pre', 'finita': st == 4,
                   'gol': '%s-%s' % (sh.get_text(strip=True) if sh else 0, sa.get_text(strip=True) if sa else 0)})
    cl, visti = [], set()
    for tr in soup.select('table.serie-a-table tbody tr[data-team-position]'):
        a = tr.select_one('a.team-link')
        c = a['href'].rstrip('/').split('/')[-1] if a else None
        if c and c not in visti:
            visti.add(c)
            cl.append((int(tr['data-team-position']), c))
    cl = [c for _, c in sorted(cl)]
    log('fantacalcio calendario %d: %d partite, classifica %d squadre' % (n, len(ev), len(cl)))
    return ev, (cl if len(cl) >= 18 else None)


# ---------------------------------------------------------------- voti live Fantacalcio.it (tutti i giocatori)
FCEV = {1: 'ammonito', 2: 'espulso', 3: 'golFatto', 4: 'golSubito', 7: 'rigoreParato', 8: 'rigoreSbagliato', 9: 'rigoreSegnato',
        10: 'autogol', 11: 'golVittoria', 12: 'golPareggio', 14: 'uscito', 15: 'entrato', 17: 'infortunio', 21: 'assistSoft',
        22: 'assist', 23: 'assistGold', 26: 'mom'}
CODE = {c: c[:3].upper() for c in CLUBS}


def pnrm(s):
    """Come nrm() della pagina: senza accenti, minuscolo, solo lettere e spazi."""
    s = unicodedata.normalize('NFD', s or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z ]', ' ', s)).strip()


def pb_read(b):
    import struct
    i, out = 0, []
    def vi():
        nonlocal i
        r = sh = 0
        while True:
            x = b[i]; i += 1
            r |= (x & 127) << sh; sh += 7
            if not x & 128:
                return r
    while i < len(b):
        k = vi(); f, w = k >> 3, k & 7
        if w == 0:
            v = vi()
        elif w == 1:
            v = struct.unpack('<d', b[i:i + 8])[0]; i += 8
        elif w == 2:
            n = vi(); v = b[i:i + n]; i += n
        elif w == 5:
            v = b[i:i + 4]; i += 4
        else:
            raise ValueError('pb')
        out.append((f, w, v))
    return out


def pb_ints(w, v):
    if w == 0:
        return [v - (1 << 64) if v >= 1 << 63 else v]
    r, a, sh = [], 0, 0
    for x in v:
        a |= (x & 127) << sh; sh += 7
        if not x & 128:
            r.append(a - (1 << 64) if a >= 1 << 63 else a); a = sh = 0
    return r


def fc_live(d):
    """Voti e bonus di tutti i giocatori dal live di Fantacalcio.it. Formato = FC.map della pagina:
    {"club|nome": {v, fv, b, sv, fin}}."""
    S, G = d.get('fcSeason') or 21, d['giornata']
    res = 'https://api.fantacalcio.it/v1/st/%d/matches/live/%d.dat' % (S, G)
    req = urllib.request.Request('https://www.fantacalcio.it/api/v1/SignedUri', method='POST',
                                 data=json.dumps({'resourcesUri': [res]}).encode(),
                                 headers=dict(UA, **{'Content-Type': 'application/json'}))
    with urllib.request.urlopen(req, timeout=25) as r:
        su = json.loads(r.read())[res]['resources'][0]['signedUri']
    if not re.match(r'^https://api\.fantacalcio\.it/v1/st/\d+/matches/live/\d+\.dat\?[A-Za-z0-9=&_~.-]+$', su):
        raise ValueError('url firmato inatteso')
    with urllib.request.urlopen(urllib.request.Request(su, headers=UA), timeout=25) as r:
        raw = r.read()
    bonus = (d.get('regole') or {}).get('bonus') or {}
    def bv(k, ruolo):
        a = bonus.get(k)
        return (a['PDCA'.index(ruolo)] or 0) if a and ruolo in 'PDCA' else 0
    def club(t):
        n = pnrm(t)
        for m in d['partite']:
            for c in (m['casa'], m['trasf']):
                if pnrm(c) == n or pnrm(CODE.get(c, '')) == n or n.startswith(pnrm(c)):
                    return c
        return n
    out = {}
    for f, _, m in pb_read(raw):
        if f != 1:
            continue
        md = {'ph': [], 'pa': [], 'st': 0, 'th': '', 'ta': ''}
        for g, w, v in pb_read(m):
            if g == 10: md['st'] = v
            elif g == 13: md['th'] = v.decode('utf-8', 'replace')
            elif g == 14: md['ta'] = v.decode('utf-8', 'replace')
            elif g in (15, 16):
                pl = {'ev': [], 'v': None, 'n': '', 'r': ''}
                for h, w2, x in pb_read(v):
                    if h == 2: pl['n'] = x.decode('utf-8', 'replace')
                    elif h == 3: pl['r'] = x.decode('utf-8', 'replace')
                    elif h == 4: pl['v'] = x if w2 == 1 else None
                    elif h == 5: pl['ev'] += pb_ints(w2, x)
                md['ph' if g == 15 else 'pa'].append(pl)
        fin = md['st'] == 4
        if not md['st']:
            continue  # partita non iniziata: Fantacalcio.it mette 6,0 di base, non è un voto
        for cl, arr in ((club(md['th']), md['ph']), (club(md['ta']), md['pa'])):
            for pl in arr:
                if not pl['n'] or pl['r'] == 'ALL':
                    continue
                r0 = (pl['r'] or 'C')[0]
                b = [FCEV[e] for e in pl['ev'] if e in FCEV]
                if r0 == 'P' and fin and pl['v'] and 4 not in pl['ev']:
                    b.append('portiereImbattuto')
                sv = not (pl['v'] and 0 < pl['v'] <= 10)  # 55 = senza voto su Fantacalcio.it
                fv = None if sv else int((pl['v'] + sum(bv(k, r0) for k in b)) * 10 + 0.5) / 10
                out[cl + '|' + pnrm(pl['n'])] = {'fc': True, 'v': None if sv else pl['v'], 'fv': fv, 'b': b, 'sv': sv, 'fin': fin}
    log('voti live Fantacalcio.it: %d giocatori' % len(out))
    return out


# ---------------------------------------------------------------- allenatori (pagine squadra Fantacalcio.it)
PARTICELLE = {'de', 'di', 'da', 'del', 'della', 'dello', 'van', 'von', 'der', 'den', 'lo', 'la', 'le', 'dos', 'du'}


def cognome(nome):
    w = nome.split()
    if len(w) >= 3 and w[-2].lower() in PARTICELLE:
        return ' '.join(w[-2:])
    return w[-1] if w else ''


def allenatori(clubs):
    """{club: cognome} letto da itemprop="coach" della pagina squadra. Un club che non risponde viene saltato."""
    from bs4 import BeautifulSoup
    out = {}
    for c in sorted(clubs):
        try:
            dd = BeautifulSoup(get('https://www.fantacalcio.it/serie-a/squadre/' + c), 'html.parser').select_one('[itemprop=coach]')
            if dd and dd.get_text(strip=True):
                out[c] = cognome(dd.get_text(' ', strip=True))
        except Exception as e:
            log('allenatore %s non letto: %s' % (c, e))
    log('allenatori: %d squadre' % len(out))
    return out


# ---------------------------------------------------------------- Fantacalcio.it listone (quotazioni + statistiche)
LISTONE_COLS = ['fid', 'nome', 'r', 'sq', 'pv', 'mv', 'fm', 'gol', 'rig', 'ass', 'amm', 'esp',
                'gs', 'rp', 'rigt', 'qi', 'qa', 'fvm', 'rm']  # le prime 12 come prima: la pagina le legge per posizione


def _num(t):
    t = (t or '').strip().replace(',', '.')
    try:
        return int(t) if re.fullmatch(r'-?\d+', t) else float(t)
    except ValueError:
        return 0


def _righe(html):
    """Righe tr.player-row di una tabella Fantacalcio.it -> {fid: {nome, r, rm, sq, <data-col-key>: testo}}."""
    from bs4 import BeautifulSoup
    out = {}
    for tr in BeautifulSoup(html, 'html.parser').select('tr.player-row'):
        a = tr.select_one('a.player-link')
        mm = re.search(r'/(\d+)/?$', a.get('href', '')) if a else None
        if not mm:
            continue
        rc = tr.select_one('.player-role-classic .role[data-value]')
        rec = {'nome': a.get_text(' ', strip=True), 'r': (rc['data-value'] if rc else '').upper(),
               'rm': '/'.join(x['data-value'].capitalize() for x in tr.select('.player-role-mantra .role[data-value]'))}
        for td in tr.select('td[data-col-key]'):
            rec[td['data-col-key']] = td.get_text(' ', strip=True)
        out[int(mm.group(1))] = rec
    return out


def listone(stagione):
    """Listone ufficiale (giocatori in Serie A con quotazioni) + statistiche di stagione, pagine pubbliche senza login.
    Base = quotazioni (chi è ancora in Serie A); le statistiche si agganciano per id Fantacalcio.it."""
    q = _righe(get('https://www.fantacalcio.it/quotazioni-fantacalcio'))
    s = _righe(get('https://www.fantacalcio.it/statistiche-serie-a/%s/fantacalcio/riepilogo' % stagione))
    if len(q) < 400:  # pagina cambiata o vuota: meglio tenere il listone vecchio (le statistiche a inizio stagione possono mancare)
        raise ValueError('listone incompleto: %d quotazioni, %d statistiche' % (len(q), len(s)))
    p = []
    for fid, x in q.items():
        y = s.get(fid, {})
        rig = [_num(v) for v in (y.get('rig') or '0 / 0').split('/')] + [0, 0]
        rig[1] = max(rig[1], rig[0])  # tirati mai meno dei segnati
        p.append([fid, x['nome'], x['r'] or y.get('r', ''), (x.get('sq') or y.get('sq') or '').upper(),
                  _num(y.get('pg')), _num(y.get('mv')), _num(y.get('mfv')), _num(y.get('gol')), rig[0],
                  _num(y.get('ass')), _num(y.get('amm')), _num(y.get('esp')),
                  _num(y.get('gs')), _num(y.get('rp')), rig[1],
                  _num(x.get('c_qi')), _num(x.get('c_qa')), _num(x.get('c_fvm')), x['rm'] or y.get('rm', '')])
    p.sort(key=lambda r: ('PDCA'.find(r[2] or 'X'), -r[16], r[1]))
    log('listone: %d giocatori, %d con statistiche' % (len(p), sum(1 for r in p if r[4])))
    return {'stagione': stagione, 'cols': LISTONE_COLS, 'p': p}


# ---------------------------------------------------------------- ESPN (riserva)
def espn_events(days_back=4, days_fwd=12):
    a = (now() - dt.timedelta(days=days_back)).strftime('%Y%m%d')
    b = (now() + dt.timedelta(days=days_fwd)).strftime('%Y%m%d')
    j = json.loads(get('https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard?limit=100&dates=%s-%s' % (a, b)))
    ev = []
    for e in j.get('events', []):
        c = e['competitions'][0]
        h = next((x for x in c['competitors'] if x.get('homeAway') == 'home'), None)
        w = next((x for x in c['competitors'] if x.get('homeAway') == 'away'), None)
        if not h or not w:
            continue
        t = lambda x: ' '.join(filter(None, [x['team'].get('displayName'), x['team'].get('shortDisplayName'), x['team'].get('name')]))
        st = e.get('status', {}).get('type', {})
        ev.append({'casa': club_of(t(h)), 'trasf': club_of(t(w)), 'ko': parse_ko(e['date']),
                   'stato': st.get('state'), 'finita': bool(st.get('completed')),
                   'gol': '%s-%s' % (h.get('score', '0'), w.get('score', '0'))})
    log('espn: %d partite tra %s e %s' % (len(ev), a, b))
    return ev


def espn_classifica():
    j = json.loads(get('https://site.api.espn.com/apis/v2/sports/soccer/ita.1/standings'))
    rows = []
    for ch in j.get('children', [j]):
        for en in ch.get('standings', {}).get('entries', []):
            stats = {s.get('name'): s.get('value') for s in en.get('stats', [])}
            rk = stats.get('rank') or stats.get('position')
            cl = club_of(' '.join(filter(None, [en['team'].get('displayName'), en['team'].get('shortDisplayName')])))
            if cl and rk:
                rows.append((rk, cl))
    rows.sort()
    return [c for _, c in rows] if len(rows) >= 18 else None


# ---------------------------------------------------------------- YouTube highlights
def embeddabile(vid):
    """oEmbed risponde 200 se il video si può incorporare in un'altra pagina, 401/403 se il canale lo vieta."""
    try:
        get('https://www.youtube.com/oembed?format=json&url=https://www.youtube.com/watch?v=' + vid, timeout=15)
        return True
    except urllib.error.HTTPError as e:
        return False if e.code in (401, 403) else None
    except Exception:
        return None


def highlights(partite, gia):
    """Video highlights standard di Sky Sport (canale YouTube ufficiale @skysport), uno per partita.
    Titolo tipo "Udinese-Frosinone 2-3: gol e highlights | Serie A". Niente Shorts (scelta di Jordi, 12/12)."""
    cid = os.environ.get('YT_CHANNEL_ID', '') or 'UCAvNr5DMVncoJnJAotXOjOQ'  # Sky Sport
    root = ET.fromstring(get('https://www.youtube.com/feeds/videos.xml?channel_id=' + cid))
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    vids = []
    for e in root.findall('a:entry', ns):
        ln = e.find('a:link', ns)
        href = ln.get('href', '') if ln is not None else ''
        v = {'yt': e.findtext('yt:videoId', '', ns), 't': e.findtext('a:title', '', ns),
             'c': e.findtext('a:author/a:name', '', ns), 'p': e.findtext('a:published', '', ns)}
        T = ' ' + nrm(v['t']) + ' '
        if v['yt'] and v['p'] and '/shorts/' not in href and ' highlights ' in T and ' serie a ' in T:
            vids.append(v)
    log('highlights: canale %s, %d video highlights Serie A nel feed' % (cid, len(vids)))
    out = {}
    for m in partite:
        if m['id'] in gia:
            continue
        ko = parse_ko(m['ko'])
        for v in vids:
            T = ' ' + nrm(v['t']) + ' '
            pub = parse_ko(v['p'])
            if ' ' + m['casa'] + ' ' in T and ' ' + m['trasf'] + ' ' in T and ko < pub < ko + dt.timedelta(days=2):
                emb = embeddabile(v['yt'])
                out[m['id']] = {'yt': v['yt'], 't': v['t'], 'c': v['c'], 'emb': emb is not False}
                if emb is False:
                    log('ATTENZIONE: %s non si può incorporare (%s), la pagina mostrerà il link' % (m['id'], v['yt']))
                break
    log('highlights: %d nuovi' % len(out))
    return out


# ---------------------------------------------------------------- notizie: infortuni e squalifiche
# Stesse regole della pagina (src/template.html, newsKind): se cambiate qui, cambiate anche lì.
N_OK = re.compile(r'\b(recuperat[oaie]|recupera|rientra|rientrano|rientrato|guarit[oaie]|smaltit[oaie]|torna (in gruppo|a disposizione|ad allenarsi|tra i convocati|in campo|dalla|dall|disponibile)|disponibil\w*|di nuovo in gruppo|regolarmente in gruppo|tutto ok|nessun problema|sta bene|sto bene|ok per|sollievo)\b')
N_NEG = re.compile(r'\b(non (e |sara |ce la fa|recupera|e recuperato|convocat|disponibil|a disposizione|ci sara)|rientr\w* (tra|a (\d+ )?(gennaio|febbraio|marzo|aprile)|dopo (la sosta|natale|le feste)|solo a|non prima)\b|tempi di recupero|stagione finita|fino a (\d+ )?(gennaio|febbraio|marzo|aprile|fine))')
N_OUT = re.compile(r'\b(lesion\w*|frattur\w*|crociat\w*|menisc\w*|operat[oa]|intervento chirurgico|out|stop|salta (la|il|lo|l) (partita|gara|sfida|trasferta|derby|match|prossim\w*)|saltera|fuori (per|fino)|squalificat[oi]|squalifica|espuls[oi]|ai box|indisponibil\w*|forfait|ko|k o|ricoverat[oa])\b')
N_DUB = re.compile(r'\b(infortun\w*|acciacc\w*|affaticament\w*|fastidi\w*|contusion\w*|distorsion\w*|risentiment\w*|problema (muscolare|fisico)|guai\w*|botta|in dubbio|a rischio|stirament\w*|elongazion\w*|influenza|febbre|virus|trauma\w*|dolore|in barella|si ferma|si e fermato|allarme|ansia|apprension\w*|terapie|differenziato|lavoro a parte|a parte|personalizzato|non al meglio|precauzion\w*)\b')


N_SQ = re.compile(r'\b(atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|empoli|pisa|cremonese|italia) (ko|k o)\b')  # "Lazio ko" = sconfitta della squadra, non un infortunio


N_CLUB = re.compile(r'\b(atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|hellas|empoli|pisa|cremonese)\b')
N_ALIAS = {'juve': 'juventus', 'hellas': 'verona'}


def news_match(t):
    """Testo normalizzato -> [(inizio, tipo)] delle parole chiave. tipo: 'out' indisponibile, 'dub' a rischio,
    'ok' recuperato. Le parole dentro una negazione ("non convocato") contano solo come negazione."""
    t = N_SQ.sub(lambda m: m.group(1) + ' ' + 'x' * len(m.group(2)), t)
    neg = [(m.start(), m.end()) for m in N_NEG.finditer(t)]
    M = [(a, 'neg') for a, _ in neg]
    for rx, k in ((N_OK, 'ok'), (N_OUT, 'out'), (N_DUB, 'dub')):
        for m in rx.finditer(t):
            if not any(a <= m.start() < b for a, b in neg):
                M.append((m.start(), k))
    return M


def surname(nome):
    return re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', nome or '').strip()


def seriea_cognomi():
    """Cognome normalizzato -> squadre di Serie A che hanno un giocatore con quel cognome (dal listone)."""
    try:
        s = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for row in s.get('p', []):
        out.setdefault(nrm(surname(row[1])), set()).add(row[3])
    return out


def news_assegna(titolo, gioc, sa=None):
    """gioc: [(chiave, cognome normalizzato, club)]; sa: seriea_cognomi(). Per ogni giocatore nominato conta la sua
    parte di titolo (tra virgole, due punti, punti): negazione > recuperato > out > a rischio. Se la sua parte non ha
    parole chiave: niente. Se il titolo nomina solo lui tra i giocatori di Serie A, conta tutto il titolo. Un cognome che c'è in più
    squadre conta solo se nel titolo c'è anche il club."""
    sa = sa or {}
    titolo = re.sub(r'\([^)]*\)', ' ', titolo or '')  # "(squalificato)" accanto a un altro nome
    t = ' ' + nrm(titolo) + ' '
    if not news_match(t):
        return []
    maiusc = {nrm(w) for w in re.split(r'[^\w]+', titolo) if w[:1].isupper()}
    club_t = {N_ALIAS.get(c, c) for c in N_CLUB.findall(t)}
    chi = []
    for key, cn, club in gioc:
        i = t.find(' ' + cn + ' ')
        if i < 0 or cn.split(' ')[-1] not in maiusc:  # "i piccoli pazienti", "calo delle commesse"
            continue
        if len(cn) <= 5 and club_t and club not in club_t:  # cognome corto (Mora, Calo) e parla di un'altra squadra
            continue
        doppio = len(sa.get(cn, ())) > 1 or sum(1 for _, c2, _ in gioc if c2 == cn) > 1
        if doppio and club not in club_t:
            continue
        chi.append((key, cn, i))
    nomi = {cn for cn in sa if len(cn) >= 4 and ' ' + cn + ' ' in t} | {cn for _, cn, _ in chi}
    parti = [nrm(x) for x in re.split(r'[,:;!?]|\.\s|\s-\s|\s–\s', ' ' + (titolo or '') + ' ')]

    def parte(i):
        n = len(t[:i].split())
        for ps in parti:
            w = len(ps.split())
            if n < w:
                return ps
            n -= w
        return ''
    out = []
    for key, cn, i in chi:
        L = [k for _, k in news_match(t if nomi <= {cn} else ' ' + parte(i) + ' ')]
        if L:
            out.append((key, 'out' if 'neg' in L else min(L, key=lambda k: {'ok': 0, 'out': 1, 'dub': 2}[k])))
    return out


def rss_items(xml):
    out = []
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return out
    for it in root.iter('item'):
        ti = it.findtext('title') or ''
        src = it.findtext('source') or ''
        if src and ti.endswith(' - ' + src):
            ti = ti[:-(len(src) + 3)]
        try:
            when = dt.datetime.strptime(it.findtext('pubDate') or '', '%a, %d %b %Y %H:%M:%S %Z').replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        out.append({'t': ti.strip(), 's': src.strip(), 'd': when})
    return out


def notizie(d, items=None):
    """Google News (italiano, ultime 48 ore) per ogni club: infortuni, squalifiche e recuperi dei giocatori delle rose
    della lega. Ritorna {"cognome|club": {k: out/dub, t: titolo, s: fonte, d: ora}}: per ogni giocatore conta la
    notizia più recente (k: ok = ha recuperato, annulla le notizie precedenti anche nell'app)."""
    gioc, seen = [], set()
    rose = [p for p in d.get('giocatori', [])] + [{'nome': e[1], 'club': e[2]} for s in (d.get('lega') or {}).get('squadre', []) for e in s['rosa']]
    for p in rose:
        cn = nrm(surname(p['nome']))
        key = cn + '|' + p['club']
        if len(cn) >= 4 and key not in seen:
            seen.add(key)
            gioc.append((key, cn, p['club']))
    if items is None:
        items = []
        parole = '(infortunio OR infortunato OR lesione OR ko OR stop OR squalificato OR squalifica OR "in dubbio" OR recuperato OR affaticamento OR "a parte")'
        for club in sorted({g[2] for g in gioc}):
            q = urllib.parse.quote('%s %s when:2d' % (club, parole))
            try:
                items += rss_items(get('https://news.google.com/rss/search?q=%s&hl=it&gl=IT&ceid=IT:it' % q))
            except Exception as e:
                log('notizie %s non lette: %s' % (club, e))
            time.sleep(1)
    lim = now() - dt.timedelta(hours=48)
    sa = seriea_cognomi()
    ultimo = {}
    for it in sorted({(x['t'], x['s'], x['d']) for x in items}, key=lambda x: x[2]):
        if it[2] < lim:
            continue
        for key, k in news_assegna(it[0], gioc, sa):
            ultimo[key] = {'k': k, 't': it[0][:140], 's': it[1][:40], 'd': it[2].isoformat(timespec='minutes')}
    out = dict(sorted(ultimo.items()))
    log('notizie: %d titoli letti, %d giocatori segnalati' % (len(items), sum(v['k'] != 'ok' for v in out.values())))
    return out, len(items)


# ---------------------------------------------------------------- aggiornamento dati
def stato_da(g):
    """Probabili Fantacalcio.it -> (stato, p, frase breve) nel formato della pagina."""
    if g.get('flag') in ('out', 'squal'):
        return 'out', 0, ('Squalificato.' if g['flag'] == 'squal' else 'Infortunato' + (': ' + g['desc'] if g.get('desc') else '.'))[:160]
    pct = g.get('pct') or 0
    if g.get('bal') is not None and g.get('bal') < 100:
        st, p, fr = 'bal', min(90, round(g['bal'] * 0.9 + (100 - g['bal']) * 0.3)), 'Ballottaggio (%d%%).' % g['bal']
    elif g.get('lista') == 's':
        st, p, fr = 'tit', min(90, round(pct * 0.9)), 'Titolare nelle probabili (%d%%).' % pct
    elif g.get('lista') == 'r':
        st, p, fr = 'pan', min(55, round(pct * 0.6 + 15)), 'Parte dalla panchina.'
    else:
        st, p, fr = 'out', 0, 'Non nelle probabili.'
    if g.get('flag') == 'dub':
        st, p, fr = 'dub', min(p, 50), 'In dubbio' + (': ' + g['desc'] if g.get('desc') else '.')
    return st, p, fr[:160]


def trova(nome, club, per_club):
    n = nrm(nome)
    cand = per_club.get(club, [])
    for g in cand:
        if nrm(g['nome']) == n:
            return g
    first = n.split(' ')[0]
    hit = [g for g in cand if nrm(g['nome']).split(' ')[0] == first]
    return hit[0] if len(hit) == 1 else None


def applica_probabili(d, pr, iniziate):
    per_club = {}
    for g in pr['giocatori'].values():
        per_club.setdefault(g['club'], []).append(g)
    ok_match = {m['id'] for m in pr['partite'] if m['n_tit'] >= 20}  # entrambe le squadre lette
    cambi = 0
    for p in d['giocatori']:
        mid = next((m['id'] for m in d['partite'] if p['club'] in (m['casa'], m['trasf'])), None)
        if not mid or mid in iniziate or mid not in ok_match:
            continue
        g = trova(p['nome'], p['club'], per_club)
        if g is None:
            if p.get('stato') != 'out':
                p.update(stato='out', p=0, news='Non nelle probabili di Fantacalcio.it.')
                cambi += 1
            continue
        st, pv, fr = stato_da(g)
        if (p.get('stato'), p.get('p')) != (st, pv):
            p.update(stato=st, p=pv, news=fr)
            cambi += 1
    # probabili delle altre squadre della lega: {fid: "s90" / "r55"}
    lp = dict(d.get('lega', {}).get('probabili') or {})
    for fid, g in pr['giocatori'].items():
        if g['match'] not in ok_match:
            continue
        if g['match'] in iniziate and str(fid) in lp:
            continue  # partita iniziata: si tengono le ultime probabili, si aggiunge solo chi manca
        if g.get('flag') in ('out', 'squal'):
            v = 'r0'
        elif g.get('lista'):
            v = g['lista'] + str(g.get('pct') or 0)
        else:
            continue
        lp[str(fid)] = v
    if 'lega' in d and lp != d['lega'].get('probabili'):
        d['lega']['probabili'] = lp
        d['lega']['probabili_fonte'] = 'Fantacalcio.it, robot ' + it_time(now())[:16].replace('T', ' ')
        cambi += 1
    log('probabili applicate: %d cambi' % cambi)


def punti_lega(d, live):
    """Fantapunti stimati di ogni squadra della lega dai voti live (live['fc']): titolari, poi cambi dalla
    panchina pari ruolo nell'ordine della panchina (massimo 5), senza modificatori. Stessa logica della pagina
    (legaTot / subTot in src/template.html). None se manca la formazione di qualche squadra."""
    L = d.get('lega') or {}
    fc = live.get('fc') or {}
    F = dict(L.get('formazioni') or {})
    F.update((live.get('lega') or {}).get('formazioni') or {})
    sv = d.get('salvata') or {}
    by = {p['id']: p for p in d.get('giocatori', [])}
    if L.get('mia') and sv.get('titolari') and all(i in by for i in sv['titolari'] + sv.get('panchina', [])):
        mk = lambda i: [by[i]['r'], by[i]['nome'], by[i]['club']]
        F[L['mia']] = {'tit': [mk(i) for i in sv['titolari']], 'pan': [mk(i) for i in sv.get('panchina', [])]}
    def voto(x):  # come legaForm della pagina: prima il voto scritto nella formazione, poi il live
        if len(x) > 3 and (x[3] is not None or (len(x) > 4 and x[4] is not None) or (len(x) > 6 and x[6])):
            return None if len(x) > 6 and x[6] else (x[4] if len(x) > 4 else None)
        return (fc.get(x[2] + '|' + pnrm(x[1])) or {}).get('fv')
    out = {}
    for s in L.get('squadre', []):
        f = F.get(s['nome'])
        if not f or not f.get('tit'):
            return None
        tot, usati, cambi = 0.0, set(), 0
        for p in f['tit']:
            v = voto(p)
            if v is None and cambi < 5:
                j = next((j for j, q in enumerate(f.get('pan') or []) if j not in usati and q[0] == p[0] and voto(q) is not None), None)
                if j is not None:
                    usati.add(j); cambi += 1; v = voto(f['pan'][j])
            tot += v or 0
        out[s['nome']] = round(tot, 1)
    return out


def chiudi_giornata_lega(d, live):
    """A giornata finita: aggiunge alla classifica di lega i risultati stimati (Leghe non viene letto)
    e scrive i fantapunti nel calendario. Segna la giornata in lega.stimate: chi poi scrive la classifica
    ufficiale di Leghe deve togliere quella giornata da lega.stimate (la pagina mostra "non ancora ufficiale")."""
    L = d.get('lega') or {}
    gl = L.get('giornata_lega')
    cal = (L.get('calendario') or {}).get(str(gl))
    cl = L.get('classifica') or []
    if not gl or not cal or not cl or any(c.get('g', 0) >= gl for c in cl):
        return False
    ids = {m['id'] for m in d.get('partite', [])}
    if not live.get('fc') or not ids <= set((live.get('risultati') or {}).keys()):
        log('classifica lega %s non chiusa: risultati o voti non completi' % gl)
        return False
    pt = punti_lega(d, live)
    by = {c['nome']: c for c in cl}
    if not pt or any(t not in pt or t not in by for m in cal for t in m[:2]):
        log('classifica lega %s non chiusa: mancano formazioni o squadre' % gl)
        return False
    S = (d.get('regole') or {}).get('soglie') or {'primo': 66, 'passo': 6}
    gol = lambda t: 0 if t < S['primo'] else 1 + int((t - S['primo']) // S['passo'])
    for m in cal:
        a, b = m[0], m[1]
        del m[2:]
        m += [pt[a], pt[b]]
        for t, o in ((a, b), (b, a)):
            c, gf, gs = by[t], gol(pt[t]), gol(pt[o])
            c['g'] += 1; c['gf'] += gf; c['gs'] += gs; c['tot'] = round(c['tot'] + pt[t], 1)
            k = 'v' if gf > gs else 'n' if gf == gs else 'p'
            c[k] += 1; c['pt'] += 3 if k == 'v' else 1 if k == 'n' else 0
    cl.sort(key=lambda c: (-c['pt'], -c['tot']))
    L['stimate'] = sorted(set(L.get('stimate') or []) | {gl})
    log('classifica lega: chiusa la giornata %s (stimata) %s' % (gl, pt))
    return True


def nuova_giornata(d, pr, ev):
    """Crea gW.json partendo dall'ultima giornata: partite nuove, live azzerato, abbinamenti di lega."""
    W = pr['giornata']
    n = copy.deepcopy(d)
    n['giornata'] = W
    part = []
    for m in pr['partite']:
        e = next((x for x in ev if x['casa'] == m['casa'] and x['trasf'] == m['trasf']), None)
        ko = it_time(e['ko']) if e else None
        part.append({'id': m['id'], 'casa': m['casa'], 'trasf': m['trasf'], 'ko': ko})
    if any(p['ko'] is None for p in part):
        log('nuova giornata %d: orari mancanti su ESPN, rimando' % W)
        return None
    n['partite'] = sorted(part, key=lambda x: x['ko'])
    n['live'], n['risultati'] = {}, {}
    n.pop('highlights', None)
    L = n.get('lega', {})
    if L:
        gl = W - (d['giornata'] - L.get('giornata_lega', d['giornata']))
        L['giornata_lega'] = gl
        cal = L.get('calendario', {}).get(str(gl))
        if cal:
            L['abbinamenti'] = [[x[0], x[1]] for x in cal]
        L['formazioni'], L['live'], L['formazioni_letta'] = {}, {}, None
    sv = n.get('salvata')
    if sv:
        sv['letta'] = None
        sv['nota'] = 'Copiata dalla giornata %d: rileggere da Leghe' % d['giornata']
    n['seriea_prossime'] = {k: v for k, v in (n.get('seriea_prossime') or {}).items() if int(k) > W}
    log('NUOVA GIORNATA %d (lega %s), prima partita %s' % (W, L.get('giornata_lega'), n['partite'][0]['ko']))
    return n


def main():
    files = sorted(glob.glob(os.path.join(SRC, 'data', 'g[0-9]*.json')), key=lambda f: int(re.findall(r'\d+', os.path.basename(f))[0]))
    if not files:
        sys.exit('nessun src/data/gNN.json')
    path = files[-1]
    d = json.load(open(path, encoding='utf-8'))
    prima = json.dumps(d, sort_keys=True, ensure_ascii=False)
    G = d['giornata']
    log('giornata attuale', G, os.path.relpath(path, ROOT))

    try:
        pr = probabili()
    except Exception as e:
        pr = None
        log('Fantacalcio.it probabili non raggiungibili:', e)
    ev, cl_fc = [], None
    for n in sorted({G, (pr or {}).get('giornata') or G}):
        try:
            e_, c_ = fc_calendario(n)
            ev += e_
            cl_fc = c_ or cl_fc
        except Exception as e:
            log('Fantacalcio.it calendario %d non raggiungibile:' % n, e)
    if not ev:
        try:
            ev = espn_events()
        except Exception as e:
            log('ESPN non raggiungibile:', e)

    def evento(m):
        return next((x for x in ev if x['casa'] == m['casa'] and x['trasf'] == m['trasf']), None)

    # orari e risultati della giornata attuale
    ris = {}
    for m in d['partite']:
        e = evento(m)
        if not e:
            continue
        ko = it_time(e['ko'])
        if e['stato'] == 'pre' and ko != m.get('ko'):
            log('orario cambiato', m['id'], m.get('ko'), '->', ko)
            m['ko'] = ko
        if e['finita']:
            ris[m['id']] = e['gol']
    finite = all((evento(m) or {}).get('finita') or parse_ko(m['ko']) < now() - dt.timedelta(hours=4) for m in d['partite'])
    iniziate = {m['id'] for m in d['partite'] if parse_ko(m['ko']) <= now() + dt.timedelta(minutes=5)}

    nuovo = False
    if pr and pr['giornata'] and pr['giornata'] > G and finite:
        try:
            lp0 = os.path.join(ROOT, 'live', 'g%d.json' % G)
            if os.path.exists(lp0):
                chiudi_giornata_lega(d, json.load(open(lp0, encoding='utf-8')))
        except Exception as e:
            log('classifica lega non chiusa:', e)
        n = nuova_giornata(d, pr, ev)
        if n:
            # la giornata vecchia resta com'è, con i risultati finali
            d.setdefault('risultati', {}).update({k: v for k, v in ris.items() if k not in d.get('risultati', {})})
            if not PROVA:
                json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            d, G, nuovo, iniziate, ris = n, n['giornata'], True, set(), {}
            path = os.path.join(SRC, 'data', 'g%d.json' % G)
            prima = ''
    if pr and pr['giornata'] == G:
        applica_probabili(d, pr, iniziate)
    # allenatori: una volta ogni 12 ore (20 pagine), servono alle notifiche di espulsione delle app
    stato_p0 = os.path.join(SRC, 'data', 'robot_stato.json')
    st0 = json.load(open(stato_p0)) if os.path.exists(stato_p0) else {}
    if not d.get('allenatori') or time.time() - st0.get('allenatori', 0) > 12 * 3600:
        try:
            al = allenatori({c for m in d['partite'] for c in (m['casa'], m['trasf'])})
            if len(al) >= 15:
                nuovo_al = dict(d.get('allenatori') or {}, **al)
                if nuovo_al != d.get('allenatori'):
                    log('allenatori cambiati:', {k: v for k, v in al.items() if (d.get('allenatori') or {}).get(k) != v})
                    d['allenatori'] = nuovo_al
                if not PROVA:
                    st0['allenatori'] = int(time.time())
                    json.dump(st0, open(stato_p0, 'w'))
        except Exception as e:
            log('allenatori non letti:', e)
    # notizie (infortuni/squalifiche da Google News), a ogni giro (20 richieste): la pagina non consiglia chi è
    # dato out e mette in panchina chi è a rischio. Vanno anche nel live/gNN.json, così le app le vedono subito.
    news_inf = None
    try:
        ni, n_tit = notizie(d)
        if n_tit:
            news_inf = ni
            if ni != d.get('news_inf'):
                log('notizie cambiate:', {k: v['k'] for k, v in ni.items() if v['k'] != 'ok'})
                d['news_inf'] = ni
    except Exception as e:
        log('notizie non lette:', e)
    # listone con statistiche: ogni 6 ore (2 pagine); cambia DATA.seriea nella pagina, quindi conta come dato cambiato
    listone_cambiato = False
    if time.time() - st0.get('listone', 0) > 6 * 3600:
        try:
            oggi = now()
            stag = '%d-%02d' % ((oggi.year, (oggi.year + 1) % 100) if oggi.month >= 7 else (oggi.year - 1, oggi.year % 100))
            lp_ = os.path.join(SRC, 'data', 'seriea_giocatori.json')
            vecchio = json.load(open(lp_, encoding='utf-8')) if os.path.exists(lp_) else {}
            nuovo_l = listone(stag)
            if nuovo_l['p'] != vecchio.get('p') or nuovo_l['cols'] != vecchio.get('cols'):
                nuovo_l['agg'] = it_time(oggi)[:10]
                listone_cambiato = True
                log('listone aggiornato')
                if not PROVA:
                    json.dump(nuovo_l, open(lp_, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            if not PROVA:
                st0['listone'] = int(time.time())
                json.dump(st0, open(stato_p0, 'w'))
        except Exception as e:
            log('listone non letto:', e)
            if not PROVA:  # riprova tra un'ora, non a ogni giro
                st0['listone'] = int(time.time()) - 5 * 3600
                json.dump(st0, open(stato_p0, 'w'))
    try:
        cl = cl_fc or espn_classifica()
        if cl and cl != d.get('classifica'):
            d['classifica'] = cl
            log('classifica Serie A aggiornata')
    except Exception as e:
        log('classifica non letta:', e)

    # live/gNN.json: risultati finali e highlights (non tocca le formazioni scritte da Claude)
    lp = os.path.join(ROOT, 'live', 'g%d.json' % G)
    live = json.load(open(lp, encoding='utf-8')) if os.path.exists(lp) else {'giornata': G, 'live': {}, 'risultati': {}, 'eventi': [], 'lega': {}}
    live_prima = json.dumps(live, sort_keys=True)
    r0 = live.setdefault('risultati', {})
    for k, v in ris.items():
        if r0.get(k, '').split(' · ')[0] != v:
            r0[k] = v
    if iniziate:
        try:
            fcm = fc_live(d)
            if fcm and fcm != live.get('fc'):
                live['fc'] = fcm
        except Exception as e:
            log('voti live non letti:', e)
    # formazioni della lega da Leghe (account di Jordi, segreti LEGHE_USER/LEGHE_PASS): solo a giornata iniziata
    L = d.get('lega') or {}
    lg_old = (live.get('lega') or {}).get('formazioni') or {}
    completa = all(s['nome'] in lg_old for s in L.get('squadre', []) if s['nome'] != L.get('mia'))
    # prova una tantum appena ci sono i segreti: rilegge la giornata di lega precedente e scrive l'esito
    # (solo quante squadre ha letto, nessun dato personale) in src/data/robot_stato.json -> leghe_prova
    if leghe.credenziali() and (st0.get('leghe_prova') or {}).get('v') != leghe.PROVA_V and not PROVA:
        gp = (L.get('giornata_lega') or 1) - 1
        abp = [x[:2] for x in (L.get('calendario') or {}).get(str(gp), [])]
        try:
            Fp = leghe.formazioni(d, leghe.scarica(gp, len(abp), log), log, abp) if abp else {}
            st0['leghe_prova'] = {'v': leghe.PROVA_V, 't': it_time(now()), 'giornata_lega': gp, 'squadre_lette': len(Fp)}
        except Exception as e:
            st0['leghe_prova'] = {'v': leghe.PROVA_V, 't': it_time(now()), 'giornata_lega': gp, 'errore': type(e).__name__ + ': ' + str(e)[:120]}
        log('Leghe prova:', st0['leghe_prova'])
        json.dump(st0, open(stato_p0, 'w'))
    leghe_ok = ((st0.get('leghe_prova') or {}).get('squadre_lette') or 0) > 0  # se la prova di accesso è fallita non si riprova a ogni giro
    if iniziate and L.get('abbinamenti') and leghe.credenziali() and leghe_ok and not (finite and completa):
        try:
            F = leghe.formazioni(d, leghe.scarica(L['giornata_lega'], len(L['abbinamenti']), log), log)
            mia = F.pop(L.get('mia'), None)
            if F and any(lg_old.get(k) != v for k, v in F.items()):
                lg = live.setdefault('lega', {})
                lg['formazioni'] = dict(lg_old, **F)
                lg['formazioni_letta'] = it_time(now())
                log('Leghe: formazioni lette per %s' % ', '.join(F))
            s = leghe.salvata(d, mia) if mia else None
            sv0 = d.get('salvata') or {}
            if s and (s['titolari'], s['panchina'], s['modulo']) != (sv0.get('titolari'), sv0.get('panchina'), sv0.get('modulo')):
                s['letta'] = it_time(now())
                d['salvata'] = s
                live['salvata'] = s
                log('Leghe: formazione salvata di %s aggiornata' % L.get('mia'))
        except Exception as e:
            log('Leghe non letto:', type(e).__name__, str(e)[:120])
    try:
        fin = [m for m in d['partite'] if m['id'] in ris]
        hl = highlights(fin, live.get('highlights', {})) if fin else {}
        if hl:
            live.setdefault('highlights', {}).update(hl)
    except Exception as e:
        log('highlights non letti:', e)
    if news_inf is not None:
        live['news_inf'] = news_inf
    live_cambiato = json.dumps(live, sort_keys=True) != live_prima

    dati_cambiati = json.dumps(d, sort_keys=True, ensure_ascii=False) != prima or listone_cambiato
    stato_p = os.path.join(SRC, 'data', 'robot_stato.json')
    st = json.load(open(stato_p)) if os.path.exists(stato_p) else {}
    ultima = st.get('build', 0)
    ricostruisci = nuovo or (dati_cambiati and time.time() - ultima > 55 * 60) or st.get('in_sospeso') and time.time() - ultima > 55 * 60
    log('dati cambiati:', dati_cambiati, '| live cambiato:', live_cambiato, '| ricostruisco pagina:', bool(ricostruisci))
    if PROVA:
        print(json.dumps({'giornata': G, 'risultati': ris, 'partite': d['partite'][:3]}, ensure_ascii=False, indent=1))
        return

    if dati_cambiati:
        d['aggiornato'] = it_time(now())
        json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if live_cambiato or nuovo:
        os.makedirs(os.path.dirname(lp), exist_ok=True)
        live['giornata'] = G
        json.dump(live, open(lp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    if ricostruisci:
        subprocess.run([sys.executable, os.path.join(SRC, 'build.py'), path], check=True)
        subprocess.run([sys.executable, os.path.join(SRC, 'make_data.py'), path, ROOT], check=True)
        import shutil
        shutil.copy(os.path.join(SRC, 'dist', 'index.html'), os.path.join(ROOT, 'index.html'))
        st = {'build': int(time.time()), 'giornata': G, 'allenatori': st.get('allenatori', 0), 'listone': st.get('listone', 0), **({'leghe_prova': st['leghe_prova']} if st.get('leghe_prova') else {})}
    elif dati_cambiati:
        st['in_sospeso'] = True
    if ricostruisci or dati_cambiati:
        json.dump(st, open(stato_p, 'w'))
    if ricostruisci or live_cambiato or nuovo:
        subprocess.run([sys.executable, os.path.join(ROOT, 'robot', 'sign_manifest.py'), ROOT], check=True)


if __name__ == '__main__':
    main()
