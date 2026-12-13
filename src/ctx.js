/* Lega e squadra scelte: Zio League di serie, oppure una lega importata dal file Excel delle rose di Leghe (resta sul dispositivo). */
const CTX=(()=>{
const LS=(k,d)=>{try{const v=localStorage.getItem(k);return v?JSON.parse(v):d}catch(e){return d}};
const ORIG={mia:DATA.lega.mia,nome:DATA.lega.nome,teams:DATA.lega.squadre.map(s=>s.nome)};
const C=LS('b11ctx',null)||{lega:'zio',team:ORIG.mia};
const LEGHE=LS('b11leghe',{});
const nrm=s=>(s||'').normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9 ]/g,' ').replace(/\s+/g,' ').trim();
const CL={ATA:'atalanta',BOL:'bologna',CAG:'cagliari',COM:'como',FIO:'fiorentina',FRO:'frosinone',GEN:'genoa',INT:'inter',JUV:'juventus',LAZ:'lazio',LEC:'lecce',MIL:'milan',MON:'monza',NAP:'napoli',PAR:'parma',ROM:'roma',SAS:'sassuolo',TOR:'torino',UDI:'udinese',VEN:'venezia'};
const SA=(DATA.seriea&&DATA.seriea.p)||[];
const saBy={},saName={};for(const p of SA){saBy[p[0]]=p;saBy[nrm(p[1])+'|'+(CL[p[3]]||'')]=p;(saName[nrm(p[1])]=saName[nrm(p[1])]||[]).push(p)}
const findSA=(n,club)=>saBy[nrm(n)+'|'+club]||((saName[nrm(n)]||[]).length===1?saName[nrm(n)][0]:null);
let custom=false;
if(C.lega!=='zio'&&LEGHE[C.lega]){custom=true;const I=LEGHE[C.lega];const old=DATA.lega;
  const sch=Object.assign({},old.schede||{});
  const squadre=I.squadre.map(s=>({nome:s.nome,allenatore:'',cred:s.cred,rosa:s.rosa.map(x=>[x[0],x[1],x[2],x[3]]),costi:s.rosa.map(x=>x[4])}));
  DATA.lega={nome:I.nome,mia:C.team,giornata_lega:null,squadre,abbinamenti:I.abbinamenti||[],classifica:[],formazioni:{},live:{},probabili:old.probabili||{},schede:sch,scambi:[],calendario:null,imp:true}}
