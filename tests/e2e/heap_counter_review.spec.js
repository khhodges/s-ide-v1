'use strict';
const {test,expect}=require('@playwright/test');
const evidence=require('../../server/heap-counter-review/evidence.json');

test('heap.counter is discoverable and opens Advance in the ordinary source editor',async({page,request})=>{
    const fs=require('node:fs');
    const source=fs.readFileSync('simulator/cloomc/heap.counter.cloomc','utf8');
    const catalog=await request.get('/api/source-files');
    expect(catalog.status()).toBe(200);
    expect((await catalog.json()).files).toEqual(expect.arrayContaining([
        expect.objectContaining({path:'simulator/cloomc/heap.counter.cloomc',
            name:'heap.counter',abstraction:'heap.counter'})
    ]));
    const file=await request.get('/simulator/cloomc/heap.counter.cloomc');
    expect(await file.text()).toBe(source);
    // Only editor metadata comments distinguish the working copy from the
    // immutable original. No binary, Namespace or saved library is modified.
    expect(source.split('\n').slice(3).join('\n')).toBe(evidence.source);
    await page.goto('/simulator/?debug=1#editor');
    await page.waitForFunction(()=>typeof showOpenFileDialog==='function' &&
        typeof window._captureEditorWriteGuard==='function');
    // Test the real catalog click and normal guarded loader, including
    // explicit consent to replacing editor text.
    await page.locator('#asmEditor').fill('');
    await page.evaluate(()=>showOpenFileDialog());
    const dialog=page.locator('#openFileDialog');
    await expect(dialog).toBeVisible();
    await page.locator('#openFileSearch').fill('heap.counter');
    const entry=dialog.getByRole('button',{name:/Editable source · heap.counter/});
    await expect(entry).toBeVisible();
    await entry.click();
    await page.getByRole('button',{name:'Confirm this change',exact:true}).click();
    await expect(dialog).not.toBeVisible();
    await expect(page.locator('#asmEditor')).toHaveValue(source);
    await expect(page.locator('#langSelector')).toHaveValue('cloomc');
    expect(await page.evaluate(()=>window._editorSourceFilePath))
        .toBe('simulator/cloomc/heap.counter.cloomc');
});

test('Counter packaging review opens and closes without changing IDE selections',async({page,request})=>{
    const writes=[];
    page.on('request',r=>{
        if(r.url().includes('/api/') && !['GET','HEAD','OPTIONS'].includes(r.method()))
            writes.push(r.method()+' '+new URL(r.url()).pathname);
    });
    const response=await request.get('/api/portability/heap-counter');
    expect(response.status()).toBe(200);
    await page.goto('/simulator/?debug=1&packagingReview=heap-counter#namespace');
    const dialog=page.getByRole('dialog',{name:'heap.counter · portable packaging review'});
    await expect(dialog).toBeVisible();
    const content=dialog.getByTestId('heap-counter-review');
    await expect(content).toContainText('Packaging: packaged. Dependencies: unbound. Execution: not tested.');
    await expect(content).toContainText('512 words · 2048 decoded bytes');
    await expect(content).toContainText(evidence.artifact.binarySha256);
    await expect(content).toContainText(evidence.sourceSha256);
    // The IDE adds read-only Copy controls to PREs; compare only source text.
    const source=await content.locator('pre').filter({hasText:'abstraction heap.counter'}).evaluate(pre=>{
        const copy=pre.cloneNode(true);
        copy.querySelectorAll('button').forEach(button=>button.remove());
        return copy.textContent;
    });
    expect(source).toBe(evidence.source);
    await expect(content.getByTestId('heap-counter-costs')).toContainText('embeddedSource2721088');
    await page.waitForFunction(()=>NamespaceDesignV1.state.document && !NamespaceDesignV1.state.loading);
    const before=await page.evaluate(()=>JSON.stringify({
        document:NamespaceDesignV1.state.document,dirty:NamespaceDesignV1.state.dirty,
        storage:{...localStorage}
    }));
    await dialog.getByRole('button',{name:'Close',exact:true}).click();
    await expect(dialog).toHaveCount(0);
    const button=page.getByRole('button',{name:'Review heap-first Counter',exact:true});
    await expect(button).toBeVisible();
    await button.click();
    await expect(dialog).toBeVisible();
    await expect(content).toContainText(evidence.artifact.filename);
    await expect(content.locator('input,textarea,select')).toHaveCount(0);
    for(const button of await content.getByRole('button').all())
        await expect(button).toHaveText('Copy');
    const after=await page.evaluate(()=>JSON.stringify({
        document:NamespaceDesignV1.state.document,dirty:NamespaceDesignV1.state.dirty,
        storage:{...localStorage}
    }));
    expect(after).toBe(before);
    // Startup may emit unrelated telemetry; review itself has no write route.
    expect(writes.filter(url=>/lumps|namespace|portability|boot|wukong/.test(url))).toEqual([]);
});
