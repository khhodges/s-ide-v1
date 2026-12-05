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
  const digest = 'a'.repeat(64);
  const browser = await chromium.launch({
    executablePath:process.env.CHROMIUM || '/repl/tools/bin/chromium',
    headless:true,args:['--no-sandbox']
  });
  try {
    for (const embedded of [false,true]) {
    const posts = [], errors = [];
    let state = 'unconfirmed', retained = false, ack = {}, id = 0;
    let interrupted = {id:41,session_id:'stopped-bridge-session'};
    const context = await browser.newContext();
    await context.addInitScript(() => {
      localStorage.setItem('church_programming_target_v1', JSON.stringify({
        mode:'wukong-runtime-ram',deviceUid:'fixture-board'
      }));
    });
    await context.route('**/__embedded-control-test',route=>route.fulfill({
      contentType:'text/html',
      body:'<script>window.TargetState={resolve:()=>({mode:"wukong-runtime-ram",deviceUid:"fixture-board"})}</script><iframe id="testingIframe" sandbox="allow-scripts allow-same-origin" src="/fpga" style="width:100%;height:900px"></iframe>'
    }));
    await context.route('**/hardware/wukong/status', route => route.fulfill({
      json:Object.assign({},baseline,{
        physical_target:target,bridge_connected:true,bridge_poll_age:0,
        hardware_controls:{mode:'genesis',state,restart_available:retained,
          interrupted_upload:interrupted,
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
      if (path.endsWith('genesis-clear-interrupted')) {
        assert.equal(body.previous_bridge_stopped,true);
        assert.equal(body.interrupted_command_id,41);
        assert.equal(body.interrupted_session_id,'stopped-bridge-session');
        assert.equal(posts.length,1,'clearing cannot trigger install or START');
        interrupted = null;
        return route.fulfill({json:{ok:true,cleared:true,queued:false,board_outcome:'unconfirmed',id:41}});
      }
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
    page.on('dialog',dialog=>{
      errors.push('Unexpected native confirmation');
      return dialog.dismiss();
    });
    await page.goto(base+(embedded ? '/__embedded-control-test' : '/fpga'));
    if (embedded) await page.frameLocator('#testingIframe').locator('#btnReboot').waitFor();
    const pane = embedded ? page.frames().find(f=>f.url().endsWith('/fpga')) : page;
    assert(pane);
    await pane.waitForFunction(() =>
      document.getElementById('btnReboot').textContent==='Restart image');
    for (const selector of ['#btnStep','#btnRun','#btnStop','#btnBp','#btnReboot'])
      assert(await pane.locator(selector).isDisabled(),selector);
    await pane.locator('#btnClearInterrupted').waitFor();
    assert(await pane.locator('#btnUpload').isDisabled());
    await pane.locator('#btnClearInterrupted').click();
    await pane.locator('#genesisConfirmCancel').click();
    await pane.waitForFunction(() => document.getElementById('controlResult').textContent.includes('cancelled'));
    assert.equal(posts.length,0,'cancelling recovery cannot POST');
    await pane.locator('#btnClearInterrupted').click();
    await pane.locator('#genesisConfirmAccept').click();
    await pane.waitForFunction(() => document.getElementById('controlResult').textContent.includes('server record cleared'));
    await pane.waitForFunction(() => document.getElementById('btnClearInterrupted').hidden);
    assert(await pane.locator('#btnRun').isDisabled(),'clearing cannot authorize START');
    assert.deepEqual(posts,['/api/namespace-image/genesis-clear-interrupted']);
    posts.length = 0;
    assert(await pane.locator('#btnUpload').isEnabled());
    const bundle = {format:'church-genesis-image-bundle/v1',name:'Reviewed browser fixture',
      artifact_sha256:digest,source_image_base64:'dGVzdA==',
      namespace_base:0,system_slot:7,sr_slot:4};
    const file = {name:'reviewed-image.json',mimeType:'application/json',
      buffer:Buffer.from(JSON.stringify(bundle))};
    const chooser = page.waitForEvent('filechooser');
    await pane.locator('#btnUpload').click();
    await (await chooser).setFiles({name:'wrong.json',mimeType:'application/json',
      buffer:Buffer.from('{}')});
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL blocked'));
    assert.equal(posts.length,0);
    await pane.locator('#genesisImageFile').setInputFiles(file);
    await pane.locator('#genesisConfirmDialog[open]').waitFor();
    assert.equal(posts.length,0,'opening confirmation must not install');
    fs.mkdirSync('generated-artifacts/genesis-ide-controls',{recursive:true});
    if (embedded) await page.screenshot({path:'generated-artifacts/genesis-ide-controls/embedded-confirmation.jpg'});
    await pane.locator('#genesisConfirmDialog button[value=cancel]').click();
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL cancelled'));
    assert.equal(posts.length,0,'cancelled confirmation cannot install');
    await pane.locator('#genesisImageFile').setInputFiles(file);
    await pane.locator('#genesisConfirmDialog[open]').waitFor();
    await pane.locator('#genesisConfirmDialog').press('Escape');
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL cancelled'));
    assert.equal(posts.length,0,'Escape must not install');
    await pane.locator('#genesisImageFile').setInputFiles(file);
    await pane.locator('#genesisConfirmDialog button[value=confirm]').click();
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('INSTALL confirmed'));
    assert.deepEqual(posts,['/api/namespace-image/genesis-install']);
    await pane.waitForFunction(() => !document.getElementById('btnRun').disabled);
    assert.equal(await pane.locator('#btnRun').textContent(),'START');
    await pane.locator('#btnRun').click();
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('START confirmed'));
    await pane.waitForFunction(() => !document.getElementById('btnReboot').disabled);
    await pane.locator('#btnReboot').click();
    await pane.locator('#genesisConfirmDialog button[value=confirm]').click();
    await pane.waitForFunction(() =>
      document.getElementById('controlResult').textContent.includes('RESTART confirmed'));
    assert.deepEqual(posts,['/api/namespace-image/genesis-install',
      '/api/namespace-image/genesis-start','/api/namespace-image/genesis-restart',
      '/api/namespace-image/genesis-start']);
    assert(await pane.locator('#btnRun').isDisabled());
    assert.equal(await pane.locator('#btnRun').textContent(),'RUNNING');
    assert(!(await pane.locator('#bootSentinel').textContent()).includes("sends 'f'"));
    assert.deepEqual(errors,[]);
    fs.mkdirSync('generated-artifacts/genesis-ide-controls',{recursive:true});
    await page.screenshot({path:'generated-artifacts/genesis-ide-controls/'+(embedded?'embedded-browser':'browser')+'.jpg'});
    await context.close();
    console.log('PASS: '+(embedded?'embedded without allow-modals':'standalone')+' FPGA page: visible confirmation, Cancel/Escape, install/READY, separate START and restart. No hardware POST reached the server.');
    }
  } finally {
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
