'use strict';
// Offline native execution only: no live server, saved catalog or host scheduler.
const assert = require('node:assert/strict');
const {spawnSync} = require('node:child_process');
const {candidate,compile,fixture} = require('./threads_run_next_fixture');
const Guard = require('./symbolic-lump-guard');
let checks = 0;
function test(name, fn) { fn(); checks++; console.log('PASS',name); }
function healthy(f) { assert.deepEqual(f.sim.faultLog,[]); }
function turns(f, n, controller = f.instances[0].controller.slot) {
    assert(f.run(()=>f.sim._currentThreadSlot === controller && f.sim.dr[10] >= n),
        JSON.stringify(f.sim.faultLog));
    healthy(f);
}
function listRow(f, i = 0, row = 1) {
    const l = f.instances[i].list;
    return l.base + l.words.length - (l.words[0]&255) + row;
}
function serviceRow(f, row, i = 0) {
    const p = f.instances[i].service;
    return p.base + p.words.length - candidate.lump.cc + row;
}

test('independent candidate embeds the exact sole public API and ordinary CHANGE', () => {
    assert.equal(candidate.api.name,'ide.threads');
    assert.deepEqual(candidate.api.methods.map(m=>[m.name,m.index,m.inputs]),
        [['runNext',0,[]]]);
    const code = candidate.result.methods[0].code;
    assert.deepEqual(code.filter(w=>(w>>>27)===4),[0x27008000]);
    assert.deepEqual(candidate.result.capabilities.map(c=>c.rights),
        [['E'],[],['R','W'],['L'],['R']]);
    const embedded = Guard.validate(candidate.words).contract;
    assert.equal(embedded.owner,'ide.threads');
});

for (const count of [0,1,2,3,7]) test(`${count} participants: idle/singleton/variable ring wraps`, () => {
    const slots = Array.from({length:count},(_,i)=>51+i);
    const f = fixture([{controller:50,workers:slots}]), s = f.sim;
    const rounds = Math.max(6,count*3+1);
    turns(f,rounds);
    assert.equal(s.dr[1],0);
    assert.equal(s.memory[f.instances[0].state.base+1],count ? rounds%count : 0);
    assert.deepEqual(f.handoffs.filter(e=>e.from===50).map(e=>e.to),
        Array.from({length:count ? rounds : 0},(_,i)=>slots[i%count]));
    for (const hop of f.handoffs) assert.equal(hop.word,
        hop.from===50 ? 0x27008000 : 0x27010000, 'canonical direct CHANGE only');
    for (const t of [f.instances[0].controller,...f.instances[0].workers])
        assert.equal(s.memory[t.base+f.layout.heapStart+1],t.slot*100,'private data marker');
    for (const t of f.instances[0].workers) {
        assert.equal(s.memory[t.base+f.layout.heapStart],7);
        const expected = Math.floor(rounds/count) + (slots.indexOf(t.slot)<rounds%count?1:0);
        assert.equal(s.memory[t.base+11],expected,'worker DR10 preserved across nested CALL and CHANGE');
    }
});

test('two local instances retain independent lists/cursors with native controller handoffs', () => {
    const f = fixture([
        {controller:40,workers:[41,42],peer:60},
        {controller:60,workers:[61,62,63],peer:40},
    ]);
    turns(f,12,40);
    assert.deepEqual(f.handoffs.filter(e=>e.from===40 && e.to!==60).map(e=>e.to),
        Array.from({length:12},(_,i)=>[41,42][i%2]));
    assert.deepEqual(f.handoffs.filter(e=>e.from===60 && e.to!==40).map(e=>e.to),
        Array.from({length:11},(_,i)=>[61,62,63][i%3]));
    assert.equal(f.sim.memory[f.instances[0].state.base+1],0);
    assert.equal(f.sim.memory[f.instances[1].state.base+1],2);
    assert.notEqual(f.instances[0].state.base,f.instances[1].state.base);
    for (const instance of f.instances) {
        const cc = candidate.lump.cc, p = instance.service;
        assert.equal(f.sim.memory[p.base+p.words.length-cc+1],f.gt(instance.controller.slot));
    }
    healthy(f);
});

