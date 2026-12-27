'use strict';
const $=s=>document.querySelector(s),$$=s=>[...document.querySelectorAll(s)];
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const LS={get(k){try{return localStorage.getItem(k)}catch(e){return null}},set(k,v){try{localStorage.setItem(k,v)}catch(e){}},del(k){try{localStorage.removeItem(k)}catch(e){}}};
const S={doctors:[],doctor:null,date:null,slot:null,resched:null,tab:'book',appts:[],req:0,scope:'upcoming'};
let token=LS.get('token'),me=null,mode='login',rrole='patient';
const ymd=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const hm=i=>i.slice(11,16);
const nice=i=>new Date(i).toLocaleDateString(undefined,{weekday:'short',day:'numeric',month:'short'})+' · '+hm(i);
const GR=['#5ac8fa,#0071e3','#ff9f0a,#ff375f','#bf5af2,#5e5ce6','#30d158,#00a6a6','#ff6b6b,#ffb340'];
const grad=id=>`linear-gradient(135deg,${GR[(id-1)%GR.length]})`;
const initials=n=>n.replace(/^Dr\.\s*/,'').split(/\s+/).map(w=>w[0]).join('').slice(0,2).toUpperCase();
const docName=id=>(S.doctors.find(d=>d.id===id)||{name:'Doctor'}).name;
const msg=d=>typeof d.detail==='string'?d.detail:'Something went wrong';
const isDoc=()=>me&&me.role==='doctor';

async function api(path,opts={}){
  const h={'content-type':'application/json'};if(token)h.authorization='Bearer '+token;
  const r=await fetch(path,{...opts,headers:h});const d=await r.json().catch(()=>({}));
  if(r.status===401&&token&&!path.startsWith('/auth/login')){logout();throw new Error('Session expired. Please sign in again.')}
  if(!r.ok)throw new Error(msg(d));return d;
}
let tt;function toast(m,bad){const t=$('#toast');t.textContent=m;t.className='on'+(bad?' bad':'');clearTimeout(tt);tt=setTimeout(()=>t.className='',3400)}
function sheet(h){$('#sheet').innerHTML=h;$('#sheet').classList.add('on');$('#scrim').classList.add('on')}
function closeSheet(){$('#sheet').classList.remove('on');$('#scrim').classList.remove('on')}
$('#scrim').onclick=closeSheet;

/* ---------- auth ---------- */
function layout(){
  const reg=mode==='register',doc=rrole==='doctor';
  $('#authSeg').dataset.i=reg?1:0;$$('#authSeg button').forEach(b=>b.classList.toggle('on',b.dataset.m===mode));
  $('#roleBtn').textContent=doc?'I’m a patient':'I’m a doctor';$('#roleBtn').classList.toggle('on',doc);
  $('#nm').hidden=!reg;$('#nm').placeholder=doc?'Your full name':'Full name';$('#nm').autocomplete=doc?'off':'name';
  $('#ph').hidden=!(reg&&!doc);$('#dfRow').hidden=!(reg&&doc);
  $('#authBtn').textContent=reg?'Create account':doc?'Sign in as doctor':'Sign in';
  $('#authSub').textContent=doc?(reg?'Join the clinic’s doctors.':'Sign in to see your schedule.'):'Book your visit in a few taps.';
  $('#authErr').textContent='';$('#pw').autocomplete=reg?'new-password':'current-password';
}
$$('#authSeg button').forEach(b=>b.onclick=()=>{mode=b.dataset.m;layout()});
$('#roleBtn').onclick=()=>{rrole=rrole==='doctor'?'patient':'doctor';layout()};
$('#authForm').onsubmit=async e=>{
  e.preventDefault();const btn=$('#authBtn'),panel=$('#authForm');
  const fail=m=>{$('#authErr').textContent=m;panel.classList.remove('shake');void panel.offsetWidth;panel.classList.add('shake')};
  const email=$('#em').value.trim(),password=$('#pw').value;
  if(!email||!password)return fail('Enter your email and password');
  let path='/auth/login',body={email,password,role:rrole};
  if(mode==='register'){
    if(password.length<8)return fail('Password must be at least 8 characters');
    const name=$('#nm').value.trim();if(!name)return fail('Enter your full name');
    if(rrole==='patient'){
      body={name,phone:$('#ph').value.trim(),email,password};path='/auth/register';
      if(body.phone.length<5)return fail('Enter your phone number');
    }else{
      body={name,specialty:$('#sp').value.trim(),invite_code:$('#inv').value.trim(),email,password};path='/auth/register-doctor';
      if(!body.specialty)return fail('Enter your specialty');
      if(!body.invite_code)return fail('Enter the clinic invite code');
    }
  }
  btn.classList.add('load');btn.disabled=true;$('#authErr').textContent='';
  try{const r=await api(path,{method:'POST',body:JSON.stringify(body)});token=r.token;LS.set('token',token);me=r.user;await enter()}
  catch(err){fail(err.message)}finally{btn.classList.remove('load');btn.disabled=false}
};
function logout(){
  token=null;me=null;LS.del('token');closeSheet();$('#bar').classList.remove('on');$('#menu').hidden=true;$('#done').hidden=true;
  $('#app').hidden=true;$('#auth').hidden=false;$('#authForm').classList.add('enter');$('#pw').value='';$('#inv').value='';
  mode='login';rrole='patient';layout();
}
$('#logout').onclick=logout;
$('#meBtn').onclick=e=>{e.stopPropagation();$('#menu').hidden=!$('#menu').hidden};
document.addEventListener('click',()=>$('#menu').hidden=true);

