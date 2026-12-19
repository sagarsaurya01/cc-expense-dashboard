let ALL = [];
let MONTH = '';
const REVIEWED = {};              // merchantKey -> chosen category (approved)
const CATS = ['Food','Travel','Subscription','Shopping','Fuel','Medical','Telecom',
  'Electricity','Card Fees','Upgrad','EMI','Business','Insurance','Health','Payment','Refund','Other'];

/* ---------- helpers ---------- */
const sum = (rows,f)=>rows.reduce((s,r)=>s+(Number(r[f])||0),0);
function merchantKey(m){
  const t=String(m||'').toUpperCase().replace(/[^A-Z0-9 ]/g,' ').trim().split(/\s+/);
  return (t[0]||'(blank)')+(t[1]&&t[1].length>2?' '+t[1]:'');  // brand = first 1-2 tokens
}
function guessCat(rows){
  const c={}; rows.forEach(r=>{const k=r.sub1||'Other';c[k]=(c[k]||0)+1;});
  return Object.entries(c).sort((a,b)=>b[1]-a[1])[0][0];
}
function monthRows(){ return MONTH ? ALL.filter(r=>r.month===MONTH) : ALL; }

/* ---------- KPIs ---------- */
function kpis(rows, pending){
  const db=sum(rows,'db'), cr=sum(rows,'cr');
  k('k-spend',fmt2(db)); k('k-paid',fmt2(cr)); k('k-net',fmt2(db-cr));
  k('k-review',pending); k('k-review-d',pending===1?'merchant to confirm':'merchants to confirm');
  document.getElementById('rev-badge').textContent=pending;
  document.getElementById('rev-badge').style.display = pending? 'grid':'none';
}
const k=(id,v)=>document.getElementById(id).textContent=v;

/* ---------- REVIEW by merchant ---------- */
function renderReview(){
  const rows=monthRows();
  const groups={};
  rows.forEach(r=>{ if(!(Number(r.db)>0)) return;         // review spend lines
    const key=merchantKey(r.merchant); (groups[key]=groups[key]||[]).push(r); });
  const list=Object.entries(groups)
    .map(([key,rs])=>({key,rs,total:sum(rs,'db'),cnt:rs.length,cat:REVIEWED[key]||guessCat(rs),
       conf: rs.length>=4?'hi':(rs.length>=2?'mid':'lo'),
       cards:[...new Set(rs.map(r=>r.card).filter(Boolean))],
       months:[...new Set(rs.map(r=>r.month).filter(Boolean))].sort((a,b)=>monthKey(a)-monthKey(b))}))
    .sort((a,b)=>(!!REVIEWED[a.key]-!!REVIEWED[b.key]) || b.total-a.total);

  const pending=list.filter(g=>!REVIEWED[g.key]).length;
  const done=list.length-pending;
  kpis(rows,pending);
  document.getElementById('rev-count').textContent=`${done} of ${list.length} merchants reviewed · ${rows.length} lines`;
  document.getElementById('rev-prog').style.width=(list.length?done/list.length*100:0)+'%';

  const el=document.getElementById('merchantList');
  el.innerHTML=list.map(g=>{
    const opts=CATS.map(c=>`<option ${c===g.cat?'selected':''}>${c}</option>`).join('');
    const ex=g.rs[0].merchant;
    const cardTags=g.cards.map(c=>`<span class="cpill">${c}</span>`).join('');
    const monTags=MONTH?'':g.months.map(m=>`<span class="mpill">${m}</span>`).join('');
    return `<div class="mrow ${REVIEWED[g.key]?'done':''}" data-key="${g.key}">
      <div class="mname"><span class="conf ${g.conf}"></span>
        <div class="mn-text">${g.key} <small title="${ex}">${ex}</small>
          <div class="mmeta">${cardTags}${monTags}</div></div></div>
      <div class="cnt">${g.cnt}×</div>
      <div class="amt">${fmt2(g.total)}</div>
      <select class="selCat">${opts}</select>
      <button class="ok">${REVIEWED[g.key]?'✓ Approved':'Approve'}</button>
    </div>`;}).join('');

  el.querySelectorAll('.mrow').forEach(row=>{
    const key=row.dataset.key;
    row.querySelector('.ok').onclick=async ()=>{
      const btn=row.querySelector('.ok');
      btn.disabled=true;
      try{
        if(REVIEWED[key]){
          delete REVIEWED[key];
          const { error }=await sb.from('rules').delete().eq('keyword',key);
          if(error) throw error;
        }else{
          const cat=row.querySelector('.selCat').value;
          REVIEWED[key]=cat;
          const { error }=await sb.from('rules').upsert({keyword:key,sub1:cat},{onConflict:'keyword'});
          if(error) throw error;
        }
      }catch(e){
        console.error('save rule failed',e); alert('Could not save: '+(e.message||e));
        // revert optimistic change
        if(REVIEWED[key]) delete REVIEWED[key]; else REVIEWED[key]=row.querySelector('.selCat').value;
      }
      renderReview();
    };
    row.querySelector('.selCat').onchange=async e=>{
      if(REVIEWED[key]){ REVIEWED[key]=e.target.value;
        await sb.from('rules').upsert({keyword:key,sub1:e.target.value},{onConflict:'keyword'}); }
    };
  });
}