const team=C.team||DATA.lega.mia;
if(!DATA.lega.squadre.some(s=>s.nome===team))return{custom:false,orig:ORIG,leghe:LEGHE,cur:{lega:'zio',team:ORIG.mia},nrm,findSA,CL};
if(team!==ORIG.mia)custom=true;
if(custom){const Lg=DATA.lega;Lg.mia=team;const S=Lg.squadre.find(s=>s.nome===team);const PRB=Lg.probabili||{},SCH=Lg.schede||(Lg.schede={});
  const gi=Math.max(1,(DATA.giornata||15)-1);
  const G=S.rosa.map((x,i)=>{const [r,nome,club,fid]=x;const sa=fid!=null?saBy[fid]:null;let k=fid!=null?SCH[fid]:null;
    if(!k&&sa){k=SCH[fid]={mv:sa[5],fm:sa[6],pv:sa[4],gol:sa[7],ass:sa[9],amm:sa[10],esp:sa[11],rig:null,pg:sa[4]}}
    const q=fid!=null?PRB[fid]:null;let p,stato;
    if(q){p=+q.slice(1)||0;stato=q[0]==='s'?(p>=60?'tit':'dub'):'pan'}
    else{const pv=k&&k.pv!=null?k.pv:0;p=Math.round(Math.min(.9,pv/gi)*100);stato=p>=60?'tit':p>=25?'pan':'out';if(p<5)p=5}
    const pg=k?(k.pg??k.pv??0):0,tt=k&&k.tit!=null?k.tit:Math.round(pg*.8);
    const id='t'+(fid!=null?fid:i);if(fid!=null&&IMG2['f'+fid]&&!IMG[id])IMG[id]=IMG2['f'+fid];
    return{id,fid,nome,r,club,p,stato,xfm:k&&k.fm||5.8,fm:k&&k.fm||5.8,mv:k&&k.mv||6,rig:k&&k.rig===1?1:0,g:k&&k.gol||0,a:k&&k.ass||0,news:'',pg,min:Math.round(tt*85+(pg-tt)*25),xg:0,xa:0,tit:pg?Math.round(tt/gi*100):0,ult5:k&&k.ult5||'',voti5:k&&k.voti5||''}});
  /* la squadra di serie (con i dati completi) diventa una delle altre: probabili, schede, figurine e formazione salvata restano visibili */
  {const OS=Lg.squadre.find(s=>s.nome===ORIG.mia),OG=DATA.giocatori,OSAL=DATA.salvata;Lg.probabili=Lg.probabili||{};const PB=Lg.probabili;
   if(OS&&OG&&team!==ORIG.mia){const fidOf=p=>{const e=OS.rosa.find(y=>y[1]===p.nome&&y[2]===p.club)||OS.rosa.find(y=>nrm(y[1]).split(' ')[0]===nrm(p.nome).split(' ')[0]&&y[2]===p.club);if(!e)return null;if(e[3]==null)e[3]='b'+p.id;return e[3]};const by={};
    for(const p of OG){const f=fidOf(p);by[p.id]=f;if(f==null)continue;if(PB[f]==null)PB[f]=(['tit','dub','bal'].includes(p.stato)?'s':'r')+p.p;
      if(!SCH[f])SCH[f]={mv:p.mv,fm:p.fm,pv:p.pg,gol:p.g,ass:p.a,rig:p.rig===1?1:null,ult5:p.ult5||'',voti5:p.voti5||'',pg:p.pg,tit:p.pg?Math.round(p.pg*(p.tit||0)/100):0};if(!IMG2['f'+f]&&IMG[p.id])IMG2['f'+f]=IMG[p.id]}
    Lg.formazioni=Lg.formazioni||{};if(!Lg.formazioni[ORIG.mia]&&OSAL&&OSAL.titolari&&OSAL.titolari.length){const mk=id=>{const f=by[id];const e=f!=null&&OS.rosa.find(y=>y[3]===f);return e?[e[0],e[1],e[2]]:null};
      Lg.formazioni[ORIG.mia]={modulo:OSAL.modulo,tit:OSAL.titolari.map(mk).filter(Boolean),pan:(OSAL.panchina||[]).map(mk).filter(Boolean)}}}}
  DATA.giocatori=G;DATA.squadra=team;
  const F=Lg.formazioni&&Lg.formazioni[team];const idOf=(n,c)=>{const g=G.find(p=>p.nome===n&&p.club===c);return g&&g.id};
  DATA.salvata=F?{modulo:F.modulo,titolari:F.tit.map(x=>idOf(x[1],x[2])).filter(Boolean),panchina:(F.pan||[]).map(x=>idOf(x[1],x[2])).filter(Boolean)}:{modulo:'3-4-3',titolari:[],panchina:[],auto:true};
  if(DATA.salvata.titolari.length!==11)DATA.salvata={modulo:'3-4-3',titolari:[],panchina:[],auto:true};
  DATA.crediti=S.cred!=null?S.cred:null;DATA.rosa_qa={};DATA.piano_asta=[];DATA.storico={};DATA.live={};
  const opp=(Lg.abbinamenti||[]).find(a=>a.includes(team));
  if(!opp&&C.opp&&Lg.squadre.some(s=>s.nome===C.opp))Lg.abbinamenti=[[team,C.opp]].concat((Lg.abbinamenti||[]).filter(a=>!a.includes(C.opp)))}
