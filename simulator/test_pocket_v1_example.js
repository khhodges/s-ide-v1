'use strict';
// Source-contract checks only, not compiler or arithmetic execution evidence.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, 'cloomc/pocket_v1_named_values.cloomc'), 'utf8');
const body = source.replace(/\/\/[^\n]*/g, '');
assert.match(source, /native-execution example; portable service packaging BLOCKED/);
assert.match(body, /abstraction example\.PocketV1\s*\{/);
assert.match(body, /method Calculate\(\) -> Text/);
for (const name of ['Set', 'Get', 'Add', 'Subtract', 'Multiply', 'Divide', 'Negate', 'Display'])
    assert(new RegExp(`\\b${name}\\(`).test(body), name);
assert.match(body, /Set\(price, 125\.50\)/);
assert.match(body, /Set\(\{\s*quantity: 3,\s*delivery: 10\s*\}\)/);
assert.match(body, /Set\(total, Add\(Multiply\(price, quantity\), delivery\)\)/);
assert.match(body, /return Display\(total\)/);
assert(!/\b(?:Digit|Enter|Advance|Math)\s*[.(]|\.\.\.|diagnostic\.Helper/.test(body));
for (const name of ['price', 'quantity', 'delivery', 'total', 'goodsOnly', 'halfTotal', 'deliveryCredit'])
    assert(body.includes(`${name}: Decimal10 = 0;`), name);
for (const text of ["caller Thread's CR5 Heap", 'CALL does not switch CR5',
    'ordinary numeric error: neither destination changes', 'no rollback guarantee',
    'Returning Text does not render or send', 'expected Text is "386.5"',
    'Saved-LUMP workflow'])
    assert(source.includes(text), text);
console.log('PASS Pocket v1 source contract; separate native tests supply execution evidence.');
