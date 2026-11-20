'use strict';
const fs = require('node:fs');
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { chromium, expect } = require('@playwright/test');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
(async () => {
  assert.match(input.url, /^http:\/\/127\.0\.0\.1:\d+$/);
  const browser = await chromium.launch({headless: true,
    executablePath: execFileSync('which', ['chromium'], {encoding:'utf8'}).trim(),
    args:['--no-sandbox']});
  const context = await browser.newContext({viewport:{width:1440,height:1000}});
  const page = await context.newPage();
  await context.route('**/*', async route => {
    const u = new URL(route.request().url());
    if (u.origin !== input.url || /hardware|wukong|uart-|flash|activate/.test(u.pathname))
      return route.abort();
    if(u.pathname === '/api/browser-diagnostics')
      return route.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'});
    return route.continue();
  });
  await context.addInitScript(() => {
    for(const key of ['church_welcome_dismissed_perm','church_whatsnew_dismissed_perm','churchMachine_mathGuideDismissed_perm'])
      localStorage.setItem(key,'1');
    localStorage.setItem('churchMachine_autoBootOnOpen','0');
    sessionStorage.setItem('church_welcome_dismissed_session','1');
    for(const lang of ['cloomc','javascript','haskell','english','symbolic','lambda','assembly'])
      localStorage.setItem(`church_intro_dismissed_${lang}`,'true');
  });
  try {
    await page.goto(input.url + '/simulator/?namespaceProfile=ascending#namespace');
    await page.waitForFunction(() => window.NamespaceDesignV1?.state.document && !NamespaceDesignV1.state.loading);
    // Select via the real Namespace picker, then the real Bind button.
    await page.locator('#namespacePickerMenu > summary').click();
    await page.locator('#namespacePickerChoices button[data-namespace-value="copy:' + input.design + '"]').click();
    await page.waitForFunction(id => NamespaceDesignV1.state.designId === id && !NamespaceDesignV1.state.loading, input.design);
    await page.locator('#nsSaveBtn').click();
    await page.getByRole('button', {name:'Confirm this change', exact:true}).click();
    try {
      await page.waitForFunction(() => !NamespaceDesignV1.state.saving && !!NamespaceDesignV1.state.composition, null, {timeout:45000});
    } catch(error) {
      console.error(await page.evaluate(() => ({
        state: NamespaceDesignV1.state.error,
        node: document.querySelector('#namespaceIdeNodeStatus')?.textContent,
        dialog: document.querySelector('#namespaceDesignDialog')?.textContent,
        notice: document.querySelector('#nsSaveLayoutNote')?.textContent
      })));
      throw error;
    }
    await expect(page.locator('#namespaceTable')).toContainText('Bound pair');
    const fp = await page.evaluate(() => NamespaceDesignV1.state.fingerprint);
    // The existing Prepare handoff validates the saved fingerprint.
    await page.goto(input.url + '/api/development-image/open?profile=ascending&design=' + input.design + '&fingerprint=' + fp);
    const image = page.frameLocator('#developmentImageFrame');
    await image.getByRole('button', {name:'Prepare application image', exact:true}).click();
    const pair = image.getByRole('region', {name:'Prepared Namespace pair'});
    try {
      await expect(pair).toBeVisible({timeout:45000});
    } catch (error) {
      const frameInfo = await page.evaluate(() => {
        const f = document.querySelector('#developmentImageFrame');
        return {src: f?.getAttribute('src'), topStatus: document.querySelector('[role="status"]')?.textContent ?? null};
      });
      const frame = page.frames().find(f => { try { return new URL(f.url()).pathname === '/development-image/'; } catch (_) { return false; } });
      const frameState = frame ? await frame.evaluate(() => ({
        url: location.href,
        alerts: [...document.querySelectorAll('[role="alert"],[role="status"]')].map(e => e.textContent),
        regions: [...document.querySelectorAll('section[aria-label],[role="region"]')].map(e => e.getAttribute('aria-label') || e.textContent.slice(0, 80)),
        buttons: [...document.querySelectorAll('button')].map(b => `${b.textContent.trim()}${b.disabled ? ' [disabled]' : ''}`),
        text: document.body.innerText.slice(0, 4000),
      })) : {missingFrame: true, frameUrls: page.frames().map(f => f.url())};
      console.error(JSON.stringify({topLevelUrl: page.url(), frameInfo, frameState}, null, 2));
      await page.screenshot({path:'generated-artifacts/peer-binding/prepare-failure.png', fullPage:true}).catch(() => {});
      throw error;
    }
    await expect(pair).toContainText('Namespace 1');
    await expect(pair).toContainText('Namespace 2');
    await expect(pair).toContainText('32768 words');
    await expect(pair).toContainText('cannot load this format');
    await expect(image.getByRole('button', {name:'Load application image', exact:true})).toBeDisabled();
    fs.mkdirSync('generated-artifacts/peer-binding', {recursive:true});
    await page.screenshot({path:'generated-artifacts/peer-binding/prepared-pair.png', fullPage:true});
    console.log('PASS peer Bind and Prepare');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