test('full 255-row C-list uses native variable indexing at the supported geometry limit', () => {
    // Repeated local GTs test the maximum list geometry without claiming 254
    // distinct Threads fit beside the fixture's code/Namespace objects.
    const f=fixture([{controller:50,workers:[51],order:Array(254).fill(0)}]);
    assert.equal(f.instances[0].list.words.length,256);
    assert.equal(f.instances[0].list.words[0]&255,255);
    turns(f,255);
    assert.equal(f.sim.memory[f.instances[0].state.base+1],1);
    assert.equal(f.handoffs.length,510);
});

test('worker nested RETURN stays on worker; suspended service and caller frames survive', () => {
    const f=fixture([{controller:50,workers:[51]}]), s=f.sim;
    const i=f.instances[0], changePC=candidate.words.slice(1,1+candidate.lump.cw).indexOf(0x27008000);
    assert(f.run(()=>s.cr[14].word1===i.service.base && s.pc===changePC));
    // CHANGE legitimately pushes its own suspension frame below current STO.
    // Existing CALL/root frames above STO must remain byte-identical.
    const sto=s.sto, stackStart=i.controller.base+sto+1;
    const stack=Array.from(s.memory.slice(stackStart,i.controller.base+f.layout.stackEnd+1));
    const cr15={...s.cr[15]};
    assert(s.step());
    assert.equal(s._currentThreadSlot,51);
    const protectedStart=i.controller.base+f.layout.stackStart;
    const suspendedStack=Array.from(s.memory.slice(protectedStart,i.controller.base+f.layout.stackEnd+1));
    // Finish the worker's nested helper CALL/RETURN, before its explicit yield.
    assert(f.run(()=>s._currentThreadSlot===51 && s.dr[10]===1));
    assert.equal(f.handoffs.length,0,'no host transfer on helper RETURN');
    assert.deepEqual(Array.from(s.memory.slice(stackStart,i.controller.base+f.layout.stackEnd+1)),stack);
    assert.deepEqual(Array.from(s.memory.slice(protectedStart,i.controller.base+f.layout.stackEnd+1)),suspendedStack,
        'worker cannot overwrite controller CHANGE suspension frame');
    assert.deepEqual(s.cr[15],cr15,'ordinary CHANGE never switches Namespace');
    assert(f.run(()=>s._currentThreadSlot===50));
    assert.equal(s.cr[14].word1,i.service.base);
    assert.equal(s.pc,changePC+1);
    assert.equal(s.sto,sto);
    assert.deepEqual(Array.from(s.memory.slice(stackStart,i.controller.base+f.layout.stackEnd+1)),stack);
    turns(f,1);
    assert.equal(s.cr[14].word1,i.caller.base);
});

test('non-yielding worker never completes the controller turn', () => {
    const f=fixture([{controller:50,workers:[51],modes:['never']}]),s=f.sim;
    assert.equal(f.run(()=>s._currentThreadSlot===50 && s.dr[10]>0,1200),false);
    assert.equal(s._currentThreadSlot,51);
    assert(s.dr[10]>10,'worker keeps computing and returning from its own nested calls');
    assert.equal(s.memory[f.instances[0].controller.base+11],0);
    assert.deepEqual(f.handoffs.map(h=>[h.from,h.to]),[[50,51]]);
    healthy(f);
});

test('worker RETURN through its root faults rather than yielding to controller', () => {
    const f=fixture([{controller:50,workers:[51],modes:['return']}]);
    f.run(null,500);
    assert.equal(f.sim._currentThreadSlot,51);
    assert.equal(f.sim.faultLog.length,1);
    assert.equal(f.sim.faultLog[0].type,'STACK_UNDERFLOW');
    assert.match(f.sim.faultLog[0].rawDiagnosticReason,/RETURN through sentinel frame/);
    assert.deepEqual(f.handoffs.map(h=>[h.from,h.to]),[[50,51]]);
    assert.equal(f.sim.memory[f.instances[0].controller.base+11],0);
});

