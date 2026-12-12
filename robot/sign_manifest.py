# Firma il manifest dei file letti dall'app: l'app accetta solo file con hash elencati in un manifest firmato.
# La chiave privata NON è nella repo: arriva dal segreto GitHub MANIFEST_KEY (variabile d'ambiente).
# Uso: MANIFEST_KEY="$(cat content_key.pem)" python3 robot/sign_manifest.py <cartella repo>
import sys, os, json, hashlib, time, base64
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
R = sys.argv[1]
KEY = os.environ.get('MANIFEST_KEY', '').strip()
if not KEY:
    sys.exit('MANIFEST_KEY mancante: aggiungi il segreto nelle impostazioni della repo (Settings > Secrets and variables > Actions)')
SALTA_DIR = {'.git', '.github', 'src', 'robot'}
SALTA = {'manifest.json', 'manifest.sig', 'README.md', '.gitignore'}
files = {}
for root, dirs, fs in os.walk(R):
    dirs[:] = [x for x in dirs if not (os.path.relpath(os.path.join(root, x), R).split(os.sep)[0] in SALTA_DIR)]
    for f in fs:
        p = os.path.relpath(os.path.join(root, f), R).replace(os.sep, '/')
        if p in SALTA:
            continue
        files[p] = hashlib.sha256(open(os.path.join(R, p), 'rb').read()).hexdigest()
m = json.dumps({'v': int(time.time()), 'files': dict(sorted(files.items()))}, separators=(',', ':')).encode()
k = serialization.load_pem_private_key(KEY.encode(), None)
open(os.path.join(R, 'manifest.json'), 'wb').write(m)
open(os.path.join(R, 'manifest.sig'), 'w').write(base64.b64encode(k.sign(m, ec.ECDSA(hashes.SHA256()))).decode())
print('manifest firmato,', len(files), 'file')
