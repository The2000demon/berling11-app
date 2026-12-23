# Genera app.json (partite + giocatori) per l'app Android da data/gNN.json.
# Uso: python3 android/make_data.py data/g15.json OUT_DIR
import json,sys,time,datetime
d=json.load(open(sys.argv[1]));L=d.get('lega') or {};mia=L.get('mia','')
opp=next((x for a in L.get('abbinamenti',[]) if mia in a for x in a if x!=mia),'')
ko=lambda s:int(datetime.datetime.fromisoformat(s).timestamp()*1000)
pl=[[p['nome'],p['club'],'mine',mia] for p in d.get('giocatori') or []]
for S in L.get('squadre') or []:
    if S['nome']==mia: continue
    pl+=[[x[1],x[2],'opp' if S['nome']==opp else S['nome'],S['nome']] for x in S['rosa']]
out={'v':int(time.time()),'giornata':d['giornata'],'mia':mia,'opp':opp,'abbinamenti':L.get('abbinamenti',[]),
     'partite':[{'id':m['id'],'casa':m['casa'],'trasf':m['trasf'],'ko':ko(m['ko'])} for m in d['partite']],'players':pl}
if d.get('allenatori'): out['allenatori']=d['allenatori']  # {club: cognome}, per le notifiche di espulsione
json.dump(out,open(sys.argv[2].rstrip('/')+'/app.json','w'),ensure_ascii=False,separators=(',',':'))
print('app.json',len(pl),'giocatori',len(out['partite']),'partite, opp',opp)
