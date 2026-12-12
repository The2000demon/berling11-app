"""Costruisce la pagina formazione: unisce template + dati giornata + figurine/loghi in un solo HTML.
Uso: python build.py data/g15.json  ->  dist/formazione-g15.html (e dist/index.html)
"""
import json, os, sys

base = os.path.dirname(os.path.abspath(__file__))
data_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(base, 'data', 'g15.json')

def load(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default

data = load(data_path, None)
data['seriea'] = load(os.path.join(base, 'data', 'seriea_giocatori.json'), {'p': []})
ctxjs = open(os.path.join(base, 'ctx.js'), encoding='utf-8').read()
img = load(os.path.join(base, 'img', 'fanta_campioncini.json'), {})
logo = load(os.path.join(base, 'img', 'fanta_loghi.json'), {})
ids = {p['id'] for p in data['giocatori']} | {s['id'] for s in data.get('svincolati', [])}
img = {k: v for k, v in img.items() if k in ids}
clubs = {p['club'] for p in data['giocatori']} | {m['casa'] for m in data['partite']} | {m['trasf'] for m in data['partite']}
logo = {k: v for k, v in logo.items() if k in clubs}
bonus = load(os.path.join(base, 'img', 'fanta_bonus.json'), {})
appicon = load(os.path.join(base, 'img', 'berling_logo.json'), {}).get('logo', '')
img2 = load(os.path.join(base, 'img', 'fanta_campioncini_lega.json'), {})
lids = {'f%s' % e[3] for sq in data.get('lega', {}).get('squadre', []) for e in sq['rosa'] if len(e) > 3}
img2 = {k: v for k, v in img2.items() if k in lids}

def js(o):
    return json.dumps(o, ensure_ascii=False).replace('</', '<\\/')

with open(os.path.join(base, 'template.html'), encoding='utf-8') as f:
    html = f.read()
html = html.replace('/*DATA*/{}', js(data)).replace('/*IMG*/{}', js(img)).replace('/*LOGO*/{}', js(logo)).replace('/*BONUS*/{}', js(bonus)).replace('/*IMG2*/{}', js(img2)).replace('/*CTX*/', ctxjs).replace('/*APPICON*/', appicon).replace('/*FAVICON*/', json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'img','berling_logo.json'))).get('favicon', appicon))
os.makedirs(os.path.join(base, 'dist'), exist_ok=True)
out = os.path.join(base, 'dist', f"formazione-g{data['giornata']}.html")
for p in (out, os.path.join(base, 'dist', 'index.html')):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(html)
print(out, len(html), 'byte,', len(img), 'figurine,', len(logo), 'loghi')
