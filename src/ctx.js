/* La mia rosa: ogni utente sceglie i suoi giocatori dalla lista della Serie A (DATA.seriea, statistiche vere elaborate dal robot).
   Resta solo sul dispositivo (localStorage b11rosa = {nome, ids:[id giocatore]}). Niente leghe, niente dati di Fantacalcio.it. */
const CTX=(()=>{
const LS=(k,d)=>{try{const v=localStorage.getItem(k);return v?JSON.parse(v):d}catch(e){return d}};
const nrm=s=>LAT(s).normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase().replace(/[^a-z0-9 ]/g,' ').replace(/\s+/g,' ').trim();
const IC={};for(const k in CODE)IC[CODE[k]]=k;
const S=DATA.seriea||{},C={};(S.cols||[]).forEach((c,i)=>C[c]=i);
const X=S.x||{};
/* ruolo come nella lega dell'utente (b11ruoli = {id: 'P'|'D'|'C'|'A'}, scelto nella schermata della rosa): vale in tutta l'app.
   football-data dà solo reparti (le ali finiscono in A); 'ri' = ruolo da controllare (fonti non d'accordo, robot/ruoli.py). */
const RU={},RU0={},RI={};{const o=LS('b11ruoli',{});if(o&&typeof o==='object')for(const k in o)if(typeof o[k]==='string'&&/^[PDCA]$/.test(o[k]))RU[k]=o[k]}
(S.p||[]).forEach(r=>{RU0[r[0]]=r[2];if(C.ri!=null&&r[C.ri])RI[r[0]]=1;if(RU[r[0]])r[2]=RU[r[0]]});
const clubOf=sq=>IC[sq]||String(sq||'').toLowerCase();
/* motivi degli indisponibili (API in inglese) in parole semplici */
const INJ=[[/suspend|red card|yellow card/i,'squalificato'],[/knee/i,'infortunio al ginocchio'],[/ankle/i,'infortunio alla caviglia'],[/hamstring|thigh|muscle|calf|groin/i,'problema muscolare'],[/illness|virus|flu/i,'malato'],[/knock|bruise/i,'botta'],[/injur/i,'infortunato'],[/inactive|coach|lack of fitness/i,'non convocato']];
const injIt=r=>{for(const [re,t] of INJ)if(re.test(r||''))return t;return r?'indisponibile':''};
/* gol/assist sconosciuti (football-data dà solo la classifica marcatori): per i calcoli una stima prudente dal ruolo e dalle
   giornate giocate, mai sopra i gol dell'ultimo dell'elenco (S.mm); a schermo "—" (p.gk/p.ak false) */
const GM=Math.max(0,(DATA.giornata||1)-1),EG={P:0,D:.04,C:.08,A:.2},EA={P:0,D:.05,C:.07,A:.07};
/* gol: se l'elenco marcatori non è pieno (mm assente) chi non c'è non ha segnato (salvo nomi non abbinati): 0, non una stima.
   Prima gli si davano 2 gol da attaccante e passava davanti a chi ne aveva segnati davvero 3 con 4 assist (Sulemana su Kvernadze). */
const stima=(x,r,mm,gol)=>{if(gol&&S.base&&mm==null)return 0;let v=Math.round(x[r]*GM*.6);if(mm!=null)v=Math.min(v,Math.max(0,mm-1));return v};
const row2p=r=>{const g=k=>C[k]!=null?r[C[k]]:null;const id='s'+r[0];const x=X[String(r[0])]||{};const inj=x.inj;const why=inj?injIt(inj[1]):'';
  const pres=g('pv')||0;
  /* modo base (senza minuti né titolarità): nessun 50% inventato, il giocatore conta come disponibile salvo notizie */
  const stato=x.st||(S.base?'tit':'pan');const p=x.p!=null?x.p:S.base?100:5;
  /* minuti mancanti (football-data non li dà): dalle presenze, o metà delle giornate giocate; senza, i gol a partita esplodono */
  const min=g('min')||(S.base?(pres?pres*75:GM*45):0);
  const news=inj?(inj[0]==='out'?(why==='squalificato'?'Squalificato':'Fuori: '+why)+' (indisponibili annunciati).':'In dubbio: '+why+'.'):
    S.base?'':stato==='tit'?`Titolare di recente (${p}%).`:stato==='bal'?`A volte titolare di recente (${p}%).`:`Gioca poco di recente (${p}%).`;
  return{id,fid:r[0],nome:r[1],r:r[2],club:clubOf(r[3]),p,stato:inj&&inj[0]==='out'?(why==='squalificato'?'squal':'out'):stato,
    mv:g('mv')||6,fm:g('fm')||6,xfm:g('fm')||6,rig:g('rig')||0,gk:g('gol')!=null,ak:g('ass')!=null,g:g('gol')!=null?g('gol'):stima(EG,r[2],S.mm,1),a:g('ass')!=null?g('ass'):stima(EA,r[2],S.mm),amm:g('amm')||0,esp:g('esp')||0,gs:g('gs')||0,rp:g('rp')||0,cs:g('cs')||0,
    pg:pres,pres,min,xg:g('gol')!=null?g('gol'):stima(EG,r[2],S.mm,1),xa:g('ass')!=null?g('ass'):stima(EA,r[2],S.mm),tit:g('tit')||0,ult5:x.ult5||'',voti5:x.voti5||'',news,cerca:nrm(r[1]+' '+String(g('cg')||'').replace(/\|/g,' '))}};
const ALL=(S.p||[]).map(row2p);const byFid={};ALL.forEach(p=>byFid[p.fid]=p);
/* prezzo stimato (crediti, base 500 per rosa): nostro, dal rendimento in stagione. Percentile nel ruolo al cubo, così pochi big costano tanto e i più vanno a 1-5. */
{const MAXQ={P:26,D:32,C:45,A:60};const sc=p=>p.g+.5*p.a+Math.max(0,p.fm-6)*2*Math.min(1,p.pres/8)+p.tit/25+(p.rig?1:0);
  for(const r of 'PDCA'){const L=ALL.filter(p=>p.r===r).sort((x,y)=>sc(x)-sc(y));const n=L.length;/* a pari punteggio stesso prezzo (senza statistiche tutti a 1) */
  L.forEach((p,i)=>{let j=i;while(j>0&&sc(L[j-1])===sc(p))j--;const q=n>1?j/(n-1):0;p.qa=Math.max(1,Math.round(1+(MAXQ[r]-1)*q*q*q))})}}
let R=LS('b11rosa',null);
if(R&&!Array.isArray(R.ids))R=null;
/* se la fonte cambia (es. da football-data.org ad API-Football) gli id cambiano: si ritrovano per nome e club */
if(R&&R.nomi){const ix={},sx={};ALL.forEach(p=>{ix[nrm(p.nome)+'|'+p.club]=p.fid;const w=nrm(p.nome).split(' ').pop();const k=w+'|'+p.club;sx[k]=sx[k]===undefined?p.fid:null});
  R.ids=R.ids.map(f=>{if(byFid[f])return f;const n=R.nomi[f];if(!n)return f;const [nm,cl]=n.split('|');return ix[nrm(nm)+'|'+cl]??sx[nrm(nm).split(' ').pop()+'|'+cl]??f})}
const mine=R?R.ids.map(f=>byFid[f]).filter(Boolean):[];
const persi=R?R.ids.filter(f=>!byFid[f]).length:0;
DATA.giocatori=mine;
DATA.svincolati=ALL.filter(p=>!R||!R.ids.includes(p.fid));
DATA.lega={nome:'',mia:(R&&R.nome)||'La mia squadra',squadre:[],abbinamenti:[],formazioni:{},classifica:[],schede:{},probabili:{},calendario:null};
DATA.salvata={modulo:'3-4-3',titolari:[],panchina:[],auto:true};
DATA.live=DATA.live||{};
return{rosa:R,all:ALL,byFid,persi,nrm,injIt,clubOf,RU,RU0,RI};
})();
/* Per le notifiche: all'APK/exe con B11Native.setCtx, alla web app in window.__b11ctx (stesso formato di prima: p = [nome, club, 'mine']). */
try{const cx=CTX.rosa?JSON.stringify({team:DATA.lega.mia,opp:'',p:DATA.giocatori.map(p=>[p.nome,p.club,'mine'])}):'';
  window.__b11ctx=cx;if(window.B11Native&&B11Native.setCtx)B11Native.setCtx(cx)}catch(e){}