test('a worker granted service E still cannot invoke another Thread instance', () => {
    const f=fixture([{controller:50,workers:[51],modes:['intrude']}]),s=f.sim;
    const state=f.instances[0].state;
    f.run(null,500);
    assert.equal(s._currentThreadSlot,51);
    assert.equal(s.faultLog.length,1);
    assert.equal(s.faultLog[0].type,'INVALID_OP');
    assert.match(s.faultLog[0].rawDiagnosticReason,/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller/);
    assert.deepEqual(f.handoffs.map(h=>[h.from,h.to]),[[50,51]]);
    assert.equal(s.memory[state.base+1],0,'only outer singleton dispatch published its cursor');
});

// Capture actual native fault evidence, then assert exact codes, not broad regexes.
function fault(name, mutate, type, reason, options) {
    test(name, () => {
        const f=fixture(options || [{controller:50,workers:[51]}]),s=f.sim;
        mutate(f);
        f.run(null,800);
        assert(s.halted,'must stop rather than retry or return idle');
        assert.equal(s.faultLog.length,1);
        const last=s.faultLog[0];
        assert.equal(last.type,type,JSON.stringify(last));
        assert.match(last.rawDiagnosticReason,reason,JSON.stringify(last));
        assert.equal(s._currentThreadSlot,50,'invalid authority never switches Thread');
        assert.equal(s.dr[10],0,'no completed CALL');
        assert.equal(f.handoffs.length,0);
    });
}
fault('NULL participant faults natively',f=>f.sim.memory[listRow(f)]=0,
    'NULL_CAP',/LOAD/);
fault('stale participant faults natively',f=>f.sim.memory[listRow(f)]=f.gt(51,'',1),
    'VERSION',/CHANGE Thread GT: gt_seq mismatch/);
fault('wrong-type participant faults natively',f=>f.sim.memory[listRow(f)]=f.gt(f.instances[0].state.slot),
    'BOUNDS',/not a valid Thread descriptor/);
fault('permission-bearing participant faults natively',f=>f.sim.memory[listRow(f)]=f.gt(51,'E'),
    'PERM',/no permissions/);