return{custom,orig:ORIG,leghe:LEGHE,cur:C,nrm,findSA,CL};
})();
/* Lettura del file .xlsx (zip) senza librerie. */
async function xlsxGrid(buf){const u=new Uint8Array(buf),dv=new DataView(buf);let e=u.length-22;while(e>=0&&dv.getUint32(e,true)!==0x06054b50)e--;if(e<0)throw new Error('zip');
  const n=dv.getUint16(e+10,true);let o=dv.getUint32(e+16,true);const F={};
  for(let i=0;i<n;i++){const m=dv.getUint16(o+10,true),cs=dv.getUint32(o+20,true),nl=dv.getUint16(o+28,true),xl=dv.getUint16(o+30,true),cl=dv.getUint16(o+32,true),lo=dv.getUint32(o+42,true);
    const name=new TextDecoder().decode(u.subarray(o+46,o+46+nl));F[name]={m,cs,lo};o+=46+nl+xl+cl}
  const rd=async nm=>{const f=F[nm];if(!f)return null;const ln=dv.getUint16(f.lo+26,true),lx=dv.getUint16(f.lo+28,true);const d=u.subarray(f.lo+30+ln+lx,f.lo+30+ln+lx+f.cs);
    if(f.m===0)return new TextDecoder().decode(d);const s=new Blob([d]).stream().pipeThrough(new DecompressionStream('deflate-raw'));return await new Response(s).text()};
  const X=s=>new DOMParser().parseFromString(s,'application/xml');
  const ss=[];const sx=await rd('xl/sharedStrings.xml');if(sx)for(const si of X(sx).getElementsByTagName('si'))ss.push([...si.getElementsByTagName('t')].map(t=>t.textContent).join(''));
  const sh=Object.keys(F).filter(k=>/^xl\/worksheets\/sheet\d+\.xml$/.test(k)).sort()[0];const doc=X(await rd(sh));const G=[];
  for(const c of doc.getElementsByTagName('c')){const ref=c.getAttribute('r')||'';const m=ref.match(/^([A-Z]+)(\d+)$/);if(!m)continue;let col=0;for(const ch of m[1])col=col*26+ch.charCodeAt(0)-64;
    const t=c.getAttribute('t');const v=c.getElementsByTagName('v')[0];let val=v?v.textContent:'';if(t==='s')val=ss[+val]||'';else if(t==='inlineStr'){val=[...c.getElementsByTagName('t')].map(x=>x.textContent).join('')}
    (G[+m[2]-1]=G[+m[2]-1]||[])[col-1]=val}
  return G}
function rosePars(G){const R=['P','D','C','A'];const head=(G[0]||[])[0]||'';const nome=String(head).replace(/^Rose lega\s*/i,'').trim()||'Lega';const url=String((G[1]||[])[0]||'');
  const T=[];const cur={};for(const row of G){if(!row)continue;for(const off of [0,5]){const c=[row[off],row[off+1],row[off+2],row[off+3]];const a=c[0]==null?'':String(c[0]).trim();
    if(!a)continue;if(R.includes(a)&&c[1]&&cur[off]){cur[off].rosa.push([a,String(c[1]).replace(/\*$/,'').trim(),String(c[2]||'').trim(),+c[3]||0])}
    else if(/^Crediti/i.test(a)&&cur[off]){cur[off].cred=+(a.match(/-?\d+/)||[0])[0]}
    else if(a!=='Ruolo'&&!c[1]&&!/^(Rose lega|https?:|\*)/i.test(a)){cur[off]={nome:a,rosa:[],cred:null};T.push(cur[off])}}}
  const squadre=T.filter(t=>t.rosa.length).map(t=>({nome:t.nome,cred:t.cred,rosa:t.rosa.map(([r,n,sq,cost])=>{const club=CTX.CL[sq.toUpperCase()]||sq.toLowerCase();const s=CTX.findSA(n,club);return[r,n,s?(CTX.CL[s[3]]||club):club,s?s[0]:null,cost]})}));
  const id=(url.match(/fantacalcio\.it\/([a-z0-9-]+)/)||[])[1]||CTX.nrm(nome).replace(/ /g,'-');
  return{id,nome,url,squadre,agg:new Date().toISOString()}}
