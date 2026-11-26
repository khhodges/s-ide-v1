'use strict';
const {expect}=require('@playwright/test');

async function holdRun(page, retireBatch) {
    const state=await page.evaluate(retire=>{
        if(window.__tupleRunGap) throw Error('Previous Run gap was not released');
        const held={timer:window.setTimeout,batches:[]};
        window.__tupleRunGap=held;
        // Keep the real IDE Run loop and real native execution. Hold only its
        // scheduled continuation, so browser events see a deterministic gap.
        window.setTimeout=function(callback,delay,...args) {
            if(typeof callback==='function' && callback.name==='runBatch') {
                held.batches.push(()=>callback(...args));
                return 0;
            }
            return held.timer.call(window,callback,delay,...args);
        };
        runBatchSize=1;
        runSim(true);
        if(retire && held.batches.length) held.batches.shift()();
        held.memory=sim.memory.slice();
        return {active:_simRunActive,engineRunning:sim.running,
            pending:held.batches.length,faults:sim.faultLog};
    },retireBatch);
    expect(state).toEqual({active:true,engineRunning:false,pending:1,faults:[]});
}

async function unchanged(page) {
    expect(await page.evaluate(()=>Array.from(sim.memory).every(
        (word,i)=>word===window.__tupleRunGap.memory[i]))).toBe(true);
}

async function releaseRun(page) {
    const stopped=await page.evaluate(()=>{
        const held=window.__tupleRunGap;
        stopSim();
        // The genuine scheduled callback observes Stop and finishes without
        // executing another instruction. Do not manufacture idle flags.
        while(held.batches.length) held.batches.shift()();
        window.setTimeout=held.timer;
        delete window.__tupleRunGap;
        return !_simRunActive && !sim.running;
    });
    expect(stopped).toBe(true);
    const inspector=page.locator('#breakpointInspector');
    if(await inspector.isVisible()) await inspector.locator('[data-bpi-close]').click();
    await page.evaluate(()=>{switchView('builder');switchBuilderViewTab('lump-thread');});
}

async function rejectsRunRaces(page) {
    const button=()=>page.getByRole('button',{
        name:'Review simulator preparation',exact:true}).nth(1);
    let requests=0;
    const count=request=>{if(request.url().endsWith('/api/tuples/prepare-plan')) requests++;};
    page.on('request',count);
    await holdRun(page,true);
    try {
        await button().click();
        await expect(page.locator('#le-ti-status')).toContainText('Stop Run or Walk');
        expect(requests).toBe(0);
        await unchanged(page);
    } finally { await releaseRun(page); }
    page.off('request',count);

    let arrived,release;
    const responseReady=new Promise(resolve=>{arrived=resolve;});
    const continueResponse=new Promise(resolve=>{release=resolve;});
    const pattern='**/api/tuples/prepare-plan';
    await page.route(pattern,async route=>{
        const response=await route.fetch();
        arrived();
        await continueResponse;
        await route.fulfill({response});
    });
    const preparing=page.evaluate(()=>TupleInstanceUI.prepare('ide.TupleCounter.Background'));
    await responseReady;
    await holdRun(page,false);
    try {
        release();
        await preparing;
        await expect(page.locator('#le-ti-status')).toContainText('Stop Run or Walk');
        await unchanged(page);
    } finally {
        release();
        await page.unroute(pattern);
        await releaseRun(page);
    }
}
module.exports={rejectsRunRaces};
