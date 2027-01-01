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
import statistiche  # noqa: E402  statistiche vere + LETTERE per nrm
import riepilogo  # noqa: E402  consigliata prima del via e riepilogo di fine giornata (Playwright, solo in quei due momenti)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')

from sorgenti import hash_sorgenti  # noqa: E402  impronta di template/ctx/build/campioncini (anche per firma_subito.py)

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


# 23/12/2026: Fantacalcio.it ha vietato accesso automatico e riuso dei suoi dati (voti compresi).
# Nessuna lettura da fantacalcio.it / leghe / api.fantacalcio.it finché FC_STOP è vero.
FC_STOP = True
FC_HOST = re.compile(r'^https?://([a-z0-9-]+\.)*fantacalcio\.it(/|$)', re.I)


def fc_vietato(url):
    if FC_STOP and FC_HOST.match(url or ''):
        raise RuntimeError('lettura da Fantacalcio.it fermata (FC_STOP)')


def get(url, timeout=25):
    fc_vietato(url)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


def nrm(s):
    s = re.sub(r'[\u2018\u2019\u02bc`´]', ' ', s or '')  # apostrofo tipografico: "l’infortunio" come la pagina, non "linfortunio"
    s = unicodedata.normalize('NFKD', s.translate(statistiche.LETTERE)).encode('ascii', 'ignore').decode().lower()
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
    fc_vietato('https://www.fantacalcio.it/')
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
_CL0 = 'atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|empoli|pisa|cremonese'
N_OK = re.compile(r'\b(recuperat[oaie]|recupera|rientra|rientrano|rientrato|guarit[oaie]|smaltit[oaie]|torn\w* (in gruppo|a disposizione|ad allenarsi|tra i convocati|in campo|disponibile|titolare|a correre|a giocare|dall infortunio|dalla squalifica|dopo (la squalifica|l infortunio|lo stop|il turno di stop))|torna(no)?(?=\s*$)|riecco|ce la fa|disponibil\w*|di nuovo in gruppo|regolarmente in gruppo|tutto ok|nessun problema|sta bene|sto bene|ok per|sollievo|stop finito|finito lo stop|fine dello stop)\b')
N_NEG = re.compile(r'\b(non (e|sara) (disponibile|convocato|recuperato|al meglio|in grado|a disposizione|tra i convocati|in campo)|non (ce la fa|recupera|convocat\w*|disponibil\w*|a disposizione|ci sara|gioca|giochera)|(rientr|torn)\w* (tra|a (fine |meta )?(\d+ )?(gennaio|febbraio|marzo|aprile|maggio)|dopo (la sosta|natale|le feste)|solo a|non prima)\b|tempi di recupero|stagione finita|fino a (\d+ )?(gennaio|febbraio|marzo|aprile|fine))')
N_OUT = re.compile(r'\b(lesion\w*|frattur\w*|crociato|menisc\w*|operat[oa]|intervento chirurgico|out|stop|salta (la|il|lo|l) (partita|gara|sfida|trasferta|derby|match|prossim\w*)|salta (il |l |la )?(' + _CL0 + r')|saltera|fuori (per (infortunio|squalifica|un mese|qualche|alcune|diverse|\d+)|fino|almeno)|squalificat[oi]|squalifica|espuls[oi]|ai box|indisponibil\w*|forfait|ko|k o|ricoverat[oa])\b')
N_DUB = re.compile(r'\b(infortunio|infortunat[oaie]|acciacc\w*|affaticament\w*|fastidi\w*|contusion\w*|distorsion\w*|risentiment\w*|problema (muscolare|fisico)|guai\w*|botta|in dubbio|a rischio|stirament\w*|elongazion\w*|influenza|febbre|virus|trauma\w*|dolore|in barella|si ferma|si e fermato|allarme|ansia|apprension\w*|terapie|differenziato|lavoro a parte|a parte|personalizzato|si infortun\w*|perde (anche )?(?!(il|la|lo|l|i|gli|le|un|uno|una|punti|terreno|quota|colpi|tempo|\d+) )|non al meglio|precauzion\w*)\b')
N_CALM = re.compile(r'\b(non preoccup\w*|nulla di grave|niente di grave|ottimismo|vuole esserci|stringe i denti)\b')  # notizia rassicurante: non conta


N_SQ = re.compile(r'\b(atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|empoli|pisa|cremonese|italia) (ko|k o)\b')  # "Lazio ko" = sconfitta della squadra, non un infortunio
N_CLUB = re.compile(r'\b(atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|hellas|empoli|pisa|cremonese)\b')
N_ALIAS = {'juve': 'juventus', 'hellas': 'verona'}
_CL = 'atalanta|bologna|cagliari|como|fiorentina|frosinone|genoa|inter|juve|juventus|lazio|lecce|milan|monza|napoli|parma|roma|sassuolo|torino|udinese|venezia|verona|hellas|empoli|pisa|cremonese'
# frasi che contengono parole chiave ma non dicono che il giocatore nominato è fuori
N_MASK = re.compile(r'\b((ko|k o) (col|con|contro|in casa|interno|esterno|casalingo)|(ko|k o) (di|a|ad|al|in) (' + _CL + r')|(come sta e )?quando torna|torna al \d|dall[oa]? (stop|infortunio|ko)|no stop|non si (e )?ferma\w*|stop (al|alla|allo|ai|agli|alle)|stop (per|di) (natale|le feste|la sosta|capodanno)|stop natalizi\w*|stop anticipat\w*|(mett|mand|sped)\w* (ko|k o) (l|la|il|lo|i|gli|le|un|una)\b|(mett|mand|sped)\w* in dubbio|futuro (in dubbio|a rischio)|stop per motivi (di )?regolament\w*|e stop a|degli stop|colpo d infortunio|(io|sono) (squalificat\w*|infortunat\w*)|fabrizio romano|non e in dubbio|(a |in )?rischi\w* (di )?(la |una )?squalific\w*|diffid\w*|(a )?un (solo )?(giallo|cartellino|ammonizione) dall[ao] squalific\w*|(?<!non )(evit|schiv)\w* (la )?squalific\w*|a un passo dall[ao] squalific\w*|squalific\w* evitat\w*|(niente|nessuna) squalific\w*|a parte (del|dell|dello|della|dei|degli|delle)|(qualita|panchina|futuro|posizione|permanenza|capacita) mess[oaie] in dubbio|dopo (il|lo|un) lungo stop|stop fisici)\b')
# notizie di mercato/prestito: "può tornare a gennaio: possibile stop anticipato al prestito" non è un infortunio
N_LOAN = re.compile(r'\b(prestito|riscatt\w*|calciomercato|mercato|rientro alla base|ritorno alla base|ritorno anticipato)\b')
N_LOAN_W = re.compile(r'\b(torn\w*|rientr\w*)\b(?!\s+(in gruppo|in campo|dall\W?infortunio|a disposizione|ad allenarsi|tra i convocati|disponibile))', re.I)
N_TORNA_MESE = re.compile(r'\b(torn|rientr)\w* a (fine |meta )?(gennaio|febbraio|marzo|aprile|maggio)\b')
N_FINE = re.compile(r'\b(squalifica scontata|dopo la squalifica)\b')  # rientro, se il titolo non dice altro
N_DOMANDA = re.compile(r'[^,:;!?|.]*\?')
N_SPORT = re.compile(r'\b(fortitudo|virtus bologna|virtus segafredo|segafredo|basket|pallavolo|volley|eurolega|olimpia milano|serie a2|pallacanestro|rugby|hockey)\b')  # altri sport ("Fortitudo Bologna: Galassi out")
N_SQUAL = re.compile(r'\b(squalific\w*|espuls\w*|giudice sportivo|turno di stop)\b')
# "rischio squalifica per la prova tv/il gesto": decide il giudice, quindi in dubbio (una diffida invece non conta)
N_RSQ = re.compile(r'\b(a |in )?rischi\w* (di )?(la |una )?squalific\w*')
N_PROVA = re.compile(r'\b(prova tv|deferit\w*|procura federale|ricorso|decisione del giudice)\b')
# titoli di mercato: un infortunio senza nome ("un infortunio riapre la pista per X") o di un altro non è del giocatore citato
N_MERC = re.compile(r'\b(calciomercato|mercato|sfuma\w*|prende quota|pista|nel mirino|trattativ\w*|riscatt\w*|riapr\w* (il canale|la pista|i contatti))\b')
# "pugno a Valle": Valle è la vittima, non lo squalificato
N_VITT = re.compile(r'\b(pugno|pugni|gomitat\w*|testat\w*|schiaff\w*|manat\w*|spint\w*|aggression\w*|insult\w*|sputo) (a|su|contro|ai danni di) $')
# parole comuni che a inizio pezzo hanno la maiuscola ma non sono nomi ("Lungo stop per Gila")
N_COMUNI = set('lungo lunga nuovo nuova altro altra primo prima brutto brutta grave ancora ennesimo ennesima doppio doppia triplo tripla piccolo leggero lieve possibile probabile tegola allarme emergenza nessuno niente ultimo ultima serio problema subito anche'.split())
N_SEP = re.compile(r'[,:;!?|]|\.\s|\s[-–]\s')
N_QUOTE = re.compile(r'"[^"]*"|“[^”]*”|«[^»]*»')


def news_match(t):
    """Testo normalizzato -> [(inizio, tipo)] delle parole chiave. tipo: 'out' indisponibile, 'dub' a rischio,
    'ok' recuperato, 'calm' rassicurante. Le parole dentro una negazione ("non convocato") contano solo come negazione."""
    t = N_SQ.sub(lambda m: m.group(1) + ' ' + 'x' * len(m.group(2)), t)
    if N_PROVA.search(t):
        t = N_RSQ.sub(lambda m: ('in dubbio ' + 'x' * len(m.group(0)))[:len(m.group(0))], t)
    t = N_MASK.sub(lambda m: 'x' * len(m.group(0)), t)
    fine = [m.start() for m in N_FINE.finditer(t)]
    t2 = N_FINE.sub(lambda m: 'x' * len(m.group(0)), t)
    if fine and (N_OUT.search(t2) or N_DUB.search(t2) or N_NEG.search(t2)):
        fine = []  # "dopo la squalifica arriva l'infortunio": vale come prima (squalifica + infortunio)
    else:
        t = t2
    neg = [(m.start(), m.end()) for m in N_NEG.finditer(t)]
    M = [(a, 'neg') for a, _ in neg] + [(a, 'fine') for a in fine]
    for rx, k in ((N_OK, 'ok'), (N_OUT, 'out'), (N_DUB, 'dub'), (N_CALM, 'calm')):
        for m in rx.finditer(t):
            if not any(a <= m.start() < b for a, b in neg):
                M.append((m.start(), k))
    return M


_CG = {'t': None, 'm': {}}


def surname(nome):
    """Cognome per riconoscere il giocatore nei titoli: quello del listone (colonna cg, ricavata una volta in
    statistiche.cognome_cmp, valida anche coi nomi completi di football-data); per nomi fuori listone, senza iniziale."""
    p = os.path.join(SRC, 'data', 'seriea_giocatori.json')
    try:
        t = os.path.getmtime(p)
    except OSError:
        t = None
    if t != _CG['t']:
        _CG['t'], _CG['m'] = t, {}
        try:
            s = json.load(open(p, encoding='utf-8'))
            c = s.get('cols') or []
            if 'cg' in c:
                i = c.index('cg')
                _CG['m'] = {r[1]: r[i].split('|') for r in s.get('p', []) if len(r) > i and r[i]}
        except (OSError, ValueError):
            pass
    return (_CG['m'].get(nome) or [None])[0] or re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', nome or '').strip()


def forme(nome):
    """Tutte le forme del cognome con cui un titolo può nominare il giocatore: la principale (surname) e gli alias
    del listone ("Juan David Cabal": David Cabal, Cabal), già filtrati perché indichino un giocatore solo."""
    surname(nome)
    return _CG['m'].get(nome) or [surname(nome)]


def seriea_cognomi():
    """Cognome normalizzato -> squadre di Serie A che hanno un giocatore con quel cognome (dal listone)."""
    try:
        s = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for row in s.get('p', []):
        for f in forme(row[1]):
            out.setdefault(nrm(f), set()).add(row[3])
    return out


