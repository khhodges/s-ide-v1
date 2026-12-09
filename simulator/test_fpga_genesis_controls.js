'use strict';
const assert = require('node:assert/strict');
const {create} = require('./fpga-genesis-controls');
const fs = require('fs'), vm = require('vm');
const html = fs.readFileSync('server/fpga_status.html','utf8');
const classifyAt = html.indexOf('  function classifyPipelineStages(');
const classifyEnd = html.indexOf('\n  }',classifyAt)+4;
const classifier = {ageStr:()=> 'recent'};
vm.createContext(classifier);
vm.runInContext(html.slice(classifyAt,classifyEnd),classifier);
const stages = classifier.classifyPipelineStages({
  hardware_controls:{mode:'genesis',state:'running'},total_bridge_polls:2,bridge_poll_age:0
});
assert.equal(stages.find(x=>x.name==='Boot info').state,'green');
assert(!stages.find(x=>x.name==='Boot info').detail.includes("sends 'f'"));
assert(stages.find(x=>x.name==='Board trace').detail.includes('native UART'));
const faultStages = classifier.classifyPipelineStages({
  hardware_controls:{mode:'genesis',state:'running',hard_fault:true},
  total_bridge_polls:2,bridge_poll_age:0
});
assert.equal(faultStages.find(x=>x.name==='Boot info').state,'red');
assert(faultStages.find(x=>x.name==='Boot info').detail.includes('Hard Fault'));
assert(faultStages.find(x=>x.name==='Boot info').detail.includes('legacy debugger controls remain disabled'));

// Verify updateRunButton surfaces HARD FAULT and Check Status while keeping legacy controls disabled.
const runBtnAt = html.indexOf('  function updateRunButton(');
const runBtnEnd = html.indexOf('\n  }', runBtnAt) + 4;
const elements = {};
for (const id of ['btnStep','btnRun','btnStop','btnBp','btnUpload','btnReboot','btnGenesisQuery']) {
  elements[id] = {disabled:false,hidden:true,textContent:'',title:'',classList:{toggle(){}}};
}
const runCtx = {
  document: {getElementById: id => elements[id] || null},
  ctlBusy: false, boardRunning: false, runUnlocked: false, pendingExecutionCmd: null,
  hardwareControls: {mode:'genesis',state:'running',hard_fault:true,restart_available:true,
    reason:'Genesis uses image reload and START; Step, Halt and breakpoints are unavailable.'}
};
vm.createContext(runCtx);
vm.runInContext(html.slice(runBtnAt, runBtnEnd), runCtx);
runCtx.updateRunButton();
assert.equal(elements.btnRun.textContent, 'HARD FAULT');
assert.equal(elements.btnRun.disabled, true);
assert.equal(elements.btnStep.disabled, true);
assert.equal(elements.btnStop.disabled, true);
assert.equal(elements.btnBp.disabled, true);
assert.equal(elements.btnUpload.disabled, false);
assert.equal(elements.btnReboot.disabled, false);
assert.equal(elements.btnGenesisQuery.hidden, false);
assert.equal(elements.btnGenesisQuery.disabled, false);

// Legacy and unknown modes keep Check Status hidden and disabled.
runCtx.hardwareControls = {mode:'unknown', reason:'Bridge protocol is unconfirmed.'};
runCtx.updateRunButton();
assert.equal(elements.btnGenesisQuery.hidden, true);
assert.equal(elements.btnGenesisQuery.disabled, true);
runCtx.hardwareControls = {mode:'legacy'};
runCtx.updateRunButton();
assert.equal(elements.btnGenesisQuery.hidden, true);
assert.equal(elements.btnGenesisQuery.disabled, true);

