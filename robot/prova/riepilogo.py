"""Riepilogo del giro di prova (nessuna chiave): fonti usate, partite, rose, nomi, profili."""
import glob, json, os, re
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = os.path.join(R, 'src', 'data')
ld = lambda n: json.load(open(os.path.join(D, n), encoding='utf-8')) if os.path.exists(os.path.join(D, n)) else {}
S, L = ld('statistiche.json'), ld('seriea_giocatori.json')
print('# Giro di prova\n')
print('- chiave football-data presente:', 'sì' if os.environ.get('FOOTBALLDATA_KEY') else 'no')
print('- giocatori da:', S.get('p_da'), '| fonti:', S.get('fonti'), '| fonte calendario:', S.get('fonte'))
print('- disaccordi tra fonti:', len(S.get('disaccordi') or []), (S.get('disaccordi') or [])[:5])
P = S.get('partite') or {}
print('- giornate:', len(P), '| partite finite con risultato:', sum(1 for L2 in P.values() for m in L2 if m[3] == 'fin' and m[4]))
print('- classifica:', (S.get('classifica') or [])[:5])
C = L.get('cols') or []
rows = L.get('p') or []
print('- listone: %d giocatori, base=%s, colonne=%s' % (len(rows), L.get('base'), C))
if rows:
    ix = {k: C.index(k) for k in C}
    club = {}
    for r in rows:
        club[r[ix['sq']]] = club.get(r[ix['sq']], 0) + 1
    print('- giocatori per club:', dict(sorted(club.items())))
    print('- con almeno 1 gol:', sum(1 for r in rows if (r[ix['gol']] or 0) > 0), '| con assist:', sum(1 for r in rows if (r[ix['ass']] or 0) > 0))
    print('\n## Nomi (nome -> cognome di confronto)')
    for r in rows[::max(1, len(rows) // 40)]:
        print('-', r[1], '->', r[ix['cg']] if 'cg' in ix else '')
    print('\n## Nomi con più forme o da controllare (Koné, trattini, 3+ parole)')
    for r in rows:
        if 'cg' in ix and ('|' in str(r[ix['cg']]) or re.search(r'kon', r[1].lower())):
            print('-', r[1], '->', r[ix['cg']])
f = sorted(glob.glob(os.path.join(D, 'g[0-9]*.json')), key=lambda x: int(re.findall(r'\d+', os.path.basename(x))[0]))
d = json.load(open(f[-1], encoding='utf-8')) if f else {}
pr = d.get('profili') or {}
print('\n## Profili: %d' % len(pr))
for k, v in list(pr.items())[:15]:
    print('-', k, json.dumps(v, ensure_ascii=False)[:300])
rm = [x for x in d.get('radiomercato') or [] if x.get('auto')]
print('\n## Radiomercato: %d voci automatiche, con id del listone: %d' % (len(rm), sum(1 for x in rm if x.get('fid') is not None)))
ni = d.get('news_inf') or {}
print('## Notizie infortuni: %d giocatori' % len(ni))
