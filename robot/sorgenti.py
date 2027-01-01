"""Impronta dei sorgenti della pagina: la usano il robot (aggiorna.py) e la firma subito (firma_subito.py)."""
import hashlib, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')


def hash_sorgenti():
    """Impronta di ciò che cambia la pagina senza passare dai dati: template, ctx, build, make_data, logo e campioncini nostri
    (src/img/campioncini). Un campioncino nuovo cambia l'impronta, quindi la pagina si ricostruisce e si firma da sola."""
    h = hashlib.sha1()
    for f in ('template.html', 'ctx.js', 'build.py', 'make_data.py', os.path.join('img', 'berling_logo.json')):
        p = os.path.join(SRC, f)
        if os.path.exists(p):
            h.update(open(p, 'rb').read())
    cdir = os.path.join(SRC, 'img', 'campioncini')
    if os.path.isdir(cdir):
        for fn in sorted(os.listdir(cdir)):
            h.update(fn.encode())
            h.update(open(os.path.join(cdir, fn), 'rb').read())
    return h.hexdigest()[:12]