/* Scelta della rosa: schermata d'ingresso la prima volta, poi dalla scheda Rosa (Modifica la rosa). */
function rosaPicker(){
  const crest=t=>`<span class="crest t" style="background:${COL[t]||'#666'}">${esc(CODE[t]||String(t).slice(0,3).toUpperCase())}</span>`;
  const R0=CTX.rosa||{nome:'',ids:[]};const sel=new Set(R0.ids.filter(f=>CTX.byFid[f]));let nome=R0.nome||'',q='',ru='',club='';
  const w=document.createElement('div');w.id='welcome';w.setAttribute('role','dialog');w.setAttribute('aria-label','La tua rosa');document.body.appendChild(w);document.documentElement.classList.add('wlon');
  const RN={P:'Portieri',D:'Difensori',C:'Centrocampisti',A:'Attaccanti'};const NEED={P:3,D:8,C:8,A:6};
  const ov=Object.assign({},CTX.RU);const rr=f=>ov[f]||CTX.RU0[f];const RN1={P:'Portiere',D:'Difensore',C:'Centrocampista',A:'Attaccante'};const unc=f=>CTX.RI[f]&&!ov[f];
  const badge=f=>`<span class="rl r${rr(f)}">${rr(f)}${unc(f)?'<i class="rq">?</i>':''}</span>`;
  const cnt=r=>[...sel].filter(f=>rr(f)===r).length;
  const counts=()=>['P','D','C','A'].map(r=>cnt(r)>NEED[r]?`<b class="rpover">${r} ${cnt(r)}/${NEED[r]} ⚠</b>`:r+' '+cnt(r)+'/'+NEED[r]).join(' · ');
  const ok=()=>cnt('P')>=1&&sel.size>=11;
  const list=()=>{const n=CTX.nrm(q);let L=CTX.all.filter(p=>(!ru||rr(p.fid)===ru)&&(!club||p.club===club)&&(!n||(p.cerca||CTX.nrm(p.nome)).includes(n)));
    L.sort((a,b)=>'PDCA'.indexOf(rr(a.fid))-'PDCA'.indexOf(rr(b.fid))||(b.pres-a.pres)||a.nome.localeCompare(b.nome));const tot=L.length;L=L.slice(0,40);
    return (L.length?`<div class="rpl">${L.map(p=>`<button type="button" class="rpi" data-rp="${p.fid}" aria-pressed="${sel.has(p.fid)}">${badge(p.fid)}<span class="rpn">${esc(p.nome)}</span><span class="rpc">${crest(p.club)}</span></button>`).join('')}</div>`:'<p class="note">Nessun giocatore trovato.</p>')+(tot>L.length?`<p class="note">Altri ${tot-L.length}: scrivi il nome o scegli il club.</p>`:'')};
  const mineH=()=>sel.size?`<div class="rpm">${['P','D','C','A'].map(r=>[...sel].filter(f=>rr(f)===r).map(f=>{const p=CTX.byFid[f];return `<span class="rpmi"><button type="button" class="rl r${r} rlb" data-rrole="${f}" aria-label="${esc(p.nome)}: ${RN1[r]}${unc(f)?', da controllare':''}. Tocca per cambiare ruolo">${r}${unc(f)?'<i class="rq">?</i>':''}</button><button type="button" class="chip on" data-rp="${f}" aria-label="Togli ${esc(p.nome)}">${esc(p.nome)} ✕</button></span>`}).join('')).join('')}</div><p class="note">Tocca la lettera per mettere il ruolo della tua lega${[...sel].some(unc)?' · <b>?</b> = da controllare':''}.</p>`:'<p class="note">Tocca i giocatori qui sotto per aggiungerli.</p>';
  const draw=()=>{w.innerHTML=`<div class="wlin"><p class="wlb"><img class="blogo" src="${window.APPICON||''}" alt=""> FantaBussola</p><h1>${CTX.rosa?'La tua rosa':'Benvenuto'}</h1>
    <p class="wls">Scegli i giocatori della tua squadra di fantacalcio: ti consigliamo formazione, scambi e asta in base alle statistiche vere delle partite.</p>
    <label class="rpname"><span>Nome della squadra</span><input type="text" data-rname maxlength="30" placeholder="La mia squadra" value="${esc(nome)}"></label>
    <h2><span>${sel.size}</span> I tuoi giocatori <small class="note">${counts()}</small></h2><div id="rpmine">${mineH()}</div>
    <div class="lstf rpf"><input type="search" data-rq placeholder="Cerca giocatore" aria-label="Cerca giocatore" value="${esc(q)}">
    <select data-rc aria-label="Club"><option value="">Tutti i club</option>${Object.keys(CODE).sort().map(c=>`<option value="${c}"${club===c?' selected':''}>${esc(c[0].toUpperCase()+c.slice(1))}</option>`).join('')}</select></div>
    <div class="chips" role="group" aria-label="Ruolo">${[['','Tutti'],['P','P'],['D','D'],['C','C'],['A','A']].map(([v,l])=>`<button type="button" data-rr="${v}" aria-pressed="${ru===v}"${v?` aria-label="${RN[v]}"`:''}>${l}</button>`).join('')}</div>
    <div id="rplist">${list()}</div>
    <button type="button" class="wlgo" data-rgo ${ok()?'':'disabled'}>${ok()?'Fatto':cnt('P')<1?'Aggiungi almeno un portiere':'Aggiungi almeno 11 giocatori'}</button>
    ${CTX.rosa?'<button type="button" class="btn" data-rno>Annulla</button>':''}<p class="note">La rosa resta solo su questo dispositivo. Si cambia dalla scheda Rosa.</p></div>`};
  const part=()=>{w.querySelector('#rplist').innerHTML=list();w.querySelector('#rpmine').innerHTML=mineH();const h=w.querySelector('h2');h.innerHTML=`<span>${sel.size}</span> I tuoi giocatori <small class="note">${counts()}</small>`;
    const g=w.querySelector('[data-rgo]');g.disabled=!ok();g.textContent=ok()?'Fatto':cnt('P')<1?'Aggiungi almeno un portiere':'Aggiungi almeno 11 giocatori'};
  w.addEventListener('click',e=>{const b=e.target.closest('[data-rp]');if(b){const f=+b.dataset.rp;if(sel.has(f))sel.delete(f);else sel.add(f);part();return}
    const ro=e.target.closest('[data-rrole]');if(ro){const f=+ro.dataset.rrole;ov[f]='ACDP'['ACDP'.indexOf(rr(f))+1]||'A';part();const b2=w.querySelector(`[data-rrole="${f}"]`);if(b2)b2.focus();return}
    const r=e.target.closest('[data-rr]');if(r){ru=r.dataset.rr;w.querySelectorAll('[data-rr]').forEach(x=>x.setAttribute('aria-pressed',x===r));part();return}
    if(e.target.closest('[data-rno]')){w.remove();document.documentElement.classList.remove('wlon');return}
    if(e.target.closest('[data-rgo]')&&ok()){try{if(Object.keys(ov).length)localStorage.setItem('b11ruoli',JSON.stringify(ov));else localStorage.removeItem('b11ruoli');localStorage.setItem('b11rosa',JSON.stringify({nome:nome.trim(),ids:[...sel],nomi:Object.fromEntries([...sel].map(f=>[f,CTX.byFid[f].nome+'|'+CTX.byFid[f].club]))}))}catch(x){}location.hash='';location.reload()}});
  w.addEventListener('input',e=>{if(e.target.matches('[data-rq]')){q=e.target.value;part()}else if(e.target.matches('[data-rname]'))nome=e.target.value});
  w.addEventListener('change',e=>{if(e.target.matches('[data-rc]')){club=e.target.value;part()}});
  draw()}
if(!CTX.rosa||!DATA.giocatori.length){if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',rosaPicker);else rosaPicker()}