/* ---------- approvals persistence ---------- */
async function loadRules(){
  const { data, error }=await sb.from('rules').select('keyword,sub1');
  if(error){ console.error('loadRules',error); return; }
  (data||[]).forEach(r=>{ if(r.keyword) REVIEWED[r.keyword]=r.sub1||'Other'; });
}

/* ---------- COVERAGE grid ---------- */
function renderCoverage(){
  const cards=[...new Set(ALL.map(r=>r.card))].sort();
  const months=[...new Set(ALL.map(r=>r.month))].sort((a,b)=>monthKey(a)-monthKey(b));
  let h='<table><thead><tr><th class="card">Card</th>'+
    months.map(m=>`<th>${m}</th>`).join('')+'</tr></thead><tbody>';
  cards.forEach(c=>{
    h+=`<tr><td class="card">${c}</td>`;
    months.forEach(m=>{
      const n=ALL.filter(r=>r.card===c&&r.month===m).length;
      const clk=n?`data-card="${c}" data-month="${m}"`:'';
      h+=`<td><div class="cell ${n?'have':'none'}" ${clk} title="${c} ${m}: ${n} rows — click to open">${n||''}</div></td>`;
    });
    h+='</tr>';
  });
  const grid=document.getElementById('covGrid');
  grid.innerHTML=h+'</tbody></table>';
  grid.querySelectorAll('.cell.have').forEach(cell=>
    cell.onclick=()=>openCardMonth(cell.dataset.card, cell.dataset.month));
}
function openCardMonth(card, month){
  MONTH=month; TX.card=card; TX.cat='';
  const fm=document.getElementById('fMonth'); if(fm) fm.value=month;
  const fc=document.getElementById('fCard'); if(fc) fc.value=card;
  const fcat=document.getElementById('fCat'); if(fcat) fcat.value='';
  go('transactions');
}

/* ---------- RECONCILE ---------- */
function renderReconcile(){
  const rows=monthRows();
  const by={};
  rows.forEach(r=>{const o=(by[r.card]=by[r.card]||{db:0,cr:0,n:0,cats:{}});
    o.db+=Number(r.db)||0; o.cr+=Number(r.cr)||0; o.n++;
    const c=r.sub1||r.sub2; if(c && Number(r.db)>0) o.cats[c]=(o.cats[c]||0)+(Number(r.db)||0);});
  const topCat=o=>{const e=Object.entries(o.cats).sort((a,b)=>b[1]-a[1])[0]; return e?e[0]:'—';};
  const list=Object.entries(by).sort((a,b)=>b[1].db-a[1].db);
  document.getElementById('reconBody').innerHTML=list.map(([card,v])=>{
    const net=v.db-v.cr;
    return `<tr><td><span class="pill">${card}</span></td><td>${topCat(v)}</td>
      <td class="num">${fmt2(v.db)}</td><td class="num cr">${v.cr?fmt2(v.cr):'—'}</td>
      <td class="num net" style="color:${net>=0?'var(--ink)':'var(--green)'}">${fmt2(net)}</td>
      <td class="num">${v.n}</td></tr>`;}).join('');
}

