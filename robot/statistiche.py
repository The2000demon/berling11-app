"""Statistiche vere della Serie A da API-Football (api-sports.io), al posto dei dati di Fantacalcio.it.

Termini API-Football: si possono usare i dati in app e siti (anche giochi di fantacalcio), non si possono
rivendere i dati grezzi. La chiave sta solo nel segreto GitHub APIFOOTBALL_KEY: mai nel codice o nella pagina
(la repo è pubblica). La pagina riceve solo numeri già elaborati dal robot.

Cosa produce (src/data/statistiche.json):
  stagione, agg, fonte
  cols / p   una riga per giocatore della rosa attuale di ogni club (statistiche di stagione)
  u5         {id: ultime partite del suo club, più recente prima: [giornata, minuti, titolare, gol, assist, amm, esp, rating, gol subiti]}
  partite    {giornata: [[casa, trasf, ko UTC, stato, "gol casa-gol trasf"|null, id partita]]}
  classifica club in ordine
  infortuni  {id: [tipo, motivo]}  ("Missing Fixture" = fuori, "Questionable" = in dubbio)
  allenatori {club: cognome}
Richieste: ~45 a giro completo (giocatori a pagine da 20), poi solo partite nuove. Il piano Pro ne permette 7.500 al giorno.
"""
import datetime as dt, json, os, re, time, unicodedata, urllib.parse, urllib.request

BASE = 'https://v3.football.api-sports.io'
LEGA = 135  # Serie A
RUOLO = {'Goalkeeper': 'P', 'Defender': 'D', 'Midfielder': 'C', 'Attacker': 'A', 'G': 'P', 'D': 'D', 'M': 'C', 'F': 'A'}
COLS = ['id', 'nome', 'r', 'club', 'pres', 'tit', 'min', 'gol', 'ass', 'amm', 'esp', 'gs', 'rigS', 'rigM', 'rigP', 'rat', 'tiri', 'eta']


def chiave():
    return os.environ.get('APIFOOTBALL_KEY', '').strip() or None


# lettere che la scomposizione Unicode non trasforma (Højlund, Yıldız, Łukasz): come LAT della pagina
LETTERE = str.maketrans({'ø': 'o', 'Ø': 'O', 'ı': 'i', 'ł': 'l', 'Ł': 'L', 'đ': 'd', 'Đ': 'D', 'ð': 'd', 'Ð': 'D', 'æ': 'ae', 'Æ': 'Ae',
                         'œ': 'oe', 'Œ': 'Oe', 'ß': 'ss', 'þ': 'th', 'Þ': 'Th'})


def nrm(s):
    s = unicodedata.normalize('NFKD', (s or '').translate(LETTERE)).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


CLUB_NOMI = {'ac milan': 'milan', 'as roma': 'roma', 'ss lazio': 'lazio', 'hellas verona': 'verona', 'inter': 'inter',
             'internazionale': 'inter', 'ssc napoli': 'napoli', 'juventus': 'juventus', 'atalanta': 'atalanta'}


def club_key(nome):
    s = nrm(nome)
    if s in CLUB_NOMI:
        return CLUB_NOMI[s]
    for w in s.split():
        if w in ('fc', 'ac', 'acf', 'as', 'ss', 'ssc', 'ssd', 'us', 'uc', 'sc', 'cfc', 'calcio', 'bc') or w.isdigit():
            continue
        return {'hellas': 'verona', 'internazionale': 'inter'}.get(w, w)
    return s


