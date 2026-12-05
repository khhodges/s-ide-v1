/* Read-only browser regression against a running development IDE. */
'use strict';
const {chromium,expect}=require('@playwright/test');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const origin=process.env.NAMESPACE_VIEW_TEST_ORIGIN || `https://${process.env.REPLIT_DEV_DOMAIN}`;
if(!origin.startsWith('https://') || !origin.includes('.replit.dev'))
  throw Error('This test only accepts a development preview, never the published hardware IDE.');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:execFileSync('which',['chromium'],{encoding:'utf8'}).trim(),
    args:['--no-sandbox']});
  try{
    const context=await browser.newContext({viewport:{width:1440,height:1050}});
    const blocked=[];
    await context.route('**/*',async route=>{
      const req=route.request();
      if(!['GET','HEAD','OPTIONS'].includes(req.method())){
        blocked.push(new URL(req.url()).pathname);
        return route.fulfill({status:409,contentType:'application/json',
          body:JSON.stringify({ok:false,error:'Read-only browser test; mutation blocked.'})});
      }
      return route.continue();
    });
    const page=await context.newPage();
    const catalog=await (await context.request.get(origin+'/api/namespace/design-copies')).json();
    const names=['NamespaceOne','NamespaceTwo'];
    for(const name of names){
      const item=catalog.copies.find(c=>c.name===name);
      assert(item,`${name} is selectable`);
      await page.goto(`${origin}/simulator/?namespaceDesign=${item.id}#namespace`,{waitUntil:'domcontentloaded'});
      await expect(page.locator('#namespaceTable')).toContainText(name,{timeout:30000});
      await expect(page.locator('#namespaceTable')).toContainText('not live RAM');
      assert.deepEqual(await page.locator('#namespaceTable .ns-table thead th').allTextContents(),
        ['Idx','v#','Label','W0: Location','W1: Type','W1: F','W1: G','W1: Limit',
          'W1: Seq','W2: Integrity32','Source']);
      for(const row of await page.locator('#namespaceTable .ns-table tbody tr').all())
        assert.equal(await row.locator('td').count(),11);
      assert.equal(await page.locator('#namespaceDesignProfile').inputValue(),'copy:'+item.id);
      if(name==='NamespaceOne'){
        await expect(page.locator('#ns-row-5')).toContainText('test.Installed');
        await expect(page.locator('#ns-row-5')).toContainText('0x00003800');
        await expect(page.locator('#ns-row-5 [data-testid="ns-load-policy"]')).toHaveText('Lazy-load · 256 bytes');
        await expect(page.locator('#ns-row-5')).toContainText('Absent in original image');
        await expect(page.getByTestId('ns-lazy-summary')).toContainText('test.Installed · 256 bytes · byte address 0x0000E000');
        await expect(page.getByTestId('ns-lazy-summary')).toContainText('Live installation is not confirmed');
      }else{
        await expect(page.locator('#ns-row-1')).toContainText('0x00004010');
        assert.equal(await page.locator('#ns-row-5').count(),0);
        await expect(page.getByTestId('ns-lazy-summary')).toHaveText('No Lazy-load LUMPs assigned in this Namespace.');
      }
      // Selecting the named inspection never creates editing/binding controls.
      assert.equal(await page.locator('#namespaceTable button').filter({hasText:/Bind|Save|Add|Edit|Prepare|Load/}).count(),0);
      const slots=name==='NamespaceOne'?[3,4,5,7,10,11]:[7];
      for(const slot of slots){
        await page.locator(`#ns-row-${slot} button`).click();
        const exact=await (await context.request.get(
          `${origin}/api/namespace/diagnostic/${item.id}/slot/${slot}`)).json();
        await expect(page.locator('#asmEditor')).toHaveValue(exact.source_snapshot,{timeout:20000});
        await expect(page.locator('#diagnosticLumpDetails')).toContainText(exact.abstraction);
        await expect(page.locator('#diagnosticLumpDetails')).toContainText('Named C-list');
        await expect(page.locator('#diagnosticLumpDetails')).toContainText('API declarations');
        await expect(page.locator('#diagnosticLumpDetails')).toContainText('not a live RAM readback');
        assert.deepEqual(await page.evaluate(()=>window._faultNavigationBinary.words),exact.words);
        await page.evaluate(()=>switchView('namespace'));
      }
      if(name==='NamespaceOne'){
        await page.locator('#ns-row-3 button').click();
        await expect(page.locator('#asmEditor')).toHaveValue(/abstraction test\.DualBoot/);
        const draft=await page.locator('#asmEditor').inputValue()+'\n; diagnostic navigation draft retained\n';
        await page.locator('#asmEditor').fill(draft);
        await page.evaluate(()=>switchView('namespace'));
        await page.locator('#ns-row-11 button').click();
        await expect(page.locator('#asmEditor')).toHaveValue(/abstraction test\.Worker/);
        await page.evaluate(()=>switchView('namespace'));
        await page.locator('#ns-row-3 button').click();
        await expect(page.locator('#asmEditor')).toHaveValue(draft);
        console.log('PASS switching diagnostic LUMPs preserves the outgoing owned draft');
        await page.evaluate(()=>switchView('namespace'));
      }
      await page.goto(`${origin}/development-image/?namespace=${item.id}`,{waitUntil:'domcontentloaded'});
      const image=page.frameLocator('iframe[src*="/development-image/"]');
      await expect(image.locator('body')).toContainText(name,{timeout:20000});
      await expect(image.locator('body')).toContainText('Read-only diagnostic inspection');
      await expect(image.locator('body')).not.toContainText('The linked Namespace is unavailable');
      for(const slot of slots){
        const exact=await (await context.request.get(
          `${origin}/api/namespace/diagnostic/${item.id}/slot/${slot}`)).json();
        await image.getByRole('button',{name:`Show details for slot ${slot}, ${exact.abstraction}`,exact:true}).click();
        const edit=image.getByRole('button',{name:`Edit ${exact.abstraction} in Code Edit`,exact:true});
        await expect(edit).toBeEnabled();
        await edit.click();
        await expect(page.locator('#asmEditor')).toBeVisible();
        await expect(page.locator('#asmEditor')).toHaveValue(exact.source_snapshot,{timeout:20000});
        await expect(page.locator('#diagnosticLumpDetails')).toContainText(name);
        assert.deepEqual(await page.evaluate(()=>window._faultNavigationBinary.words),exact.words);
        await page.evaluate(()=>switchView('development-image'));
      }
      console.log(`PASS ${name}: Memory Glass Edit opens every exact diagnostic LUMP`);
      console.log(`PASS ${name}: Namespace table, original addresses, shared picker, image viewer`);
    }
    assert(!blocked.some(path=>/\/hardware\/|\/prepare|\/bind/.test(path)),JSON.stringify(blocked));
    console.log('PASS no hardware, preparation or binding writes requested');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