// Last QUERY result surfaces in Boot info stage without polling automatically.
const queriedStages = classifier.classifyPipelineStages({
  hardware_controls:{mode:'genesis',state:'running',hard_fault:false,
    last_query:{state:'running',epoch:12,hard_fault:false}},
  total_bridge_polls:2,bridge_poll_age:0
});
assert(queriedStages.find(x=>x.name==='Boot info').detail.includes('Last QUERY: RUNNING (epoch 12)'));
// Verify fpga_status.html only invokes genesisController().query from btnGenesisQuery.onclick, never automatically.
const queryCalls = html.match(/genesisController\(\)\.query\(/g) || [];
assert.equal(queryCalls.length, 1);
assert(html.includes('id="btnGenesisQuery"'));
assert(html.includes('HARD FAULT (latched)'));
assert(html.includes('Genesis REPLY state bit 7 (0x80) latched'));
const target = {target_device_uid:'board', target_session_id:'session'};
const caps = {image_sha256:'a'.repeat(64), restart_available:true};
function status(id, state, live = true, overrides = {}) {
  return {
    bridge_connected:live,
    physical_target:{device_uid:'board',session_id:'session',live},
    command_delivery:{id},
    runtime_upload_ack:Object.assign({
      id,ok:true,genesis_state:state,genesis_epoch:8,
      artifact_sha256:caps.image_sha256,target_device_uid:'board',session_id:'session'
    }, overrides)
  };
}
function harness(states, extra = {}) {
  const posts = [], notes = [], locks = [];
  const io = Object.assign({
    status: async () => { assert(states.length, 'unexpected status poll'); return states.shift(); },
    post: async (url, body) => { posts.push({url,body}); return {id:posts.length}; },
    delay: async () => {}, confirm: () => true,
    busy: b => locks.push(b), note: n => notes.push(n)
  }, extra);
  return {controller:create(io),posts,notes,locks};
}
(async () => {
  const bundle = {format:'church-genesis-image-bundle/v1',name:'Reviewed fixture',
    artifact_sha256:caps.image_sha256,source_image_base64:'dGVzdA==',
    namespace_base:0,system_slot:7,sr_slot:4,
    target_device_uid:'must-not-be-used',target_session_id:'must-not-be-used'};
  let install = harness([status(1,'ready',false),status(1,'ready')]);
  assert(await install.controller.install(target,bundle));
  assert.deepEqual(install.posts.map(x=>x.url),['/api/namespace-image/genesis-install']);
  assert.equal(install.posts[0].body.target_device_uid,'board');
  assert(install.notes.at(-1).includes('No START or Lazy delivery'));
  for (const bad of [{}, {...bundle,format:'raw'}, {...bundle,sr_slot:undefined},
    {...bundle,artifact_sha256:'wrong'}, {...bundle,lazy_packet_base64:'x'}]) {
    install=harness([]);
    assert.equal(await install.controller.install(target,bad),false);
    assert.equal(install.posts.length,0);
  }
  install=harness([], {confirm:async()=>false});
  assert.equal(await install.controller.install(target,bundle),false);
  assert.equal(install.posts.length,0);
  assert(install.notes.at(-1).includes('INSTALL cancelled'));
  let decide;
  install=harness([status(1,'ready')],{
    confirm:()=>new Promise(resolve=>{decide=resolve;})
  });
  const pendingInstall=install.controller.install(target,bundle);
  assert.equal(install.posts.length,0,'pending confirmation cannot queue');
  assert.equal(await install.controller.install(target,bundle),false,'duplicate click while confirming');
  decide(false);
  assert.equal(await pendingInstall,false);
  assert.equal(install.posts.length,0);
  assert.deepEqual(install.locks,[true,false]);
  install=harness([],{confirm:async()=>{throw new Error('confirmation unavailable');}});
  assert.equal(await install.controller.install(target,bundle),false);
  assert.equal(install.posts.length,0);
  assert(install.notes.at(-1).includes('confirmation unavailable'));
  install=harness([status(1,'ready',true,{artifact_sha256:'b'.repeat(64)})]);
  assert.equal(await install.controller.install(target,bundle),false);
  assert.equal(install.posts.length,1,'failed install cannot START');
  let h = harness([status(1,'ready',false),status(1,'ready'),status(2,'running')]);
  assert(await h.controller.restart(target,caps));
  assert.deepEqual(h.posts.map(x=>x.url), [
    '/api/namespace-image/genesis-restart','/api/namespace-image/genesis-start']);
  assert.deepEqual(h.locks,[true,false]);
  assert(h.notes.at(-1).includes('RUNNING'));
  assert(h.posts.every(x=>x.body.artifact_sha256===caps.image_sha256 && !x.body.cmd));
  for (const bad of [
    status(1,'ready',true,{ok:false,error:'transfer failed'}),
    status(1,'ready',true,{artifact_sha256:'b'.repeat(64)}),
    status(1,'ready',true,{session_id:'stale'}),
    {...status(1,'ready'),physical_target:{device_uid:'other',session_id:'session'}},
    {...status(0,'ready'),command_delivery:{id:99}}
  ]) {
    h=harness([bad]);
    assert.equal(await h.controller.restart(target,caps),false);
    assert.equal(h.posts.length,1,'invalid READY must not authorize START');
    assert.deepEqual(h.locks,[true,false]);
  }
  h=harness([status(1,'ready'),status(2,'running',true,{genesis_epoch:9})]);
  assert.equal(await h.controller.restart(target,caps),false);
  assert.equal(h.posts.length,2);
  h=harness([], {confirm:()=>false});
  assert.equal(await h.controller.restart(target,caps),false);
  assert.equal(h.posts.length,0);
  assert(h.notes.at(-1).includes('RESTART cancelled'));
  h=harness([]);
  assert.equal(await h.controller.restart(target,{restart_available:false}),false);
  assert.equal(h.posts.length,0);
  h=harness([status(1,'running')]);
  assert(await h.controller.start(target,caps));
  assert.equal(h.posts[0].url,'/api/namespace-image/genesis-start');
  h=harness([status(1,'ready'),status(2,'running')]);
  const first=h.controller.restart(target,caps);
  assert.equal(await h.controller.restart(target,caps),false);
  assert(await first);

  // Explicit read-only Check Status (QUERY): exact board/session correlation, no confirm dialog, no auto-poll.
  function queryStatus(id, state, epoch, hardFault, live = true, overrides = {}) {
    return {
      bridge_connected: live,
      physical_target: {device_uid:'board', session_id:'session', live},
      command_delivery: {id},
      runtime_upload_ack: Object.assign({
        id, ok:true, genesis_action:'query', genesis_state:state,
        genesis_epoch:epoch, genesis_hard_fault:hardFault,
        artifact_sha256:'', artifact_size:0,
        artifact_identity:'genesis-framed-v1:query',
        target_device_uid:'board', session_id:'session'
      }, overrides)
    };
  }
  let confirmCalls = 0;
  let q = harness([queryStatus(1, 'idle', 0, false, false), queryStatus(1, 'idle', 0, false)], {
    confirm: () => { confirmCalls++; return true; }
  });
  const idleAck = await q.controller.query(target);
  assert(idleAck);
  assert.equal(idleAck.genesis_state, 'idle');
  assert.equal(idleAck.genesis_epoch, 0);
  assert.equal(idleAck.genesis_hard_fault, false);
  assert.equal(confirmCalls, 0, 'read-only query must not open destructive confirm dialog');
  assert.deepEqual(q.posts, [{url:'/api/namespace-image/genesis-query', body:target}]);
  assert.deepEqual(q.locks, [true, false]);
  assert(q.notes.at(-1).includes('IDLE (epoch 0), Hard Fault: none'));

  q = harness([queryStatus(1, 'running', 9, true)]);
  const hfAck = await q.controller.query(target);
  assert(hfAck && hfAck.genesis_hard_fault === true);
  assert(q.notes.at(-1).includes('RUNNING (epoch 9), Hard Fault: latched'));

  // Missing target blocks before any POST.
  q = harness([]);
  assert.equal(await q.controller.query(null), false);
  assert.equal(q.posts.length, 0);

  // Mismatched board, session, identity, or invalid Hard Fault outside RUNNING fails cleanly.
  for (const bad of [
    queryStatus(1, 'running', 2, false, true, {ok:false, error:'timeout'}),
    queryStatus(1, 'running', 2, false, true, {session_id:'stale-session'}),
    queryStatus(1, 'running', 2, false, true, {target_device_uid:'other-board'}),
    queryStatus(1, 'running', 2, false, true, {artifact_identity:'genesis-framed-v1:other'}),
    queryStatus(1, 'idle', 0, true, true),
    {...queryStatus(1, 'running', 2, false), physical_target:{device_uid:'other', session_id:'session', live:true}},
    {...queryStatus(0, 'running', 2, false), command_delivery:{id:5}}
  ]) {
    q = harness([bad]);
    assert.equal(await q.controller.query(target), false);
    assert.equal(q.posts.length, 1);
    assert.deepEqual(q.locks, [true, false]);
  }

  console.log('PASS: Genesis restart/START/query, exact acknowledgements, transient liveness, refusal, cancellation and duplicate-click guards');
})().catch(e=>{console.error(e);process.exitCode=1;});