def news_assegna(titolo, gioc, sa=None):
    """gioc: [(chiave, cognome normalizzato, club)]; sa: seriea_cognomi(). Il titolo si divide in pezzi (virgole, due
    punti, " e ", "|"...); il testo tra virgolette (dichiarazioni) e tra parentesi non conta. In ogni pezzo ogni parola
    chiave va al giocatore nominato più vicino; se il pezzo non nomina nessuno, va al giocatore solo se il titolo nomina
    solo lui. Per ogni giocatore: rassicurante > negazione > recuperato > out > a rischio. Un cognome che c'è in più
    squadre conta solo se nel titolo c'è anche il club."""
    sa = sa or {}
    if N_SPORT.search(' ' + nrm(titolo or '') + ' '):
        return []
    titolo = re.sub(r'\([^)]*\)', ' ', titolo or '')
    maiusc = {nrm(w) for w in re.split(r'[^\w]+', titolo) if w[:1].isupper()}
    t = ' ' + nrm(titolo) + ' '
    club_t = {N_ALIAS.get(c, c) for c in N_CLUB.findall(t)}
    chi = {}
    for g in gioc:
        key, cn, club = g[:3]
        if ' ' + cn + ' ' not in t or cn.split(' ')[-1] not in maiusc:  # "i piccoli pazienti", "calo delle commesse"
            continue
        if len(g) > 3 and g[3] and not nome_completo_coerente(titolo, g[3], cn):
            continue  # "Luiz Henrique out" non è Luis Henrique dell'Inter
        if len(cn) <= 5 and club_t and club not in club_t and not t.startswith(' ' + cn + ' '):  # cognome corto (Mora, Calo) e parla di un'altra squadra
            continue
        doppio = len(sa.get(cn, ())) > 1 or sum(1 for g2 in gioc if g2[1] == cn) > 1
        if doppio and club not in club_t:
            continue
        chi.setdefault(cn, []).append(key)
    if not chi:
        return []
    nomi = {cn for cn in sa if len(cn) >= 4 and ' ' + cn + ' ' in t and cn.split(' ')[-1] in maiusc} | set(chi)  # "alla caviglia" non è Caviglia
    # "Khephren Thuram" assorbe "Thuram"; ma un giocatore cercato solo per cognome non viene assorbito dal suo nome intero
    dentro = lambda a, b: a != b and ' ' + a + ' ' in ' ' + b + ' '
    nomi = {cn for cn in nomi if not any(dentro(cn, c2) and (c2 in chi or cn not in chi) for c2 in nomi)
            and not (cn not in chi and any(dentro(c2, cn) and c2 in chi for c2 in nomi))}
    # le dichiarazioni tra virgolette contano solo se nominano un giocatore
    titolo = N_QUOTE.sub(lambda m: m.group(0) if any(' ' + cn + ' ' in ' ' + nrm(m.group(0)) + ' ' for cn in nomi) else ' ', titolo)
    # una domanda in un titolo di mercato ("Baturina già out?") o sul mese del ritorno ("torna a gennaio?") non è una notizia
    loan = N_LOAN.search(' ' + nrm(titolo) + ' ')
    titolo = N_DOMANDA.sub(lambda m: ' ' if loan or N_TORNA_MESE.search(' ' + nrm(m.group(0)) + ' ') else m.group(0), titolo)
    if loan:
        titolo = N_LOAN_W.sub(' ', titolo)  # "stop al prestito", "torna alla base a gennaio": parlano del prestito
    if not news_match(' ' + nrm(titolo) + ' '):
        return []
    merc = bool(N_MERC.search(' ' + nrm(titolo) + ' '))
    if N_PROVA.search(' ' + nrm(titolo) + ' ') and 'diffid' not in nrm(titolo):  # "rischia la squalifica: attesa la prova tv" = in dubbio in tutto il titolo
        titolo = re.sub(r'\b(a |in )?rischi\w* (di )?(la |una )?squalific\w*', 'in dubbio', titolo, flags=re.I)
    parole = re.findall(r'[^\W\d_]{2,}', titolo)
    urla = sum(1 for w in parole if w[0].isupper()) * 4 >= len(parole) * 3 > 0  # titolo tutto (o quasi) maiuscolo: le maiuscole non dicono chi è un nome
    solo = len(nomi) == 1 and not merc
    K, F, PERDE = {}, set(), set()
    pezzi = N_SEP.split(' ' + titolo + ' ')
    for pz in pezzi:
        ps = ' ' + nrm(pz) + ' '
        km = news_match(ps)
        if not km:
            continue
        pos = sorted((m.start(), m.end(), cn) for cn in nomi for m in re.finditer(r'(?<= )' + re.escape(cn) + r'(?= )', ps))
        pos = [p for p in pos if not N_VITT.search(ps[:p[0]])]  # "pugno a Valle"
        for i, k in km:
            prima_w = ps[:i].split()[-1:]  # "Endrick ko, il Milan valuta Diallo": il ko è di Endrick
            if k in ('out', 'dub') and prima_w and ps[:i].split() == prima_w and len(prima_w[0]) >= 4 and prima_w[0] in maiusc - N_CLUB_SET - N_COMUNI and not urla and not any(p[1] == i - 1 for p in pos) and not ps[i:].startswith('perde '):
                continue
            if merc and ps[:i].endswith(' un '):  # "un infortunio riapre la pista per Pierini"
                continue
            dj = re.match(r'\S+( \S+)? di ', ps[i:])  # "l'infortunio di Gila": va a Gila
            w1 = ps[i + dj.end():].split(' ', 1)[0] if dj else ''
            if dj and not any(p[0] <= i + dj.end() < p[1] or p[0] in (i + dj.end() - 3, i + dj.end() + len(w1) + 1) for p in pos) and w1 in maiusc - N_CLUB_SET:
                continue  # "dopo l'infortunio di Kvaratskhelia": è di un altro, anche se non è in Serie A
            m2 = re.match(r'(infortunio|infortunat\w*|lesione|stop) (?!(di|del|della|dello|dell|al|alla|per|in|da|su|e|a) )(\S+)', ps[i:])
            if m2 and m2.group(3) in maiusc - N_CLUB_SET and not any(p[0] in (i + m2.start(3), i + m2.end(3) + 1) for p in pos):
                continue  # "infortunio Chukwueze: cosa succede con Moreira"
            if ps[i:].startswith('perde '):  # "Amorim perde Rabiot e Chukwueze": vale solo per chi viene subito dopo
                dopo = [p for p in pos if p[0] > i]
                if dopo and ps[i + 6:dopo[0][0]].strip() in ('', 'anche'):
                    for x in range(len(pos)):
                        if pos[x][0] > i and (pos[x] is dopo[0] or ps[pos[x - 1][1]:pos[x][0]].strip() in ('e', '')):
                            K.setdefault(pos[x][2], set()).add(k)
                            PERDE.add(pos[x][2])
                        elif pos[x][0] > i:
                            break
                continue
            if not pos:
                F.add(k)
                continue
            dj = dj and [x for x in range(len(pos)) if pos[x][0] == i + dj.end()]
            j = dj[0] if dj else min(range(len(pos)), key=lambda j: min(abs(pos[j][0] - i), abs(pos[j][1] - i)))
            grp = {j}
            for d in (-1, 1):  # "Mancini e Wesley in dubbio", "De Bruyne, Rrahmani out"
                x = j
                while 0 <= x + d < len(pos):
                    a, b = (pos[x], pos[x + d]) if d > 0 else (pos[x + d], pos[x])
                    if ps[a[1]:b[0]].strip() not in ('e', ''):
                        break
                    x += d
                    grp.add(x)
            for x in grp:
                K.setdefault(pos[x][2], set()).add(k)
    if solo and F and not K:
        K[next(iter(nomi))] = F
    if F and PERDE and set(K) <= PERDE and all(K[c] == {'dub'} for c in K):  # "Conte perde Lobotka: lesione": la lesione è sua
        for c in PERDE:
            K[c] |= F
    lead = ' ' + nrm(pezzi[0]) + ' ' if pezzi else ''
    if F and not K and lead.strip() in nomi:  # "Kolo Muani, multa e due giornate di squalifica"
        K[lead.strip()] = F
    out = []
    for cn, keys in chi.items():
        L = set(K.get(cn) or ())
        calm = 'calm' in L
        L.discard('calm')
        if 'fine' in L:  # "squalifica scontata": rientro, ma non se il titolo parla anche di un infortunio
            L.discard('fine')
            L = L or {'ok'}
        if not L:
            continue
        k = 'out' if 'neg' in L else min(L, key=lambda k: {'ok': 0, 'out': 1, 'dub': 2}[k])
        if calm and k == 'out':  # "lesione, ma c'è ottimismo": resta a rischio
            k = 'dub'
        out += [(key, k) for key in keys]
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
        if FC_STOP and 'fantacalcio' in (src + ' ' + (it.find('source').get('url', '') if it.find('source') is not None else '')).lower():
            continue  # niente notizie prese da Fantacalcio.it
        out.append({'t': ti.strip(), 's': src.strip(), 'd': when, 'l': (it.findtext('link') or '').strip()})
    return out


N_UFF = re.compile(r'\b(giudice sportivo|comunicato (ufficiale|del club|della societa)|bollettino medico|nota ufficiale|(?<!attende l )(?<!attesa per l )(?<!in attesa dell )esito degli esami|esami strumentali hanno evidenziato)\b')


def news_conferma(ultimo, storia, prima, ind):
    """Una notizia è certa solo se la confermano almeno 2 fonti indipendenti (siti e titoli diversi), una fonte
    ufficiale (giudice sportivo, comunicato, bollettino medico) o le probabili di Fantacalcio.it (lista indisponibili).
    Altrimenti: infortunio/squalifica -> "a rischio" (k dub, dc = da confermare); un "recuperato" non confermato dopo
    un infortunio -> resta a rischio, così un infortunato vero non torna disponibile per un sito solo.
    Ogni voce tiene le fonti già contate (f), così una conferma arrivata giorni dopo vale lo stesso."""
    for key, v in ultimo.items():
        k = v['k']
        old = prima.get(key) or {}
        f = [tuple(x) for x in old.get('f', []) if old.get('k0', old.get('k')) == k]
        f += [(sito, tit[:100]) for sito, tit, kk in storia.get(key, []) if kk == k]
        f = list(dict.fromkeys(f))[-6:]
        v['f'] = [list(x) for x in f]
        v['nf'] = fonti_indipendenti([(a, b, k) for a, b in f])
        v['k0'] = k
        certa = v['nf'] >= 2 or N_UFF.search(nrm(v['t'])) or any(N_UFF.search(nrm(b)) for _, b in f)
        # infortunio già confermato (prima o in questa lettura) + "recuperato"/"in dubbio" non confermato: resta fuori
        out_f = [(a, b, 'out') for a, b, kk in storia.get(key, []) if kk == 'out']
        out_ok = (fonti_indipendenti(out_f) >= 2 or any(N_UFF.search(nrm(b)) for a, b, _ in out_f)) if out_f else False
        if k in ('ok', 'dub') and not certa and (out_ok or (old.get('k') == 'out' and not old.get('dc'))):
            if old.get('k') == 'out' and not old.get('dc'):
                ultimo[key] = dict(old)
            else:
                last = [x for x in storia.get(key, []) if x[2] == 'out'][-1]
                v.update({'k': 'out', 'k0': 'out', 't': last[1][:140], 's': last[0][:40], 'nf': fonti_indipendenti(out_f),
                          'f': [[a, b[:100]] for a, b, _ in out_f][-6:]})
            continue
        if k == 'out' and not certa and key not in ind:
            v['k'], v['dc'] = 'dub', 1
        elif k == 'ok' and not certa:
            prima_out = any(kk == 'out' for _, _, kk in storia.get(key, [])) or old.get('k0', old.get('k')) == 'out'
            if prima_out or key in ind:
                v['k'], v['dc'] = 'dub', 1  # "recuperato" detto da un sito solo: resta a rischio


def notizie(d, items=None, prima=None, tutti=None):
    """Google News (italiano, ultime 48 ore) per ogni club: infortuni, squalifiche e recuperi dei giocatori delle rose
    della lega. Ritorna {"cognome|club": {k: out/dub, t: titolo, s: fonte, d: ora}}: per ogni giocatore conta la
    notizia più recente (k: ok = ha recuperato, annulla le notizie precedenti anche nell'app)."""
    gioc, seen = [], set()
    rose = [p for p in d.get('giocatori') or []] + [{'nome': e[1], 'club': e[2]} for s in (d.get('lega') or {}).get('squadre', []) for e in s['rosa']]
    if tutti:  # versione senza lega: tutta la Serie A (club dalla sigla del listone)
        inv = club_da_sigla()
        rose += [{'nome': r[1], 'club': inv.get(r[3], str(r[3]).lower())} for r in tutti.get('p') or []]
    for p in rose:
        cn = nrm(surname(p['nome']))
        key = cn + '|' + p['club']
        if len(cn) >= 4 and key not in seen:
            seen.add(key)
            gioc += [(key, nrm(f), p['club'], p['nome']) for f in forme(p['nome']) if len(nrm(f)) >= 4]  # anche gli alias (Cabal, Kalulu), stessa chiave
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
    # notizie già salvate rilette con le regole di oggi: le fonti che non danno più quel giocatore si tolgono,
    # e se non ne resta nessuna la notizia sparisce subito (non aspetta 7 giorni)
    if prima:
        pulita, noti = {}, {g[0] for g in gioc}
        for key, v in prima.items():
            v = dict(v)
            if key not in noti or N_UFF.search(nrm(v.get('t', ''))):
                pulita[key] = v
                continue
            vale = lambda ti: dict(news_assegna(ti, gioc, sa)).get(key) not in (None, 'ok') or v.get('k') == 'ok'  # "squalifica scontata" = rientro
            ok_t = vale(v.get('t', ''))
            f0 = v.get('f') or []
            f = [x for x in f0 if vale(x[1])]
            if not ok_t and not f:
                log('notizie: tolta %s (%s)' % (key, v.get('t', '')[:60]))
                continue
            if len(f) != len(f0) or not ok_t:  # fonti cambiate: si ricontano, e il titolo diventa una di quelle rimaste
                k0 = v.get('k0', v.get('k'))
                v['f'] = f
                if not ok_t:
                    v['t'], v['s'] = f[-1][1], f[-1][0]
                v['nf'] = fonti_indipendenti([(a, b, k0) for a, b in f])
                if k0 == 'out' and v['nf'] < 2 and not any(N_UFF.search(nrm(b)) for _, b in f):
                    v['k'], v['dc'] = 'dub', 1
            pulita[key] = v
        prima = pulita
    ultimo, storia = {}, {}
    for it in sorted({(x['t'], x['s'], x['d']) for x in items}, key=lambda x: x[2]):
        if it[2] < lim:
            continue
        for key, k in news_assegna(it[0], gioc, sa):
            ultimo[key] = {'k': k, 't': it[0][:140], 's': it[1][:40], 'd': it[2].isoformat(timespec='minutes')}
            storia.setdefault(key, []).append((it[1], it[0], k))
    news_conferma(ultimo, storia, prima or {}, set(d.get('ind_prob') or []))
    # un infortunio lungo non deve sparire se nessuno ne riscrive: le notizie "out" restano 7 giorni, le altre 48 ore
    lim7 = now() - dt.timedelta(days=7)
    for key, v in (prima or {}).items():
        if key in ultimo or v.get('k0', v.get('k')) != 'out':
            continue
        try:
            quando = dt.datetime.fromisoformat(v['d'])
        except (KeyError, ValueError):
            continue
        if quando > lim7:
            v = dict(v)
            if 'nf' not in v:  # notizia salvata prima della regola delle fonti: la ricontrollo
                news_conferma({key: v}, {key: [(v.get('s', ''), v.get('t', ''), 'out')]}, {}, set(d.get('ind_prob') or []))
            ultimo[key] = v
    # una squalifica vale per una giornata: conta solo se è uscita dopo la partita precedente del club
    # (d['ko_prec'] = {club: orario}, salvato al cambio giornata: vale anche con soste e turni infrasettimanali)
    kp = d.get('ko_prec') or {}
    for key in [k for k, v in ultimo.items() if v.get('k0', v['k']) == 'out' and N_SQUAL.search(nrm(v['t']))]:
        lim = kp.get(key.split('|')[-1])
        if lim and dt.datetime.fromisoformat(ultimo[key]['d']) < parse_ko(lim):
            del ultimo[key]
    out = dict(sorted(ultimo.items()))
    log('notizie: %d titoli letti, %d giocatori segnalati' % (len(items), sum(v['k'] != 'ok' for v in out.values())))
    return out, len(items)