/* ---------- TRANSACTIONS ---------- */
let TX={card:'',cat:''};
function renderTx(){
  let rows=monthRows();
  if(TX.card) rows=rows.filter(r=>r.card===TX.card);
  if(TX.cat)  rows=rows.filter(r=>(r.sub1||'')===TX.cat);
  rows=[...rows].sort((a,b)=>String(b.date).localeCompare(String(a.date)));
  document.getElementById('txBody').innerHTML=rows.slice(0,400).map(r=>`
    <tr><td class="mono">${r.date||''}</td><td><span class="pill">${r.card}</span></td>
    <td>${r.merchant||''}</td><td class="num">${r.db?fmt2(r.db):''}</td>
    <td class="num cr">${r.cr?fmt2(r.cr):''}</td><td><span class="tag">${r.sub1||'—'}</span></td></tr>`).join('');
  document.getElementById('txCount').textContent=rows.length+' rows';
  const tDb=sum(rows,'db'), tCr=sum(rows,'cr');
  document.getElementById('txTotals').innerHTML=
    `<span>Total Debit <b class="red">${fmt2(tDb)}</b></span>`+
    `<span>Total Credit <b class="green">${fmt2(tCr)}</b></span>`+
    `<span>Net <b>${fmt2(tDb-tCr)}</b></span>`;
}

/* ---------- EXPORT: CC_Mastersheet workbook ---------- */
function finalCat(r){ return REVIEWED[merchantKey(r.merchant)] || r.sub1 || 'Other'; }
const safeSheet = s => String(s||'Sheet').replace(/[\\\/\?\*\[\]:]/g,' ').trim().slice(0,31) || 'Sheet';
function lineRow(r){
  return {Date:r.date||'', Card:r.card||'', Month:r.month||'', Merchant:r.merchant||'',
    Debit:Number(r.db)||0, Credit:Number(r.cr)||0, Category:finalCat(r),
    'Cost Centre':r.cost_centre||'', Person:r.person||''};
}
function exportWorkbook(){
  if(typeof XLSX==='undefined'){ alert('Export library still loading — try again in a moment.'); return; }
  if(!ALL.length){ alert('No transactions to export.'); return; }
  const wb=XLSX.utils.book_new();

  // 1) Master — every line with its final category
  const master=[...ALL].sort((a,b)=>String(a.card).localeCompare(String(b.card))
      ||monthKey(a.month)-monthKey(b.month)||String(a.date).localeCompare(String(b.date)));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(master.map(lineRow)), 'Master');

  // 2) By Card summary
  const byCard={};
  ALL.forEach(r=>{const c=r.card||'(none)';(byCard[c]=byCard[c]||{Spend:0,Paid:0,Rows:0});
    byCard[c].Spend+=Number(r.db)||0; byCard[c].Paid+=Number(r.cr)||0; byCard[c].Rows++;});
  const cardSum=Object.entries(byCard).sort((a,b)=>b[1].Spend-a[1].Spend)
    .map(([Card,v])=>({Card,Spend:Math.round(v.Spend),Paid:Math.round(v.Paid),Net:Math.round(v.Spend-v.Paid),Rows:v.Rows}));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(cardSum), 'By Card');

  // 3) By Month summary
  const byMonth={};
  ALL.forEach(r=>{const m=r.month||'(none)';(byMonth[m]=byMonth[m]||{Spend:0,Paid:0,Rows:0});
    byMonth[m].Spend+=Number(r.db)||0; byMonth[m].Paid+=Number(r.cr)||0; byMonth[m].Rows++;});
  const monSum=Object.entries(byMonth).sort((a,b)=>monthKey(a[0])-monthKey(b[0]))
    .map(([Month,v])=>({Month,Spend:Math.round(v.Spend),Paid:Math.round(v.Paid),Net:Math.round(v.Spend-v.Paid),Rows:v.Rows}));
  XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(monSum), 'By Month');

  // 4) One sheet per card
  [...new Set(ALL.map(r=>r.card))].filter(Boolean).sort().forEach(card=>{
    const rows=ALL.filter(r=>r.card===card)
      .sort((a,b)=>monthKey(a.month)-monthKey(b.month)||String(a.date).localeCompare(String(b.date)))
      .map(lineRow);
    XLSX.utils.book_append_sheet(wb, XLSX.utils.json_to_sheet(rows), safeSheet(card));
  });

  const d=new Date().toISOString().slice(0,10);
  XLSX.writeFile(wb, `CC_Mastersheet_${d}.xlsx`);
}

