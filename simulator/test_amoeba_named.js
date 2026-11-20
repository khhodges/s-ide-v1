'use strict';
const assert=require('node:assert/strict');
const {fixture}=require('./amoeba_named_fixture');
function ok(r,status=0){
    assert.equal(r.fault,null,JSON.stringify(r.fault));
    assert.equal(r.status,status);
    assert(r.trace.some(x=>x.slot===44),'native Amoeba executed');
}
function fault(r,id){
    assert(r.fault,'expected HardFault');
    if(id){
        assert(JSON.stringify(r.fault).includes(id),JSON.stringify(r.fault));
        assert.equal(r.status,Number(id.split('_')[1]),'native diagnostic ID in DR1');
    }
}
{
    const f=fixture();
    for(let thread=0;thread<3;thread++)for(let name=0;name<2;name++)
        ok(f.run(thread,0,{name,message:100*thread+name,payload:f.gt(f.slots.payload,'R')}));
    for(let thread=0;thread<3;thread++)for(let name=0;name<2;name++){
        const r=f.run(thread,1,{name});ok(r);
        assert.equal(r.message,100*thread+name);
        assert.equal(r.payload,f.gt(f.slots.payload,'R'));
        ok(f.run(thread,1,{name}),1);
    }
}
{
    const f=fixture();
    for(let round=0;round<3;round++){
        for(let i=0;i<4;i++)ok(f.run(0,0,{message:round*10+i}));
        const before=f.sim.memory.slice(f.stores[0].base,f.stores[0].base+64);
        ok(f.run(0,0),2);
        assert.deepEqual(f.sim.memory.slice(f.stores[0].base,f.stores[0].base+64),before);
        let r=f.run(0,3);ok(r);assert.equal(r.count,4);assert.equal(r.message,4);
        r=f.run(0,2);ok(r);assert.equal(r.message,round*10);
        for(let i=0;i<4;i++){
            r=f.run(0,1);ok(r);assert.equal(r.message,round*10+i);assert.equal(r.payload,0);
        }
        ok(f.run(0,2),1);
        assert(f.sim.memory.slice(f.stores[0].base+60,f.stores[0].base+64).every(x=>x===0));
    }
}
{
    const f=fixture();
    fault(f.run(0,0,{name:99}),'AMOEBA_101');
    fault(f.run(99,0),'AMOEBA_101');
    f.sim.memory[f.amoebaCaps+f.stores[0].threadRow]=f.gt(f.slots.thread[0],'',1);
    fault(f.run(0,0),'AMOEBA_101');
}
{
    const f=fixture(),base=f.stores[0].base;
    f.sim.memory[base+3]=123;
    fault(f.run(0,0),'AMOEBA_103');
    f.sim.memory[base+3]=701;f.sim.memory[base+5]=4;
    fault(f.run(0,0),'QUEUE_201');
}
{
    // Generic tuple storage is not a Queue: metadata is arbitrary and reads
    // do not consume. Direct entry here is explicit test privilege, not an
    // application grant in the delivered Queue provisioning contract.
    const f=fixture();
    ok(f.run(0,1,{target:'amoeba',operation:1,index:2,message:555,
        payload:f.gt(f.slots.payload,'R'),work:[0,77,88]}));
    for(let i=0;i<2;i++){
        const r=f.run(0,0,{target:'amoeba',operation:1,index:2});ok(r);
        assert.equal(r.message,555);assert.equal(r.payload,f.gt(f.slots.payload,'R'));
    }
    fault(f.run(0,0,{target:'amoeba',operation:1,index:4}),'AMOEBA_104');
    fault(f.run(0,1,{target:'amoeba',work:[0,0,0]}),'AMOEBA_105');
    f.sim.memory[f.stores[0].base+2]=0xffffffff;
    fault(f.run(0,1,{target:'amoeba',work:[0xffffffff,0,0]}),'AMOEBA_106');
}
{
    const f=fixture(),base=f.stores[0].base;
    ok(f.run(0,0,{payload:f.gt(f.slots.payload,'RB'),message:77}));
    assert.equal(f.sim.memory[base+60],f.gt(f.slots.payload,'R'));
    f.sim.withNamespaceWrite('stale payload fixture',()=>
        f.sim.writeNSEntry(f.slots.payload,f.bases.payload,63,0,0,1,1,0,0));
    let r=f.run(0,2);ok(r);assert.equal(r.payload,f.gt(f.slots.payload,'R'));
    fault(f.run(0,1,{usePayload:true}));
    assert.equal(f.sim.memory[base+6],0,'no rollback after committed dequeue');
}
{
    const f=fixture();
    ok(f.run(0,0,{payload:f.sim.createGT(0,1234,{E:1},2)>>>0}));
    fault(f.run(0,1),'AMOEBA_107');
    assert.equal(f.sim.memory[f.stores[0].base+6],1);
}
{
    // A valid NS target used to enter _absentLumpIntercept and wait forever.
    // Exercise the same native input, not merely an out-of-range Outform.
    for(const method of [1,2]){
        const f=fixture(),base=f.stores[0].base;
        const outform=f.sim.createGT(0,f.slots.payload,{R:1},2)>>>0;
        ok(f.run(0,0,{message:99,payload:outform}));
        const original=f.sim.memory.slice(base,base+64);
        const r=f.run(0,method);
        fault(r,'AMOEBA_107');
        assert(!f.sim.awaitingLump,'no external fetch entered');
        assert(r.trace.length<f.artifacts.rtc.maxSteps);
        assert.deepEqual(f.sim.memory.slice(base,base+64),original,
            'neither Peek nor failed Dequeue consumes or rewrites the tuple');
    }
}
{
    const f=fixture(),e=f.stores[0];
    f.sim.memory[f.amoebaCaps+e.dataRow]=f.gt(e.slot,'R');
    fault(f.run(0,0));
    assert.equal(f.sim.memory[e.base+1],0);
    f.sim.memory[f.amoebaCaps+e.dataRow]=f.gt(e.slot,'RW');
    f.sim.memory[f.amoebaCaps+e.capRow]=f.gt(e.slot,'L');
    fault(f.run(0,0,{message:333,payload:f.gt(f.slots.payload,'R')}));
    assert.equal(f.sim.memory[e.base+1],1);
    fault(f.run(0,3),'AMOEBA_102');
    ok(f.run(1,3));
}
{
    for(const method of [0,1])for(let cutAt=1;cutAt<=7;cutAt++){
        const f=fixture(),base=f.stores[0].base;
        if(method===1)ok(f.run(0,0,{message:123,payload:f.gt(f.slots.payload,'R')}));
        let writes=0;
        const r=f.run(0,method,{message:456,payload:f.gt(f.slots.payload,'R'),
            cut(sim,trace){
                const t=trace.at(-1),op=t.raw>>>27,source=(t.raw>>>15)&15;
                if(t.slot===f.slots.amoeba&&(op===1||(op===17&&source===8)))writes++;
                return writes===cutAt;
            }});
        assert(r.cut,`publication cut ${method}/${cutAt}`);
        if(cutAt<7)fault(f.run(0,3),'AMOEBA_102');
        else {
            const read=f.run(0,3);ok(read);assert.equal(read.count,method===0?1:0);
            if(method===0){
                const tuple=f.run(0,2);ok(tuple);assert.equal(tuple.message,456);
                assert.equal(tuple.payload,f.gt(f.slots.payload,'R'));
            }
        }
        ok(f.run(0,3,{name:1}));
        assert.equal(f.sim.memory[base+1],cutAt===7?0:1);
    }
}
{
    const f=fixture(),base=f.stores[0].base;
    ok(f.run(0,0,{message:808,payload:f.gt(f.slots.payload,'R')}));
    const original=f.sim.memory.slice(base,base+64);
    const r=f.run(0,1,{cut(sim,trace){
        const t=trace.at(-1);
        // Stop after Queue's scratch count write, before entering Save.
        return t.slot===f.slots.queue&&(t.raw>>>27)===17&&
            ((t.raw>>>15)&15)===5;
    }});
    assert(r.cut);
    assert.deepEqual(f.sim.memory.slice(base,base+64),original);
    const read=f.run(0,2);ok(read);assert.equal(read.message,808);
    for(const i of [2,3,4,7,8,9,10,11])
        assert.equal(f.sim.cr[i].word0,0,'no private capability escapes');
}
console.log('PASS native named instances: 3 Threads, 2 names each; generic tuples; FIFO; authority; GT semantics; all publication cuts');
