// Esegue newsAssegna della pagina (src/template.html) sugli stessi titoli di test_notizie.py e stampa i risultati in JSON.
const fs=require('fs'),path=require('path');const ROOT=path.join(__dirname,'..','..');
const t=fs.readFileSync(path.join(ROOT,'src','template.html'),'utf8');
const DATA={seriea:JSON.parse(fs.readFileSync(path.join(ROOT,'src','data','seriea_giocatori.json'),'utf8'))};
eval(t.slice(t.indexOf('const LAT='),t.indexOf('\n',t.indexOf('const LAT=')))+';'+t.slice(t.indexOf('const CGM='),t.indexOf('const nkey='))+';globalThis.NA=newsAssegna;globalThis.SC=seriaCognomi');
const T=JSON.parse(fs.readFileSync(path.join(__dirname,'titoli_notizie.json'),'utf8'));const gioc=[],seen=new Set();
for(const x of T)if(!seen.has(x.giocatore)){seen.add(x.giocatore);const [cn,club]=x.giocatore.split('|');gioc.push({key:x.giocatore,cn,club})}
console.log(JSON.stringify(T.map(x=>(NA(x.titolo,gioc,SC()).find(r=>r[0]===x.giocatore)||[null,null])[1])));
