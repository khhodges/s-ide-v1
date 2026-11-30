/* Read-only visual inventory. Never invokes build, connect, save, run or flash. */
const { chromium } = require('@playwright/test');
const fs = require('node:fs');
const path = require('node:path');

const out = path.resolve('generated-artifacts/ide-menu-reference');
const origin = process.env.IDE_CAPTURE_ORIGIN || 'http://127.0.0.1:5000';
const targets = [];
const add = (label, view, fn, arg) => targets.push({ label, view, fn, arg });
const url = (label, pathname) => targets.push({ label, pathname });
url('Landing page', '/');
url('Individual view', '/simulator/amobea/index.html#individual');
url('Thread Studio', '/simulator/amobea/index.html#thread');
add('Programs / Editor', 'editor');
url('Resume Draft', '/start');
for (const [label, tab] of [['HP-35','hp35'], ['Abacus','abacus'], ['Slide Rule calculator','sliderule'], ['Pure Math','interactive']])
  add(label, 'repl', 'switchMathMode', tab);
for (const [label, tab] of [['Source Library','sources'], ['Logic Catalog','catalog'], ['Lump Registry','registry']])
  add(label, 'abstractions', 'switchAbsSubtab', tab);
for (const [label, tab] of [['Connect Wukong','ti60-connect'], ['Build Log','buildlog'], ['Thread LUMP','lump-thread'], ['Namespace LUMP','lump-ns'], ['Built Namespace','lump-resident'], ['Versions','versions'], ['Build Approval','build'], ['Testing','testing'], ['Topology','cyberspace']])
  add(label, 'builder', 'switchBuilderViewTab', tab);
add('IDE node', 'ide-node');
url('Alice / Mallory Test Lab', '/simulator/alice-mallory-lab.html');
for (const [label, tab] of [['Devices','devices'], ['Launch Readiness','launch'], ['Reliability','reliability']])
  add(label, 'devices', 'switchDevicesTab', tab);
add('Get Started', 'start');
for (const [label, tab] of [['Slide Rule','sliderule'], ['CLOOMC Language','cloomc'], ['Security','security'], ['Threads','thread'], ['Abstractions','abstraction'], ['Namespace','namespace'], ['Secure Boot','secureboot'], ['Loops','englishloops'], ['Strings','englishstring'], ['Contacts','englishcontact']])
  add(label, 'tutorial', 'selectTutorial', tab);
for (const [label, view] of [['Namespace Table','namespace'], ['Development Image','development-image'], ['GT Inspector','gt-view'], ['Memory Dump','memory'], ['Pipeline','pipeline'], ['Trace','trace'], ['GC','gc'], ['LUMP Repository','lumps'], ['Mum Tunnel','hello-mum'], ['GitHub / Community','github'], ['Site Map','sitemap'], ['Internal IDE Home','home'], ['Namespace DNA','namespace-dna']])
  add(label, view);
for (const [label, tab] of [['Context Registers','cr'], ['Data Registers','dr'], ['Gate Log','gatelog'], ['Machine State','state'], ['Memory Status','memstats']])
  add(label, 'dashboard', 'switchDashTab', tab);
for (const [label, tab] of [['Instruction Reference','isa'], ['Hardware Architecture','hardware']])
  add(label, 'reference', 'switchRefTab', tab);
for (const [label, doc] of [['ISA Reference','instruction-set.md'], ['Hardware Guide','HARDWARE.md'], ['CLOOMC++ Guide','cloomc-foundation.md'], ['API Reference','api-reference.md'], ['Quick Start & Guides','quick-start.md']])
  add(label, 'docs', 'openDocAnchor', doc);