# ---------------------------------------------------------------- listone -> rose, e trasferimenti
def club_da_sigla():
    return {CODE[c]: c for c in CLUBS}


def sync_listone(d, L):
    """Allinea rose, giocatori e svincolati al listone ufficiale (abbinati per id Fantacalcio.it): club nuovo dopo un
    trasferimento, gol/assist/presenze/medie di stagione. Ai giocatori senza id (la rosa di serie) lo aggiunge,
    abbinando nome e club. Ritorna [(nome, club vecchio, club nuovo)]."""
    rows = L.get('p') or []
    if not rows:
        return []
    C = L.get('cols') or LISTONE_COLS
    ix = {k: C.index(k) for k in ('fid', 'nome', 'r', 'sq', 'pv', 'mv', 'fm', 'gol', 'ass')}  # colonne per nome, non per posizione
    rows = [[r[ix['fid']], r[ix['nome']], r[ix['r']], r[ix['sq']], r[ix['pv']], r[ix['mv']], r[ix['fm']], r[ix['gol']], None, r[ix['ass']]] for r in rows]
    inv = club_da_sigla()
    byf = {r[0]: r for r in rows}
    byn = {}
    for r in rows:
        byn.setdefault(nrm(surname(r[1])), []).append(r)
    mossi = []

    def trova_fid(nome, club, ruolo):
        for full in (True, False):
            k = nrm(nome) if full else nrm(surname(nome))
            c = [r for r in (rows if full else byn.get(k, [])) if (nrm(r[1]) == k if full else True) and (not ruolo or r[2] == ruolo)]
            c1 = [r for r in c if inv.get(r[3]) == club]
            if len(c1) == 1:
                return c1[0][0]
            if len(c) == 1 and full:
                return c[0][0]
        return None

    def sposta(nome, club, r):
        c = inv.get(r[3])
        if c and c != club:
            mossi.append((nome, club, c))
            return c
        return club
    for p in list(d.get('giocatori', [])) + list(d.get('svincolati', [])):
        if p.get('fid') is None:
            p['fid'] = trova_fid(p['nome'], p['club'], p.get('r'))
        r = byf.get(p.get('fid'))
        if not r:
            continue
        p['club'] = sposta(p['nome'], p['club'], r)
        p.update(pg=r[4], mv=r[5], fm=r[6], g=r[7], a=r[9])
    for sq in (d.get('lega') or {}).get('squadre', []):
        for e in sq['rosa']:
            if len(e) < 4 or e[3] is None or str(e[3]).startswith('b'):
                f = None
                if sq['nome'] == (d.get('lega') or {}).get('mia'):
                    f = next((p.get('fid') for p in d.get('giocatori', []) if p['nome'] == e[1]), None)
                f = f or trova_fid(e[1], e[2], e[0])
                if f is None:
                    continue
                e[3:] = [f]
            r = byf.get(e[3])
            if r:
                e[2] = sposta(e[1], e[2], r)
    mossi = sorted(set(mossi))
    if mossi:
        log('trasferimenti dal listone:', mossi)
    return mossi


# Radiomercato: stato della voce, dal più forte al più debole (vince il primo che compare nel titolo)
M_STATI = [
    ('smentita', re.compile(r'\b(smentit\w*|smentisce|smentiscono|nessun contatto|nessuna trattativa|nessuna offerta|fake news|tutto falso|non e vero|non c e (assolutamente |alcuna |nessuna |nessun |stata )?(trattativa|offerta|contatto)|non (e|e mai stato) (un |mai un )?obiettivo|nessuna pista|nessun interesse|non interessa( piu)? (a|al|alla|ai|agli|alle|all)|non (e|sono) interessat\w*)\b')),
    ('rinnovo', re.compile(r'\b(rinnov\w*|prolung\w*)\b')),
    ('sfumata', re.compile(r'\b(?<!non e )(?<!non )(saltat\w*|salta tutto|(?<!mai )(?<!non )interrott\w*|respin\w*|mancat\w*|sfuma\w*|salta(to)? l affare|affare saltato|frenata|frena (la |il |l )?(trattativa|pista|affare|operazione|corsa)|frena (su|per) |frenano (su|per) |si raffredda\w*|raffredd\w*|si complica\w*|in salita|piu lontan\w*|non apre|porta chiusa|chiude (la porta|le porte)|pista fredda|niente da fare|rifiut\w*|resta (al|alla|all|a)|non si muove|incedibile|blindat\w*)\b')),
    ('ufficiale', re.compile(r'(?<!offerta )(?<!proposta )(?<!comunicazione )\b(ufficiale|ufficializzat\w*|ha firmato|e un nuovo giocatore|nuovo acquisto|benvenuto|e (del|della|dell) (' + _CL + r'))\b')),
    ('trattativa', re.compile(r'\b(visite mediche|accordo (raggiunto|totale|trovato|vicino)|affare fatto|fatta per|e fatta|a un passo|ad un passo|chiusura vicina|si chiude|stretta finale|ai dettagli|ultimi dettagli|c e l accordo|verso (il|la|l|lo) (' + _CL + r')|(?<!possibile )(?<!super )offert\w*|propost\w*|trattativ\w*|contatt\w*|incontro|in pole|si avvicina|accelera|rilancia|bozza|cifre)\b')),
    ('voce', re.compile(r'\b((possibile|super) offert\w*|interess\w*|obiettiv\w*|piace|pista|sondaggi\w*|nel mirino|mirino|pensa (a|al|alla)|ci pensa|sirene|tentazione|idea|occhi su|valuta|osserva|in lista|vuole|cerca|caccia|su di lui|torna di moda|nome nuovo|spunta|ipotesi|chiede|richiest\w*)\b')),
]
M_MKT = re.compile(r'\b(ufficiale|calciomercato|mercato|acquist\w*|cession\w*|trasferiment\w*|prestito|titolo definitivo|riscatto|visite mediche|ingaggi\w*|contratto|nuovo giocatore|accordo|affare|colpo|firma|benvenuto|gennaio|offert\w*|trattativ\w*|rinnov\w*|interess\w*|obiettiv\w*|sondaggi\w*|pista|nel mirino|sirene|in pole|addio|lascia|milioni|agente|procurator\w*|passaggio|a un passo|ad un passo|pretendent\w*)\b')
M_PARTITA = re.compile(r'\b(gol|formazion\w*|sfida|vittoria|sconfitta|pareggio|partita|probabili|in campo|giornata|risultato|highlights|pagelle|voti|ammonit\w*|espuls\w*|infortun\w*)\b')
M_DA = re.compile(r'(?<!passo )(?<!vicino )\b(ex|dal|dalla|dall|dallo|lascia( la| il| l| lo)?|via (dal|dalla|dall)) (' + _CL + r')\b')
M_VIA = re.compile(r'\b(lascia|addio|ceduto|saluta|passaggio (al|alla|all)|cession\w*|va in|vola in|all estero|in premier|in liga|in bundesliga|in ligue 1|in arabia|in mls|in turchia)\b')
# squadre estere più citate dal mercato italiano (nome come va mostrato)
ESTERE = ['Real Madrid', 'Barcellona', 'Atletico Madrid', 'Siviglia', 'Valencia', 'Villarreal', 'Betis', 'Real Sociedad', 'Athletic Bilbao',
          'Manchester City', 'Manchester United', 'Liverpool', 'Arsenal', 'Chelsea', 'Tottenham', 'Newcastle', 'Aston Villa', 'West Ham',
          'Brighton', 'Everton', 'Fulham', 'Crystal Palace', 'Wolverhampton', 'Nottingham Forest', 'Bournemouth', 'Brentford',
          'Bayern', 'Borussia Dortmund', 'Dortmund', 'Lipsia', 'Leverkusen', 'Stoccarda', 'Francoforte', 'Wolfsburg',
          'PSG', 'Paris Saint-Germain', 'Marsiglia', 'Monaco', 'Lione', 'Lille', 'Nizza', 'Benfica', 'Porto', 'Sporting', 'Ajax', 'PSV',
          'Feyenoord', 'Galatasaray', 'Fenerbahce', 'Besiktas', 'Trabzonspor', 'Al Nassr', 'Al Hilal', 'Al Ittihad', 'Al Ahli', 'Al Qadsiah',
          'Celtic', 'Rangers', 'Club Brugge', 'Salisburgo', 'Zenit', 'Flamengo', 'Palmeiras', 'Corinthians', 'Boca Juniors', 'River Plate',
          'Inter Miami', 'Espanyol', 'Girona', 'Celta Vigo', 'Olympiacos', 'Stella Rossa', 'Dinamo Zagabria', 'Copenaghen', 'Bodo Glimt']
# stessa squadra scritta in modi diversi (Jordi 1/1: "PSG" e "Paris Saint-Germain" erano due notizie): nome unico
ESTERE_ALIAS = {'Paris Saint-Germain': 'PSG', 'Paris Saint Germain': 'PSG', 'Dortmund': 'Borussia Dortmund', 'Sevilla': 'Siviglia',
                'Man United': 'Manchester United', 'Man Utd': 'Manchester United', 'Man City': 'Manchester City',
                'Bayern Monaco': 'Bayern', 'Bayern Munich': 'Bayern', 'RB Lipsia': 'Lipsia', 'Lipsia RB': 'Lipsia', 'Bayer Leverkusen': 'Leverkusen',
                'Spurs': 'Tottenham', 'Barcelona': 'Barcellona', 'Atletico': 'Atletico Madrid', 'Atlético Madrid': 'Atletico Madrid',
                'Marseille': 'Marsiglia', 'Olympique Marsiglia': 'Marsiglia', 'Lyon': 'Lione', 'Olympique Lione': 'Lione', 'Nice': 'Nizza',
                'Al-Hilal': 'Al Hilal', 'Al-Nassr': 'Al Nassr', 'Al-Ittihad': 'Al Ittihad', 'Al-Ahli': 'Al Ahli', 'Al-Qadsiah': 'Al Qadsiah',
                'Salisburgo': 'Salisburgo', 'Salzburg': 'Salisburgo', 'Stuttgart': 'Stoccarda', 'Frankfurt': 'Francoforte', 'Eintracht Francoforte': 'Francoforte'}
ESTERE += [k for k in ESTERE_ALIAS if k not in ESTERE and k not in ('Atletico', 'Nice', 'Spurs')]
M_ESTERE = re.compile(r'\b(' + '|'.join(re.escape(nrm(c)) for c in sorted(ESTERE, key=len, reverse=True)) + r')\b')
ESTERE_N = {nrm(c): ESTERE_ALIAS.get(c, c) for c in ESTERE}


def club_canon(v):
    """Nome unico della squadra interessata: chiave per i club di Serie A ("Napoli" -> napoli), un nome solo per le estere."""
    if not isinstance(v, str) or not v:
        return v
    n = nrm(v)
    if n in N_CLUB_SET or n in N_ALIAS:
        return N_ALIAS.get(n, n)
    if n in ESTERE_N:
        return ESTERE_N[n]
    return {nrm(k): w for k, w in ESTERE_ALIAS.items()}.get(n, v)


M_PARTITA2 = re.compile(r'\b(rientr\w*|rimonta|rosso per|zona retrocessione|si allena\w*|allenament\w*|classifica|salvezza|espulso|doppietta|tripletta)\b')
M_SOCIETA = re.compile(r'\b(cessione (della )?societa|societa in vendita|proprieta|closing|nuovo presidente|iervolino|fondo)\b')
M_NONINC = re.compile(r'\bnon e (piu )?(cosi )?incedibile\b')
# rinnovo solo se vicino o fatto, non quando è in dubbio
M_RIN_OK = re.compile(r'\b(accordo|firmat\w*|firma|ufficiale|vicin\w*|trovat\w*|blind\w*|pronto|fatta|dettagli|cifre|a un passo|accelera|chiuso|raggiunt\w*)\b')
M_RIN_NO = re.compile(r'\b(salt\w*|mancat\w*|interrott\w*|in salita|rebus|scontato|senza rinnovo|tra rinnovo|ipotesi|distanza|nodo|dubbi\w*|o addio|lontan\w*|non punta|salta|stallo|frenata|non c e)\b')
# club italiani fuori dalla Serie A: contano come squadre, così il titolo diventa ambiguo invece di finire al club sbagliato
ALTRE_IT = ['Sampdoria', 'Catania', 'Salernitana', 'Palermo', 'Bari', 'Spezia', 'Sudtirol', 'Modena', 'Reggiana', 'Cesena', 'Carrarese',
            'Juve Stabia', 'Avellino', 'Padova', 'Mantova', 'Entella', 'Pescara', 'Brescia', 'Cittadella', 'Ternana', 'Benevento', 'Triestina',
            'Vicenza', 'Perugia', 'Ascoli', 'Reggina', 'Catanzaro', 'Cosenza', 'Pro Vercelli', 'Arezzo', 'Pescara']
