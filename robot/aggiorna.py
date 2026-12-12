"""Robot dati FantaAI: aggiorna da solo la giornata senza login.

Gira su GitHub Actions (vedi .github/workflows/aggiorna-dati.yml) dalla radice della repo:
    python robot/aggiorna.py            # aggiorna, ricostruisce, firma
    python robot/aggiorna.py --prova    # mostra cosa cambierebbe, non scrive niente

Fonti (tutte pubbliche, senza account):
  - Fantacalcio.it probabili formazioni: giornata in corso, titolari/panchina/ballottaggi/infortunati con %
  - Fantacalcio.it calendario: orari, risultati finali, classifica Serie A (ESPN come riserva)
  - YouTube (feed RSS del canale ufficiale Serie A): highlights delle partite finite, SOLO Shorts
Leghe Fantacalcio NON viene letto: formazioni salvate e voti delle squadre della lega restano manuali.

Cosa scrive:
  - src/data/gNN.json  (giornata, partite, probabilità dei tuoi giocatori, lega.probabili, classifica)
  - live/gNN.json      (risultati finali e highlights: file piccolo, aggiornato a ogni giro)
  - index.html + app.json (solo se cambiano i dati della giornata, al massimo una volta ogni ora,
                           subito se inizia una nuova giornata)
  - manifest.json + manifest.sig (firma con la chiave nel segreto MANIFEST_KEY)
Ogni passo è protetto: se una fonte non risponde o cambia forma, quella parte viene saltata e il resto va avanti.
"""
import copy, datetime as dt, glob, json, os, re, subprocess, sys, time, unicodedata, urllib.error, urllib.request
import xml.etree.ElementTree as ET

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
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(v):
    """Uno Short ha il link /shorts/ nel feed; in dubbio: /shorts/<id> risponde 200, un video normale rimanda a /watch."""
    if '/shorts/' in v.get('href', ''):
        return True
    try:
        op = urllib.request.build_opener(_NoRedirect)
        r = op.open(urllib.request.Request('https://www.youtube.com/shorts/' + v['yt'], headers=UA), timeout=15)
        return r.status == 200
    except urllib.error.HTTPError as e:
        if os.environ.get('DEBUG_YT'):
            log('  shorts check', v['yt'], e.code, e.headers.get('Location', ''))
        return False
    except Exception as e:
        if os.environ.get('DEBUG_YT'):
            log('  shorts check', v['yt'], e)
        return False


def highlights(partite, gia):
    """Cerca nel feed del canale ufficiale Serie A uno Short con i nomi delle due squadre (solo Shorts, scelta di Jordi)."""
    cid = os.environ.get('YT_CHANNEL_ID', '') or 'UCBJeMCIeLQos7wacox4hmLQ'  # canale ufficiale "Serie A" (@SerieA)
    if not cid:
        for handle in ('@SerieA', '@seriea'):
            try:
                m = re.search(r'rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"', get('https://www.youtube.com/' + handle))
                if m:
                    cid = m.group(1)
                    break
            except Exception:
                pass
    if not cid:
        log('highlights: canale non trovato')
        return {}
    root = ET.fromstring(get('https://www.youtube.com/feeds/videos.xml?channel_id=' + cid))
    ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015', 'media': 'http://search.yahoo.com/mrss/'}
    vids = []
    for e in root.findall('a:entry', ns):
        ln = e.find('a:link', ns)
        vids.append({'yt': e.findtext('yt:videoId', '', ns), 't': e.findtext('a:title', '', ns),
                     'c': e.findtext('a:author/a:name', '', ns), 'p': e.findtext('a:published', '', ns),
                     'href': ln.get('href', '') if ln is not None else ''})
    tot = len(vids)
    if '--debug-yt' in sys.argv or os.environ.get('DEBUG_YT'):
        for v in vids[:6]:
            log('  yt:', v['t'][:70], '|', v['href'], '|', is_short(v))
    recenti = now() - dt.timedelta(days=3)
    vids = [v for v in vids if v['yt'] and v['p'] and parse_ko(v['p']) > recenti and is_short(v)]  # Jordi: solo gli Shorts
    log('highlights: canale %s, %d video nel feed, %d Shorts, esempio: %s' % (cid, tot, len(vids), (vids or [{}])[0].get('t', '')))
    # Gli Shorts ufficiali sono di solito un gol o un'azione: "ZACCAGNI's outrageous BACKHEEL goal".
    # Li abbiniamo alla partita se nel titolo c'è una delle due squadre o il cognome di un loro giocatore,
    # e se sono usciti dopo il calcio d'inizio (entro 2 giorni). Si tiene il più recente.
    nomi = {}
    try:
        sg = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
        cols = sg['cols']
        for r in sg['p']:
            x = dict(zip(cols, r))
            sur = nrm(re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', x['nome']))
            if len(sur) >= 4:
                nomi.setdefault(x['sq'].upper(), set()).add(sur)
    except Exception:
        pass
    out = {}
    for m in partite:
        if m['id'] in gia:
            continue
        ko = parse_ko(m['ko'])
        chiavi = {m['casa'], m['trasf']} | nomi.get(m['casa'][:3].upper(), set()) | nomi.get(m['trasf'][:3].upper(), set())
        best = None
        for v in vids:
            if not v['p']:
                continue
            pub = parse_ko(v['p'])
            if not (ko < pub < ko + dt.timedelta(days=2)):
                continue
            T = ' ' + nrm(v['t']) + ' '
            if any(' ' + k + ' ' in T for k in chiavi) and (best is None or pub > parse_ko(best['p'])):
                best = v
        if best:
            out[m['id']] = {'yt': best['yt'], 't': best['t'], 'c': best['c'], 'short': True}
    log('highlights: %d nuovi' % len(out))
    return out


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
        if g['match'] in iniziate or g['match'] not in ok_match:
            continue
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
    try:
        fin = [m for m in d['partite'] if m['id'] in ris]
        hl = highlights(fin, live.get('highlights', {})) if fin else {}
        if hl:
            live.setdefault('highlights', {}).update(hl)
    except Exception as e:
        log('highlights non letti:', e)
    live_cambiato = json.dumps(live, sort_keys=True) != live_prima

    dati_cambiati = json.dumps(d, sort_keys=True, ensure_ascii=False) != prima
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
        st = {'build': int(time.time()), 'giornata': G}
    elif dati_cambiati:
        st['in_sospeso'] = True
    if ricostruisci or dati_cambiati:
        json.dump(st, open(stato_p, 'w'))
    if ricostruisci or live_cambiato or nuovo:
        subprocess.run([sys.executable, os.path.join(ROOT, 'robot', 'sign_manifest.py'), ROOT], check=True)


if __name__ == '__main__':
    main()