/* ---------- shell ---------- */
async function enter(){
  $('#auth').hidden=true;$('#app').hidden=false;
  const h=new Date().getHours(),doc=isDoc();
  const first=doc?me.name.split(' ').slice(0,2).join(' '):me.name.split(' ')[0];
  $('#hello').textContent=`${h<12?'Good morning':h<18?'Good afternoon':'Good evening'}, ${first}.`;
  $('#lead').textContent=doc?'Here’s your schedule.':'How can we help today?';
  $('#meBtn').textContent=initials(me.name);
  $('#meInfo').innerHTML=`<b>${esc(me.name)}</b>${esc(me.email||'')}<br><span class="who">${doc?'Doctor':'Patient'}</span>`;
  $('#patientView').hidden=doc;$('#doctorView').hidden=!doc;
  S.doctors=await api('/doctors');
  if(doc){$('#bar').classList.remove('on');S.scope='upcoming';$('#dTabs').dataset.i=0;$$('#dTabs button').forEach(b=>b.classList.toggle('on',b.dataset.s==='upcoming'));loadAgenda();return}
  S.doctor=S.doctors[0].id;S.date=ymd(new Date());S.slot=null;S.resched=null;
  renderBanner();renderDoctors();renderDays();loadSlots();loadAppts();setTab('book');
}
function setTab(t){
  S.tab=t;$('#tabs').dataset.i=t==='book'?0:1;$$('#tabs button').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
  $('#pBook').hidden=t!=='book';$('#pVisits').hidden=t!=='visits';updateBar();if(t==='visits')loadAppts();
}
$$('#tabs button').forEach(b=>b.onclick=()=>setTab(b.dataset.t));