for (const [label, pathname] of [
  ['CM Simulator','/ctmm/'], ['IDE Introduction','/ide-intro/'],
  ['Facilitator Handout','/ide-intro/handout'],
  ['Biology of Abstractions','/docs/figures/biology-of-abstractions.html'],
  ['Technical Figures','/docs/figures/lumps-directory.html'],
  ['Six Laws of CLOOMC','/six-laws/'], ['Patent Portfolio','/patents/'],
  ['Unified Patent Submission','/docs/patent-unified.html'],
  ['Business Plan','/business/plan.html'], ['Investor Deck','/business/deck.html'],
  ['Getting Started guide','/start-guide'], ['Taxi Laboratory','/simulator/taxi-demo/index.html'],
  ['Standalone Development Image','/development-image/'],
  ['Switch lifecycle document','/docs/switch-lifecycle.html'],
]) url(label, pathname);
add('Settings', 'home', 'openSettings');
add('Step settings', 'dashboard', 'toggleStepSettingsPopover');
add('Memory Map (Glass)', 'namespace', 'memoryGlass');
for (const [label, tab] of [['Console Output','console'], ['Syntax','syntax'], ['History','history'], ['JS','js']])
  add(label, 'editor', 'switchCodeTab', tab);
for (const [label, tab] of [['Connection','connection'], ['Configuration','configuration'], ['Unit Under Test','unit-under-test']])
  targets.push({label, view:'builder', fn:'switchBuilderViewTab', arg:'ti60-connect', second:['switchTi60ConnectTab',tab]});

const slug = label => label.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

(async () => {
  fs.mkdirSync(out, {recursive:true});
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM || '/repl/tools/bin/chromium',
    args:['--no-sandbox'],
  });
  const context = await browser.newContext({viewport:{width:1200,height:800}});
  // Reject every mutating HTTP request, including automatic background writes.
  await context.route('**/*', route => ['GET','HEAD','OPTIONS'].includes(route.request().method())
    ? route.continue() : route.abort('blockedbyclient'));
  const main = await context.newPage();
  await main.goto(origin + '/simulator/#home', {waitUntil:'domcontentloaded'});
  await main.waitForFunction(() => typeof switchView === 'function' &&
    document.querySelector('#home') && getComputedStyle(document.querySelector('#home')).display !== 'none',
    {timeout:60000});
  await main.waitForTimeout(16000);
  const results = [];
  for (const target of targets) {
    const p = target.pathname ? await context.newPage() : main;
    const record = {...target, slug:slug(target.label), status:'captured'};
    try {
      if (target.pathname) {
        const response = await p.goto(origin + target.pathname, {waitUntil:'domcontentloaded',timeout:45000});
        record.httpStatus = response?.status();
        if (record.httpStatus >= 400) record.status = 'unavailable';
      } else {
        await p.evaluate(async t => {
          if (typeof closeSettings === 'function') closeSettings();
          if (typeof closeIntro === 'function') closeIntro();
          const step = document.getElementById('stepSettingsPopover');
          if (step && getComputedStyle(step).display !== 'none' &&
              typeof toggleStepSettingsPopover === 'function') toggleStepSettingsPopover();
          window._startupDefaultView = null;
          switchView(t.view);
          if (t.fn === 'memoryGlass') {
            DevelopmentImageView.show(NamespaceSelection.current());
          } else if (t.fn) {
            if (typeof window[t.fn] !== 'function') throw Error('Missing navigation function ' + t.fn);
            await window[t.fn](t.arg);
          }
          if (t.second) await window[t.second[0]](t.second[1]);
        }, target);
      }
      await p.waitForTimeout(target.pathname ? 2000 : 1400);
      await p.evaluate(() => window.scrollTo(0,0));
      record.title = await p.title();
      record.url = target.pathname || '/simulator/#' + target.view;
      record.visibleViews = await p.locator('.view:visible').evaluateAll(els => els.map(el=>el.id));
      if (target.view && !['Memory Map (Glass)'].includes(target.label) &&
          !record.visibleViews.includes(target.view)) record.status='unexpected-view';
      await p.screenshot({path:path.join(out, record.slug+'.jpg'),type:'jpeg',quality:65});
    } catch (error) {
      record.status='failed';
      record.error=error.message;
    }
    results.push(record);
    fs.writeFileSync(path.join(out,'captures.json'),JSON.stringify(results,null,2));
    console.log(`${results.length}/${targets.length} ${record.status}: ${target.label}`);
    if (target.pathname) await p.close();
  }
  await browser.close();
})().catch(error => {console.error(error);process.exitCode=1;});