class Api:
    def __init__(self, key, log=print, pausa=0.25):
        self.key, self.log, self.pausa, self.n = key, log, pausa, 0

    def get(self, path, **q):
        url = BASE + path + ('?' + urllib.parse.urlencode(q) if q else '')
        req = urllib.request.Request(url, headers={'x-apisports-key': self.key, 'Accept': 'application/json'})
        for tent in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    j = json.loads(r.read().decode('utf-8'))
                self.n += 1
                err = j.get('errors')
                if err and (not isinstance(err, list) or err):
                    if 'rateLimit' in str(err) and tent < 2:
                        time.sleep(7)
                        continue
                    raise RuntimeError('API-Football %s: %s' % (path, str(err)[:200]))
                time.sleep(self.pausa)
                return j
            except (urllib.error.URLError, TimeoutError) as e:
                if tent == 2:
                    raise
                time.sleep(3)

    def tutte(self, path, **q):
        out, page = [], 1
        while True:
            j = self.get(path, page=page, **q)
            out += j.get('response') or []
            tot = (j.get('paging') or {}).get('total') or 1
            if page >= tot:
                return out
            page += 1


def giornata_di(round_):
    m = re.search(r'(\d+)\s*$', round_ or '')
    return int(m.group(1)) if m else None


def stagione_da(oggi=None):
    oggi = oggi or dt.datetime.now(dt.timezone.utc)
    return oggi.year if oggi.month >= 7 else oggi.year - 1


FINITE = {'FT', 'AET', 'PEN', 'AWD', 'WO'}
IN_CORSO = {'1H', 'HT', '2H', 'ET', 'BT', 'P', 'SUSP', 'INT', 'LIVE'}


def leggi_partite(api, stag):
    """Tutto il calendario della stagione con orari UTC, stato e risultato."""
    P, team = {}, {}
    for x in api.get('/fixtures', league=LEGA, season=stag).get('response') or []:
        f, t, g = x['fixture'], x['teams'], x['goals']
        gi = giornata_di((x.get('league') or {}).get('round'))
        if not gi:
            continue
        c, tr = club_key(t['home']['name']), club_key(t['away']['name'])
        team[t['home']['id']], team[t['away']['id']] = c, tr
        st = (f.get('status') or {}).get('short') or 'NS'
        ris = '%d-%d' % (g['home'], g['away']) if g.get('home') is not None and st in FINITE | IN_CORSO else None
        P.setdefault(str(gi), []).append([c, tr, (f.get('date') or '')[:16], 'fin' if st in FINITE else 'live' if st in IN_CORSO else 'pre', ris, f['id']])
    for v in P.values():
        v.sort(key=lambda m: m[2])
    return P, team


def leggi_classifica(api, stag):
    r = api.get('/standings', league=LEGA, season=stag).get('response') or []
    try:
        rows = r[0]['league']['standings'][0]
    except (IndexError, KeyError):
        return []
    return [club_key(x['team']['name']) for x in sorted(rows, key=lambda x: x['rank'])]


def _n(x):
    try:
        return int(x or 0)
    except (TypeError, ValueError):
        return 0


def leggi_giocatori(api, stag, team):
    """Statistiche di stagione di tutti i giocatori della Serie A (solo il club in cui giocano ora)."""
    righe = {}
    for x in api.tutte('/players', league=LEGA, season=stag):
        pl, S = x['player'], [s for s in x.get('statistics') or [] if (s.get('league') or {}).get('id') == LEGA]
        if not S:
            continue
        s = S[-1]  # se ha cambiato club a gennaio, l'ultima voce è il club attuale
        tid = (s.get('team') or {}).get('id')
        gm, gl, cd, pe, sh = s.get('games') or {}, s.get('goals') or {}, s.get('cards') or {}, s.get('penalty') or {}, s.get('shots') or {}
        tot = lambda k, kk: sum(_n((z.get(k) or {}).get(kk)) for z in S)
        r = RUOLO.get(gm.get('position') or '', 'C')
        rat = [float(z['games']['rating']) for z in S if (z.get('games') or {}).get('rating')]
        righe[pl['id']] = [pl['id'], pl.get('name') or '', r, team.get(tid) or club_key((s.get('team') or {}).get('name')),
                           tot('games', 'appearences'), tot('games', 'lineups'), tot('games', 'minutes'),
                           tot('goals', 'total'), tot('goals', 'assists'), tot('cards', 'yellow'), tot('cards', 'red'),
                           tot('goals', 'conceded') if r == 'P' else 0, tot('penalty', 'scored'), tot('penalty', 'missed'),
                           tot('penalty', 'saved') if r == 'P' else 0, round(sum(rat) / len(rat), 2) if rat else None,
                           tot('shots', 'total'), pl.get('age')]
    return righe