/* ---------- patient: booking ---------- */
function renderDoctors(){
  $('#doctors').classList.toggle('lock',!!S.resched);
  $('#doctors').innerHTML=S.doctors.map((d,i)=>`<button class="doc ${S.doctor===d.id?'on':''}" style="--i:${i}" data-id="${d.id}"><div class="av" style="background:${grad(d.id)}">${esc(initials(d.name))}</div><b>${esc(d.name)}</b><span>${esc(d.specialty)}</span></button>`).join('');
  $$('.doc').forEach(b=>b.onclick=()=>{S.doctor=+b.dataset.id;S.slot=null;updateBar();renderDoctors();loadSlots()});
}
function renderDays(){
  const out=[];for(let i=0;i<14;i++){const d=new Date();d.setDate(d.getDate()+i);out.push(d)}
  $('#days').innerHTML=out.map(d=>`<button class="day ${S.date===ymd(d)?'on':''}" data-d="${ymd(d)}"><small>${d.toLocaleDateString(undefined,{weekday:'short'})}</small><strong>${d.getDate()}</strong></button>`).join('');
  $$('.day').forEach(b=>b.onclick=()=>{S.date=b.dataset.d;S.slot=null;updateBar();renderDays();loadSlots()});
}
async function loadSlots(){
  const box=$('#slots'),id=++S.req;
  box.innerHTML='<div class="grid">'+'<div class="sk"></div>'.repeat(8)+'</div>';
  try{
    const d=await api(`/doctors/${S.doctor}/availability?date=${S.date}`);if(id!==S.req)return;
    if(!d.slots.length){box.innerHTML='<div class="empty"><span class="big">🌙</span>No free times this day.<br>Try another day.</div>';return}
    const groups=[['Morning',s=>+hm(s)<12],['Afternoon',s=>+hm(s)>=12&&+hm(s)<17],['Evening',s=>+hm(s)>=17]];let n=0;
    box.innerHTML=groups.map(([t,f])=>{const l=d.slots.filter(s=>f(s.start_time));return l.length?`<div class="grp"><h4>${t}</h4><div class="grid">${l.map(s=>`<button class="slot ${S.slot===s.start_time?'on':''}" style="--i:${n++}" data-t="${s.start_time}">${hm(s.start_time)}</button>`).join('')}</div></div>`:''}).join('');
    $$('.slot').forEach(b=>b.onclick=()=>{S.slot=b.dataset.t;$$('.slot').forEach(x=>x.classList.toggle('on',x===b));updateBar()});
  }catch(e){if(id===S.req)box.innerHTML=`<div class="empty">${esc(e.message)}</div>`}
}
function updateBar(){
  const on=!isDoc()&&S.tab==='book'&&!!S.slot;$('#bar').classList.toggle('on',on);
  if(S.slot){$('#barT').textContent=docName(S.doctor);$('#barS').textContent=nice(S.slot);$('#barBtn').textContent=S.resched?'Move it':'Confirm'}
}
function renderBanner(){
  $('#banner').innerHTML=S.resched?`<div class="banner"><span>Pick a new time for your ${esc(nice(S.resched.start_time))} visit</span><button class="link" id="stop">Cancel</button></div>`:'';
  if(S.resched)$('#stop').onclick=()=>{S.resched=null;S.slot=null;renderBanner();renderDoctors();updateBar();loadSlots()};
}
$('#barBtn').onclick=async()=>{
  const b=$('#barBtn'),detail=`${docName(S.doctor)} · ${nice(S.slot)}`,moved=!!S.resched;b.classList.add('load');b.disabled=true;
  try{
    if(moved)await api(`/appointments/${S.resched.id}/reschedule`,{method:'PATCH',body:JSON.stringify({start_time:S.slot,doctor_id:S.doctor})});
    else await api('/appointments',{method:'POST',body:JSON.stringify({doctor_id:S.doctor,start_time:S.slot})});
    S.resched=null;S.slot=null;renderBanner();renderDoctors();updateBar();celebrate(moved?'Appointment moved':'You’re booked',detail);
  }catch(e){toast(e.message,1);S.slot=null;updateBar()}
  finally{b.classList.remove('load');b.disabled=false;loadSlots();loadAppts()}
};
function celebrate(title,detail){
  const cols=['#ff375f','#ff9f0a','#30d158','#5ac8fa','#bf5af2'];
  const cf=Array.from({length:16},(_,i)=>{const a=i/16*Math.PI*2,r=70+Math.random()*50;return `<i class="cf" style="--x:${Math.cos(a)*r}px;--y:${Math.sin(a)*r}px;background:${cols[i%5]}"></i>`}).join('');
  const d=$('#done');d.hidden=false;
  d.innerHTML=`<div class="card">${cf}<svg class="tick" viewBox="0 0 52 52"><circle cx="26" cy="26" r="24"/><path d="M15 27l8 8 15-17"/></svg><h3>${esc(title)}</h3><p>${esc(detail)}</p><button class="btn" id="dv">View my visits</button><button class="btn ghost" id="dd">Done</button></div>`;
  const close=()=>d.hidden=true;$('#dd').onclick=close;$('#dv').onclick=()=>{close();setTab('visits')};d.onclick=e=>{if(e.target===d)close()};
}

