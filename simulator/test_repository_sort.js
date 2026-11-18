'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {JSDOM} = require('jsdom');
const source = fs.readFileSync(__dirname + '/app-abstractions.js', 'utf8');
const dom = new JSDOM(`<div id="lumpsListContent">
<select id="lumpPickerSelect"><option value="">Pick</option><option value="b">Beta pinned</option><option value="a">Alpha</option></select>
<div><div class="lump-item" data-lump-token="b">Beta</div><div class="lump-item" data-lump-token="a">Alpha</div></div>
</div><div id="detail">Selected Beta history</div>`, {url:'https://example.test'});
const {document} = dom.window;
const rows = [
    {token:'b',abstraction:'Beta',compiled_at:20,mtbf:{status:'green'}},
    {token:'a',abstraction:'Alpha',compiled_at:10,mtbf:{status:'red'}},
    {token:'outside',abstraction:'Unassigned',compiled_at:99},
];
let expanded = false, clicks = 0;
const beta = document.querySelector('[data-lump-token="b"]');
beta.addEventListener('click', () => clicks++);
const picker = document.getElementById('lumpPickerSelect');
picker.value = 'b';
const scope = vm.createContext({window:{LumpRegistry:{getServerList:()=>rows}},
    document, localStorage:dom.window.localStorage, _lumpSortOrder:'name',
    _lumpGetLastViewed:token=>token==='a'?30:10,
    _setLumpRepositoryCollapsed:value=>{expanded=!value;}});
vm.runInContext(source.slice(source.indexOf('function _lumpsSorted('),
    source.indexOf('function _lumpRepositoryName(')), scope);
vm.runInContext(source.slice(source.indexOf('window._lumpSortChanged ='),
    source.indexOf('// ── Live Lump Banner')), scope);
const order = () => [...document.querySelectorAll('.lump-item')].map(n=>n.dataset.lumpToken);
for (const [mode, expected] of [['name',['a','b']],['compiled',['b','a']],
    ['recent',['a','b']],['mtbf',['b','a']]]) {
    scope.window._lumpSortChanged(mode);
    assert.deepEqual(order(), expected);
    assert.deepEqual([...picker.options].map(o=>o.value), ['',...expected]);
    assert.equal(picker.value,'b');
    assert.equal(document.getElementById('detail').textContent,'Selected Beta history');
    assert.equal(dom.window.localStorage.getItem('lumpSortOrder'),mode);
    assert.equal(expanded,true);
}
beta.click();
assert.equal(clicks,1,'existing card listeners survive');
assert.equal(picker.options[1].textContent,'Beta pinned','pinned labels survive');
const extra = document.createElement('option');
extra.value = 'outside';
extra.textContent = 'Unassigned';
picker.appendChild(extra);
scope.window._lumpSortChanged('compiled');
assert.deepEqual([...picker.options].map(o=>o.value),['','outside','b','a'],
    'all-saved dropdown sorts independently of filtered cards');
assert.deepEqual(order(),['b','a']);
assert.equal(picker.value,'b');
let picked;
scope.window.lumpPickerChanged = token => {picked=token;};
vm.runInContext(source.slice(source.indexOf('window.lumpLibraryPickerChanged ='),
    source.indexOf('window._lumpSortChanged =')),scope);
scope.window.lumpLibraryPickerChanged('outside');
assert.equal(picked,'outside');
assert.equal(scope.window._lumpLibraryBrowsing,true,'unassigned choice opens in library inspection mode');
picker.remove();
scope.window._lumpSortChanged('name');
assert.deepEqual(order(),['a','b'],'cards sort even without a legacy picker');
document.querySelectorAll('.lump-item').forEach(n=>n.remove());
scope.window._lumpSortChanged('compiled');
assert.deepEqual(order(),[],'empty view cannot import unassigned library entries');
scope.window._lumpSortChanged('invalid');
assert.equal(dom.window.localStorage.getItem('lumpSortOrder'),'compiled');
console.log('PASS repository sort: four orders, exact visible membership, selection, detail, listeners and empty/card-only views');
