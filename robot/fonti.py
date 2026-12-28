"""Più fonti per gli stessi dati (scelta di Jordi 23/12: "usa più fonti possibili").

Regola: si usano SOLO fonti i cui termini permettono di riusare i dati in un'app. Niente Fantacalcio.it/Leghe,
niente siti con termini "solo uso personale" (Lega Serie A, ESPN, FotMob, Sofascore, Transfermarkt...).

Chi dà cosa (in ordine di priorità quando più fonti dicono la stessa cosa):
  API-Football     (statistiche.py, segreto APIFOOTBALL_KEY)  calendario, risultati, statistiche per giocatore e per
                   partita, formazioni ufficiali, indisponibili, allenatori. Termini: uso in app consentito.
  football-data.org (segreto FOOTBALLDATA_KEY, gratis)         calendario, risultati, rose dei club, marcatori/assist.
                   Termini: attribuzione obbligatoria ("Football data provided by the Football-Data.org API"),
                   chiave riservata: solo nel segreto, mai nella repo pubblica né nella pagina.
  openfootball     (senza chiave, raw.githubusercontent.com)  calendario e risultati. Pubblico dominio.
Se una fonte manca o non risponde si usano le altre. Dove si sovrappongono (orari, risultati, gol dei giocatori)
si confrontano: i disaccordi finiscono in S['disaccordi'] e nel log; vince la fonte con priorità più alta,
e un risultato che la fonte principale non ha ancora si usa ma si segnala.
La classifica non si prende da nessuno: si calcola dai risultati.
"""
import urllib.error, time, datetime as dt, json, os, re, urllib.request
from zoneinfo import ZoneInfo

try:
    from statistiche import club_key, nrm
except ImportError:  # pragma: no cover
    from robot.statistiche import club_key, nrm

