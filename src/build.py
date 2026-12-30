"""Costruisce la pagina formazione: unisce template + dati giornata + figurine/loghi in un solo HTML.
Uso: python build.py data/gNN.json  ->  dist/formazione-gNN.html (e dist/index.html); senza argomento usa la giornata più alta
"""
import glob, json, os, re, sys

base = os.path.dirname(os.path.abspath(__file__))
data_path = sys.argv[1] if len(sys.argv) > 1 else max(glob.glob(os.path.join(base, 'data', 'g[0-9]*.json')), key=lambda f: int(re.sub(r'\D', '', os.path.basename(f))))

def load(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return default

data = load(data_path, None)
data['seriea'] = load(os.path.join(base, 'data', 'seriea_giocatori.json'), {'p': []})
ctxjs = open(os.path.join(base, 'ctx.js'), encoding='utf-8').read()
# niente immagini di Fantacalcio/Leghe (campioncini, loghi, icone bonus/malus): archiviate fuori dalla repo il 23/12/2026
img, logo, bonus, img2 = {}, {}, {}, {}
# campioncini NOSTRI (disegni fatti da foto con licenza libera): un file <id football-data>.webp in img/campioncini,
# autore/licenza della foto in img/campioncini/fonti.json. Basta aggiungere il file: il robot ricostruisce e firma.
import base64
cdir = os.path.join(base, 'img', 'campioncini')
for fn in sorted(glob.glob(os.path.join(cdir, '*.webp'))):
    with open(fn, 'rb') as f:
        img['s' + os.path.splitext(os.path.basename(fn))[0]] = 'data:image/webp;base64,' + base64.b64encode(f.read()).decode()
crediti = load(os.path.join(cdir, 'fonti.json'), {})
data['crediti_img'] = {'s' + k: v for k, v in crediti.items() if 's' + k in img}
appicon = load(os.path.join(base, 'img', 'berling_logo.json'), {}).get('logo', '')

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
print(out, len(html), 'byte')