def leggi_partita(api, fid, team):
    """Statistiche di ogni giocatore in una partita finita: {id: [minuti, titolare, gol, assist, amm, esp, rating, gol subiti]}."""
    out = {}
    for t in api.get('/fixtures/players', fixture=fid).get('response') or []:
        for x in t.get('players') or []:
            s = (x.get('statistics') or [{}])[0]
            gm, gl, cd = s.get('games') or {}, s.get('goals') or {}, s.get('cards') or {}
            mi = _n(gm.get('minutes'))
            if not mi:
                continue
            rat = gm.get('rating')
            out[str(x['player']['id'])] = [mi, 0 if gm.get('substitute') else 1, _n(gl.get('total')), _n(gl.get('assists')),
                                          _n(cd.get('yellow')), _n(cd.get('red')), float(rat) if rat else None,
                                          _n(gl.get('conceded')) if gm.get('position') == 'G' else None]
    return out


def leggi_infortuni(api, stag, oggi=None):
    """Indisponibili annunciati per le prossime partite: {id: [tipo, motivo]}; tipo 'out' (Missing Fixture) o 'dub' (Questionable)."""
    oggi = oggi or dt.datetime.now(dt.timezone.utc)
    out = {}
    for x in api.get('/injuries', league=LEGA, season=stag).get('response') or []:
        d = ((x.get('fixture') or {}).get('date') or '')[:10]
        if d and d < oggi.strftime('%Y-%m-%d'):
            continue
        pl = x.get('player') or {}
        k = 'out' if (pl.get('type') or '').lower().startswith('missing') else 'dub'
        prev = out.get(pl.get('id'))
        if not prev or (k == 'out' and prev[0] != 'out'):
            out[pl.get('id')] = [k, pl.get('reason') or '']
    return out


def leggi_formazioni(api, fid):
    """Formazioni ufficiali (escono circa 40' prima): {id: 'tit'|'pan'}."""
    out = {}
    for t in api.get('/fixtures/lineups', fixture=fid).get('response') or []:
        for k, lab in (('startXI', 'tit'), ('substitutes', 'pan')):
            for x in t.get(k) or []:
                out[str(x['player']['id'])] = lab
    return out


def leggi_allenatori(api, team):
    out = {}
    for tid, c in team.items():
        r = api.get('/coachs', team=tid).get('response') or []
        cur = [x for x in r if any((cr.get('team') or {}).get('id') == tid and not cr.get('end') for cr in x.get('career') or [])]
        if cur:
            out[c] = (cur[0].get('lastname') or cur[0].get('name') or '').split(' ')[-1]
    return out