ROMA = ZoneInfo('Europe/Rome')
PRIO = ['API-Football', 'football-data.org', 'openfootball']
LICENZE = {
    'API-Football': {'url': 'https://www.api-football.com', 'nota': 'Statistiche: API-Football'},
    'football-data.org': {'url': 'https://www.football-data.org', 'nota': 'Football data provided by the Football-Data.org API'},
    'openfootball': {'url': 'https://github.com/openfootball', 'nota': 'Calendario: openfootball (pubblico dominio)'},
}


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=dict({'Accept': 'application/json', 'User-Agent': 'FantaBussola-robot'}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


# ------------------------------------------------------------------ openfootball (pubblico dominio)
def openfootball_partite(stag, log=print, get=_get):
    """{giornata: [[casa, trasf, ko UTC 'AAAA-MM-GGTHH:MM', stato, ris|None, None]]}. Orari della fonte = ora italiana."""
    url = 'https://raw.githubusercontent.com/openfootball/football.json/master/%d-%02d/it.1.json' % (stag, (stag + 1) % 100)
    d = get(url)
    P = {}
    for m in d.get('matches') or []:
        g = re.search(r'(\d+)\s*$', m.get('round') or '')
        if not g:
            continue
        ko = None
        if m.get('date'):
            t = dt.datetime.strptime(m['date'] + ' ' + (m.get('time') or '15:00')[:5], '%Y-%m-%d %H:%M').replace(tzinfo=ROMA)
            ko = t.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M')
        sc = m.get('score')
        ft = sc.get('ft') if isinstance(sc, dict) else sc if isinstance(sc, list) else None
        ris = '%d-%d' % (ft[0], ft[1]) if ft and len(ft) == 2 and ft[0] is not None else None
        P.setdefault(g.group(1), []).append([club_key(m['team1']), club_key(m['team2']), ko, 'fin' if ris else 'pre', ris, None])
    return P


# ------------------------------------------------------------------ football-data.org (gratis con chiave)
def fd_chiave():
    return os.environ.get('FOOTBALLDATA_KEY', '').strip() or None


class FD:
    BASE = 'https://api.football-data.org/v4'

    def __init__(self, key, get=_get, dorme=time.sleep):
        self.key, self._get, self.n, self.dorme = key, get, 0, dorme

    def get(self, path):
        """Chiave nell'intestazione X-Auth-Token. Rallenta da solo leggendo le intestazioni della risposta
        (X-Requests-Available-Minute, X-RequestCounter-Reset), come chiede football-data.org; su 429 aspetta e riprova."""
        self.n += 1
        if self._get is not _get:  # prove: get finto
            return self._get(self.BASE + path, {'X-Auth-Token': self.key})
        req = urllib.request.Request(self.BASE + path, headers={'Accept': 'application/json', 'User-Agent': 'FantaBussola-robot', 'X-Auth-Token': self.key})
        for tent in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    dati = json.loads(r.read().decode('utf-8'))
                    self._rallenta(r.headers)
                    return dati
            except urllib.error.HTTPError as e:
                if e.code != 429 or tent == 2:
                    raise
                self.dorme(min(65, self._num(e.headers.get('X-RequestCounter-Reset'), 61) + 1))

    @staticmethod
    def _num(x, base):
        try:
            return int(x)
        except (TypeError, ValueError):
            return base

    def _rallenta(self, h):
        if self._num(h.get('X-Requests-Available-Minute'), 9) <= 1:
            self.dorme(min(65, self._num(h.get('X-RequestCounter-Reset'), 61) + 1))


FD_STATO = {'FINISHED': 'fin', 'AWARDED': 'fin', 'IN_PLAY': 'live', 'PAUSED': 'live', 'LIVE': 'live'}
FD_RUOLO = {'Goalkeeper': 'P', 'Defence': 'D', 'Midfield': 'C', 'Offence': 'A'}


def fd_ruolo(pos):
    pos = pos or ''
    if pos in FD_RUOLO:
        return FD_RUOLO[pos]
    p = pos.lower()
    return 'P' if 'keeper' in p else 'D' if 'back' in p or 'defen' in p else 'A' if 'forward' in p or 'winger' in p or 'striker' in p or 'offen' in p else 'C'


def fd_partite(fd, stag):
    P = {}
    for m in fd.get('/competitions/SA/matches?season=%d' % stag).get('matches') or []:
        g = m.get('matchday')
        if not g:
            continue
        st = FD_STATO.get(m.get('status'), 'pre')
        ft = ((m.get('score') or {}).get('fullTime')) or {}
        ris = '%d-%d' % (ft['home'], ft['away']) if st != 'pre' and ft.get('home') is not None else None
        P.setdefault(str(g), []).append([club_key((m.get('homeTeam') or {}).get('name')), club_key((m.get('awayTeam') or {}).get('name')),
                                         (m.get('utcDate') or '')[:16] or None, st, ris, None])
    return P


def fd_rose(fd, stag):
    """Rose attuali dei club: {id: [id, nome, ruolo, club, età, nascita, posizione, nazionalità]}. Gli id sono
    spostati (+10.000.000) per non confondersi con quelli di API-Football. I primi 5 campi restano in quest'ordine
    (statistiche.aggiorna li legge per posizione); gli ultimi 3 servono al profilo del giocatore (profili.py)."""
    out, oggi = {}, dt.date.today()
    for t in fd.get('/competitions/SA/teams?season=%d' % stag).get('teams') or []:
        c = club_key(t.get('name'))
        for p in t.get('squad') or []:
            eta = None
            if p.get('dateOfBirth'):
                b = dt.date.fromisoformat(p['dateOfBirth'][:10])
                eta = oggi.year - b.year - ((oggi.month, oggi.day) < (b.month, b.day))
            pid = 10_000_000 + int(p['id'])
            out[pid] = [pid, p.get('name') or '', fd_ruolo(p.get('position')), c, eta,
                        (p.get('dateOfBirth') or '')[:10] or None, p.get('position') or None, p.get('nationality') or None]
    return out


def fd_marcatori(fd, stag):
    """{(club, cognome normalizzato) e 'id:<id listone>': {gol, ass, rig, pres, nome}} dei marcatori. football-data
    dà la classifica marcatori, non tutti i giocatori: chi non c'è ha gol e assist sconosciuti (non zero).
    In più '_min': gol dell'ultimo dell'elenco quando l'elenco è pieno (chi manca ne ha al massimo tanti)."""
    out, L, lim = {}, None, 0
    for lim in (500, 100):
        try:
            L = fd.get('/competitions/SA/scorers?season=%d&limit=%d' % (stag, lim)).get('scorers') or []
            break
        except Exception:
            if lim == 100:
                raise
    for s in L:
        p = s.get('player') or {}
        v = {'nome': p.get('name'), 'gol': s.get('goals') or 0, 'ass': s.get('assists') or 0, 'rig': s.get('penalties') or 0,
             'pres': s.get('playedMatches') or 0}
        out[(club_key((s.get('team') or {}).get('name')), cognome(p.get('name')))] = v
        if p.get('id'):
            out['id:%d' % (10_000_000 + int(p['id']))] = v
    if L and len(L) >= lim:
        out['_min'] = min(x.get('goals') or 0 for x in L)
    return out


def cognome(nome):
    w = nrm(nome).split()
    return w[-1] if w else ''


# ------------------------------------------------------------------ unione e confronto
def unisci_partite(fonti, log=print):
    """fonti: [(nome, P)] in qualunque ordine. Restituisce (P unito, disaccordi, usate).
    Partita = stessa giornata + stesse squadre. Orario e risultato dalla fonte con priorità più alta che li ha;
    l'id API-Football resta (serve per leggere i dettagli della partita)."""
    fonti = sorted([f for f in fonti if f[1]], key=lambda f: PRIO.index(f[0]) if f[0] in PRIO else 99)
    U, dis = {}, []
    for nome, P in fonti:
        for g, L in P.items():
            for m in L:
                k = (str(g), m[0], m[1])
                if k not in U:
                    U[k] = {'m': list(m), 'da': {nome: m}}
                    continue
                u = U[k]
                u['da'][nome] = m
                if m[2] and (not u['m'][2] or (_provv(u['m'][2]) and not _provv(m[2]) and u['m'][2][:10] == m[2][:10])):
                    u['m'][2] = m[2]  # orario vero al posto di quello provvisorio (stesso giorno)
                if u['m'][5] is None and m[5] is not None:
                    u['m'][5] = m[5]
                if not u['m'][4] and m[4] and m[3] == 'fin':
                    u['m'][3], u['m'][4] = m[3], m[4]
    for k, u in U.items():
        V = u['da']
        ris = {n: x[4] for n, x in V.items() if x[3] == 'fin' and x[4]}
        if len(set(ris.values())) > 1:
            dis.append({'g': k[0], 'partita': k[1] + '-' + k[2], 'cosa': 'risultato', 'valori': ris})
        ko = {n: x[2] for n, x in V.items() if x[2] and not _provv(x[2])}  # mezzanotte UTC = giorno fissato, ora da definire
        orari = sorted(set(ko.values()))
        if len(orari) > 1 and _minuti(orari[0], orari[-1]) > 20:
            dis.append({'g': k[0], 'partita': k[1] + '-' + k[2], 'cosa': 'orario', 'valori': ko})
        # risultato finale che la fonte principale non ha ancora: si usa, ma si segnala
        if len(ris) == 1 and fonti and next(iter(ris)) != fonti[0][0] and fonti[0][0] in V:
            dis.append({'g': k[0], 'partita': k[1] + '-' + k[2], 'cosa': 'risultato da una sola fonte', 'valori': ris})
    out = {}
    for (g, _, _), u in U.items():
        out.setdefault(g, []).append(u['m'])
    for L in out.values():
        L.sort(key=lambda m: m[2] or '9')
    for d in dis:
        log('fonti in disaccordo:', d)
    return out, dis, [f[0] for f in fonti]


def _provv(ko):
    """football-data mette le partite senza orario a mezzanotte UTC (in Italia l'1 di notte, mai usato in Serie A)."""
    return str(ko)[11:16] == '00:00'


def _minuti(a, b):
    f = lambda s: dt.datetime.strptime(s[:16], '%Y-%m-%dT%H:%M')
    return abs((f(b) - f(a)).total_seconds()) / 60


def classifica(P):
    """Classifica calcolata dai risultati finali (3 punti vittoria, 1 pareggio; poi differenza reti e gol fatti)."""
    T = {}
    for L in P.values():
        for m in L:
            for c in m[:2]:
                T.setdefault(c, [0, 0, 0])
            if m[3] != 'fin' or not m[4]:
                continue
            a, b = (int(x) for x in m[4].split('-'))
            for c, f, s in ((m[0], a, b), (m[1], b, a)):
                T[c][0] += 3 if f > s else 1 if f == s else 0
                T[c][1] += f - s
                T[c][2] += f
    return sorted(T, key=lambda c: (-T[c][0], -T[c][1], -T[c][2], c))


def confronta_gol(righe, marc, log=print):
    """Confronta i gol/assist di API-Football (righe stagione, COLS di statistiche.py) con i marcatori di football-data.
    Restituisce i disaccordi (più di 1 gol di differenza: possono essere autogol o rigori assegnati diversamente)."""
    dis = []
    for r in righe:
        k = (r[3], cognome(r[1]))
        if k in marc and abs(marc[k]['gol'] - r[7]) > 1:
            dis.append({'cosa': 'gol', 'giocatore': r[1], 'club': r[3], 'valori': {'API-Football': r[7], 'football-data.org': marc[k]['gol']}})
    for d in dis:
        log('fonti in disaccordo:', d)
    return dis
