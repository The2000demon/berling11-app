"""Aggiunge un campioncino nostro all'app.

Uso:
  python robot/campioncino.py immagine.png --nome "Mike Maignan" --club MIL \
      --autore "Nome autore" --licenza "CC BY 4.0" --foto https://commons.wikimedia.org/wiki/File:...

Trova il giocatore nel listone (src/data/seriea_giocatori.json) per nome e club, rimpicciolisce
l'immagine (3:4, webp) e la salva in src/img/campioncini/<id>.webp; autore e licenza della foto
di partenza vanno in src/img/campioncini/fonti.json (la scheda del giocatore li mostra).
Dopo il commit il robot ricostruisce e firma la pagina da solo (hash_sorgenti in aggiorna.py).
"""
import argparse, json, os, re, sys, unicodedata

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
CDIR = os.path.join(SRC, 'img', 'campioncini')
W, H, Q = 216, 288, 80


def nrm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z ]', ' ', s).split()


def trova(nome, club):
    d = json.load(open(os.path.join(SRC, 'data', 'seriea_giocatori.json'), encoding='utf-8'))
    C = {c: i for i, c in enumerate(d['cols'])}
    nm = nrm(nome)
    righe = [r for r in d['p'] if r[C['sq']] == club]
    esatti = [r for r in righe if nrm(r[C['nome']]) == nm]
    if len(esatti) == 1:
        return esatti[0]
    cg = C.get('cg')
    cogn = [r for r in righe if nm[-1] in nrm(r[C['nome']]) + (nrm(r[cg]) if cg is not None else [])]
    if len(cogn) == 1:
        return cogn[0]
    raise SystemExit(f'Giocatore non trovato senza dubbi: {nome} ({club}) -> {[r[C["nome"]] for r in cogn]}')


def converti(src, dst):
    im = Image.open(src).convert('RGB')
    w, h = im.size
    if w * 4 > h * 3:  # più largo di 3:4: taglio ai lati
        nw = h * 3 // 4
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    elif w * 4 < h * 3:  # più alto: taglio sotto
        im = im.crop((0, 0, w, w * 4 // 3))
    im.resize((W, H), Image.LANCZOS).save(dst, 'WEBP', quality=Q, method=6)


def main():
    a = argparse.ArgumentParser()
    a.add_argument('immagine')
    a.add_argument('--nome', required=True)
    a.add_argument('--club', required=True)
    a.add_argument('--id', type=int, help='id football-data se il nome non basta')
    a.add_argument('--autore', required=True)
    a.add_argument('--licenza', required=True)
    a.add_argument('--foto', required=True, help='pagina Commons della foto di partenza')
    o = a.parse_args()
    fid = o.id if o.id else trova(o.nome, o.club)[0]
    os.makedirs(CDIR, exist_ok=True)
    dst = os.path.join(CDIR, f'{fid}.webp')
    converti(o.immagine, dst)
    fp = os.path.join(CDIR, 'fonti.json')
    F = json.load(open(fp, encoding='utf-8')) if os.path.exists(fp) else {}
    F[str(fid)] = [o.autore, o.licenza, o.foto, o.nome]
    with open(fp, 'w', encoding='utf-8') as f:
        json.dump(dict(sorted(F.items())), f, ensure_ascii=False, indent=1)
    print(fid, dst, os.path.getsize(dst), 'byte')


if __name__ == '__main__':
    sys.exit(main())
