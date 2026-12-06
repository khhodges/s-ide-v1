'use strict';
const {test,expect}=require('@playwright/test');
const evidence=require('../../server/heap-counter-review/evidence.json');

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