/* ---------- STATEMENTS library ---------- */
function prettySize(b){ b=Number(b)||0; return b>=1048576?(b/1048576).toFixed(1)+' MB':(b/1024).toFixed(0)+' KB'; }
async function openStatement(path, btn){
  const old=btn.textContent; btn.textContent='Opening…'; btn.disabled=true;
  try{
    const { data, error }=await sb.storage.from('statements').createSignedUrl(path, 3600);
    if(error) throw error;
    window.open(data.signedUrl, '_blank');
  }catch(e){ alert('Could not open: '+(e.message||e)); }
  btn.textContent=old; btn.disabled=false;
}
async function renderStatements(){
  const host=document.getElementById('stmtList');
  host.innerHTML='<div class="empty">Loading…</div>';
  try{
    const root=await sb.storage.from('statements').list('',{limit:1000,sortBy:{column:'name',order:'asc'}});
    if(root.error) throw root.error;
    const entries=root.data||[];
    const folders=entries.filter(o=>o.id===null);
    const rootFiles=entries.filter(o=>o.id!==null);
    const groups=[];
    for(const f of folders){
      const sub=await sb.storage.from('statements').list(f.name,{limit:1000,sortBy:{column:'name',order:'asc'}});
      groups.push([f.name,(sub.data||[]).filter(o=>o.id!==null).map(o=>({...o,path:f.name+'/'+o.name}))]);
    }
    if(rootFiles.length) groups.unshift(['Uploaded',rootFiles.map(o=>({...o,path:o.name}))]);
    const total=groups.reduce((n,g)=>n+g[1].length,0);
    document.getElementById('stmtCount').textContent=total?`${total} statement${total>1?'s':''} stored — click to open`:'No statements yet';
    if(!total){ host.innerHTML='<div class="empty">No statements stored yet. Upload one from the Upload page.</div>'; return; }
    host.innerHTML=groups.filter(g=>g[1].length).map(([name,files])=>`
      <div class="stmtgrp"><div class="stmtgrp-h">${name} <small>${files.length}</small></div>
      ${files.map(f=>`<div class="stmtrow">
        <div class="stmtname">${f.name}</div>
        <div class="stmtmeta mono">${prettySize(f.metadata&&f.metadata.size)} · ${String(f.created_at||'').slice(0,10)}</div>
        <button class="btn sm" data-path="${encodeURIComponent(f.path)}">Open</button>
      </div>`).join('')}</div>`).join('');
    host.querySelectorAll('button[data-path]').forEach(b=>
      b.onclick=()=>openStatement(decodeURIComponent(b.dataset.path), b));
  }catch(e){
    host.innerHTML='<div class="empty">Could not load statements: '+(e.message||e)+'</div>';
  }
}

