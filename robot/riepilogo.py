"""Riepilogo di giornata con la pagina stessa (stesse formule della card in Live).

snapshot(d, html, log): alla prima partita iniziata salva in d["consigliata"] la formazione che la pagina
consigliava prima del via ({g, modulo, titolari, panchina}). Usa l'index.html costruito prima del via.
chiudi(d, live, html, log): a giornata finita salva in d["riepilogo"][g] quanto ha fatto la consigliata,
il massimo possibile, la formazione schierata (solo se letta da Leghe) e i punti persi evitabili.
Playwright parte solo in questi due momenti, non a ogni giro."""
import json
import os

import leghe


def _valuta(html, js, arg=None, log=print):
    sp = leghe._playwright()
    with sp() as p:
        b = p.chromium.launch()
        try:
            pg = b.new_page()
            pg.add_init_script("try{localStorage.setItem('b11ctx',JSON.stringify({lega:'zio',team:'BERLING-11'}))}catch(e){}")
            pg.goto('file://' + os.path.abspath(html))
            pg.wait_for_timeout(1500)
            return pg.evaluate(js, arg)
        finally:
            b.close()


def snapshot(d, html, log=print):
    c = d.get('consigliata') or {}
    if c.get('g') == d.get('giornata') or not os.path.exists(html):
        return False
    s = _valuta(html, '() => fbSnap()', log=log)
    if not s or s.get('g') != d.get('giornata') or len(s.get('titolari') or []) != 11:
        log('consigliata non salvata:', s and s.get('g'))
        return False
    d['consigliata'] = s
    log('consigliata della giornata %s salvata (%s)' % (s['g'], s['modulo']))
    return True


def chiudi(d, live, html, log=print):
    g = str(d.get('giornata'))
    if not os.path.exists(html) or not live.get('fc'):
        return False
    r = _valuta(html, 'fc => fbRecapFrom(fc)', live.get('fc'), log=log)
    if not r:
        log('riepilogo giornata %s non calcolato' % g)
        return False
    if (d.get('riepilogo') or {}).get(g) == r:
        return False
    d.setdefault('riepilogo', {})[g] = r
    log('riepilogo giornata %s: %s' % (g, json.dumps(r, ensure_ascii=False)))
    return True