M_ALTRE = re.compile(r'\b(' + '|'.join(re.escape(nrm(c)) for c in sorted(set(ALTRE_IT), key=len, reverse=True)) + r')\b')
ALTRE_N = {nrm(c): c for c in ALTRE_IT}
M_VENDE = re.compile(r'\b(il |la |l )?(' + _CL + '|' + '|'.join(re.escape(nrm(c)) for c in ESTERE + ALTRE_IT) + r') (chiede|vuole|pretende|fissa|valuta) (\d|almeno|non meno|una cifra|il prezzo)')


M_VENDE2 = re.compile(r'\b(al|il|la|alla|all) (' + _CL + '|' + '|'.join(re.escape(nrm(c)) for c in ESTERE + ALTRE_IT) + r') (conviene )?(vender\w*|vende|cedere|cederlo)')
M_SU = re.compile(r'\b(' + _CL + r'|united|' + '|'.join(re.escape(nrm(c)) for c in ESTERE) + r') su [a-z]')
# prestito chiuso in anticipo / giocatore che torna alla squadra proprietaria (anche dalla Serie B o dall'estero)
M_RIENTRO = re.compile(r'\b(rientr\w* (anticipat\w* )?(dal|al termine del) prestito|torna dal prestito|tornare dal prestito|'
                       r'prestit[oi]( \w+){0,3} (interrott\w*|chius\w*|terminat\w*)|(interromp\w*|interrott\w*|chiud\w*|chiuso) (in anticipo )?(il )?prestito|'
                       r'richiam\w*( \w+){0,2} dal prestito|torna(re)? alla base|riport\w* (a casa|alla base)|riport\w* \w+ (in|a) (azzurro|casa|nerazzurro|rossonero|bianconero|giallorosso|biancoceleste|viola|granata|rossoblu)|'
                       r'(rientro|ritorno) (anticipato|dal prestito|alla base)|verso il (rientro|ritorno)|pronto il (rientro|ritorno))\b')
# un rientro dal prestito deve parlare di prestito (o di "riportarlo a casa / alla base"); fuori infortuni e allenamenti
M_RIENTRO_SI = re.compile(r'\b(prestit\w*|riport\w*)\b')  # "torna alla base" da solo vale anche per gli ex (Totti, Osimhen)
M_RIENTRO_NO = re.compile(r'\b(lesion\w*|infortun\w*|in gruppo|gruppo|recuper\w*|allenament\w*|si allena\w*|in campo|convocat\w*|stagione finita)\b')
M_NORISC = re.compile(r'\b(' + _CL + r') non (?:lo |la )?riscatt\w*')
M_INTENZ = re.compile(r'\b(vuole|vorrebbe|vogliono|ci prova|ci pensa|pensa (a|al|alla)|ipotesi|idea|valuta|potrebbe|potrebbero|chiede|tentazione|sondaggio)\b')


def rientro_ok(t):
    return bool(M_RIENTRO.search(t) and M_RIENTRO_SI.search(t) and not M_RIENTRO_NO.search(t))
_NOME = r"([A-Z][a-zA-Z'’]+(?: [A-Z][a-zA-Z'’]+)?)"
M_RIENTRO_NOME = [re.compile(r'\b(?:riport\w*|richiam\w*|(?:rientro|ritorno) di|torna|rientra) ' + _NOME + r'\b'),
                  re.compile(r'\b' + _NOME + r",? (?:torna|tornera|rientra|rientrera|verso il (?:rientro|ritorno)|pronto a tornare|rientro)\b")]
NOMI_NO = {'torna', 'rientra', 'pronto', 'ufficiale', 'sky', 'video', 'calciomercato', 'mercato', 'napoli', 'il', 'la', 'lo', 'gli', 'in',
           'news', 'ultime', 'ultim', 'dal', 'al', 'serie', 'gennaio', 'azzurri', 'ecco', 'anche', 'subito', 'ora', 'cosi', 'manna',
           'ds', 'presidente', 'tecnico', 'allenatore', 'mister', 'societa', 'club', 'clamoroso', 'colpo', 'svolta', 'esclusiva'}


def rientro_fuori(titolo, listone_cogn, escl=()):
    """Rientro dal prestito di un giocatore che NON è nel listone (era in Serie B, C o all'estero): titolo ->
    (nome, club di Serie A che lo riprende) o None. Il nome deve stare accanto alla parola del rientro."""
    t = ' ' + nrm(titolo) + ' '
    if not rientro_ok(t) or M_SOCIETA.search(t) or M_GIOV.search(t):
        return None
    via = {N_ALIAS.get(m.group(3), m.group(3)) for m in re.finditer(r'\b(prestito (al|alla|all|a)|dal|dalla|dall|addio al) (' + _CL + r')\b', t)} | {N_ALIAS.get(c, c) for c in M_NORISC.findall(t)}
    clubs = {N_ALIAS.get(c, c) for c in N_CLUB.findall(t)} - via
    clubs &= set(CLUBS)  # chi lo riprende deve essere un club di questa Serie A
    if len(clubs) != 1:
        return None
    pulito = unicodedata.normalize('NFKD', titolo.translate(statistiche.LETTERE)).encode('ascii', 'ignore').decode()
    nomi = set()
    for rx in M_RIENTRO_NOME:
        for m in rx.finditer(pulito):
            n = m.group(1).strip()
            w = [x for x in n.split() if nrm(x) not in NOMI_NO and nrm(x) not in N_CLUB_SET and nrm(x) not in ESTERE_N_LOW]
            if w and len(nrm(w[-1])) >= 3 and nrm(w[-1]) not in GIORNALISTI and nrm(w[-1]) not in escl:
                nomi.add(' '.join(w))
    cogn = {nrm(n.split()[-1]) for n in nomi}
    if len(cogn) != 1 or cogn & listone_cogn:
        return None  # nessun nome, nomi diversi, o è un giocatore del listone (lo gestisce mercato_assegna)
    st = 'voce' if ('?' in titolo or M_INTENZ.search(t) or M_ATTESA.search(t)) else 'rientro'
    return max(nomi, key=len), clubs.pop(), st


M_GIOV = re.compile(r'\b(under ?\d\d|primavera|giovanili|allievi|classe 20[01]\d|20(0[5-9]|1\d))\b')
M_ATTESA = re.compile(r'\b(attes[ao] (per )?(la |l |una )?(prima )?offert\w*|in attesa (della|di una|dell) offert\w*|si attende (la |l |una )?offert\w*|potrebbe|potrebbero|possibile trattativa)\b')
M_FRENA = re.compile(r'\b(non lo (cede|vende|libera)|non vorrebbe ceder\w*|salvo offert\w*|incedibil\w*|fuori mercato)\b')
M_RANGO = {'voce': 1, 'trattativa': 2, 'ufficiale': 3}


N_CLUB_SET = set(_CL.split('|')) | {'hellas', 'verona', 'pisa'}
ESTERE_N_LOW = {w for k in ESTERE_N for w in k.split()} | {nrm(c) for c in ALTRE_IT}


def mercato_stato(t):
    for st, rx in M_STATI:
        if rx.search(t):
            return st
    return None


GIORNALISTI = {'romano', 'di marzio', 'moretto', 'pedulla', 'schira', 'longo', 'sconcerti', 'criscitiello'}


def nome_completo_coerente(titolo, nome, cn):
    """Listone con nome completo ("Luis Henrique", "Tiago Gabriel"), cn = forma del cognome trovata nel titolo.
    È un altro giocatore se nel titolo il cognome è preceduto da un nome proprio diverso da quello del listone
    ("Luiz Henrique", "Roberto Fernandez") o se la forma è seguita da un'altra parola maiuscola che non è un club e
    nel listone non c'è ("Gabriel Sara": lì Gabriel è il nome proprio)."""
    import statistiche
    nn = nrm(nome).split()
    cn = cn or nrm(surname(nome))
    k = len(cn.split())
    NP, EX = nomi_propri(), nc_escl()
    if cn.split()[0] in statistiche.PARTICELLE:  # "il rinnovo di Lorenzo Insigne" non parla di Di Lorenzo
        for pz in re.split(r'[,:;|–—!?"«»()\-]', titolo):
            w = re.findall(r"[^\W\d_]+", pz)
            n = [nrm(x) for x in w]
            for i in range(len(n) - k + 1):
                if ' '.join(n[i:i + k]) == cn and w[i][:1].islower() and i + k < len(w) and w[i + k][:1].isupper() and len(w[i + k]) > 2 and n[i + k] not in EX:
                    return False
    pos = next((i for i in range(len(nn) - k + 1) if ' '.join(nn[i:i + k]) == cn), None)
    if pos is None or pos == 0:
        return True  # forma senza nome proprio davanti nel listone (nome d'arte, una parola): niente da confrontare
    stesso = lambda a: a in nn or any(len(min(a, b, key=len)) >= 4 and (a.startswith(b) or b.startswith(a)) for b in nn[:pos])  # Rafa = Rafael
    for pz in re.split(r'[,:;|–—!?"«»()\-]', titolo):
        w = re.findall(r"[^\W\d_]+", pz)
        n = [nrm(x) for x in w]
        for i in range(len(n) - k + 1):
            if ' '.join(n[i:i + k]) != cn:
                continue
            # titolo Tutto Maiuscole ("Il Mister Vuole Lucca"): contano le altre parole lunghe, senza club, la forma e la parola dopo
            alt = [w[x] for x in range(len(w)) if not (i <= x <= i + k) and len(w[x]) > 3 and n[x] not in EX]
            cap = sum(x[:1].isupper() for x in alt)
            tm = cap >= 2 and cap >= .7 * len(alt)
            # parola maiuscola che fa da nome proprio: un nome noto; altrimenti, se il titolo non è tutto maiuscole, ogni parola
            # maiuscola tranne le parole tipiche di inizio titolo ("Calciomercato", "Ufficiale"), che sono maiuscole comunque
            nome_p = lambda x: (w[x][:1].isupper() and len(w[x]) > 2 and n[x] not in EX and (n[x] in NP or (not tm and (x > 0 or n[x] not in INIZIO))))
            if i > 0 and nome_p(i - 1) and not stesso(n[i - 1]):
                return False  # "Luiz Henrique" non è Luis Henrique, "Roberto Fernandez" non è Enzo Fernandez
            j = i + k
            if j < len(n) and k == 1 and cn in NP and pos + k == len(nn) and nome_p(j) and n[j] not in nn and n[j] not in seriea_cognomi():
                return False  # "Gabriel Sara": Gabriel è il nome proprio di un altro, non Tiago Gabriel
    return True


_NP = {'t': None, 'v': set()}


def nomi_propri():
    """Nomi propri (colonna np del listone, fatta da statistiche.nomi_propri; la pagina usa la stessa)."""
    import statistiche
    p = os.path.join(SRC, 'data', 'seriea_giocatori.json')
    try:
        t = os.path.getmtime(p)
    except OSError:
        t = None
    if _NP['t'] != t:
        _NP['t'], _NP['v'] = t, set(statistiche.NOMI_BASE)
        try:
            _NP['v'] |= set(json.load(open(p, encoding='utf-8')).get('np') or [])
        except (OSError, ValueError):
            pass
    return _NP['v']


NC_ESCL = None
INIZIO = set('''calciomercato mercato ufficiale ufficiali infortunio infortuni ecco clamoroso clamorosa esclusiva esclusivo retroscena
fantacalcio intanto anche solo ora oggi domani ieri occhio attenzione tegola stop allarme ansia guai nuovo nuova colpo affare idea
sorpresa doppio gol rigore premio pagelle voti probabili formazione formazioni news ultime ultimora breaking incredibile dalla dalle
dagli dal per con senza tra fra niente nessun anche ancora sempre altro altra pista trattativa accordo offerta rinnovo addio
ritorno rientro squalifica squalificato lesione problema problemi pronto pronta assalto sfida vertice summit spunta piace vuole
scatto sprint dietrofront frenata stallo riecco bomber mister talento gioiello''' .split())


def nc_escl():
    """Parole maiuscole che non sono nomi propri: club, squadre estere, giornalisti (anche la pagina le riceve, in nx)."""
    global NC_ESCL
    if NC_ESCL is None:
        NC_ESCL = N_CLUB_SET | ESTERE_N_LOW | set(N_ALIAS) | {w for g in GIORNALISTI for w in g.split() if len(w) > 2}
    return NC_ESCL