fault('wrong controller cannot access state',f=>f.sim.memory[serviceRow(f,1)]=f.gt(51),
    'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
fault('stale controller cannot access state',f=>f.sim.memory[serviceRow(f,1)]=f.gt(50,'',1),
    'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
for (const cursor of [1,0xffffffff]) fault(`malformed cursor ${cursor} faults`,
    f=>f.sim.memory[f.instances[0].state.base+1]=cursor,
    'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
fault('empty list requires zero cursor',f=>f.sim.memory[f.instances[0].state.base+1]=1,
    'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/,[{controller:50,workers:[]}]);
fault('configuration with no SELF row faults',f=>{
    const l=f.instances[0].list; f.sim.memory[l.base]&=~255;
},'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
fault('configuration with wrong object type faults',f=>{
    const l=f.instances[0].list; f.sim.memory[l.base]|=256;
},'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
fault('configuration with invalid header tag faults',f=>{
    const l=f.instances[0].list; f.sim.memory[l.base]&=0x07ffffff;
},'INVALID_OP',/authored HARDFAULT EXPLICIT_FAULT: threads.runNext: invalid controller or private state/);
fault('stale private state authority faults without retry',f=>
    f.sim.memory[serviceRow(f,2)]=f.gt(f.instances[0].state.slot,'RW',1),
    'VERSION',/DREAD: CR7: gt_seq mismatch/);
fault('configuration without capability-load authority faults',f=>
    f.sim.memory[serviceRow(f,3)]=f.gt(f.instances[0].list.slot,'R'),
    'PERMISSION',/LOAD CR8 lump-hdr: CR8 L-read @\d+: lacks L permission/);
fault('missing state write permission is not idle',f=>
    f.sim.memory[serviceRow(f,2)]=f.gt(f.instances[0].state.slot,'R'),
    'PERMISSION',/DWRITE: CR7: lacks W permission/);
fault('invalid incoming protected continuation faults',f=>
    f.sim.memory[f.instances[0].workers[0].base+17]=0,
    'BOUNDS',/invalid CHURCH frame/);

test('fault after cursor publication is terminal and does not undo or retry the turn', () => {
    const f=fixture(),s=f.sim;
    s.memory[listRow(f)]=f.gt(51,'',1);
    f.run(null,1000);
    assert.equal(s.faultLog.length,1);
    assert.equal(s.faultLog[0].type,'VERSION');
    assert.equal(s.memory[f.instances[0].state.base+1],1);
    assert.equal(s._currentThreadSlot,50);
    assert.equal(s.dr[10],0);
    assert.deepEqual(f.handoffs,[]);
});

test('portable unresolved caller binds to actual embedded candidate API; fresh CALL is equivalent', () => {
    // Same portable caller shape/name as test_forward_named_calls.js.
    const existingCaller=`abstraction ide.ForwardCaller {
capabilities { SELF E, ide.threads E }
method Start() {
CALL ide.threads.runNext
RETURN
}
}`;
    const portable=compile(existingCaller);
    const fresh=compile(existingCaller,{callApiAuthorities:{
        'ide.threads':{embedded:true,api:candidate.api},
    }});
    const contract=Guard.validate(portable.words).contract;
    const site=contract.calls[0];
    assert.equal(site.full_name,'ide.threads.runNext');
    assert.equal(portable.words[site.word_offset]>>>0,Guard.placeholder(14));
    const f=fixture([{controller:50,workers:[51,52]}]),i=f.instances[0];
    const response=spawnSync('python3',['-c',`
import json,sys
from server.symbolic_binding import embedded, embedded_api, bind
payload=json.load(sys.stdin)
w=payload["caller"]
api=embedded_api(payload["candidate"])
assert api["name"]=="ide.threads"
target=dict(name=api["name"],slot=payload["target"],seq=0,rights=["E"],methods=api["methods"])
local,report=bind(w,embedded(w),dict(name="ide.ForwardCaller",slot=payload["owner"],seq=0,rights=["E"]),[target])
assert report["status"]=="bound",report
json.dump(dict(words=local,report=report),sys.stdout)
`],{input:JSON.stringify({caller:portable.words,candidate:candidate.words,
        target:i.service.slot,owner:i.caller.slot}),
        encoding:'utf8',cwd:require('node:path').join(__dirname,'..')});
    assert.equal(response.status,0,response.stderr);
    const bound=JSON.parse(response.stdout);
    assert.equal(bound.report.calls[0].methodSelector,candidate.api.methods[0].index+1);
    assert.equal(bound.words[site.word_offset]>>>0,fresh.words[site.word_offset]>>>0);
    assert.equal(bound.words[site.word_offset]>>>0,0x17040021);
    assert.equal(portable.words[site.word_offset]>>>0,Guard.placeholder(14),'canonical bytes remain unresolved');
    // Run the binder's actual localized CALL and C-list in the disposable
    // controller. Do not substitute a host call or merely compare metadata.
    assert.equal(bound.words.length,i.caller.words.length);
    f.sim.memory.set(bound.words,i.caller.base);
    f.sim._installLumpHeaderContext(f.sim.parseGT(f.gt(i.caller.slot,'E')),i.caller.slot,
        f.sim.readNSEntry(i.caller.slot),f.sim.parseLumpHeader(bound.words[0]));
    f.sim.pc=bound.words[1]-1;
    assert(f.run(()=>f.handoffs.length===2 &&
        f.sim.cr[14].word1===i.caller.base && f.sim.pc===site.word_offset));
    assert.equal(f.sim.dr[1],0);
    healthy(f);
});
console.log(`${checks} native threads.runNext checks passed`);
console.log(JSON.stringify({codeWords:candidate.lump.cw,cListWords:candidate.lump.cc,
    codeOnlyWords:candidate.lump.words.length,fullEmbeddedWords:candidate.words.length}));
