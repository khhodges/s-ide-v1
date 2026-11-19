const fs = require('fs');
const vm = require('vm');
const assert = require('assert/strict');
const source = fs.readFileSync(__dirname + '/namespace-design-v1.js', 'utf8');
const functions = source.slice(source.indexOf('    function artixDeviceMap()'),
    source.indexOf('    function missingTarget('));
let rendered;
const context = vm.createContext({
    state: {dirty:false,saving:false},
    esc: value => value == null ? '' : String(value),
    hex: value => value == null ? 'Unresolved' : '0x'+value.toString(16),
    profileLabel: () => 'Boot.Services',
    dialog: (title, html) => { rendered = {title,html}; },
});
vm.runInContext(functions, context);
const row = {slot:3,name:'Artix7',kind:'mmio',address:null,limit:null,sequence:0,policy:'Hardware'};
const before = JSON.stringify(row);
context.row = row;
vm.runInContext('definitionTarget(row)', context);
for (const value of ['LEDs','Button inputs','Application UART','Timer','Ethernet','HDMI text console',
    '0x40000000','0x4000000F','0x40000100','0x400002FF','0xFFFFFF1C',
    'TRANSACTION / COMMIT','Reserved areas','Missing address and limit','zero ordinary RAM']) {
    assert(rendered.html.includes(value), value);
}
assert.equal(JSON.stringify(row), before, 'Viewing the map must not change the draft');
assert(!rendered.html.includes('<input'));
assert(rendered.html.indexOf('Namespace configuration incomplete') < rendered.html.indexOf('Artix7 · approved'));
context.row = {...row,address:0x40000000,limit:0x3ff};
vm.runInContext('definitionTarget(row)', context);
assert(!rendered.html.includes('Namespace configuration incomplete'));
context.row = {...row,address:0x40000040,limit:7};
vm.runInContext('definitionTarget(row)', context);
assert(rendered.html.includes('differ from the approved map'));
assert(!rendered.html.includes('<input'));
context.row = {...row,name:'Other device'};
vm.runInContext('definitionTarget(row)', context);
assert(rendered.html.includes('MMIO Designer'));
assert(!rendered.html.includes('Artix7 · approved'));
console.log('PASS Artix7 device map, addresses, draft preservation and generic MMIO editor');
