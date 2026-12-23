"""Formazioni della lega da Leghe Fantacalcio, con l'account di Jordi (solo per la Zio League).

Le credenziali arrivano SOLO dai segreti di GitHub (variabili d'ambiente LEGHE_USER e LEGHE_PASS):
non vengono mai scritte in un file, in un log o nella repo.

Come funziona: Leghe protegge l'accesso con una verifica anti-robot (AWS WAF) che serve un browser
vero, quindi si usa Chromium (Playwright). Si entra dalla pagina di login come farebbe una persona,
poi si apre la pagina della giornata per ogni sfida (.../round/N?i=K) e si legge la risposta che la
pagina stessa riceve da Leghe (gaming/v1/teamLineup): titolari e panchina con l'id Fantacalcio
dei giocatori (pid = quarto campo di lega.squadre[].rosa).
"""
import os, subprocess, sys

BASE = 'https://leghe.fantacalcio.it'
ALIAS = 'zio-ricky-enjoyers'
COMP = 518897
PROVA_V = 2  # alza per far ripetere la prova di accesso


def credenziali():
    return None  # 23/12/2026: nessun accesso a Leghe (divieto di Fantacalcio.it)
    u, p = os.environ.get('LEGHE_USER', '').strip(), os.environ.get('LEGHE_PASS', '')
    return (u, p) if u and p else None


def _playwright():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'playwright'], check=True)
    subprocess.run([sys.executable, '-m', 'playwright', 'install', '--with-deps', 'chromium'],
                   check=True, stdout=subprocess.DEVNULL)
    from playwright.sync_api import sync_playwright
    return sync_playwright


def scarica(giornata_lega, n_sfide, log=print):
    """Lista di risposte teamLineup (dict), una per sfida nell'ordine del calendario di Leghe."""
    cr = credenziali()
    if not cr:
        return None
    sync_playwright = _playwright()
    out = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(locale='it-IT', viewport={'width': 1280, 'height': 900})
        pg = ctx.new_page()
        pg.goto(BASE + '/login', wait_until='domcontentloaded', timeout=60000)
        try:
            pg.get_by_role('button', name='Continua senza accettare').click(timeout=10000)
        except Exception:
            pass
        pg.get_by_placeholder('Username').fill(cr[0])
        pg.get_by_placeholder('Password').fill(cr[1])
        risp = {}

        def su_risposta(r):  # solo esito della richiesta di accesso: codice e codice errore, mai dati personali
            if r.request.method == 'POST' and r.url.rstrip('/').endswith('/login'):
                risp['status'] = r.status
                try:
                    risp['code'] = (r.json() or {}).get('code')
                except Exception:
                    pass
        pg.on('response', su_risposta)
        pg.get_by_placeholder('Password').press('Enter')
        try:
            pg.wait_for_url(lambda u: '/login' not in u, timeout=45000)
        except Exception:
            raise RuntimeError('accesso a Leghe non riuscito: risposta login %s %s' % (risp.get('status', 'nessuna'), risp.get('code') or ''))
        pg.close()
        for i in range(n_sfide):
            q = ctx.new_page()  # pagina nuova = niente cache della sessione, la risposta arriva intera
            url = '%s/%s/view/competition/%d/round/%d?i=%d' % (BASE, ALIAS, COMP, giornata_lega, i)
            try:
                with q.expect_response(lambda r: '/gaming/v1/teamLineup/' in r.url and r.status == 200, timeout=45000) as ri:
                    q.goto(url, wait_until='domcontentloaded', timeout=60000)
                out.append(ri.value.json())
            except Exception as e:
                log('Leghe sfida %d non letta: %s' % (i, type(e).__name__))
                out.append(None)
            q.close()
        b.close()
    return out


def formazioni(d, risposte, log=print, abbinamenti=None):
    """Da risposte teamLineup a {squadra: {modulo, tit, pan}} nel formato di lega.formazioni."""
    L = d['lega']
    rose = {s['nome']: {str(x[3]): x for x in s['rosa'] if len(x) > 3} for s in L['squadre']}
    out = {}
    for ab, js in zip(abbinamenti or L.get('abbinamenti') or [], risposte or []):
        if not js:
            continue
        for lato, squadra in (('home', ab[0]), ('away', ab[1])):
            t = js.get(lato) or {}
            st, bn = t.get('starts') or [], t.get('bench') or []
            if not st:
                continue  # formazione non ancora visibile
            R = rose.get(squadra, {})
            mk = lambda x: R.get(str(x.get('pid')))
            tit, pan = [mk(x) for x in st], [mk(x) for x in bn]
            if not all(tit):
                log('Leghe: %s ha giocatori non in rosa, salto' % squadra)
                continue
            m = str(t.get('mdl') or '')
            out[squadra] = {'modulo': '-'.join(m) if m.isdigit() else m,
                            'tit': [x[:3] for x in tit], 'pan': [x[:3] for x in pan if x]}
    return out


def salvata(d, f):
    """La formazione della mia squadra in formato salvata (id dei giocatori della pagina), o None."""
    import re, unicodedata

    def n(s):
        s = unicodedata.normalize('NFD', s or '')
        return re.sub(r'[^a-z]', '', ''.join(c for c in s if not unicodedata.combining(c)).lower())
    by = {(n(p['nome']), p['club']): p['id'] for p in d.get('giocatori', [])}
    ids = lambda xs: [by.get((n(x[1]), x[2])) for x in xs]
    t, b = ids(f['tit']), ids(f['pan'])
    if not all(t) or not all(b):
        return None
    return {'modulo': f['modulo'], 'titolari': t, 'panchina': b}