/* ---------- patient: visits ---------- */
const rel=i=>{const d=new Date(i),t=new Date();d.setHours(0,0,0,0);t.setHours(0,0,0,0);const n=Math.round((d-t)/864e5);return n<=0?'Today':n===1?'Tomorrow':`In ${n} days`};
async function loadAppts(){
  if(isDoc())return;
  try{S.appts=await api(`/patients/${me.id}/appointments`)}catch(e){return}
  const b=$('#badge');b.hidden=!S.appts.length;b.textContent=S.appts.length;
  $('#visits').innerHTML=S.appts.length?S.appts.map((a,i)=>{const d=new Date(a.start_time);return `<div class="visit" style="--i:${i}"><div class="dt"><small>${d.toLocaleDateString(undefined,{month:'short'})}</small><b>${d.getDate()}</b></div><div class="info"><b>${esc(docName(a.doctor_id))}</b><span>${d.toLocaleDateString(undefined,{weekday:'long'})} · ${hm(a.start_time)}</span><span class="chip">${rel(a.start_time)}</span></div><div class="acts"><button class="link" data-r="${a.id}">Reschedule</button><button class="link red" data-c="${a.id}">Cancel</button></div></div>`}).join(''):'<div class="empty"><span class="big">🗓️</span>No upcoming visits.<br><button class="link" id="goBook">Book one</button></div>';
  $$('[data-r]').forEach(b=>b.onclick=()=>{S.resched=S.appts.find(a=>a.id==b.dataset.r);S.doctor=S.resched.doctor_id;S.slot=null;S.date=ymd(new Date());renderBanner();renderDoctors();renderDays();loadSlots();setTab('book');window.scrollTo({top:0,behavior:'smooth'})});
  $$('[data-c]').forEach(b=>b.onclick=()=>askCancel(+b.dataset.c));
  if($('#goBook'))$('#goBook').onclick=()=>setTab('book');
}
function askCancel(id){
  const rs=isDoc()?['Doctor unavailable','Emergency','Schedule change','Other']:['Schedule conflict','Feeling better','Booked by mistake','Other'];
  sheet(`<h3>Cancel this visit?</h3><p>${isDoc()?'The patient will see it as cancelled.':'Tell us why — it helps us improve.'}</p><div class="chips">${rs.map(r=>`<button>${r}</button>`).join('')}</div><input id="why" placeholder="Reason" maxlength="500"><button class="btn danger" id="go">Cancel appointment</button><button class="btn ghost" id="no">Keep it</button>`);
  $$('.chips button').forEach(c=>c.onclick=()=>{$$('.chips button').forEach(x=>x.classList.toggle('on',x===c));$('#why').value=c.textContent==='Other'?'':c.textContent;$('#why').focus()});
  $('#no').onclick=closeSheet;
  $('#go').onclick=async()=>{
    const reason=$('#why').value.trim();if(!reason)return toast('Please add a reason',1);
    const b=$('#go');b.classList.add('load');b.disabled=true;
    try{await api(`/appointments/${id}/cancel`,{method:'PATCH',body:JSON.stringify({reason})});closeSheet();toast('Appointment cancelled');if(isDoc())loadAgenda();else{loadSlots();loadAppts()}}
    catch(e){toast(e.message,1);b.classList.remove('load');b.disabled=false}
  };
}

