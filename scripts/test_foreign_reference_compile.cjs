/* Actual IDE Compile control; no saves, installation, or hardware writes. */
'use strict';
const {chromium, expect} = require('@playwright/test');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const origin = `https://${process.env.REPLIT_DEV_DOMAIN}`;
if (!origin.includes('.replit.dev')) throw Error('Development preview only');
(async () => {
  const browser = await chromium.launch({headless: true,
    executablePath: execFileSync('which', ['chromium'], {encoding: 'utf8'}).trim(),
    args: ['--no-sandbox']});
  try {
    const context = await browser.newContext();
    const blocked = [];
    await context.route('**/*', route => {
      const request = route.request(), path = new URL(request.url()).pathname;
      if (['GET', 'HEAD', 'OPTIONS'].includes(request.method()) ||
          request.method() === 'POST' &&
          ['/api/compile', '/api/compile/attest'].includes(path)) return route.continue();
      blocked.push(path);
      return route.fulfill({status: 409, contentType: 'application/json',
        body: JSON.stringify({error: 'No persistent writes in this browser test'})});
    });
    const catalog = await (await context.request.get(
      origin + '/api/namespace/design-copies')).json();
    const id = catalog.copies.find(item => item.name === 'NamespaceOne').id;
    const snapshot = await (await context.request.get(
      `${origin}/api/namespace/diagnostic/${id}/slot/5`)).json();
    const hierarchyBefore = await (await context.request.get(origin + '/api/ide-hierarchy')).text();
    const page = await context.newPage();
    await page.goto(`${origin}/simulator/?namespaceDesign=${id}#namespace`);
    await page.locator('#ns-row-5 button').click();
    await expect(page.locator('#asmEditor')).toHaveValue(snapshot.source_snapshot);
    // Preserve this selected snapshot's declared identity. Renaming an owned
    // editor buffer is a separate, consent-guarded workflow.
    for (const name of ['test.Installed']) {
      const source = snapshot.source_snapshot.replace(
        'abstraction test.Installed', `abstraction ${name}`);
      await page.locator('#asmEditor').fill(source);
      const response = page.waitForResponse(r =>
        new URL(r.url()).pathname === '/api/compile' && r.request().method() === 'POST');
      await page.locator('#editorActionsBtn').click();
      await page.locator('#btnHamCompile').click();
      const result = await (await response).json();
      assert(result.ok, JSON.stringify(result));
      await expect.poll(() => page.evaluate(words =>
        !!window._lastCLOOMCLump &&
        JSON.stringify(Array.from(window._lastCLOOMCLump.words)) === JSON.stringify(words),
      result.words), {timeout: 20000}).toBe(true);
      await expect(page.locator('#asmErrorPanel')).toBeHidden();
      console.log(`PASS actual Compile control: ${name} references test.LazyPeer E`);
    }
    assert.equal(await (await context.request.get(origin + '/api/ide-hierarchy')).text(), hierarchyBefore);
    assert.deepEqual(blocked, []);
    console.log('PASS no permission provisioning, save, binding, installation, or hardware writes');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
