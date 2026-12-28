// newsAssegna della pagina sul listone finto di test_cognomi.py: argomenti cartella, gioc, titoli (JSON). Stampa i risultati.
const fs=require('fs'),path=require('path');const ROOT=path.join(__dirname,'..','..');
const t=fs.readFileSync(path.join(ROOT,'src','template.html'),'utf8');
const DATA={seriea:JSON.parse(fs.readFileSync(path.join(process.argv[2],'data','seriea_giocatori.json'),'utf8'))};
eval(t.slice(t.indexOf('const LAT='),t.indexOf('\n',t.indexOf('const LAT=')))+';'+t.slice(t.indexOf('const CGM='),t.indexOf('const nkey='))+';globalThis.NA=newsAssegna;globalThis.SC=seriaCognomi');
const gioc=JSON.parse(process.argv[3]).map(([key,cn,club,nome])=>({key,cn,club,nome}));
console.log(JSON.stringify(JSON.parse(process.argv[4]).map(x=>NA(x,gioc,SC()))));