def nome_coerente(titolo, nome, serve_nome=False, cn=None):
    """'Fernandez T.' del listone non è il 'Roberto Fernandez' del titolo: se il listone ha l'iniziale e nel titolo il
    cognome è preceduto da un nome proprio con un'altra iniziale, è un altro giocatore. Coi nomi completi
    (football-data) si confronta il nome proprio intero (Luiz Henrique non è Luis Henrique)."""
    m = re.match(r'^(.*?)\s+([A-Z][a-z]?)\.$', nome.strip())
    if not m:
        return nome_completo_coerente(titolo, nome, cn) if not serve_nome else True
    cn, ini = nrm(m.group(1)), nrm(m.group(2))
    w = re.findall(r"[^\W\d_]+", titolo)
    n = [nrm(x) for x in w]
    k = len(cn.split())
    for i in range(1, len(n) - k + 1):
        if ' '.join(n[i:i + k]) == cn:
            prev = w[i - 1]
            ok_nome = prev[:1].isupper() and nrm(prev).startswith(ini)
            if serve_nome and ok_nome:
                return True
            if prev[:1].isupper() and len(prev) > 2 and not N_CLUB.match(nrm(prev)) and nrm(prev) not in ESTERE_N and not ok_nome:
                return False
    return not serve_nome


def altro_nome_intero(titolo, nome, escl=()):
    """Il titolo nomina per intero (nome proprio noto + cognome maiuscolo) un'altra persona oltre al giocatore?"""
    NP, EX, nn = nomi_propri(), nc_escl(), set(nrm(nome).split())
    for pz in re.split(r'[,:;|–—!?"«»()\-]', titolo):
        w = re.findall(r"[^\W\d_]+", pz)
        n = [nrm(x) for x in w]
        for i in range(len(w) - 1):
            if (n[i] in NP and n[i] not in nn and w[i][:1].isupper() and w[i + 1][:1].isupper() and len(w[i + 1]) > 2
                    and n[i + 1] not in nn and n[i + 1] not in EX and n[i + 1] not in NP and n[i + 1] not in escl):
                return True
    return False


# La notizia parla di un altro giocatore o la squadra nominata non è quella che lo vuole (Jordi 28/12, Douvikas):
# "caccia al vice-Douvikas: Zirkzee in prestito dallo United", "il dopo Dovbyk: Shpendi del Cesena",
# "Aboukhlal verso l'addio, piace Barbieri della Cremonese", "Pongracic torna in gruppo: obiettivo Lazio".
M_RIF = r'\b(vice|dopo|nuovo|nuova|erede( di)?|al posto( di)?|sostituto( di)?|alternativa a|se parte|se va via|se lascia|fattore|post) '
M_FUORI_TEMA = re.compile(r'\b(trigoria|in gruppo|nuovo allenatore|nuovo tecnico|alla panchina|dalla panchina|escrow|retroscena sull?\w* addio)\b')
M_RUOLO = set(('ala esterno centrale terzino difensore centrocampista attaccante portiere regista trequartista mediano punta bomber '
               'talento gioiello capitano giocatore calciatore laterale fantasista croato francese brasiliano argentino spagnolo '
               'olandese tedesco inglese belga danese turco portoghese clausola').split())


def club_forme(dest):
    """Come può comparire nel titolo (normalizzato) la squadra interessata."""
    n = nrm(dest)
    f = {n} | {k for k, v in N_ALIAS.items() if v == n} | ({'toro', 'granata'} if n == 'torino' else set())
    if n == 'manchester united':
        f.add('united')
    return f


def soggetto_sbagliato(titolo, cn, dest):
    """Motivo per cui il titolo non dice che `dest` vuole il giocatore `cn` (cognome normalizzato), o None."""
    t = ' ' + nrm(titolo) + ' '
    cg = cn.split(' ')[-1]
    if M_FUORI_TEMA.search(t):
        return 'non è mercato del giocatore'
    if re.search(M_RIF + re.escape(cg) + r'\b', t):
        return 'nominato solo come riferimento'
    if dest in ('estero', 'rinnovo', 'resta'):
        return None
    fm = '|'.join(re.escape(x) for x in sorted(club_forme(dest), key=len, reverse=True))
    if re.search(r'(?<!passo )(?<!vicino )(?<!vicinissimo )\b(ex|dal|dalla|dall|dallo|dai|dagli) (' + fm + r')\b', t):
        return 'squadra di provenienza'
    maiusc = [w for w in re.findall(r"[^\W\d_]+", titolo)]
    for m in re.finditer(r"([^\W\d_]+)\s+(?:del|della|dello|dell'|dell’)\s*(?:" + '|'.join(
            re.escape(x) for x in club_forme(dest) | {dest}) + r')\b', titolo, flags=re.I):
        w, a = m.group(1), m.start(1)
        prima = titolo[:a].rstrip()
        if nrm(w) in M_RUOLO or (w[:1].isupper() and nrm(w) != cg and prima and prima[-1] not in ':,|–—-!?.' and nrm(w) not in N_CLUB_SET):
            return 'squadra di un altro giocatore'
    return None


def mercato_assegna(titolo, rows, escl=(), fuori=()):
    """Titolo di una notizia di mercato -> (riga listone, squadra interessata, stato) o None.
    stato: ufficiale, trattativa, voce, sfumata, smentita, rinnovo. Squadra: club italiano (chiave), squadra estera
    (nome), 'estero' o, per i rinnovi, il club del giocatore. Conta solo se il titolo nomina un solo giocatore del
    listone e una sola squadra interessata diversa dalla sua; le cronache delle partite sono scartate."""
    t = ' ' + nrm(titolo) + ' '
    if (M_PARTITA.search(t) and 'mercato' not in t) or (M_PARTITA2.search(t) and not M_RIENTRO.search(t)) or M_SOCIETA.search(t):
        return None
    if not M_MKT.search(t):
        return None
    t = M_NONINC.sub(' ', t)
    st = mercato_stato(t)
    if M_GIOV.search(t):
        return None  # "il bomber 2010 dell'Under 17": un omonimo delle giovanili, non il giocatore del listone
    if st != 'smentita' and rientro_ok(t):
        st = 'voce' if ('?' in titolo or M_INTENZ.search(t) or M_ATTESA.search(t)) else 'rientro'  # "vuole richiamare", "torna alla base?" = voce
    domanda = any(mercato_stato(' ' + nrm(x) + ' ') in ('trattativa', 'ufficiale') for x in re.split(r'[:|–—,]', titolo) if '?' in x)
    if st in ('trattativa', 'ufficiale') and (domanda or M_ATTESA.search(t)):
        st = 'voce'  # "Rrahmani verso il Milan?", "attesa la prima offerta": non è ancora una trattativa
    if st == 'trattativa' and M_FRENA.search(t):
        st = 'voce'  # "il Torino non lo cede, salvo offerte fuori mercato": non è una trattativa
    if not st and M_SU.search(t):
        st = 'voce'  # "lo United su Malen"
    if not st or st == 'rinnovo' and (M_RIN_NO.search(t) or not M_RIN_OK.search(t)):
        return None
    inv = club_da_sigla()
    maiusc = {nrm(w) for w in re.split(r'[^\w]+', titolo) if w[:1].isupper()}
    da = {N_ALIAS.get(m.group(4), m.group(4)) for m in M_DA.finditer(t)}  # club di provenienza
    club_t = {N_ALIAS.get(c, c) for c in N_CLUB.findall(t)} - da
    est = {ESTERE_N[m] for m in M_ESTERE.findall(t)}
    if 'Dortmund' in est:
        est = (est - {'Dortmund'}) | {'Borussia Dortmund'}
    if re.search(r'(?<!manchester )(?<!newcastle )(?<!west ham )\bunited\b', t):
        est.add('Manchester United')
    est |= {ALTRE_N[m] for m in M_ALTRE.findall(t)}
    vende = {m.group(2) for m in M_VENDE.finditer(t)} | {m.group(2) for m in M_VENDE2.finditer(t)}  # "il Newcastle chiede 50 milioni": chi vende, non chi compra
    club_t -= {N_ALIAS.get(v, v) for v in vende}
    est = {e for e in est if nrm(e) not in vende}
    per_r = {}
    for r in rows:
        for cn in (nrm(f) for f in forme(r[1])):  # la forma più lunga trovata nel titolo ("Kalulu Kyatengwa" prima di "Kalulu")
            if len(cn) >= 4 and ' ' + cn + ' ' in t and cn.split(' ')[-1] in maiusc and cn not in GIORNALISTI and cn not in escl:
                if r[0] not in per_r or len(cn) > len(per_r[r[0]][0]):
                    per_r[r[0]] = (cn, r)
    trovate = {cn for cn, _ in per_r.values()}
    hit = {}
    for cn, r in per_r.values():
        if not any(c2 != cn and ' ' + cn + ' ' in ' ' + c2 + ' ' for c2 in trovate):  # "Sebastiano Esposito" assorbe "Esposito" di Pio
            hit.setdefault(cn, []).append(r)
    if len(hit) != 1:
        return None
    (cn, rs), = hit.items()
    if len(rs) > 1:
        rs = [r for r in rs if inv.get(r[3]) in club_t | da]
        if len(rs) != 1:
            return None
    r = rs[0]
    mio = inv.get(r[3])
    if not nome_coerente(titolo, r[1], cn=cn):
        return None
    if soggetto_sbagliato(titolo, cn, 'estero'):
        return None  # "caccia al vice-Douvikas", "Pongracic torna in gruppo"
    if cn.split(' ')[-1] in fuori and mio not in club_t | da and not (len(nrm(r[1]).split()) > 1 and ' ' + nrm(r[1]).split()[0] + ' ' in t):
        return None  # nel Radiomercato c'è un omonimo fuori listone (Balde del Barcellona): serve il nome proprio o il club
    if altro_nome_intero(titolo, r[1], {w for e in escl for w in nrm(e).split()}):
        return None  # "Luka Modrić tenta Mateo Kovačić": c'è un altro giocatore (fuori listone), la squadra potrebbe essere sua
    if re.search(r'\s[A-Z][a-z]?\.$', r[1].strip()) and mio not in club_t | da and not nome_coerente(titolo, r[1], serve_nome=True):
        return None  # cognome con omonimi (iniziale nel listone): serve il nome o il suo club nel titolo
    if st == 'rinnovo':
        return (r, 'rinnovo', st) if not (club_t - {mio}) else None
    if st == 'rientro':
        # il rientro vale solo se la frase del rientro parla di lui (non "un giovane torna alla base, Lucca verso il Genoa")
        pezzo = next((x for x in re.split(r'[,:;|–—!?]', titolo) if ' ' + cn + ' ' in ' ' + nrm(x) + ' '), '')
        if not M_RIENTRO.search(' ' + nrm(pezzo) + ' ') and not re.search(r'\b(torna|rientra)\b', nrm(pezzo)):
            return None
        via = {N_ALIAS.get(m.group(3), m.group(3)) for m in re.finditer(r'\b(prestito (al|alla|all|a)|dal|dalla|dall|addio al) (' + _CL + r')\b', t)} | {N_ALIAS.get(c, c) for c in M_NORISC.findall(t)}
        dest = club_t - {mio} - via  # "Musah rientra dal prestito all'Atalanta": torna al Milan, non all'Atalanta
        return (r, dest.pop(), st) if len(dest) == 1 else None
    for m in re.finditer(r'\b(' + _CL + r'|toro|granata)( \w+){0,2} (il |al )?riscatt|\briscatto (anticipato )?(del|della|dell) (' + _CL + r')\b', t):
        c = m.group(1) or m.group(6)
        altra = (club_t - {mio}) | est
        if {'toro': 'torino', 'granata': 'torino'}.get(c, N_ALIAS.get(c, c)) == mio and not any(
                re.search(r'\b(' + '|'.join(club_forme(a)) + r') (\w+ )?su ' + re.escape(cn.split(' ')[-1]), t) for a in altra):
            return r, 'resta', st  # "il Toro vuole il riscatto di Comuzzo": resta dov'è in prestito, la Fiorentina non lo vuole
    if mio in club_t and st == 'ufficiale' and len(club_t) == 1 and not est:
        return None  # già nel club nominato (il listone è già aggiornato)
    dest = (club_t - {mio}) | est
    if len(dest) == 1:
        dest = dest.pop()
        return None if soggetto_sbagliato(titolo, cn, dest) else (r, dest, st)
    if not dest and st == 'sfumata' and mio in club_t:
        return r, 'resta', st  # "resta al Napoli", "si raffredda la pista": niente partenza
    if not dest and M_VIA.search(t) and st in ('ufficiale', 'trattativa'):
        return r, 'estero', st
    return None


def mercato_quando(x):
    """Data di una voce di mercato: iso del robot, altrimenti "gg/mm" scritto a mano (anno dedotto)."""
    try:
        return dt.datetime.fromisoformat(x['iso'])
    except (KeyError, TypeError, ValueError):
        pass
    try:
        g, m = [int(v) for v in str(x.get('data', '')).split('/')[:2]]
        oggi = now()
        q = oggi.replace(month=m, day=g, hour=12, minute=0, second=0, microsecond=0)
        return q.replace(year=q.year - 1) if q > oggi + dt.timedelta(days=1) else q
    except (ValueError, TypeError):
        return None


def mercato_scadute(RM):
    """Toglie le voci vecchie, anche quelle scritte a mano: voci e trattative dopo 3 settimane, ufficiali e rinnovi dopo 45 giorni."""
    out = []
    for x in RM:
        q = mercato_quando(x)
        gg = 45 if x.get('stato') in ('ufficiale', 'rinnovo', 'rientro') else 21
        if q and now() - q <= dt.timedelta(days=gg):
            out.append(x)
    return out


def fonti_indipendenti(grp):
    """Quante fonti indipendenti dicono la stessa cosa: siti diversi con titoli diversi (due siti che riprendono lo
    stesso articolo, con quasi le stesse parole, contano una volta sola). grp = [(sito, titolo, stato)]."""
    scelti = []
    for sito, tit, _ in grp:
        w = set(nrm(tit).split())
        sito = nrm(sito or '')
        if any(sito == s0 or len(w & w0) / max(1, len(w | w0)) > 0.6 for s0, w0 in scelti):
            continue
        scelti.append((sito, w))
    return len(scelti)