/* ---------- nav ---------- */
const TITLES={
  review:['Review & sort','Confirm the category once per merchant — it applies to every matching line.'],
  coverage:['Statement coverage','Which card-months we have, and which are missing.'],
  reconcile:['Reconcile','Spend vs payments per card, net to net.'],
  transactions:['Transactions','Every sorted line. Filter by card or category.'],
  upload:['Upload statements','Drop any card statement — the engine sorts it into the worksheet.'],
  statements:['Statement library','Every statement stored in the app — click any to open or download.']
};
function go(view){
  document.querySelectorAll('.rail a').forEach(a=>a.classList.toggle('on',a.dataset.view===view));
  document.querySelectorAll('.view').forEach(v=>v.classList.toggle('on',v.id==='v-'+view));
  document.getElementById('pg-title').textContent=TITLES[view][0];
  document.getElementById('pg-sub').textContent=TITLES[view][1];
  if(view==='coverage')renderCoverage();
  if(view==='reconcile')renderReconcile();
  if(view==='transactions')renderTx();
  if(view==='statements')renderStatements();
}

/* ---------- init ---------- */
function opt(id,vals,label){document.getElementById(id).innerHTML=
  [`<option value="">${label}</option>`].concat(vals.map(v=>`<option>${v}</option>`)).join('');}

async function init(){
  ALL=await loadTransactions();
  await loadRules();
  const months=[...new Set(ALL.map(r=>r.month))].sort((a,b)=>monthKey(a)-monthKey(b));
  const cards=[...new Set(ALL.map(r=>r.card))].sort();
  const cats=[...new Set(ALL.map(r=>r.sub1).filter(Boolean))].sort();
  opt('fMonth',months,'All months'); opt('fCard',cards,'All cards'); opt('fCat',cats,'All categories');
  document.getElementById('fMonth').onchange=e=>{MONTH=e.target.value;
    renderReview();                                   // always refreshes the top KPI cards
    const on=document.querySelector('.view.on');
    const id=on?on.id.replace('v-',''):'';
    if(id==='reconcile')renderReconcile();
    if(id==='transactions')renderTx();
    if(id==='coverage')renderCoverage();};
  document.getElementById('fCard').onchange=e=>{TX.card=e.target.value;renderTx();};
  document.getElementById('fCat').onchange =e=>{TX.cat =e.target.value;renderTx();};
  document.querySelectorAll('.rail a').forEach(a=>a.onclick=()=>go(a.dataset.view));
  document.getElementById('exportBtn').onclick=exportWorkbook;

  // upload page
  const drop=document.getElementById('drop'),input=document.getElementById('file'),fl=document.getElementById('filelist');
  const q=[];
  const draw=()=>fl.innerHTML=q.map(f=>`<div class="filerow"><b>${f.n}</b>
    <span class="mono" style="color:${f.ok===false?'var(--red)':'var(--muted)'};font-size:12px">${f.s} · ${f.msg||f.t}</span></div>`).join('');
  async function uploadOne(f){
    const item={n:f.name,s:(f.size/1024).toFixed(0)+' KB',t:new Date().toLocaleString('en-IN'),msg:'uploading…'};
    q.unshift(item); draw();
    const path=Date.now()+'_'+f.name.replace(/[^\w.\-]+/g,'_');
    const { error }=await sb.storage.from('statements').upload(path,f,{upsert:false});
    if(error){ item.ok=false; item.msg='failed: '+error.message; draw(); return; }
    await sb.from('uploads').insert({file_path:path,file_name:f.name,status:'pending'});
    item.ok=true; item.msg='uploaded · pending sort'; draw();
  }
  const add=fs=>{[...fs].forEach(uploadOne);};
  document.getElementById('pick').onclick=()=>input.click();
  input.onchange=e=>add(e.target.files);
  drop.ondragover=e=>{e.preventDefault();drop.classList.add('hot');};
  drop.ondragleave=()=>drop.classList.remove('hot');
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove('hot');add(e.dataTransfer.files);};

  renderReview();
}
document.addEventListener('DOMContentLoaded', async ()=>{
  await requireAuth();   // shows the login form; resolves once signed in
  init();
});