function ctxSet(c){localStorage.setItem('b11ctx',JSON.stringify(c));location.hash='';location.reload()}
function ctxDialog(){const d=document.getElementById('dlg');const L=CTX.leghe;const cur=CTX.cur;
  const blk=(id,nome,teams,del)=>`<div class="box"><h3>${esc(nome)}${del?` <button class="lk" data-ldel="${esc(id)}">✕</button>`:''}</h3><div class="chips">${teams.map(t=>`<button class="chip${cur.lega===id&&cur.team===t?' on':''}" data-lg="${esc(id)}" data-tm="${esc(t)}">${typeof fcr==='function'&&id==='zio'?fcr(t)+' ':''}${esc(t)}</button>`).join('')}</div></div>`;
  const zioTeams=CTX.orig.teams;const IL=cur.lega!=='zio'&&L[cur.lega];
  const oppB=IL?`<div class="box"><h3>Avversario</h3><div class="chips">${IL.squadre.map(s=>s.nome).filter(t=>t!==cur.team).map(t=>`<button class="chip${cur.opp===t?' on':''}" data-op="${esc(t)}">${esc(t)}</button>`).join('')}</div></div>`:'';
  const PAL=[['ardesia','Ardesia','#22272e'],['nord','Notte blu','#2e3440'],['grafite','Grafite','#201f1d'],['verde','Verde','#0e2219']];let pal='ardesia';try{pal=localStorage.getItem('b11pal')||'ardesia'}catch(e){}
  const palB=`<div class="box"><h3>Colori</h3><div class="pals">${PAL.map(([k,n,c])=>`<button type="button" data-pal="${k}" aria-pressed="${k===pal}"><i style="background:${c}"></i>${n}</button>`).join('')}</div></div>`;
  d.innerHTML=`<form method="dialog"><h2>Lega e squadra</h2>${oppB}${blk('zio',CTX.orig.nome,zioTeams,false)}${Object.values(L).map(l=>blk(l.id,l.nome,l.squadre.map(s=>s.nome),true)).join('')}
    <label class="btn" style="display:inline-block;margin-top:8px">Importa rose (.xlsx)<input type="file" id="ximp" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden></label> <span class="note" id="xmsg"></span>
    <p style="margin-top:12px"><button class="btn">Chiudi</button></p></form>`;
  d.querySelectorAll('[data-pal]').forEach(b=>b.onclick=e=>{e.preventDefault();const k=b.dataset.pal;try{localStorage.setItem('b11pal',k)}catch(x){}if(k==='verde')delete document.documentElement.dataset.pal;else document.documentElement.dataset.pal=k;d.querySelectorAll('[data-pal]').forEach(x=>x.setAttribute('aria-pressed',x===b))});
  d.querySelectorAll('[data-lg]').forEach(b=>b.onclick=e=>{e.preventDefault();ctxSet({lega:b.dataset.lg,team:b.dataset.tm})});
  d.querySelectorAll('[data-op]').forEach(b=>b.onclick=e=>{e.preventDefault();ctxSet(Object.assign({},cur,{opp:b.dataset.op}))});
  d.querySelectorAll('[data-ldel]').forEach(b=>b.onclick=e=>{e.preventDefault();delete L[b.dataset.ldel];localStorage.setItem('b11leghe',JSON.stringify(L));if(cur.lega===b.dataset.ldel)ctxSet({lega:'zio',team:CTX.orig.mia});else ctxDialog()});
  d.querySelector('#ximp').onchange=async ev=>{const f=ev.target.files[0];const msg=d.querySelector('#xmsg');if(!f)return;try{const lg=rosePars(await xlsxGrid(await f.arrayBuffer()));
    if(!lg.squadre.length)throw new Error('vuoto');const miss=lg.squadre.reduce((s,t)=>s+t.rosa.filter(x=>x[3]==null).length,0);
    L[lg.id]=lg;localStorage.setItem('b11leghe',JSON.stringify(L));ctxDialog();const m2=document.querySelector('#xmsg');if(m2)m2.textContent=lg.nome+': '+lg.squadre.length+' squadre'+(miss?' · '+miss+' non trovati':'')}catch(e){msg.textContent='File non valido'}};
  if(!d.open)d.showModal()}