def aggiorna(path, log=print, api=None, oggi=None, fd=None, get=None):
    """Aggiorna src/data/statistiche.json unendo più fonti (vedi fonti.py). Funziona anche senza API-Football:
    calendario e risultati da football-data.org e openfootball, rose da football-data.org.
    Le partite finite di API-Football si leggono una volta sola (cache 'pf')."""
    try:
        import fonti
    except ImportError:  # pragma: no cover
        from robot import fonti
    key = chiave()
    api = api or (Api(key, log) if key else None)
    fkey = fonti.fd_chiave()
    fd = fd or (fonti.FD(fkey) if fkey else None)
    oggi = oggi or dt.datetime.now(dt.timezone.utc)
    S = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
    stag = stagione_da(oggi)
    if S.get('stagione') != stag:
        S = {'stagione': stag}
    cal, team = [], {}
    if api:
        try:
            P_af, team = leggi_partite(api, stag)
            cal.append(('API-Football', P_af))
        except Exception as e:
            log('API-Football calendario non letto:', e)
    if fd:
        try:
            cal.append(('football-data.org', fonti.fd_partite(fd, stag)))
        except Exception as e:
            log('football-data.org calendario non letto:', e)
    try:
        cal.append(('openfootball', fonti.openfootball_partite(stag, log, **({'get': get} if get else {}))))
    except Exception as e:
        log('openfootball non letto:', e)
    if not cal:
        log('statistiche: nessuna fonte raggiungibile, tengo i dati di prima')
        return S or None
    P, dis, usate = fonti.unisci_partite(cal, log)
    S['partite'] = P
    # classifica dai risultati solo se ci sono tutti quelli delle partite già giocate (openfootball è in ritardo):
    # altrimenti resta quella di prima
    adesso = oggi.strftime('%Y-%m-%dT%H:%M')
    giocate = [m for L in P.values() for m in L if m[2] and m[2] < adesso and m[3] != 'live']
    mancano = [m for m in giocate if not (m[3] == 'fin' and m[4]) and m[2] < (oggi - dt.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M')]
    if not mancano:
        S['classifica'] = fonti.classifica(P)
    else:
        log('classifica non ricalcolata: mancano %d risultati' % len(mancano))
    pf = S.setdefault('pf', {})
    nuove = 0
    if api:
        for g, L in P.items():
            for m in L:
                if m[3] == 'fin' and m[5] is not None and str(m[5]) not in pf:
                    try:
                        pf[str(m[5])] = leggi_partita(api, m[5], team)
                        nuove += 1
                    except Exception as e:
                        log('partita %s non letta:' % m[5], e)
    # stagione: dopo partite nuove o almeno ogni 12 ore (trasferimenti, ruoli)
    if api and (nuove or not S.get('p') or S.get('p_da') != 'API-Football' or time.time() - S.get('t_gioc', 0) > 12 * 3600):
        try:
            G = leggi_giocatori(api, stag, team)
            if G:
                S['cols'], S['p'], S['t_gioc'], S['p_da'] = COLS, sorted(G.values(), key=lambda r: (r[3], 'PDCA'.index(r[2]), r[1])), int(time.time()), 'API-Football'
        except Exception as e:
            log('API-Football giocatori non letti:', e)
    marc = {}
    if fd:
        try:
            marc = fonti.fd_marcatori(fd, stag)
        except Exception as e:
            log('football-data.org marcatori non letti:', e)
        # senza API-Football: rose da football-data.org, con gol/assist/rigori dei marcatori
        if S.get('p_da') != 'API-Football' and (not S.get('p') or S.get('marc_v') != 4 or time.time() - S.get('t_gioc', 0) > 12 * 3600):
            try:
                R = fonti.fd_rose(fd, stag)
                rows, prof = [], {}
                # elenco marcatori "completo" solo se non è pieno e i suoi gol coprono quasi tutti quelli delle partite finite
                # (autogol a parte): altrimenti chi manca ha gol sconosciuti, non 0 (474 su 498: mancavano Carlos Augusto, Éderson...)
                tot = sum(sum(int(x) for x in m[4].split('-')) for L in (S.get('partite') or {}).values() for m in L
                          if m[3] == 'fin' and m[4] and re.match(r'^\d+-\d+$', m[4]))
                somma = sum(v['gol'] for k, v in marc.items() if isinstance(k, str) and k.startswith('id:'))
                completo_m = bool(marc) and '_min' not in marc and tot > 0 and somma >= .97 * tot
                log('marcatori: %d gol in elenco su %d nelle partite finite (%s)' % (somma, tot, 'completo' if completo_m else 'non completo: chi manca ha gol sconosciuti'))
                for pid, (i_, nome, r, c, eta, *pr) in R.items():
                    if any(pr):
                        prof[str(pid)] = pr  # [nascita, posizione, nazionalità] per il profilo (profili.py)
                    per_id = any(isinstance(k, str) and k.startswith('id:') for k in marc)
                    # per id; per cognome solo se la fonte non dà gli id (Josep Martinez non prende i gol di Lautaro Martínez)
                    mk = marc.get('id:%d' % pid) if per_id else marc.get((c, fonti.cognome(nome)))
                    if mk:
                        rows.append([pid, nome, r, c, mk.get('pres', 0), 0, 0, mk.get('gol', 0), mk.get('ass', 0), 0, 0, 0, mk.get('rig', 0), 0, 0, None, 0, eta])
                    else:  # non tra i marcatori: se l'elenco è completo (non pieno) 0 gol; assist e presenze sconosciuti (None)
                        z = 0 if completo_m else None
                        rows.append([pid, nome, r, c, None, 0, 0, z, None, 0, 0, 0, z, 0, 0, None, 0, eta])
                if rows:
                    S['cols'], S['p'], S['t_gioc'], S['p_da'] = COLS, sorted(rows, key=lambda r: (r[3], 'PDCA'.index(r[2]), r[1])), int(time.time()), 'football-data.org'
                    S['prof'] = prof
                    S['marc_min'], S['marc_v'] = marc.get('_min'), 4  # marc_v: cambia quando cambia come si leggono i marcatori
            except Exception as e:
                log('football-data.org rose non lette:', e)
    if marc and S.get('p_da') == 'API-Football':
        dis += fonti.confronta_gol(S['p'], marc, log)
        if 'football-data.org' not in usate:
            usate.append('football-data.org')
    # ultime 5 partite del club di ogni giocatore (anche quelle in cui non ha giocato: conta per la titolarità)
    club_fix = {}
    for g, L in sorted(P.items(), key=lambda x: -int(x[0])):
        for m in L:
            if m[3] == 'fin' and m[5] is not None:
                for c in m[:2]:
                    if len(club_fix.setdefault(c, [])) < 5:
                        club_fix[c].append((int(g), str(m[5])))
    u5 = {}
    for r in S.get('p') or []:
        u5[str(r[0])] = [[g] + (pf.get(f, {}).get(str(r[0])) or [0, 0, 0, 0, 0, 0, None, None]) for g, f in club_fix.get(r[3], [])]
    S['u5'] = u5
    if api:
        try:
            S['infortuni'] = leggi_infortuni(api, stag, oggi)
        except Exception as e:
            log('infortuni non letti:', e)
        if not S.get('allenatori') or time.time() - S.get('t_all', 0) > 24 * 3600:
            try:
                S['allenatori'], S['t_all'] = leggi_allenatori(api, team), int(time.time())
            except Exception as e:
                log('allenatori non letti:', e)
    if S.get('p_da') and S['p_da'] not in usate:
        usate.append(S['p_da'])
    S['fonti'] = [f for f in fonti.PRIO if f in usate]
    S['fonte'] = ' + '.join(S['fonti'])
    S['disaccordi'] = dis[-50:]
    S['agg'] = oggi.isoformat(timespec='minutes')
    json.dump(S, open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    log('statistiche: fonti %s, %d giocatori, %d partite nuove, %d disaccordi, richieste API-Football %d' % (
        S['fonte'], len(S.get('p') or []), nuove, len(dis), api.n if api else 0))
    return S


# ---------------------------------------------------------------- per la pagina
SIGLE = {'atalanta': 'ATA', 'bologna': 'BOL', 'cagliari': 'CAG', 'como': 'COM', 'fiorentina': 'FIO', 'frosinone': 'FRO',
         'genoa': 'GEN', 'inter': 'INT', 'juventus': 'JUV', 'lazio': 'LAZ', 'lecce': 'LEC', 'milan': 'MIL', 'monza': 'MON',
         'napoli': 'NAP', 'parma': 'PAR', 'roma': 'ROM', 'sassuolo': 'SAS', 'torino': 'TOR', 'udinese': 'UDI', 'venezia': 'VEN',
         'verona': 'VER', 'empoli': 'EMP', 'pisa': 'PIS', 'cremonese': 'CRE', 'salernitana': 'SAL', 'spezia': 'SPE',
         'sampdoria': 'SAM', 'palermo': 'PAL', 'bari': 'BAR', 'pescara': 'PES'}
PCOLS = ['fid', 'nome', 'r', 'sq', 'pv', 'mv', 'fm', 'gol', 'rig', 'ass', 'amm', 'esp', 'gs', 'rp', 'rigt', 'cs', 'tit', 'min', 'tiri', 'eta', 'cg']


def cognome_cmp(nome, completo):
    """Cognome con cui notizie, mercato e pagina riconoscono il giocatore nei titoli, ricavato una volta sola qui.
    Toglie le iniziali ("L. Martínez", "Martinez L."). Con i nomi completi (football-data: "Giovanni Di Lorenzo")
    toglie il primo nome e tiene il resto, così i cognomi doppi restano interi ("Di Lorenzo", "De Bruyne")."""
    return cognome_forme(nome, completo)[0]


def cognome_forme(nome, completo):
    """[forma principale, altre forme possibili]. Coi nomi di 3 o più parole i giornali usano spesso una sola parte:
    "Juan David Cabal" -> Cabal, "Pierre Kalulu Kyatengwa" -> Kalulu. Le altre forme vengono filtrate in alias_cognomi."""
    n = re.sub(r'^(?:[A-Z]\.\s*)+', '', (nome or '').strip())
    n = re.sub(r'\s+[A-Z][a-z]{0,2}\.$', '', n).strip()
    w = n.split()
    if not (completo and len(w) > 1):
        return [n] + trattini([n])
    c = w[1:]
    out = [' '.join(c)]
    if len(c) > 1:
        out += [' '.join(c[i:]) for i in range(1, len(c)) if c[i - 1].lower() not in PARTICELLE]  # "David Cabal" -> "Cabal", non "Di Lorenzo" -> "Lorenzo"
        if c[0].lower() not in PARTICELLE:
            out.append(c[0])  # prima parte del cognome: "Kalulu Kyatengwa" -> "Kalulu"
    out += [x.replace("'", '').replace('\u2019', '') for x in out if "'" in x or '\u2019' in x]  # N'Dicka anche come NDicka
    out += trattini(out)  # "Thuram-Ulien" -> Thuram, Ulien
    if '-' in out[0]:
        out.insert(0, out[0].split('-')[0])  # principale (anche per mostrarlo nelle card): Thuram, non Thuram-Ulien
    out += [' '.join(w)] + [w[0] + ' ' + y for y in trattini([' '.join(c)])]  # nome intero: "Khéphren Thuram" distingue dall'altro Thuram
    return [x for i, x in enumerate(out) if x and x not in out[:i]]


def trattini(forme):
    return [y for x in forme if '-' in x for y in x.split('-') if len(y) >= 4]


NOMI_BASE = set('''luiz luis roberto gabriel juan david pierre jose carlos marco marcos luca andrea matteo alessandro francesco lorenzo
giovanni antonio mario paulo paolo pedro joao diego nicolas lucas mateo matias tiago thiago rafael bruno felipe enzo kevin christian
federico simone stefano daniele davide riccardo tommaso nicolo emanuele gianluca fabio samuel alexis ivan victor vitor santiago
sebastian martin joaquin angel ruben sergio mohamed ahmed ibrahim moussa youssef jonathan alex alejandro manuel miguel rodrigo
fernando ricardo eduardo leonardo gustavo henrique arthur kenan dusan nikola luka filip mattia giorgio pietro michele khephren marcus'''.split())


def _k(x):
    return re.sub(r'[^a-z0-9]+', ' ', unicodedata.normalize('NFD', (x or '').translate(LETTERE)).encode('ascii', 'ignore').decode().lower()).strip()


def nomi_propri(nomi, completo=True):
    """Nomi propri: quelli comuni più i primi nomi dei giocatori coi nomi completi (senza iniziale). Servono a non
    prendere un nome per un cognome (alias "David", "Roberto Fernandez")."""
    return NOMI_BASE | {_k(n).split()[0] for n in nomi if completo and n and len(n.split()) > 1 and not re.search(r'(^|\s)[A-Z][a-z]?\.', n)}


PARTICELLE = {'de', 'di', 'da', 'del', 'della', 'van', 'von', 'der', 'den', 'dos', 'das', 'do', 'du', 'le', 'la', 'el', 'al', 'ben', 'mac', 'mc', 'st', 'ter', 'ten'}


# nomi di football-data diversi da come li scrivono i giornali (per id del listone): nome mostrato e forme in più
NOMI_FIX = {
    10215433: ('Pio Esposito', ['Francesco Esposito']),
    10156819: ('Vitinha', ['Vitor Oliveira']),
    10011224: ('Carlos Augusto', []),
    10212456: ('Oliver Provstgaard', ['Nielsen']),
    10175839: ('Romano Floriani Mussolini', ['Floriani']),
    10144909: ('Ardon Jashari', ['Jasari']),
    10001839: ('Enrico Delprato', ['Del Prato']),
}


def alias_cognomi(nomi, completo, club=None, extra=None):
    """{nome: 'principale|alias|...'}. Un alias resta se non è un nome proprio (niente "David" per Juan David Cabal) e se
    nel suo club nessun altro ha la stessa forma. Tra club diversi può ripetersi ("Thuram" di Marcus all'Inter e di
    Khéphren Thuram-Ulien alla Juventus): lì decide il club nominato nel titolo, oppure nessuno."""
    club = club or {}
    F = {n: list(dict.fromkeys(cognome_forme(n, completo) + [x for x in (extra or {}).get(n, []) if x])) for n in nomi}
    conta = {}
    for n, f in F.items():
        for x in set(_k(y) for y in f):
            conta[(x, club.get(n))] = conta.get((x, club.get(n)), 0) + 1
    NP = nomi_propri(nomi) if completo else set()
    return {n: '|'.join([f[0]] + [x for x in f[1:] if conta.get((_k(x), club.get(n))) == 1 and _k(x) not in NP and len(x) >= 4])
            for n, f in F.items()}


PESI5 = [.35, .25, .18, .12, .10]


def punti(r, mi, gol, ass, amm, esp, rat, gs, rig_sb=0, rig_par=0):
    """Punti FantaBussola di una partita: rating della partita (6 se manca) + bonus/malus classici dai fatti veri.
    Gol +3, assist +1, ammonizione -0,5, espulsione -1, rigore sbagliato -3; portiere: -1 a gol subito, +1 porta inviolata (almeno 60'), +3 rigore parato."""
    v = (rat if rat else 6.0) + 3 * gol + ass - .5 * amm - esp - 3 * rig_sb
    if r == 'P':
        v += -(gs or 0) + (1 if (gs or 0) == 0 and mi >= 60 else 0) + 3 * rig_par
    return round(v, 2)


def prob_gioca(u5, stag_tit, inf=None, form=None):
    """Probabilità (0-100) che giochi la prossima partita e stato: tit / bal / pan / dub / out.
    Dalle ultime 5 partite del club (titolare 1, entrato almeno 30' 0,6, meno 0,35, fuori 0) pesate verso le più recenti,
    più un quarto di titolarità di stagione. Infortunio annunciato = out; in dubbio = al massimo 50%.
    Formazione ufficiale (form: 'tit'/'pan'/None se uscita e non c'è) vince su tutto."""
    if form is not None:
        return (100, 'tit') if form == 'tit' else (20, 'pan') if form == 'pan' else (0, 'out')
    if inf and inf[0] == 'out':
        return 0, 'out'
    rec = 0.0
    w = PESI5[:len(u5)]
    for x, pw in zip(u5, w):
        mi, ti = x[1], x[2]
        rec += pw * (1 if ti else .6 if mi >= 30 else .35 if mi > 0 else 0)
    rec = rec / sum(w) if w else stag_tit
    p = round(100 * (.75 * rec + .25 * stag_tit))
    p = max(5, min(95, p))
    if inf and inf[0] == 'dub':
        return min(p, 50), 'dub'
    return p, 'tit' if p >= 60 else 'bal' if p >= 35 else 'pan'


def per_pagina(S, formazioni=None):
    """statistiche.json -> seriea_giocatori.json (colonne PCOLS) + x {id: {p, st, ult5, voti5, inj}} per la pagina."""
    pf = S.get('pf') or {}
    # porte inviolate e partite giocate dal club (per la titolarità di stagione)
    cs, club_n = {}, {}
    for g, L in (S.get('partite') or {}).items():
        for m in L:
            if m[3] != 'fin':
                continue
            for c in m[:2]:
                club_n[c] = club_n.get(c, 0) + 1
            for pid, v in (pf.get(str(m[5])) or {}).items():
                if v[7] is not None and v[7] == 0 and v[0] >= 60:
                    cs[pid] = cs.get(pid, 0) + 1
    rig_club = {}
    for r in S.get('p') or []:
        n = (r[12] or 0) + (r[13] or 0)
        if n and n > rig_club.get(r[3], (0, None))[0]:
            rig_club[r[3]] = (n, r[0])
    # modo base: giocatori da football-data.org, senza statistiche partita per partita. Niente rating, media punti
    # o probabilità inventati: la pagina lo dice e consiglia solo con gol, assist, rigori e calendario.
    base = S.get('p_da') != 'API-Football'
    rows, X = [], {}
    inf_all = {str(k): v for k, v in (S.get('infortuni') or {}).items()}
    for r in S.get('p') or []:
        (pid, nome, ru, club, pres, tit, mi, gol, ass, amm, esp, gs, rigS, rigM, rigP, rat, tiri, eta) = r
        k = str(pid)
        mv = None if base else rat or (6.0 if pres else None)
        fm = None
        if pres and not base:
            bon = 3 * gol + ass - .5 * amm - esp - 3 * rigM
            if ru == 'P':
                bon += -gs + cs.get(k, 0) + 3 * rigP
            fm = round(mv + bon / pres, 2)
        rows.append([pid, nome, ru, SIGLE.get(club, club[:3].upper()), pres, mv, fm, gol, 1 if rig_club.get(club, (0, None))[1] == pid else 0,
                     ass, amm, esp, gs if ru == 'P' else 0, rigP if ru == 'P' else 0, None if rigS is None else rigS + (rigM or 0), cs.get(k, 0) if ru == 'P' else 0,
                     round(100 * tit / club_n[club]) if club_n.get(club) else 0, mi, tiri, eta])
        u5 = (S.get('u5') or {}).get(k) or []
        fo = None
        if formazioni is not None and club in formazioni:
            fo = formazioni[club].get(k)
        p, st = prob_gioca(u5, tit / club_n[club] if club_n.get(club) else 0, inf_all.get(k), fo if formazioni and club in formazioni else None)
        ult5 = ' '.join(('T%d' % x[1]) if x[2] else ('E%d' % x[1]) if x[1] else 'S0' for x in u5)
        voti5 = ' '.join(('%s/%s' % (str(x[7] if x[7] else 6).replace('.', ','), str(punti(ru, x[1], x[3], x[4], x[5], x[6], x[7], x[8])).replace('.', ','))) if x[1] else '-' for x in u5)
        X[k] = {'p': None, 'st': None, 'ult5': '', 'voti5': ''} if base else {'p': p, 'st': st, 'ult5': ult5, 'voti5': voti5}
        if k in inf_all:
            X[k]['inj'] = inf_all[k]
    completo = S.get('p_da') == 'football-data.org'
    extra = {}
    for r in rows:
        fx = NOMI_FIX.get(r[0])
        if fx and completo:
            extra[fx[0]] = list(dict.fromkeys(list(fx[1]) + [r[1]]))
            r[1] = fx[0]
    CG = alias_cognomi([r[1] for r in rows], completo, {r[1]: r[3] for r in rows}, extra)
    for r in rows:
        r.append(CG[r[1]])
    return {'cols': PCOLS, 'p': rows, 'x': X, 'mm': S.get('marc_min') if base else None, 'np': sorted(nomi_propri([r[1] for r in rows], completo)), 'fonte': S.get('fonte'), 'fonti': S.get('fonti') or [], 'base': base, 'agg': (S.get('agg') or '')[:10]}