/* ---------- doctor: agenda ---------- */
$$('#dTabs button').forEach(b=>b.onclick=()=>{S.scope=b.dataset.s;$('#dTabs').dataset.i=S.scope==='upcoming'?0:1;$$('#dTabs button').forEach(x=>x.classList.toggle('on',x===b));loadAgenda()});
function dayLabel(d){const x=new Date(d+'T00:00:00'),t=new Date();t.setHours(0,0,0,0);const n=Math.round((x-t)/864e5);
  const base=x.toLocaleDateString(undefined,{weekday:'long',day:'numeric',month:'long'});return n===0?'Today':n===1?'Tomorrow':base}
function updateStats(list){
  const t=ymd(new Date()),w=new Date();w.setDate(w.getDate()+7);
  $('#stToday').textContent=list.filter(a=>a.start_time.slice(0,10)===t).length;
  $('#stWeek').textContent=list.filter(a=>new Date(a.start_time)<w).length;$('#stAll').textContent=list.length;
}
function agendaCard(a,i){
  const phone=a.patient.phone.replace(/[^0-9+]/g,'');
  const cancelled=a.status==='cancelled',past=!cancelled&&new Date(a.end_time)<new Date();
  const chip=cancelled?`<span class="chip bad">Cancelled</span>`:past?`<span class="chip gray">Completed</span>`:'';
  const note=cancelled&&a.cancel_reason?`<span>${esc(a.cancel_reason)}</span>`:'';
  const act=!cancelled&&!past?`<div class="acts"><button class="link red" data-c="${a.id}">Cancel</button></div>`:'';
  return `<div class="visit" style="--i:${i}"><div class="tm">${hm(a.start_time)}</div><div class="info"><b>${esc(a.patient.name)}</b><a href="tel:${esc(phone)}">${esc(a.patient.phone)}</a>${chip}${note}</div>${act}</div>`;
}
async function loadAgenda(){
  const box=$('#agenda');box.innerHTML='<div class="sk" style="height:84px;margin-bottom:12px"></div><div class="sk" style="height:84px"></div>';
  try{
    const list=await api('/doctors/me/appointments?scope='+S.scope);
    if(S.scope==='upcoming')updateStats(list);
    if(!list.length){box.innerHTML=`<div class="empty"><span class="big">${S.scope==='upcoming'?'☕️':'📂'}</span>${S.scope==='upcoming'?'Nothing scheduled yet.':'No earlier appointments.'}</div>`;return}
    const g={};list.forEach(a=>{(g[a.start_time.slice(0,10)]=g[a.start_time.slice(0,10)]||[]).push(a)});let n=0;
    box.innerHTML=Object.entries(g).map(([d,items])=>`<div class="grp"><h4>${esc(dayLabel(d))}</h4>${items.map(a=>agendaCard(a,n++)).join('')}</div>`).join('');
    $$('#agenda [data-c]').forEach(b=>b.onclick=()=>askCancel(+b.dataset.c));
  }catch(e){box.innerHTML=`<div class="empty">${esc(e.message)}</div>`}
}

/* ---------- background scene: always edge to edge; narrower windows keep the hospital side in view ---------- */
function fitScene(){
  const s=$('#scene svg');if(!s)return;const r=innerWidth/innerHeight;
  if(r<.9){ /* phones: frame the ER door, stretcher and ambulance */
    const w=600*r,x0=Math.max(0,Math.min(960-w,745-w/2));
    s.setAttribute('viewBox',`${x0} 0 ${w} 600`);s.setAttribute('preserveAspectRatio','xMidYMax slice');
  }else{s.setAttribute('viewBox','0 0 960 600');s.setAttribute('preserveAspectRatio',r<1.6?'xMaxYMax slice':'xMidYMax slice')}
}
addEventListener('resize',fitScene);fitScene();

/* ---------- boot ---------- */
(async()=>{
  layout();
  if(token){try{me=await api('/auth/me');await enter();return}catch(e){token=null;LS.del('token')}}
  $('#auth').hidden=false;$('#authForm').classList.add('enter');
})();