M_CONF = {'ufficiale': ('ufficiale',), 'rientro': ('rientro',), 'trattativa': ('trattativa', 'ufficiale'), 'rinnovo': ('rinnovo',),
          'sfumata': ('sfumata', 'smentita'), 'smentita': ('sfumata', 'smentita')}
M_NEG = ('sfumata', 'smentita')
SITI_UFF = {'as roma', 'ac milan', 'inter', 'fc internazionale milano', 'juventus', 'juventus fc', 'ssc napoli', 'ss lazio',
            'atalanta', 'acf fiorentina', 'bologna fc 1909', 'torino fc', 'genoa cfc', 'udinese calcio', 'cagliari calcio',
            'us lecce', 'parma calcio 1913', 'como 1907', 'hellas verona', 'us sassuolo', 'us cremonese', 'pisa sporting club',
            'venezia fc', 'frosinone calcio', 'ac monza', 'monza', 'lega serie a'}


def riclassifica(F):
    """Fonti già salvate: se le regole delle smentite/frenate sono cambiate, il titolo si rilegge (solo per passare a
    o da una negazione; il resto dello stato lo decide mercato_assegna quando il titolo arriva)."""
    out = []
    for f in F:
        f = list(f)
        ns = mercato_stato(' ' + nrm(f[1]) + ' ')
        if f[2] in ('rientro', 'ufficiale', 'rinnovo'):  # stati con regole proprie: restano come li ha decisi mercato_assegna
            pass
        elif ns in M_NEG and f[2] not in M_NEG:
            f[2] = ns
        elif f[2] in M_NEG and ns not in M_NEG:
            f[2] = ns if ns in ('trattativa', 'voce') else 'voce'
        out.append(tuple(f))
    return sorted(out, key=lambda f: f[3])


def mercato_stato_certo(F):
    """Fonti [(sito, titolo, stato, iso[, link])] della stessa voce (giocatore + squadra) -> (stato, n. fonti che lo confermano,
    fonte da mostrare) oppure None. Uno stato è certo con almeno 2 fonti indipendenti o con il sito ufficiale di un club
    (sfumata e smentita si sommano). Se l'ultima notizia è una sfumata/smentita certa vince quella; una negazione non
    confermata non si mostra (sarebbe il contrario della notizia): vale ciò che dicono le altre fonti, o niente.
    Notizie in contrasto (richiesta Jordi 28/12): se dopo l'ultima conferma esce una smentita o una frenata, anche da una
    fonte sola, la voce non è più certa: stato "dubbio" (IN DUBBIO), mostrando la notizia che la contraddice. Resta
    certo solo l'ufficiale."""
    def nf(stati):
        g = [(a, b, c) for a, b, c, *_ in F if c in stati]
        n = fonti_indipendenti(g)
        return n + 1 if n and any(nrm(a) in SITI_UFF for a, _, _ in g) else n
    def ultima(stati):
        return next(f for f in reversed(F) if f[2] in stati)
    if F[-1][2] in M_NEG and nf(M_NEG) >= 2:
        return F[-1][2], nf(M_NEG), F[-1]
    for st in ('ufficiale', 'rientro', 'trattativa', 'rinnovo'):
        if st == 'rinnovo' and not any(f[2] == 'rinnovo' for f in F[-1:]):
            continue
        n = nf(M_CONF[st])
        if n >= 2:
            u = ultima(M_CONF[st])
            contro = [f for f in F if f[2] in M_NEG and f[3] > u[3]]
            if contro and st != 'ufficiale':
                return 'dubbio', n, contro[-1]
            return st, n, u
    pos = [f for f in F if f[2] not in M_NEG]
    if not pos:
        return None
    contro = [f for f in F if f[2] in M_NEG and f[3] > pos[-1][3]]
    if contro:
        return 'dubbio', len({nrm(a) for a, *_ in pos}), contro[-1]
    return 'voce', len({nrm(a) for a, *_ in pos}), pos[-1]


def mercato(d, L, items=None):
    """Colpi di mercato di Serie A da Google News (ultimi 3 giorni): li aggiunge a d['radiomercato'] (voci con
    "auto": true e "fid"), che la pagina mostra in Mercato > Radiomercato e come etichetta nel Listone.
    Voci 3 settimane, ufficiali 45 giorni (mercato_scadute); "ufficiale" non torna a "trattativa"."""
    rows = L.get('p') or []
    if items is None:
        items = []
        # due ricerche per club: affari chiusi o vicini, e voci/interessi/smentite (40 richieste ogni 3 ore)
        parole = ['(ufficiale OR "visite mediche" OR "ha firmato" OR accordo OR "affare fatto" OR "a un passo" OR rinnovo OR "dal prestito" OR rientro)',
                  '(trattativa OR offerta OR interessa OR obiettivo OR sondaggio OR pista OR smentisce OR sfuma OR "si raffredda")']
        for club in CLUBS:
            for pw in parole:
                q = urllib.parse.quote('calciomercato %s %s when:3d' % (club, pw))
                try:
                    items += rss_items(get('https://news.google.com/rss/search?q=%s&hl=it&gl=IT&ceid=IT:it' % q))
                except Exception as e:
                    log('mercato %s non letto: %s' % (club, e))
                time.sleep(1)
    inv = club_da_sigla()
    RM = mercato_scadute(list(d.get('radiomercato') or []))
    # squadra scritta in modi diversi ("PSG" / "Paris Saint-Germain"): un nome solo, così più sotto le due voci diventano una, con le fonti unite
    for x in RM:
        if x.get('verso') and club_canon(x['verso']) != x['verso'] and ',' not in str(x['verso']):
            x['verso'] = club_canon(x['verso'])
    # voci scritte a mano: id del listone (cognome + club), così la pagina le unisce a quelle del robot sullo stesso giocatore
    byn = {}
    for r in rows:
        byn.setdefault((nrm(surname(r[1])), inv.get(r[3])), []).append(r)
    for x in RM:
        if x.get('fid') is None and x.get('chi') and ',' not in x['chi']:
            c = byn.get((nrm(surname(x['chi'])), x.get('club')), [])
            if len(c) == 1:
                x['fid'] = c[0][0]
    # fonti già salvate che parlano di un altro (prima del controllo del nome proprio: "il rinnovo di Lorenzo Insigne"
    # finito su Di Lorenzo): si tolgono; se non ne resta nessuna, la voce sparisce
    for x in list(RM):
        if x.get('auto') and x.get('f') and x.get('chi'):
            buone = [f for f in x['f'] if nome_coerente(f[1], x['chi'])]
            if len(buone) == len(x['f']):
                continue
            log('mercato: tolte %d fonti che parlano di un altro da %s' % (len(x['f']) - len(buone), x['chi']))
            if not buone:
                RM.remove(x)
                continue
            if not any(f[1] == x.get('testo', '')[:120] for f in buone):
                u = buone[-1]
                x.update(testo=u[1], sito=u[0], fonte=u[4] if len(u) > 4 else '', iso=u[3], data=dt.datetime.fromisoformat(u[3]).strftime('%d/%m'))
            x['f'] = buone
    # fonti già salvate in cui il giocatore è solo un riferimento o la squadra non è quella che lo vuole (Jordi 28/12,
    # "vice-Douvikas: Zirkzee in prestito dallo United"), o che oggi il robot assegnerebbe a un altro giocatore o a
    # un'altra squadra: si tolgono, così le voci sbagliate già salvate spariscono senza aspettare che scadano
    escl0 = {nrm(a) for a in (d.get('allenatori') or {}).values()}
    ids0 = {r[0] for r in rows}
    for x in list(RM):
        if not (x.get('auto') and x.get('f') and x.get('chi')) or x.get('nuovo') or x.get('stato') == 'rientro':
            continue
        cg = nrm(surname(str(x['chi']))).split(' ')[-1]

        def sbagliata(f):
            if soggetto_sbagliato(f[1], cg, str(x.get('verso') or '')):
                return True
            if nrm(str(x.get('verso') or '')) not in N_CLUB_SET and altro_nome_intero(f[1], x['chi'], escl0) and not re.search(
                    r'\b(lo |la )?(vorrebbe|vuole|porta|chiama)\b', nrm(f[1])):  # "Kovacic del Manchester City", non "Inzaghi lo vorrebbe all'Al-Hilal"
                return True
            a = mercato_assegna(f[1], rows, escl0)
            if not a or a[2] in M_NEG:
                return False
            altro = a[0][0] != x.get('fid') if x.get('fid') in ids0 else nrm(surname(a[0][1])).split(' ')[-1] != cg  # id vecchi: per cognome
            return altro or a[1] != x.get('verso')

        buone = [f for f in x['f'] if not sbagliata(f)]
        if len(buone) == len(x['f']):
            continue
        log('mercato: tolte %d fonti fuori tema da %s -> %s' % (len(x['f']) - len(buone), x['chi'], x.get('verso')))
        if not buone:
            RM.remove(x)
            continue
        if not any(f[1] == x.get('testo', '')[:120] for f in buone):
            u = buone[-1]
            x.update(testo=u[1], sito=u[0], fonte=u[4] if len(u) > 4 else '', iso=u[3], data=dt.datetime.fromisoformat(u[3]).strftime('%d/%m'))
        x['f'] = buone
    # Regola delle fonti (vale per tutte le voci, anche quelle scritte a mano): uno stato certo (ufficiale, trattativa,
    # rinnovo, sfumata, smentita) serve che lo dicano almeno 2 fonti indipendenti, cioè siti diversi con titoli diversi,
    # oppure il sito ufficiale del club. Con una fonte sola resta SOLO VOCE.
    for x in list(RM):
        if x.get('auto') and x.get('f'):
            x['f'] = [list(f) for f in riclassifica(x['f'])]
            res = mercato_stato_certo([tuple(f) for f in x['f']])
            if not res:
                RM.remove(x)
            elif res[0] != x['stato']:
                x['stato'], x['nf'] = res[0], res[1]
                u = res[2]  # la notizia che decide lo stato (per "dubbio" quella che contraddice)
                x.update(testo=u[1], sito=u[0], iso=u[3], data=dt.datetime.fromisoformat(u[3]).strftime('%d/%m'),
                         **({'fonte': u[4]} if len(u) > 4 and u[4] else {}))
        elif x.get('stato') != 'voce' and (x.get('nf') or 0) < 2:
            if x.get('stato') in M_NEG:
                RM.remove(x)  # negazione con una fonte sola: non la mostro come voce (sarebbe il contrario)
            else:
                x['stato'] = 'voce'
    # id cambiati (listone nuovo, es. da Fantacalcio.it a football-data.org): la voce si riaggancia per cognome e club;
    # se non si trova un giocatore solo, resta senza id (la pagina la mostra lo stesso, senza statistiche)
    ids = {r[0] for r in rows}
    for x in RM:
        if x.get('fid') is not None and x['fid'] not in ids:
            cg = nrm(surname(str(x.get('chi') or ''))).split(' ')[-1]
            c = [r for r in rows if nrm(surname(r[1])).split(' ')[-1] == cg and inv.get(r[3]) == x.get('club')]
            x['fid'] = c[0][0] if len(c) == 1 else None
    # rientri di chi non era nel listone: appena Fantacalcio.it lo aggiunge, la voce si ricollega al giocatore
    for x in RM:
        if x.get('nuovo') and x.get('fid') is None:
            cg = nrm(surname(str(x.get('chi') or ''))).split(' ')[-1]
            c = [r for r in rows if nrm(surname(r[1])).split(' ')[-1] == cg and inv.get(r[3]) == x.get('verso')]
            if len(c) == 1:
                x['fid'], x['club'] = c[0][0], inv.get(c[0][3])
                x.pop('nuovo', None)
    # stessa voce due volte (es. "Malen" e "Donyell Malen" dopo il cambio di listone): resta la più recente, con le fonti unite
    tieni = {}
    for x in sorted(RM, key=lambda x: x.get('iso') or ''):
        k = (x['fid'] if x.get('fid') is not None else nrm(str(x.get('chi') or '')).split(' ')[-1] + '|' + str(x.get('club')),
             nrm(str(x.get('verso') or '')))
        o = tieni.get(k)
        if o:
            f = [list(t) for t in dict.fromkeys(tuple(t) for t in (o.get('f') or []) + (x.get('f') or []))]
            for c in ('fanta', 'testo'):
                if not x.get(c) and o.get(c):
                    x[c] = o[c]
            if f:
                x['f'] = f
                res = mercato_stato_certo([tuple(t) for t in f])
                if res:
                    x['stato'], x['nf'] = res[0], res[1]
        tieni[k] = x
    if len(tieni) < len(RM):
        log('mercato: unite %d voci doppie' % (len(RM) - len(tieni)))
        RM[:] = [x for x in RM if any(x is v for v in tieni.values())]
    escl = {nrm(a) for a in (d.get('allenatori') or {}).values()}
    gruppi = {}
    cogn_l = {nrm(surname(r[1])).split(' ')[-1] for r in rows}
    fuori = {nrm(str(x.get('chi') or '')).split(' ')[-1] for x in RM if x.get('fid') is None and x.get('chi') and ',' not in x['chi']} - {''}
    for it in sorted({(x['t'], x['s'], x['d'], x.get('l', '')) for x in items}, key=lambda x: x[2]):
        res = mercato_assegna(it[0], rows, escl, fuori)
        if res:
            r, dest, st = res
            gruppi.setdefault((r[0], dest), []).append((it, r, st))
            continue
        rf = rientro_fuori(it[0], cogn_l, escl)
        if rf:  # rientro di un giocatore che non è ancora nel listone (es. dalla Serie B)
            nome, dest, st = rf
            gruppi.setdefault(('n:' + nrm(nome.split()[-1]), dest), []).append((it, [None, nome, None, None], st))
    nuove = 0
    lim_f = (now() - dt.timedelta(days=7)).isoformat(timespec='minutes')
    for (fid, dest), L2 in gruppi.items():
        it, r, _ = L2[-1]  # il titolo più recente
        chiave = lambda x: x.get('fid') if x.get('fid') is not None else 'n:' + nrm(str(x.get('chi') or '').split(' ')[-1])
        old = next((x for x in RM if chiave(x) == fid and x.get('auto') and x.get('verso') == dest), None)  # una voce per squadra interessata
        F = riclassifica((old or {}).get('f', [])) if old else []
        if old and not old.get('f'):
            F = [(old.get('sito', ''), old.get('testo', ''), old.get('stato'), old.get('iso', ''))]
        # il link (5° campo) serve al tasto "Fonti" della pagina (richiesta Jordi 28/12)
        F += [(x[0][1][:40], x[0][0][:120], x[2], x[0][2].isoformat(timespec='minutes'), x[0][3] or '') for x in L2]
        F = sorted({f[:2]: f for f in F if f[3] >= lim_f}.values(), key=lambda f: f[3])  # fonti degli ultimi 7 giorni
        # si tengono prima le fonti che confermano uno stato (non le voci): 8 al massimo
        tieni = {f[:2] for f in ([f for f in F if f[2] != 'voce'][-8:] + [f for f in F if f[2] == 'voce'])[:8]}
        F = [f for f in F if f[:2] in tieni]
        if not F:
            continue
        res = mercato_stato_certo(F)
        if not res:
            if old:
                RM.remove(old)
            continue
        st, nf, mostra = res
        it = next((x[0] for x in reversed(L2) if x[0][0][:120] == mostra[1] and x[0][1][:40] == mostra[0]), None)
        when = dt.datetime.fromisoformat(mostra[3])
        voce = {'chi': r[1], 'club': inv.get(r[3]), 'verso': dest, 'stato': st, 'testo': (it[0] if it else mostra[1])[:160],
                'fonte': it[3] if it else (old or {}).get('fonte', ''), 'sito': mostra[0][:40], 'data': when.strftime('%d/%m'),
                'iso': mostra[3], 'fid': fid if r[0] is not None else None, 'nf': nf, 'f': [list(f) for f in F], 'auto': True}
        if r[0] is None:
            voce['nuovo'] = True  # non ancora nel listone di Fantacalcio.it
        if old:
            if old == voce:
                continue
            RM.remove(old)
        RM.append(voce)
        nuove += 1
    log('mercato: %d titoli letti, %d voci nuove' % (len(items), nuove))
    if RM != (d.get('radiomercato') or []):
        d['radiomercato'] = RM
        return True, len(items)
    return False, len(items)


