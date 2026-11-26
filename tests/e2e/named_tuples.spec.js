'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {test,expect} = require('@playwright/test');
const {rejectsRunRaces}=require('./helpers/named_tuple_run_races');
if (process.env.CHURCH_TEST_ISOLATED_MODE !== '1' ||
        !process.env.CHURCH_TEST_LUMPS_DIR ||
        path.resolve(process.env.CHURCH_TEST_LUMPS_DIR).startsWith(path.resolve(__dirname,'../../server')))
    throw new Error('Run named tuple browser acceptance through scripts/run-named-tuples-e2e.sh');
const source = `abstraction ide.TupleCounter {
capabilities { SELF E }
tuples {
    Turn: U32 = 1;
}
method Next() {
    DREAD DR3, Turn
    IADD DR4, DR3, #1
    DWRITE DR4, Turn
    IADD DR1, DR0, #0
    RETURNAL #0
}
}
`;
const retained = () => ['boot-image.bin','boot-image.provenance.json','ns-state.json'].map(name=>{
    const file=path.join(process.env.CHURCH_TEST_LUMPS_DIR,name);
    return fs.existsSync(file)?crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'):null;
});
async function protectedApproval(page) {
    const button=page.getByRole('button',{name:'Confirm this change',exact:true});
    if(await button.waitFor({state:'visible',timeout:10000}).then(()=>true,()=>false)) await button.click();
}
test('default threads source uses the real trusted capability ownership route',async({request})=>{
    const source=fs.readFileSync(path.join(__dirname,'../../simulator/cloomc/threads_run_next.cloomc'),'utf8');
    const accepted=await request.post('/api/compile',{data:{source,language:'javascript'}});
    const good=await accepted.json();
    expect(good.ok,JSON.stringify(good)).toBe(true);
    const guard=require('../../simulator/symbolic-lump-guard');
    const contract=guard.validate(good.words).contract;
    const hierarchy=JSON.parse(fs.readFileSync(process.env.CHURCH_TEST_IDE_HIERARCHY_PATH,'utf8'));
    expect(contract.dependencies.slice(1).map(d=>d.name)).toEqual(
        ['Thread.2','Thread.3'].map(n=>hierarchy.aliases[n] || n));
    expect(contract.tuples.requirements[0].name).toBe('Turn');
    expect(contract.tuples.accesses.map(a=>a.operation)).toEqual(['DREAD','DWRITE']);
    const rejected=await request.post('/api/compile',{data:{
        source:source.replaceAll('Thread.2','foreign.Worker.Thread'),language:'javascript'}});
    expect((await rejected.json()).ok).toBe(false);
});
test('real IDE compile, save, reopen, qualified reservation and initialize-once preparation',async({page})=>{
    test.setTimeout(240000);
    const before=retained();
    page.on('pageerror',error=>console.log('Browser error:',error.message));
    page.on('console',m=>{if(m.type()==='error' && m.text().includes('save failure')) console.log(m.text());});
    page.on('dialog',dialog=>dialog.accept());
    await page.context().addInitScript(()=>{
        localStorage.setItem('church_namespace_design_profile','legacy');
        localStorage.setItem('church_welcome_dismissed','1');
        localStorage.setItem('church_welcome_dismissed_perm','1');
        sessionStorage.setItem('church_welcome_dismissed_session','1');
        localStorage.setItem('church_petname','ide');
    });
    await page.context().route('**/*',route=>{
        if(/\/(?:api\/)?(?:hardware|wukong|fpga|serial|usb)\//.test(route.request().url())) return route.abort();
        return route.continue();
    });
    await page.goto('/simulator/index.html#editor');
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(60000);
    await page.waitForFunction(()=>typeof assembleAndLoad==='function' && typeof sim!=='undefined' && sim);
    expect(await page.evaluate(()=>NamespaceDesignV1.state.active)).toBe(false);
    const compiled=await page.evaluate(async source=>{
        switchView('editor');
        document.getElementById('asmEditor').value=source;
        document.getElementById('asmEditor').dispatchEvent(new Event('input',{bubbles:true}));
        return await IDEActions.compile({source,languageIdentity:'javascript'});
    },source);
    expect(compiled && compiled.ok,JSON.stringify(compiled)).toBe(true);
    await page.getByRole('button',{name:'Close — view output',exact:true}).click();
    if(await page.locator('#introModal').isVisible())
        await page.locator('#introModal .intro-close').click();
    const review=await page.evaluate(async()=>await IDEActions.save());
    expect(review && review.ok,JSON.stringify(review)).toBe(true);
    await expect(page.locator('#saveNSDialog')).toBeVisible();
    await expect(page.locator('#saveNSLabel')).toHaveValue('ide.TupleCounter');
    const planResponse=page.waitForResponse(r=>r.url().endsWith('/api/lumps/save-plan'));
    planResponse.catch(()=>{});
    await page.locator('#saveNSConfirmBtn').click();
    const plan=await(await planResponse).json();
    expect(plan.error,JSON.stringify(plan)).toBeUndefined();
    await expect(page.locator('#saveNSConfirmBtn')).toHaveText('Approve & Save');
    const protectedRequest=page.waitForResponse(r=>r.url().endsWith('/api/lumps/save'),{timeout:90000});
    const savedResponse=page.waitForResponse(r=>r.url().endsWith('/api/lumps/save') && r.status()===200,{timeout:90000});
    savedResponse.catch(()=>{});
    await page.locator('#saveNSConfirmBtn').click();
    const initialResponse=await protectedRequest;
    if(initialResponse.status()===428) {
        const confirm=page.getByRole('button',{name:'Confirm this change',exact:true});
        await expect(confirm).toBeVisible();
        await confirm.click();
    } else expect(initialResponse.status(),await initialResponse.text()).toBe(200);
    const saved=await(await savedResponse).json();
    expect(saved.error,JSON.stringify(saved)).toBeUndefined();
    // Reopen the durable repository commit in a fresh tab/session. The
    // authoring tab's asynchronous save-alignment barrier remains intact:
    // reloading it mid-handoff would test an interrupted save notification,
    // not reopening the saved artifact. No barrier/success state is assigned.
    expect(retained()).toEqual(before);
    const manifest=JSON.parse(fs.readFileSync(path.join(process.env.CHURCH_TEST_LUMPS_DIR,'manifest.json'),'utf8'));
    const record=manifest.find(r=>r.abstraction==='ide.TupleCounter' && !r.archived);
    expect(record).toBeTruthy();
    const binaryBefore=fs.readFileSync(path.join(process.env.CHURCH_TEST_LUMPS_DIR,record.filename));
    const authoringPage=page;
    page=await authoringPage.context().newPage();
    page.on('dialog',dialog=>dialog.accept());
    page.on('pageerror',error=>console.log('Browser error:',error.message));
    page.setDefaultTimeout(15000);
    page.setDefaultNavigationTimeout(60000);
    await page.goto('/simulator/index.html#editor');
    await page.waitForFunction(()=>typeof openLumpInEditor==='function');
    await expect(authoringPage.locator('#asmEditor')).toHaveValue(source);
    await authoringPage.close();
    await page.evaluate(async token=>{await openLumpInEditor(token);},record.token);
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    if(await page.locator('#introModal').isVisible())
        await page.locator('#introModal .intro-close').click();
    // The existing explicit private-image workflow supplies the real disposable
    // Thread contexts. No test seeds heap data or manufactures Thread homes.
    const context=await page.evaluate(async()=>{
        for(const action of ['prepare','approve','activate']) {
            if(!await SimulationPreparation[action]())
                return {ok:false,action,detail:SimulationPreparation.markup()};
        }
        return {ok:true};
    });
    expect(context.ok,JSON.stringify(context)).toBe(true);
    const boot=await page.evaluate(async()=>{
        switchView('builder');
        // The IDE owns reset/boot stepping; sim.step() alone executes ordinary
        // words and must not be used to treat the Namespace header as code.
        for(let n=0;!sim.bootComplete && !sim.halted && n<32;n++) await stepSim();
        return {complete:sim.bootComplete,halted:sim.halted,faults:sim.faultLog,
            output:document.getElementById('editorConsole').textContent,
            realignment:window._savedLumpRealignment};
    });
    expect(boot.complete,JSON.stringify(boot)).toBe(true);
    expect(boot.halted).toBe(false);
    expect(boot.faults).toEqual([]);
    const inspector=page.locator('#breakpointInspector');
    if(await inspector.isVisible())
        await inspector.locator('[data-bpi-close]').click();
    if(await page.locator('#builderHelpModal').isVisible())
        await page.locator('#builderHelpModal button.btn-primary').click();
    await page.evaluate(()=>{
        switchView('builder');
        switchBuilderViewTab('lump-thread');
    });
    await page.waitForFunction(()=>document.querySelectorAll('#le-thread-design option').length>1);
    const thread=await page.locator('#le-thread-design option').evaluateAll(options=>{
        const o=options.find(o=>o.textContent.startsWith('Boot.Thread'));
        return o && o.value;
    });
    expect(thread).toBeTruthy();
    await page.selectOption('#le-thread-design',thread);
    if(await page.locator('#builderHelpModal').isVisible())
        await page.locator('#builderHelpModal button.btn-primary').click();
    await page.getByRole('button',{name:'Refresh saved tuple programs',exact:true}).click();
    await expect(page.locator('#le-ti-artifact option').filter({hasText:'ide.TupleCounter —'})).toHaveCount(1);
    const option=await page.locator('#le-ti-artifact option').evaluateAll(options=>
        options.find(o=>o.textContent.startsWith('ide.TupleCounter ')).value);
    await page.selectOption('#le-ti-artifact',option);
    await page.getByRole('button',{name:'Review new reservation',exact:true}).click();
    await expect(page.locator('#le-ti-status')).toContainText('ide.TupleCounter.Turn');
    await page.locator('#le-ti-name').fill('ide.TupleCounter.Background');
    await page.getByRole('button',{name:'Review new reservation',exact:true}).click();
    await expect(page.locator('#le-ti-status')).toContainText('ide.TupleCounter.Background.Turn');
    await page.getByRole('button',{name:'Save for next build',exact:true}).click();
    await protectedApproval(page);
    await expect(page.locator('#lumpThreadPanel')).toContainText('Approved design saved');
    const prepare=page.getByRole('button',{name:'Review simulator preparation',exact:true}).first();
    await prepare.click();
    await expect(page.locator('#le-ti-status')).toContainText('Initialized 1 tuple words');
    const screenshots=path.resolve(__dirname,'../../generated-artifacts/named-tuples');
    fs.mkdirSync(screenshots,{recursive:true});
    await page.locator('#le-tuple-instances').screenshot({
        path:path.join(screenshots,'prepared-instance.png')});
    // Step the exact prepared native method on its actual configured Thread,
    // with its normal CR5. No test writes the tuple initial value.
    const execution=await page.evaluate(()=>{
        const text=document.getElementById('le-ti-status').textContent;
        const slot=Number(/executable NS\[(\d+)\]/.exec(text)[1]);
        const code=sim.readNSEntry(slot),base=code.word0_location;
        const thread=sim.readNSEntry(1),header=sim.parseLumpHeader(sim.memory[base]);
        const state=JSON.parse(localStorage.getItem('lump_editor_state'));
        const d=state.threadDesigns[state.selectedThreadDesign];
        const turn=d.tuples.find(t=>t.name==='ide.TupleCounter.Turn');
        const threadLayout=ThreadDesign.layout(2**d.thread.lumpPow2,d.thread.stackFrames*2);
        const address=thread.word0_location+threadLayout.heapStart+turn.offset;
        const initial=sim.memory[address];
        if(sim.cr[5].word1!==thread.word0_location+threadLayout.heapStart)
            throw new Error('Native boot did not establish the selected Thread heap; no context was repaired');
        sim.mElevation=false;
        const gt=sim.createGT(code.gtSeq,slot,{E:1},1);
        sim._installLumpHeaderContext(sim.parseGT(gt),slot,code,header,gt);
        sim.pc=sim.memory[base+1]-1;
        for(let n=0;n<3;n++) sim.step();
        return {initial,value:sim.memory[address],faults:sim.faultLog,address,slot};
    });
    expect(execution.initial).toBe(1);
    expect(execution.value).toBe(2);
    expect(execution.faults).toEqual([]);
    await prepare.click();
    await expect(page.locator('#le-ti-status')).toContainText('Already prepared');
    expect(await page.evaluate(address=>sim.memory[address],execution.address)).toBe(2);
    await rejectsRunRaces(page);
    expect(await page.evaluate(address=>{
        const state=JSON.parse(localStorage.getItem('lump_editor_state'));
        const d=state.threadDesigns[state.selectedThreadDesign];
        const bg=d.tuples.find(t=>t.name==='ide.TupleCounter.Background.Turn');
        const turn=d.tuples.find(t=>t.name==='ide.TupleCounter.Turn');
        return {turn:sim.memory[address],background:sim.memory[address-turn.offset+bg.offset],
            backgroundCode:TuplePreparation.existingSlot(sim,{slot:1},'ide.TupleCounter.Background')};
    },execution.address)).toEqual({turn:2,background:0,backgroundCode:null});
    expect(fs.readFileSync(path.join(process.env.CHURCH_TEST_LUMPS_DIR,record.filename))).toEqual(binaryBefore);
    expect(retained()).toEqual(before);
});
