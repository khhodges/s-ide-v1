'use strict';
const {test,expect}=require('@playwright/test');
const fs=require('node:fs');

test('Pocket named-value v1 example opens from source catalog without compilation or publication',async({page,request})=>{
    const sourcePath='simulator/cloomc/pocket_v1_named_values.cloomc';
    const source=fs.readFileSync(sourcePath,'utf8');
    const catalog=await request.get('/api/source-files');
    expect(catalog.status()).toBe(200);
    expect((await catalog.json()).files).toEqual(expect.arrayContaining([
        expect.objectContaining({path:sourcePath,abstraction:'example.PocketV1'})
    ]));
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof showOpenFileDialog==='function');
    await page.locator('#asmEditor').fill('');
    await page.evaluate(()=>showOpenFileDialog());
    const dialog=page.locator('#openFileDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#openFileSearch').fill('pocket_v1_named_values');
    await dialog.getByRole('button',{name:/Editable source · pocket_v1_named_values/}).click();
    await page.getByRole('button',{name:'Confirm this change',exact:true}).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    await expect(page.locator('#langSelector')).toHaveValue('cloomc');
    expect(writes.filter(path=>/compile|lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});

test('Pocket private-state outline opens from source catalog without compilation or publication',async({page,request})=>{
    const source=fs.readFileSync('simulator/cloomc/Pocket.cloomc','utf8');
    const design=await request.get('/docs/reviews/pocket-v1-design.md');
    expect(design.status()).toBe(200);
    expect(await design.text()).toBe(fs.readFileSync(
        'docs/reviews/pocket-v1-design.md','utf8'));
    const catalog=await request.get('/api/source-files');
    expect(catalog.status()).toBe(200);
    const files=(await catalog.json()).files;
    expect(files).toEqual(expect.arrayContaining([
        expect.objectContaining({path:'simulator/cloomc/Pocket.cloomc',
            abstraction:'Pocket'})
    ]));
    expect(files.some(f=>f.path==='simulator/cloomc/Calculator.cloomc')).toBe(false);
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof showOpenFileDialog==='function');
    await page.locator('#asmEditor').fill('');
    await page.evaluate(()=>showOpenFileDialog());
    const dialog=page.locator('#openFileDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#openFileSearch').fill('Pocket');
    await dialog.getByRole('button',{name:/Editable source · Pocket/}).click();
    await page.getByRole('button',{name:'Confirm this change',exact:true}).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    await expect(page.locator('#langSelector')).toHaveValue('cloomc');
    expect(writes.filter(path=>/compile|lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});

test('IDE exposes malformed Pocket named-value diagnostics and compiles valid example cleanly',async({page})=>{
    const source=fs.readFileSync('simulator/cloomc/pocket_v1_named_values.cloomc','utf8');
    const badSource=source.replace('halfTotal: Divide(total, 2),','goodsOnly: Divide(total, 2),');
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(new URL(r.url()).pathname);
    });
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>window.IDEActions && typeof window.IDEActions.compile==='function');
    await page.locator('#langSelector').selectOption('cloomc');
    await page.locator('#asmEditor').fill(badSource);
    const badOutcome=await page.evaluate(()=>window.IDEActions.compile());
    expect(badOutcome.ok).toBe(false);
    const closeConsole=page.getByRole('button',{name:'Close — view output'});
    if(await closeConsole.isVisible()) await closeConsole.click();
    const errPanel=page.locator('#asmErrorPanel');
    await expect(errPanel).toBeVisible();
    await expect(errPanel).toContainText('Duplicate Set destination.');
    await expect(errPanel).toContainText(/Line \d+:/);

    await page.locator('#asmEditor').fill(source);
    const goodOutcome=await page.evaluate(()=>window.IDEActions.compile());
    if(await closeConsole.isVisible()) await closeConsole.click();
    expect(goodOutcome.ok).toBe(true);
    await expect(errPanel).toBeHidden();
    expect(writes.filter(path=>/lumps|namespace|portability|boot|wukong/.test(path))).toEqual([]);
});
