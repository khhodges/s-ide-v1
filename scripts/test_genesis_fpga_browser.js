/* Real browser control test. All hardware mutations are intercepted locally. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {chromium} = require('playwright');

(async () => {
  const base = process.env.GENESIS_CONTROL_TEST_URL;
  assert(base, 'Set GENESIS_CONTROL_TEST_URL to the development app URL');
  const baseline = await (await fetch(base + '/hardware/wukong/status')).json();
  const target = {device_uid:'fixture-board',session_id:'fixture-session',live:true};
  const digest = 'a'.repeat(64), posts = [], errors = [];
  let state = 'unconfirmed', retained = false, ack = {}, id = 0;
  const browser = await chromium.launch({
    executablePath:process.env.CHROMIUM || '/repl/tools/bin/chromium',
    headless:true,args:['--no-sandbox']
  });
  try {
    const context = await browser.newContext();
    await context.addInitScript(() => {
      localStorage.setItem('church_programming_target_v1', JSON.stringify({
        mode:'wukong-runtime-ram',deviceUid:'fixture-board'
      }));
    });
    await context.route('**/hardware/wukong/status', route => route.fulfill({
      json:Object.assign({},baseline,{
        physical_target:target,bridge_connected:true,bridge_poll_age:0,
        hardware_controls:{mode:'genesis',state,restart_available:retained,
          image_sha256:retained ? digest : null,reason:'Genesis uses image reload and START.'},
        command_delivery:{id},runtime_upload_ack:ack,pending_command:null
      })
    }));
    // No physical control request can reach the server from this browser.
    await context.route('**/api/namespace-image/**', async route => {
      assert.equal(route.request().method(),'POST');
      const path = new URL(route.request().url()).pathname;
      const body = route.request().postDataJSON();
      posts.push(path);
      assert.equal(body.target_device_uid,target.device_uid);
      assert.equal(body.target_session_id,target.session_id);
      assert.equal(body.artifact_sha256,digest);
      assert.equal(body.genesis_approved,true);
      assert(!('cmd' in body));
      assert(['/api/namespace-image/genesis-install','/api/namespace-image/genesis-restart',
        '/api/namespace-image/genesis-start'].includes(path));
      id++;
      retained = true;
      state = path.endsWith('genesis-start') ? 'running' : 'ready';
      ack = {id,ok:true,genesis_state:state,genesis_epoch:9,
        artifact_sha256:digest,target_device_uid:target.device_uid,
        session_id:target.session_id};
      await route.fulfill({json:{id,ok:true,queued:true}});
    });
    await context.route('**/hardware/wukong/command', route => {
      if (route.request().method()==='POST') {
        errors.push('Unexpected legacy command POST');
        return route.fulfill({status:409,json:{ok:false,error:'Legacy command refused'}});
      }
      return route.fulfill({json:{}});
    });
    const page = await context.newPage();
    page.on('pageerror',error=>errors.push(error.message));
    let approve = false;
    page.on('dialog',dialog=>approve ? dialog.accept() : dialog.dismiss());
    await page.goto(base+'/fpga');
    await page.waitForFunction(() =>
      document.getElementById('btnReboot').textContent==='Restart image');
    for (const selector of ['#btnStep','#btnRun','#btnStop','#btnBp','#btnReboot'])
      assert(await page.locator(selector).isDisabled(),selector);
    assert(await page.locator('#btnUpload').isEnabled());
    const bundle = {format:'church-genesis-image-bundle/v1',name:'Reviewed browser fixture',
      artifact_sha256:digest,source_image_base64:'dGVzdA==',
      namespace_base:0,system_slot:7,sr_slot:4};
    const file = {name:'reviewed-image.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify(bundle))};
    const chooser = page.waitForEvent('filechooser');
    await page.locator('#btnUpload').click();
    await (await chooser).setFiles({name:'wrong.json',mimeType:'application/json',
      buffer:Buffer.from('{}')});
    await page.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL blocked'));
    assert.equal(posts.length,0);
    await page.locator('#genesisImageFile').setInputFiles(file);
    await page.waitForTimeout(100);
    assert.equal(posts.length,0,'cancelled confirmation cannot install');
    approve = true;
    await page.locator('#genesisImageFile').setInputFiles(file);
    await page.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL confirmed'));
    assert.deepEqual(posts,['/api/namespace-image/genesis-install']);
    await page.waitForFunction(() => !document.getElementById('btnRun').disabled);
    assert.equal(await page.locator('#btnRun').textContent(),'START');
    await page.locator('#btnRun').click();
    await page.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('START confirmed'));
    await page.waitForFunction(() => !document.getElementById('btnReboot').disabled);
    await page.locator('#btnReboot').click();
    await page.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('RESTART confirmed'));
    assert.deepEqual(posts,['/api/namespace-image/genesis-install',
      '/api/namespace-image/genesis-start','/api/namespace-image/genesis-restart',
      '/api/namespace-image/genesis-start']);
    assert(await page.locator('#btnRun').isDisabled());
    assert.equal(await page.locator('#btnRun').textContent(),'RUNNING');
    assert(!(await page.locator('#bootSentinel').textContent()).includes("sends 'f'"));
    assert.deepEqual(errors,[]);
    fs.mkdirSync('generated-artifacts/genesis-ide-controls',{recursive:true});
    await page.screenshot({path:'generated-artifacts/genesis-ide-controls/browser.jpg'});
    console.log('PASS: actual FPGA page recovered from no retained image via file selection, cancellation, explicit install/READY, separate START and exact-image restart. No hardware POST reached the server.');
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
