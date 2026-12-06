'use strict';
const {test,expect}=require('@playwright/test');
const crypto=require('node:crypto');
const imageHash='4d5c9391cbd7abca5dafd2c0de54dba97b6d18ce9ba216b1e579053fb5aea800';
const namespace=crypto.createHash('sha256').update(imageHash+':0').digest('hex').slice(0,32);

test('Namespace inspection compares exact bytes without adopting or executing a candidate',async({page,request})=>{
    const url=`/api/namespace/design-v1?profile=ascending&design=${namespace}`;
    const before=await (await request.get(url)).json();
    const writes=[];
    page.on('request',r=>{
        if(r.method()!=='GET' && r.url().includes('/api/namespace/')) writes.push(r.url());
    });
    await page.goto(`/simulator/?namespaceDesign=${namespace}#namespace`);
    const row=page.locator('#ns-row-10');
    await expect(row).toContainText('test.Requester');
    await row.getByRole('button',{name:'Compare LUMP bytes'}).click();
    const dialog=page.locator('#namespaceDesignDialog');
    await expect(dialog).toContainText('Assigned: test.Requester');
    await expect(dialog).toContainText('unavailable · choose a candidate');
    await dialog.locator('#portabilityCandidate').selectOption('test.Requester.1.6c0c2562.lump');
    const summary=dialog.getByTestId('portability-summary');
    await expect(summary.locator('tr').filter({hasText:'Instructions'})).toHaveText('Instructionsmatch193193193');
    await expect(summary.locator('tr').filter({hasText:'Embedded API frame'})).toHaveText('Embedded API framediffer01780');
    await dialog.locator('summary').filter({hasText:'Embedded API frame · 178 word differences'}).click();
    await expect(dialog).toContainText('194 : 0xAB0002C1');
    await expect(dialog).toContainText('Live RAM / board observation · unavailable');
    await expect(dialog).toContainText('Generated trial image · not tested');
    await dialog.getByRole('button',{name:'Close',exact:true}).click();
    await expect(row).toContainText('test.Requester');
    const after=await (await request.get(url)).json();
    expect(after).toEqual(before);
    expect(writes).toEqual([]);
});
