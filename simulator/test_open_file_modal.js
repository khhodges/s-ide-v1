'use strict';
// Real browser focus semantics; no backend, saved files or hardware requests.
const fs = require('node:fs');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');
const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const shell = fs.readFileSync(__dirname + '/app-shell.js', 'utf8');
const modal = html.slice(html.indexOf('<dialog id="openFileDialog"'),
    html.indexOf('<!-- ── Save File / Save File As dialog'));
const section = (a, b) => shell.slice(shell.indexOf(a), shell.indexOf(b));

(async () => {
    const browser = await chromium.launch({
        executablePath: execFileSync('which', ['chromium'], {encoding:'utf8'}).trim(),
        headless:true, args:['--no-sandbox'],
    });
    try {
        const page = await browser.newPage({viewport:{width:727,height:450}});
        await page.setContent('<button id="trigger">Open</button><input id="background">' + modal);
        await page.addStyleTag({content:fs.readFileSync(__dirname + '/styles-dashboard.css','utf8')});
        await page.addScriptTag({content:`
            var _openFileTrigger=null, _openFileTrap=null;
            var lastQuery='', selected=false;
            function _renderOpenFileList(q) { lastQuery=q; }
            function _loadOpenFileCatalog() {
                document.getElementById('openFileList').innerHTML =
                    '<button onclick="selected=true;closeOpenFileDialog()">Dijkstra</button>';
            }
            ${section('function _modalFocusableControls(', 'var _shortcutsHelpTrigger')}
            ${section('function showOpenFileDialog()', '/* One catalog')}
            ${section('function closeOpenFileDialog()', 'function _groupOpenFileEntries(')}
            document.getElementById('trigger').onclick=showOpenFileDialog;
        `});
        await page.locator('#trigger').click();
        assert(await page.locator('#openFileDialog').evaluate(e=>e.matches(':modal')));
        assert.equal(await page.evaluate(()=>document.activeElement.id),'openFileSearch');
        // An underlying editor's focus request must not steal modal input.
        await page.evaluate(()=>document.getElementById('background').focus());
        assert.equal(await page.evaluate(()=>document.activeElement.id),'openFileSearch');
        await page.locator('#openFileSearch').click();
        await page.keyboard.type('Mint');
        assert.equal(await page.evaluate(()=>lastQuery),'Mint');
        await page.getByRole('button',{name:'Close file catalog'}).click();
        assert.equal(await page.evaluate(()=>document.activeElement.id),'trigger');
        await page.locator('#trigger').click();
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#openFileDialog').evaluate(e=>e.open),false);
        await page.locator('#trigger').click();
        await page.getByRole('button',{name:'Dijkstra',exact:true}).click();
        assert(await page.evaluate(()=>selected));
        assert.equal(await page.locator('#openFileDialog').evaluate(e=>e.open),false);
        console.log('PASS native catalog focus, search input, Close, Escape, reopen and entry selection');
    } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
