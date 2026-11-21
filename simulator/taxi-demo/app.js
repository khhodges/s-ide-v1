'use strict';
(function(){
const NAMES=['TOD','Button','LED','UART/Ethernet receive','MMI','Transmit'];
const ST=['unused','ready','assigned','waiting','done'];
const $=id=>document.getElementById(id);
let ctl=null,snap=null,timer=null,todTimer=null,running=false,failed=false;
const esc=s=>String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));

function fail(msg){
  failed=true;stop();
  const f=$('fault');f.hidden=false;f.textContent='FAULT — simulation halted\n'+msg;
  $('phase').className='phase err';$('phase').textContent='Fault';
  document.querySelectorAll('button:not(#reset)').forEach(b=>b.disabled=true);
}
function guard(fn){try{fn();}catch(e){fail(e&&e.message?e.message:String(e));}}
function faultText(x){if(typeof x==='string')return x;try{return x.message||JSON.stringify(x);}catch(e){return String(x);}}

function render(){
  if(!snap)return;
  if(snap.fault){fail(faultText(snap.fault));}
  const booted=snap.trips.length>=6||snap.tasks.every(t=>t.trips>0);
  $('steps').textContent=snap.steps.toLocaleString();
  $('tripcount').textContent=snap.tasks.reduce((a,t)=>a+t.trips,0);
  if(!failed){const p=$('phase');
    if(!booted){p.className='phase boot';p.textContent='Initializing';}
    else{p.className='phase '+(running?'run':'pause');p.textContent=running?'Running':'Paused';}}

  $('taxis').innerHTML=snap.taxis.map(x=>`<div class="taxi ${x.busy?'busy':''}"><div class="n">Taxi ${x.id}</div>
    <div class="t">${!booted&&!x.busy?'Initializing…':x.busy?'Carrying task '+x.task+' · '+esc(NAMES[x.task]||'?'):'Idle, at queue'}</div></div>`).join('');

  const led=snap.output[2]?1:0;$('led').classList.toggle('on',!!led);
  $('ledtxt').textContent='output[2] = '+snap.output[2]+(led?' (on)':' (off)');
  $('mmi').textContent=snap.output[4];$('acks').textContent=snap.acknowledgements;
  $('ackled').textContent=snap.ackLed;$('txr').textContent=snap.txReady;
  $('tx').setAttribute('aria-pressed',snap.txReady?'true':'false');
  $('tx').textContent='Transmit ready: '+(snap.txReady?'on':'off');
  $('outputs').innerHTML=snap.output.map((v,i)=>`<span>out[${i}] ${v}</span>`).join('');

  const ready=snap.tasks.filter(t=>t.status===1).sort((a,b)=>b.priority-a.priority||a.order-b.order);
  $('ready').innerHTML=ready.length?ready.map(t=>`<li><span>${t.id} ${esc(NAMES[t.id])}</span><span>p${t.priority}</span></li>`).join(''):`<li class="empty">${booted?'No ready tasks':'Initializing…'}</li>`;
  const waiting=snap.tasks.filter(t=>t.status===3);
  $('waiting').innerHTML=waiting.length?waiting.map(t=>`<li><span>${t.id} ${esc(NAMES[t.id])}</span><span>event ${t.event}</span></li>`).join(''):'<li class="empty">None waiting</li>';
  $('gens').innerHTML=snap.events.map((g,i)=>`<span>ev${i+1}: gen ${g}</span>`).join('');

  $('tasks').innerHTML=snap.tasks.map(t=>`<tr><td>${t.id}</td><td>${esc(NAMES[t.id])}</td><td><span class="st s${t.status}">${ST[t.status]||t.status}</span></td><td>${t.priority}</td><td>${t.event}</td><td>${t.trips}</td><td>${t.busy}</td><td>${t.count}</td></tr>`).join('');

  const tr=snap.trips.slice().reverse();
  $('log').innerHTML=tr.length?tr.map(x=>`<li class="th${x.thread}">step ${x.step.toLocaleString()} · Taxi ${x.thread} → ${x.task} ${esc(NAMES[x.task])}</li>`).join(''):'<li class="empty">No trips yet — press Run or Step.</li>';
}

// The native machine executes only a few thousand instructions per second in a
// browser, so one fixed 2,500-step chunk would freeze the page for about half a
// second. Run short time-boxed slices and yield between them instead, which
// keeps the controls and the LED animation responsive at any CPU speed.
const SLICE_MS=25,YIELD_MS=8;
let slice=100;
function advance(n){guard(()=>{snap=ctl.advance(n);render();});}
function pump(){
  if(!running)return;
  guard(()=>{
    const t0=performance.now();snap=ctl.advance(slice);const dt=performance.now()-t0;
    slice=Math.max(25,Math.min(2500,Math.round(slice*SLICE_MS/Math.max(dt,1))));
    render();
  });
  if(running&&!failed)timer=setTimeout(pump,YIELD_MS);
}
function stop(){running=false;clearTimeout(timer);clearInterval(todTimer);timer=todTimer=null;$('run').setAttribute('aria-pressed','false');$('run').textContent='Run';}
function start(){if(failed)return;running=true;$('run').setAttribute('aria-pressed','true');$('run').textContent='Pause';
  timer=setTimeout(pump,YIELD_MS);syncTod();render();}
function syncTod(){clearInterval(todTimer);todTimer=null;
  if(running&&$('autotod').checked)todTimer=setInterval(()=>ev(1,undefined),1000);}
function ev(id,v){guard(()=>{ctl.event(id,v);snap=ctl.snapshot();render();});}
function reset(){stop();failed=false;$('fault').hidden=true;
  document.querySelectorAll('button').forEach(b=>b.disabled=false);
  guard(()=>{if(!window.TaxiDemo)throw Error('runtime.generated.js did not load (window.TaxiDemo missing)');
    ctl=window.TaxiDemo.create();snap=ctl.snapshot();render();});
  if(!failed)start();}

$('run').onclick=()=>running?(stop(),render()):start();
$('chunk').onclick=()=>advance(2500);
$('reset').onclick=reset;
$('autotod').onchange=syncTod;
$('tx').onclick=()=>ev(5,snap&&snap.txReady?0:1);
document.querySelectorAll('[data-ev]').forEach(b=>b.onclick=()=>ev(+b.dataset.ev,b.dataset.v===undefined?undefined:+b.dataset.v));
reset();
})();
