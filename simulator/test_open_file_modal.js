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
        // Model another editor/picker still handling document-level keys.
        // Native modal focus alone does not stop these handlers cancelling
        // the browser's text-entry default action.
        await page.evaluate(() => {
            window.backgroundKeys = 0;
            window.backgroundKeyboardGuard = event => {
                window.backgroundKeys++;
                event.preventDefault();
            };
            for (const type of ['keydown', 'keypress', 'keyup'])
                document.addEventListener(type, window.backgroundKeyboardGuard, true);
        });
        await page.locator('#openFileSearch').evaluate(el => el.select());
        await page.keyboard.type('Amoeba');
        assert.equal(await page.locator('#openFileSearch').inputValue(), 'Amoeba');
        assert.equal(await page.evaluate(()=>lastQuery), 'Amoeba');
        await page.keyboard.press('Backspace');
        assert.equal(await page.evaluate(()=>lastQuery), 'Amoeb');
        await page.keyboard.insertText('a'); // paste/IME-style input, no keydown.
        assert.equal(await page.evaluate(()=>lastQuery), 'Amoeba');
        assert.equal(await page.evaluate(()=>window.backgroundKeys), 0,
            'background handlers never receive catalog typing');
        await page.keyboard.press('Tab');
        assert.notEqual(await page.evaluate(()=>document.activeElement.id), 'openFileSearch');
        await page.keyboard.press('Shift+Tab');
        assert.equal(await page.evaluate(()=>document.activeElement.id), 'openFileSearch');
        await page.getByRole('button',{name:'Close file catalog'}).click();
        assert.equal(await page.evaluate(()=>document.activeElement.id),'trigger');
        await page.keyboard.type('x');
        assert(await page.evaluate(()=>window.backgroundKeys > 0),
            'closing removes modal keyboard ownership');
        await page.evaluate(() => {
            for (const type of ['keydown', 'keypress', 'keyup'])
                document.removeEventListener(type, window.backgroundKeyboardGuard, true);
        });
        await page.locator('#trigger').click();
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#openFileDialog').evaluate(e=>e.open),false);
        await page.locator('#trigger').click();
        await page.getByRole('button',{name:'Dijkstra',exact:true}).click();
        assert(await page.evaluate(()=>selected));
        assert.equal(await page.locator('#openFileDialog').evaluate(e=>e.open),false);
        // Exercise the production filter and renderer, not only an input stub.
        await page.addScriptTag({content:`
            var _catalogActiveIdentity = null;
            var _openFileCache = [
                {kind:'file',name:'Amoeba',abstraction:'ide.Amoeba',
                    language:'CLOOMC++',path:'simulator/cloomc/amoeba.cloomc'},
                {kind:'file',name:'Mint',abstraction:'ide.Mint',
                    language:'Assembly',path:'simulator/cloomc/mint.cloomc'}
            ];
            function _escHtml(value) {
                var node = document.createElement('span');
                node.textContent = value;
                return node.innerHTML;
            }
            ${section('function _groupOpenFileEntries(', 'function _catalogArg(')}
            function _loadOpenFileCatalog() {}
        `});
        await page.locator('#trigger').click();
        await page.evaluate(() => {
            document.addEventListener('keydown', window.backgroundKeyboardGuard, true);
        });
        await page.keyboard.type('Amoeba');
        assert.equal(await page.locator('.of-group').count(), 1);
        assert((await page.locator('#openFileList').innerText()).includes('ide.Amoeba'));
        assert(!(await page.locator('#openFileList').innerText()).includes('ide.Mint'));
        await page.locator('#openFileSearch').evaluate(el => el.select());
        await page.keyboard.type('no-such-file');
        assert.equal(await page.locator('#openFileList').innerText(), 'No files match.');
        await page.locator('#openFileSearch').evaluate(el => el.select());
        await page.keyboard.press('Backspace');
        assert.equal(await page.locator('.of-group').count(), 2);
        await page.keyboard.press('Escape');
        assert.equal(await page.locator('#openFileDialog').evaluate(e=>e.open),false);
        console.log('PASS native catalog focus, protected typing, paste, Tab, filtering, no matches, clear, Close, Escape and reopen');
    } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
