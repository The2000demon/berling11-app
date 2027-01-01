// Prova della pagina nel modo base (football-data, senza minuti né titolarità): gol attesi credibili, nessun 50% inventato,
// stesso valore in campo e in panchina. Uso: python src/build.py && node robot/test/test_pagina_base.js (serve playwright).
let chromium;try{({chromium}=require('playwright'))}catch(e){console.log('pagina base: playwright assente, salto');process.exit(0)}
const path=require('path');const URL='file://'+path.join(__dirname,'..','..','src','dist','index.html');
(async()=>{const b=await chromium.launch();const p=await b.newPage();const err=[];p.on('pageerror',e=>err.push('errore JS: '+e.message));
  await p.goto(URL);
  const ids=await p.evaluate(()=>{const A=DATA.svincolati.slice().sort((x,y)=>(y.g||0)-(x.g||0));return A.filter(x=>x.r==='P').slice(0,2).concat(A.filter(x=>x.r!=='P').slice(0,20)).map(x=>x.fid)});
  await p.evaluate(ids=>localStorage.setItem('b11rosa',JSON.stringify({nome:'Prova',ids})),ids);await p.reload();
  const r=await p.evaluate(()=>({base:!!(DATA.seriea&&DATA.seriea.base),G:DATA.giocatori.map(x=>({n:x.nome,pg:x.pg,st:x.stato,v:x.v,ev:x.ev,p:x.p,u:/out|squal/.test(x.stato)}))}));
  if(r.base){
    for(const x of r.G){
      if(x.pg>.70)err.push(`${x.n}: probabilità di segnare ${Math.round(x.pg*100)}% (oltre 1,2 gol attesi)`);
      if(x.st==='bal')err.push(`${x.n}: ballottaggio inventato`);
      if(!x.u&&x.ev>0&&Math.abs(x.v-x.ev)>.05)err.push(`${x.n}: valore in campo ${x.v} diverso da quello in panchina ${x.ev}`)}
    /* chi non ha dati (fuori dall'elenco marcatori) non vale più di chi ha segnato davvero: svincolati, stesso avversario neutro */
    const U=await p.evaluate(()=>{const o=[];for(const r of 'DCA'){const L=DATA.svincolati.filter(x=>x.r===r&&x.v!=null);const ign=L.filter(x=>x.gk===false);const ok=L.filter(x=>x.gk!==false&&3*x.g+x.a>=10);
      if(!ign.length||!ok.length)continue;const a=ign.sort((x,y)=>y.v-x.v)[0],b=ok.sort((x,y)=>x.v-y.v)[0];if(a.v>=b.v)o.push(`${a.nome} senza dati (${a.v}) vale più di ${b.nome} con ${b.g} gol e ${b.a} assist (${b.v})`)}return o});
    err.push(...U);
    await p.click('[data-tab="notizie"]');if(/Ballottaggio/.test(await p.textContent('[data-pane="notizie"]')))err.push('Notizie: "Ballottaggio" nel modo base')}
  else console.log('pagina base: dati non in modo base, controllo solo errori JS');
  for(const e of err)console.log('SBAGLIATO',e);console.log('pagina base: errori',err.length);await b.close();process.exit(err.length?1:0)})();