/* La squadra scelta (e il suo avversario) per le notifiche: all'APK/exe con B11Native.setCtx, alla web app in window.__b11ctx (stesso testo). */
try{let cx='';if(CTX.custom){const Lg=DATA.lega;const S=Lg.squadre.find(s=>s.nome===Lg.mia);const ab=(Lg.abbinamenti||[]).find(a=>a.includes(Lg.mia));const opp=ab?ab.find(x=>x!==Lg.mia):'';const O=Lg.squadre.find(s=>s.nome===opp);
  cx=JSON.stringify({team:Lg.mia,opp,p:S.rosa.map(x=>[x[1],x[2],'mine']).concat(O?O.rosa.map(x=>[x[1],x[2],'opp']):[])})}
  window.__b11ctx=cx;if(window.B11Native&&B11Native.setCtx)B11Native.setCtx(cx)}catch(e){}
/* Schermata d'ingresso: la prima volta (anche per gli amici) si sceglie lega e squadra; poi si cambia dal tasto in alto. */
(function(){let st=null;try{st=localStorage.getItem('b11ctx')}catch(e){}if(st)return;
  const w=document.createElement('div');w.id='welcome';w.setAttribute('role','dialog');w.setAttribute('aria-label','Scegli lega e squadra');document.body.appendChild(w);document.documentElement.classList.add('wlon');
  let lg=null,tm=null;
  const draw=()=>{const L=CTX.leghe;const leghe=[{id:'zio',nome:CTX.orig.nome,n:CTX.orig.teams.length}].concat(Object.values(L).map(l=>({id:l.id,nome:l.nome,n:l.squadre.length})));
    const teams=!lg?[]:lg==='zio'?CTX.orig.teams:(L[lg]?L[lg].squadre.map(s=>s.nome):[]);
    w.innerHTML=`<div class="wlin"><p class="wlb">⚽ FantaAI</p><h1>Benvenuto</h1><p class="wls">Formazione consigliata, live, mercato e asta per la tua squadra di fantacalcio.</p>
      <h2><span>1</span> La tua lega</h2><div class="wll">${leghe.map(x=>`<button type="button" data-wlg="${esc(x.id)}" aria-pressed="${x.id===lg}"><b>${esc(x.nome)}</b><small>${x.n} squadre</small></button>`).join('')}
      <label class="wlimp"><b>+ Un'altra lega</b><small>Carica il file delle rose di Leghe Fantacalcio</small><input type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden></label></div>
      <p class="note" id="wlmsg">Il file si scarica da Leghe Fantacalcio: Rose, menu ⁝, Scarica XLSX. Resta solo sul tuo telefono.</p>
      <h2 class="${lg?'':'wloff'}"><span>2</span> La tua squadra</h2><div class="chips wlt" id="wlteams">${lg?teams.map(t=>`<button type="button" data-wtm="${esc(t)}" aria-pressed="${t===tm}">${typeof fcr==='function'&&lg==='zio'?fcr(t)+' ':''}${esc(t)}</button>`).join(''):'<p class="note">Prima scegli la lega qui sopra.</p>'}</div>
      <button type="button" class="wlgo" data-wgo ${tm?'':'disabled'}>${tm?'Entra come '+esc(tm):lg?'Scegli la tua squadra':'Scegli la lega'}</button>
      <p class="note">Puoi cambiare lega e squadra quando vuoi dal tasto in alto, accanto a FantaAI.</p></div>`};
  w.addEventListener('click',e=>{const a=e.target.closest('[data-wlg]');if(a){lg=a.dataset.wlg;tm=null;draw();const s=w.querySelector('#wlteams');if(s)s.scrollIntoView({block:'center',behavior:'smooth'});return}
    const b=e.target.closest('[data-wtm]');if(b){tm=b.dataset.wtm;draw();w.querySelector('[data-wgo]').scrollIntoView({block:'nearest',behavior:'smooth'});return}
    if(e.target.closest('[data-wgo]')&&tm)ctxSet({lega:lg,team:tm})});
  w.addEventListener('change',async e=>{const f=e.target.files&&e.target.files[0];if(!f)return;const msg=w.querySelector('#wlmsg');try{const x=rosePars(await xlsxGrid(await f.arrayBuffer()));if(!x.squadre.length)throw new Error('vuoto');
      CTX.leghe[x.id]=x;localStorage.setItem('b11leghe',JSON.stringify(CTX.leghe));lg=x.id;tm=null;draw()}catch(err){msg.textContent='Questo file non sembra quello delle rose di Leghe. Riprova con il file XLSX scaricato da Rose.'}});
  draw()})();
