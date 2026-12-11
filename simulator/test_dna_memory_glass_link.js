'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
(async () => {
  const {JSDOM} = await import('jsdom');
  const dom = new JSDOM('<div id="testingBuildDna"></div>', {
    url: 'https://ide.example/', runScripts: 'outside-only', pretendToBeVisual: true
  });
  const w = dom.window, opened = [];
  w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  w.HTMLDialogElement.prototype.close = function () {
    this.open = false; this.dispatchEvent(new w.Event('close'));
  };
  w.DevelopmentImageView = {show: id => opened.push(id)};
  w.fetch = async url => ({ok: true, json: async () =>
    String(url).includes('?') ? {ok:true, status:'available', nodes:[], edges:[]} :
    {ok:true, bitstreams:[], namespaces:[
      {id:'hist-new',label:'Historical New',imageAvailable:true,featured:false,createdAt:'2026-12-10T12:00:00Z'},
      {id:'namespace:copy:selected-one',label:'One',imageAvailable:true,featured:true,createdAt:'2026-12-09T10:00:00Z'},
      {id:'hist-old',label:'Historical Old',imageAvailable:true,featured:false,createdAt:'2026-11-20T08:00:00Z'},
      {id:'namespace:copy:selected-two',label:'Two',imageAvailable:true,featured:true,createdAt:'2026-12-11T18:00:00Z'}
    ]}});
  w.eval(fs.readFileSync('simulator/testing-build-dna.js','utf8'));
  const settle = () => new Promise(resolve => setTimeout(resolve, 30));
  await settle();
  const select = w.document.getElementById('tbdNamespace');
  const sortSel = w.document.getElementById('tbdNamespaceSort');
  assert(sortSel, 'Sort selector is rendered');
  const optionIds = () => [...select.querySelectorAll('option')].map(o => o.value).filter(Boolean);
  assert.deepStrictEqual(optionIds(), ['namespace:copy:selected-two', 'namespace:copy:selected-one', 'hist-new', 'hist-old'],
    'Default sort puts key frozen images first (newest first), then historical snapshots');
  assert.deepStrictEqual([...select.querySelectorAll('optgroup')].map(g => g.label), ['Key frozen images', 'Historical snapshots']);

  select.value = 'namespace:copy:selected-one';
  select.dispatchEvent(new w.Event('change'));
  sortSel.value = 'newest';
  sortSel.dispatchEvent(new w.Event('change'));
  assert.deepStrictEqual(optionIds(), ['namespace:copy:selected-two', 'hist-new', 'namespace:copy:selected-one', 'hist-old'],
    'Date newest-first sorts all images strictly by descending date');
  assert.equal(select.value, 'namespace:copy:selected-one', 'Sort change preserves current selection');

  sortSel.value = 'oldest';
  sortSel.dispatchEvent(new w.Event('change'));
  assert.deepStrictEqual(optionIds(), ['hist-old', 'namespace:copy:selected-one', 'hist-new', 'namespace:copy:selected-two'],
    'Date oldest-first sorts all images strictly by ascending date');
  assert.equal(select.value, 'namespace:copy:selected-one', 'Oldest-first sort preserves current selection');

  for (const id of ['namespace:copy:selected-one', 'namespace:copy:selected-two']) {
    select.value = id;
    select.dispatchEvent(new w.Event('change'));
    w.document.querySelector('[aria-label="Open Namespace DNA"]').click();
    await settle();
    const button = [...w.document.querySelectorAll('button')].find(b => b.textContent === 'Memory Glass');
    assert(button && !button.disabled, 'Link works even for an empty Namespace graph');
    button.click();
    await settle();
    assert.equal(opened.at(-1), id, 'Carry exact inspected Namespace, not a default');
  }
  const html = fs.readFileSync('simulator/index.html','utf8');
  assert(html.includes('id="namespaceDnaMemoryGlass" onclick="DevelopmentImageView.show(NamespaceSelection.current() || NamespaceSelection.read())"'));
  dom.window.close();
  console.log('PASS DNA Memory Glass navigation preserves selected Namespace');
})().catch(error => { console.error(error); process.exitCode = 1; });