# ---------------------------------------------------------------- aggiornamento dati
def stato_da(g):
    """Probabili Fantacalcio.it -> (stato, p, frase breve) nel formato della pagina."""
    if g.get('flag') in ('out', 'squal'):
        return 'out', 0, ('Squalificato.' if g['flag'] == 'squal' else 'Infortunato' + (': ' + g['desc'] if g.get('desc') else '.'))[:160]
    pct = g.get('pct') or 0
    if g.get('bal') is not None and g.get('bal') < 100:
        st, p, fr = 'bal', min(90, round(g['bal'] * 0.9 + (100 - g['bal']) * 0.3)), 'Ballottaggio (%d%%).' % g['bal']
    elif g.get('lista') == 's':
        st, p, fr = 'tit', min(95, pct), 'Titolare nelle probabili (%d%%).' % pct  # stessa % delle altre squadre (lega.probabili)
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
    for p in d['giocatori'] + d.get('svincolati', []):  # anche gli svincolati: probabilità di oggi, non del giorno in cui sono stati scritti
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
    ind = sorted({nrm(surname(g['nome'])) + '|' + g['club'] for g in pr['giocatori'].values() if g.get('flag') in ('out', 'squal')})
    if pr['partite'] and ind != d.get('ind_prob'):
        d['ind_prob'] = ind  # indisponibili secondo le probabili: confermano infortuni e squalifiche delle notizie
        cambi += 1
    if 'lega' in d and lp != d['lega'].get('probabili'):
        d['lega']['probabili'] = lp
        d['lega']['probabili_fonte'] = 'Fantacalcio.it, robot ' + it_time(now())[:16].replace('T', ' ')
        cambi += 1
    if cambi and 'lega' in d:
        d['lega']['probabili_ts'] = now().isoformat(timespec='minutes')  # la pagina confronta le notizie con l'ora delle probabili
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
            f = prob_xi(d, s['nome'])  # Leghe non letto: formazione probabile, i punti sono una stima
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


def prob_xi(d, team):
    """Formazione probabile di una fantasquadra, come probXI della pagina: per ruolo i giocatori con più probabilità
    (titolari pieni, panchinari al 40%, dati out dalle notizie a zero, in dubbio a metà), modulo che somma di più.
    Serve quando Leghe non si può leggere: i punti che ne escono sono stime."""
    L = d.get('lega') or {}
    S = next((q for q in L.get('squadre', []) if q['nome'] == team), None)
    if not S:
        return None
    PR = L.get('probabili') or {}
    NI = d.get('news_inf') or {}
    KO = {}
    for m in d.get('partite', []):
        for c in (m['casa'], m['trasf']):
            KO[c] = parse_ko(m['ko'])
    ps = []
    for x in S['rosa']:
        q = (PR.get(str(x[3])) or PR.get(x[3]) or '') if len(x) > 3 else ''
        try:
            pc = float(q[1:]) if q else 0
        except ValueError:
            pc = 0
        nf = NI.get(nrm(surname(x[1])) + '|' + x[2]) or {}
        try:  # una notizia uscita dopo il calcio d'inizio non poteva cambiare la formazione
            if nf and x[2] in KO and dt.datetime.fromisoformat(nf['d']) > (KO[x[2]] if KO[x[2]].tzinfo else KO[x[2]].replace(tzinfo=dt.timezone(dt.timedelta(hours=1)))):
                nf = {}
        except (KeyError, ValueError, TypeError):
            pass
        if nf.get('k') == 'out':
            pc = 0
        sc = (pc if q[:1] == 's' else pc * 0.4) * (0.5 if nf.get('k') == 'dub' else 1)
        ps.append({'r': x[0], 'x': [x[0], x[1], x[2]], 'sc': sc})
    by = lambda r: sorted([p for p in ps if p['r'] == r], key=lambda p: -p['sc'])
    moduli = [m.strip() for m in str((d.get('regole') or {}).get('moduli') or '3-4-3, 3-5-2, 4-3-3, 4-4-2, 4-5-1, 5-3-2, 5-4-1').split(',')]
    best = None
    for m in moduli:
        dd, cc, aa = [int(v) for v in m.split('-')]
        t = by('P')[:1] + by('D')[:dd] + by('C')[:cc] + by('A')[:aa]
        sc = sum(p['sc'] for p in t)
        if best is None or sc > best[0]:
            best = (sc, t)
    tit = best[1]
    pan = sorted([p for p in ps if p not in tit], key=lambda p: ('PDCA'.index(p['r']), -p['sc']))[:12]
    return {'tit': [p['x'] for p in tit], 'pan': [p['x'] for p in pan], 'prob': True}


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


def ult5_da_fc(d, fc):
    """A giornata finita aggiunge l'ultima partita a "Ultime 5" (ult5) e ai voti (voti5) di rosa e svincolati, dai
    voti di Fantacalcio.it (live/gNN.json "fc"). T = titolare (T70 se uscito), E = entrato, S2 = fuori per
    infortunio, S3 = squalificato, S4 = non entrato. Così gol, presenze e forma non restano fermi."""
    if len(fc or {}) < 150 or (d.get('ult5_g') or 0) >= d['giornata']:
        return 0
    d['ult5_g'] = d['giornata']
    def tok(p):
        x = fc.get(p['club'] + '|' + pnrm(p['nome']))
        if not x:
            st = (p.get('stato') or '')
            n = (p.get('news') or '').lower()
            return ('S3' if 'squalific' in n else 'S2' if st == 'out' and 'infortun' in n else 'S4'), '-'
        b = x.get('b') or []
        t = 'E25' if 'entrato' in b else 'T70' if 'uscito' in b else 'T90'
        if x.get('sv') or x.get('v') is None:
            return t, '-'
        f = lambda v: ('%g' % v).replace('.', ',')
        return t, '%s/%s' % (f(x['v']), f(x['fv'] if x.get('fv') is not None else x['v']))
    n = 0
    G = d['giornata']
    for p in d.get('giocatori', []) + d.get('svincolati', []):
        t, v = tok(p)
        # titolarità (% delle giornate da titolare) e minuti della stagione: così non restano fermi
        if p.get('tit') is not None and G > 1:
            p['tit'] = round((p['tit'] * (G - 1) + (100 if t[0] == 'T' else 0)) / G)
        if p.get('min') is not None and t[0] in 'TE':
            p['min'] += int(t[1:])
        u = (p.get('ult5') or '').split()
        w = (p.get('voti5') or '').split()
        w += ['-'] * (len(u) - len(w))
        p['ult5'] = ' '.join((u + [t])[-5:])
        p['voti5'] = ' '.join((w + [v])[-5:])
        n += 1
    # stesse ultime 5 nelle schede dei giocatori delle altre fantasquadre (scambi, simulatori, confronti)
    S = (d.get('lega') or {}).get('schede') or {}
    NI = d.get('news_inf') or {}
    fatti = set()
    for sq in (d.get('lega') or {}).get('squadre', []):
        for e in sq.get('rosa', []):
            K = S.get(str(e[3])) if len(e) > 3 else None
            if not K or str(e[3]) in fatti:
                continue
            fatti.add(str(e[3]))
            ni = NI.get(nrm(surname(e[1])) + '|' + e[2]) or {}
            t, v = tok({'club': e[2], 'nome': e[1], 'stato': 'out' if ni.get('k') == 'out' else '', 'news': ni.get('t', '')})
            if t[0] == 'T' and K.get('tit') is not None:
                K['tit'] += 1  # partite da titolare
            u, w = (K.get('ult5') or '').split(), (K.get('voti5') or '').split()
            w += ['-'] * (len(u) - len(w))
            K['ult5'] = ' '.join((u + [t])[-5:])
            K['voti5'] = ' '.join((w + [v])[-5:])
    log('ultime 5 aggiornate per %d giocatori e %d schede' % (n, len(fatti)))
    return n


def schede_da_listone(d, L):
    """Schede dei giocatori della lega (lega.schede, per id Fantacalcio): media voto, fantamedia, quotazione, presenze,
    gol subiti, assist, cartellini e rigori parati presi dal listone a ogni lettura, invece di restare a quando
    sono state scritte. Descrizione e ultime 5 restano. Ritorna quante schede sono cambiate."""
    S = (d.get('lega') or {}).get('schede')
    rows = L.get('p') or []
    if S is None or not rows:
        return 0
    C = L.get('cols') or LISTONE_COLS
    ix = {k: C.index(k) for k in C}
    by = {str(r[ix['fid']]): r for r in rows}
    mappa = {'mv': 'mv', 'fm': 'fm', 'qa': 'qa', 'pv': 'pv', 'gs': 'gs', 'ass': 'ass', 'amm': 'amm', 'esp': 'esp', 'rp': 'rp'}
    n = 0
    for fid, k in S.items():
        r = by.get(str(fid))
        if not r:
            continue
        nuovo = {a: r[ix[b]] for a, b in mappa.items() if b in ix and r[ix[b]] is not None}
        nuovo['pg'] = nuovo.get('pv', k.get('pg'))
        if 'gol' in ix and r[ix['gol']] is not None:
            nuovo['gol'] = r[ix['gol']]
        if 'rigt' in ix and 'rig' in ix and r[ix['rigt']] is not None and r[ix['rig']] is not None:
            nuovo['rs'] = max(0, r[ix['rigt']] - r[ix['rig']])  # rigori sbagliati ("rig" della scheda è l'ordine dei rigoristi: non si tocca)
        if any(k.get(a) != v for a, v in nuovo.items()):
            k.update(nuovo)
            n += 1
    if n:
        (d.get('lega') or {})['schede_nota'] = 'Schede aggiornate dal listone di Fantacalcio.it (%s).' % (L.get('agg') or '')
    return n


