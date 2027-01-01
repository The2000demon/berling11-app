"""Firma subito: dopo ogni pubblicazione su main (workflow firma-subito.yml) e dopo che il robot unisce i suoi dati
con una pubblicazione arrivata nel frattempo, rimette in ordine pagina e firma senza aspettare il giro del robot.

  - se template/ctx/build/campioncini sono cambiati (impronta diversa da robot_stato "tpl") ricostruisce index.html
    e app.json dai dati della giornata più recente (app.json "v" nuovo = le app si accorgono della versione nuova);
  - se un file servito dall'app non corrisponde al manifest (pagina rifatta, APK/exe nuovi, live cambiato...) rifirma.
Non legge nessuna fonte esterna: dura pochi secondi. Senza niente da fare non cambia nulla.
Uso: MANIFEST_KEY=... python robot/firma_subito.py
"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sorgenti import ROOT, SRC, hash_sorgenti  # noqa: E402

SALTA_DIR = {'.git', '.github', 'src', 'robot'}  # come sign_manifest.py
SALTA = {'manifest.json', 'manifest.sig', 'README.md', '.gitignore'}


def file_serviti():
    out = {}
    for root, dirs, fs in os.walk(ROOT):
        dirs[:] = [x for x in dirs if os.path.relpath(os.path.join(root, x), ROOT).split(os.sep)[0] not in SALTA_DIR]
        for f in fs:
            p = os.path.relpath(os.path.join(root, f), ROOT).replace(os.sep, '/')
            if p not in SALTA:
                out[p] = hashlib.sha256(open(os.path.join(ROOT, p), 'rb').read()).hexdigest()
    return out


def main():
    stato_p = os.path.join(SRC, 'data', 'robot_stato.json')
    st = json.load(open(stato_p)) if os.path.exists(stato_p) else {}
    tpl = hash_sorgenti()
    if st.get('tpl') != tpl:
        files = sorted(glob.glob(os.path.join(SRC, 'data', 'g[0-9]*.json')), key=lambda f: int(re.findall(r'\d+', os.path.basename(f))[0]))
        path = files[-1]
        subprocess.run([sys.executable, os.path.join(SRC, 'build.py'), path], check=True)
        subprocess.run([sys.executable, os.path.join(SRC, 'make_data.py'), path, ROOT], check=True)
        shutil.copy(os.path.join(SRC, 'dist', 'index.html'), os.path.join(ROOT, 'index.html'))
        st.update({'build': int(time.time()), 'tpl': tpl, 'in_sospeso': False})
        json.dump(st, open(stato_p, 'w'))
        print('pagina ricostruita (impronta sorgenti', tpl + ')')
    try:
        firmati = json.load(open(os.path.join(ROOT, 'manifest.json'))).get('files', {})
    except Exception:
        firmati = {}
    if firmati == file_serviti():
        print('firma già giusta')
        return
    subprocess.run([sys.executable, os.path.join(ROOT, 'robot', 'sign_manifest.py'), ROOT], check=True)


if __name__ == '__main__':
    main()