def ko_prec(d):
    """{club: orario della sua partita nella giornata d} (in UTC), per sapere quali squalifiche sono già scontate."""
    out = {}
    for m in d.get('partite', []):
        if m.get('ko'):
            t = parse_ko(m['ko'])
            t = (t if t.tzinfo else t.replace(tzinfo=dt.timezone(dt.timedelta(hours=1)))).astimezone(dt.timezone.utc)
            for c in (m['casa'], m['trasf']):
                out[c] = t.isoformat(timespec='minutes')
    return out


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
    n['ko_prec'] = ko_prec(d)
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
                live0 = json.load(open(lp0, encoding='utf-8'))
                chiudi_giornata_lega(d, live0)
                try:
                    riepilogo.chiudi(d, live0, os.path.join(ROOT, 'index.html'), log)
                except Exception as e:
                    log('riepilogo di fine giornata non calcolato:', e)
                ult5_da_fc(d, live0.get('fc'))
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
    # allenatori: una volta ogni 12 ore (20 pagine), servono alle notifiche di espulsione delle app
    stato_p0 = os.path.join(SRC, 'data', 'robot_stato.json')
    st0 = json.load(open(stato_p0)) if os.path.exists(stato_p0) else {}
    # rose allineate al listone (club dopo i trasferimenti, statistiche di stagione) e colpi di mercato ogni 3 ore
    try:
        Lst = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
        sync_listone(d, Lst)
        schede_da_listone(d, Lst)
        if time.time() - st0.get('mercato', 0) > 3 * 3600:
            _, n_mk = mercato(d, Lst)
            if n_mk:
                d.setdefault('letture', {})['mercato'] = it_time(now())[:10]
            else:  # Google News non risponde: le voci vecchie scadono lo stesso
                d['radiomercato'] = mercato_scadute(list(d.get('radiomercato') or []))
            if n_mk and not PROVA:  # se Google News non risponde si riprova al giro dopo
                st0['mercato'] = int(time.time())
                json.dump(st0, open(stato_p0, 'w'))
    except Exception as e:
        log('mercato/listone non applicati:', e)
    # probabili dopo il listone: chi ha cambiato club prende le probabilità del club nuovo
    # letture riuscite (al giorno, per non cambiare i dati a ogni giro): la pagina avvisa solo se una fonte non risponde da giorni
    lett = d.setdefault('letture', {})
    oggi_l = it_time(now())[:10]
    if pr and pr['giornata'] == G:
        applica_probabili(d, pr, iniziate)
    if pr:
        lett['probabili'] = oggi_l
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
        ni, n_tit = notizie(d, prima=d.get('news_inf'))
        if n_tit:
            news_inf = ni
            lett['notizie'] = oggi_l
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
            lett['listone'] = oggi_l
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
    # calendario delle prossime 5 giornate di Serie A (colonna "Prossime 5" e calendario dei consigli)
    sp = d.setdefault('seriea_prossime', {})
    for n in range(G + 1, min(38, G + 5) + 1):
        if str(n) in sp:
            continue
        try:
            e_, _ = fc_calendario(n)
            cp = [[x['casa'], x['trasf']] for x in e_ if x.get('casa') and x.get('trasf')]
            if len(cp) >= 9:
                sp[str(n)] = cp
                log('calendario giornata %d aggiunto' % n)
        except Exception as e:
            log('calendario %d non letto:' % n, e)
            break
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
    # consigliata salvata nei 20' prima della prima partita (pagina non ancora bloccata: stessa scelta che vede l'utente),
    # o al più nelle prime 3 ore se il robot non è passato prima; dopo la pagina potrebbe già contenere notizie della giornata
    ko1 = min(parse_ko(m['ko']) for m in d['partite']) if d.get('partite') else None
    if ko1 and (d.get('consigliata') or {}).get('g') != G and now() - dt.timedelta(hours=3) < ko1 <= now() + dt.timedelta(minutes=20):
        try:
            riepilogo.snapshot(d, os.path.join(ROOT, 'index.html'), log)
        except Exception as e:
            log('consigliata non salvata:', e)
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
            elif s and not sv0.get('letta'):
                # stessa formazione della copiata ma letta davvero da Leghe: va segnata come letta
                sv0['letta'] = it_time(now())
                d['salvata'] = sv0
                live['salvata'] = sv0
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
    # pagina cambiata (template/ctx/build pubblicati da un thread): si ricostruisce e firma subito, senza aspettare i dati
    import hashlib
    tpl_h = hash_sorgenti()
    ricostruisci = nuovo or st.get('tpl') != tpl_h or (dati_cambiati and time.time() - ultima > 55 * 60) or st.get('in_sospeso') and time.time() - ultima > 55 * 60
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
        st = {'build': int(time.time()), 'giornata': G, 'allenatori': st.get('allenatori', 0), 'listone': st.get('listone', 0), 'mercato': st.get('mercato', 0), 'tpl': tpl_h, **({'leghe_prova': st['leghe_prova']} if st.get('leghe_prova') else {})}
    elif dati_cambiati:
        st['in_sospeso'] = True
    if ricostruisci or dati_cambiati:
        json.dump(st, open(stato_p, 'w'))
    if ricostruisci or live_cambiato or nuovo:
        subprocess.run([sys.executable, os.path.join(ROOT, 'robot', 'sign_manifest.py'), ROOT], check=True)


# ---------------------------------------------------------------- versione senza Fantacalcio.it (dal 23/12/2026)
# Togli dai dati della giornata tutto ciò che veniva da Fantacalcio.it/Leghe (archiviato nei file di progetto, non nella repo).
VIA_FC = ('lega', 'squadra', 'salvata', 'giocatori', 'live', 'crediti', 'rosa_qa', 'svincolati', 'rimborso', 'budget_asta',
          'piano_asta', 'ult5_nota', 'mercato_date', 'regole', 'storico', 'ult5_g', 'ind_prob', 'consigliata', 'riepilogo',
          'fcSeason', 'stimate', 'fc', 'fonti')


def giornata_attuale(P):
    """Prima giornata con partite non finite (dati statistiche: {g: [[casa, trasf, ko UTC, stato, ris, id]]})."""
    # una partita senza risultato conta come giocata 3 ore dopo il via: una fonte lenta a dare i risultati
    # (openfootball) non deve tenere ferma la giornata
    adesso = now().strftime('%Y-%m-%dT%H:%M')
    tardi = lambda m: bool(m[2]) and (dt.datetime.strptime(m[2][:16], '%Y-%m-%dT%H:%M') + dt.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M') < adesso
    gs = sorted(int(g) for g in P)
    for g in gs:
        if any(m[3] != 'fin' and not tardi(m) for m in P[str(g)]):
            return g
    return gs[-1] if gs else None


def utc_it(s):
    return it_time(dt.datetime.fromisoformat(s.replace('Z', '+00:00')).replace(tzinfo=dt.timezone.utc) if len(s) <= 16 else dt.datetime.fromisoformat(s))


def partite_da_stat(L):
    from statistiche import SIGLE
    sg = lambda c: SIGLE.get(c, c[:3].upper())
    return [{'id': '%s-%s' % (sg(m[0]), sg(m[1])), 'casa': m[0], 'trasf': m[1], 'ko': utc_it(m[2])} for m in L]


def main_stat():
    import statistiche
    files = sorted(glob.glob(os.path.join(SRC, 'data', 'g[0-9]*.json')), key=lambda f: int(re.findall(r'\d+', os.path.basename(f))[0]))
    path = files[-1]
    d = json.load(open(path, encoding='utf-8'))
    prima = json.dumps(d, sort_keys=True, ensure_ascii=False)
    for k in VIA_FC:
        d.pop(k, None)
    sp_ = os.path.join(SRC, 'data', 'statistiche.json')
    stato_p = os.path.join(SRC, 'data', 'robot_stato.json')
    st0 = json.load(open(stato_p)) if os.path.exists(stato_p) else {}
    S = None
    try:
        S = statistiche.aggiorna(sp_, log) if not PROVA else None
    except Exception as e:
        log('statistiche non lette:', type(e).__name__, str(e)[:160])
    if S is None and os.path.exists(sp_):
        S = json.load(open(sp_, encoding='utf-8'))
    nuovo = False
    G = d['giornata']
    lett = d.setdefault('letture', {})
    for k in ('probabili', 'listone'):
        lett.pop(k, None)
    oggi_l = it_time(now())[:10]
    form = None
    if S and S.get('partite'):
        lett['statistiche'] = (S.get('agg') or '')[:10] or oggi_l
        Gs = giornata_attuale(S['partite'])
        if Gs and Gs > G:
            # giornata nuova: quella vecchia resta com'è, con i risultati finali
            d.setdefault('risultati', {}).update({m['id']: r for m, r in ((m, next((x[4] for x in S['partite'].get(str(G), []) if x[0] == m['casa'] and x[1] == m['trasf']), None)) for m in d['partite']) if r})
            if not PROVA:
                json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            d = {k: v for k, v in d.items() if k not in ('risultati', 'highlights')}
            d['ko_prec'] = ko_prec(d)
            d['giornata'], G, nuovo, prima = Gs, Gs, True, ''
            path = os.path.join(SRC, 'data', 'g%d.json' % G)
            log('nuova giornata', G)
        L = S['partite'].get(str(G)) or []
        if L:
            d['partite'] = partite_da_stat(L)
            d['risultati'] = {m['id']: x[4] for m, x in zip(d['partite'], L) if x[3] == 'fin' and x[4]}
        d['seriea_prossime'] = {str(n): [[m[0], m[1]] for m in S['partite'][str(n)]] for n in range(G + 1, min(38, G + 5) + 1) if str(n) in S['partite']}
        if S.get('classifica'):
            d['classifica'] = S['classifica']
        if S.get('allenatori'):
            d['allenatori'] = dict(d.get('allenatori') or {}, **S['allenatori'])
        # formazioni ufficiali: escono ~40' prima del via; si leggono da 60' prima fino a fine partita, una volta per partita
        if statistiche.chiave() and not PROVA:
            F = S.setdefault('form', {})
            api = statistiche.Api(statistiche.chiave(), log)
            for x in L:
                if x[5] is None or not x[2]:
                    continue
                ko = dt.datetime.fromisoformat(x[2]).replace(tzinfo=dt.timezone.utc)
                if str(x[5]) not in F and ko - dt.timedelta(minutes=60) <= now() <= ko + dt.timedelta(hours=3):
                    try:
                        fo = statistiche.leggi_formazioni(api, x[5])
                        if fo:
                            F[str(x[5])] = fo
                    except Exception as e:
                        log('formazione %s non letta: %s' % (x[5], e))
            json.dump(S, open(sp_, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            form = {}
            for x in L:
                if str(x[5]) in (S.get('form') or {}):
                    for c in x[:2]:
                        form[c] = S['form'][str(x[5])]
        # listone della pagina: solo dati elaborati da noi (punti, probabilità), mai le risposte grezze dell'API
        lp_ = os.path.join(SRC, 'data', 'seriea_giocatori.json')
        vecchio = json.load(open(lp_, encoding='utf-8')) if os.path.exists(lp_) else {}
        nuovo_l = statistiche.per_pagina(S, form)
        nuovo_l['nx'], nuovo_l['ni'], nuovo_l['pa'] = sorted(nc_escl()), sorted(INIZIO), sorted(statistiche.PARTICELLE)  # la pagina controlla i nomi propri come il robot
        # ruoli da controllare (colonna 'ri'): football-data e Wikidata non d'accordo; l'utente li cambia nella rosa
        try:
            import ruoli
            rc_ = os.path.join(SRC, 'data', 'ruoli_wd.json')
            cache_r = ruoli.aggiorna(rc_, nuovo_l['p'], S.get('prof'), st0, log) if not PROVA else (
                json.load(open(rc_, encoding='utf-8')) if os.path.exists(rc_) else {})
            ruoli.segna(nuovo_l, cache_r)
        except Exception as e:
            log('ruoli non controllati:', type(e).__name__, str(e)[:120])
        listone_cambiato = {k: nuovo_l.get(k) for k in ('p', 'x')} != {k: vecchio.get(k) for k in ('p', 'x')}
        if listone_cambiato and not PROVA:
            json.dump(nuovo_l, open(lp_, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    else:
        log('nessuna statistica: calendario e giocatori restano quelli di prima')
        listone_cambiato = False
    Lst = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
    if 'x' not in Lst:  # listone vecchio di Fantacalcio.it: non si usa più
        Lst = {'cols': [], 'p': []}
    # notizie su infortuni e squalifiche per tutti i giocatori della Serie A (ognuno sceglie i suoi), da Google News
    news_inf = None
    try:
        ni, n_tit = notizie(d, prima=d.get('news_inf'), tutti=Lst)
        if n_tit:
            news_inf = ni
            lett['notizie'] = oggi_l
            d['news_inf'] = ni
    except Exception as e:
        log('notizie non lette:', e)
    try:
        if Lst['p'] and time.time() - st0.get('mercato', 0) > 3 * 3600:
            _, n_mk = mercato(d, Lst)
            if n_mk:
                lett['mercato'] = oggi_l
                st0['mercato'] = int(time.time())
            else:
                d['radiomercato'] = mercato_scadute(list(d.get('radiomercato') or []))
    except Exception as e:
        log('mercato non letto:', e)
    # profilo dei giocatori del Radiomercato (età, tipo di giocatore, premi): football-data + Wikidata (CC0)
    try:
        import profili
        if not PROVA:
            profili.aggiorna(d, Lst, S, log)
    except Exception as e:
        log('profili non letti:', e)
    lp = os.path.join(ROOT, 'live', 'g%d.json' % G)
    live = json.load(open(lp, encoding='utf-8')) if os.path.exists(lp) and not nuovo else {'giornata': G, 'risultati': {}}
    for k in ('fc', 'lega', 'salvata'):
        live.pop(k, None)
    live_prima = json.dumps(live, sort_keys=True)
    ris = d.get('risultati') or {}
    live.setdefault('risultati', {}).update(ris)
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
    import hashlib
    tpl_h = hash_sorgenti()
    ultima = st0.get('build', 0)
    ricostruisci = nuovo or st0.get('tpl') != tpl_h or (dati_cambiati and time.time() - ultima > 55 * 60) or st0.get('in_sospeso') and time.time() - ultima > 55 * 60
    log('dati cambiati:', dati_cambiati, '| live cambiato:', live_cambiato, '| ricostruisco pagina:', bool(ricostruisci))
    if PROVA:
        return d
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
        st0.update({'build': int(time.time()), 'giornata': G, 'tpl': tpl_h, 'in_sospeso': False})
    elif dati_cambiati:
        st0['in_sospeso'] = True
    json.dump(st0, open(stato_p, 'w'))
    if ricostruisci or live_cambiato or nuovo:
        subprocess.run([sys.executable, os.path.join(ROOT, 'robot', 'sign_manifest.py'), ROOT], check=True)
    return d


if __name__ == '__main__':
    main_stat() if FC_STOP else main()
