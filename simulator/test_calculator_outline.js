'use strict';
// Structural outline review only; no compiler or execution qualification.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync(__dirname + '/cloomc/Pocket.cloomc', 'utf8');
assert(!fs.existsSync(__dirname + '/cloomc/Calculator.cloomc'),
    'Do not expose the superseded caller-owned Calculator as the current outline.');
assert.match(source, /^\/\/ Language: cloomc/);
assert.match(source, /SOURCE OUTLINE ONLY/);
assert.match(source, /abstraction Pocket \{/);
const body = source.replace(/\/\/[^\n]*/g, '');
assert.deepEqual([...body.matchAll(/\bmethod\s+(\w+)\(/g)].map(m => m[1]),
    ['Digit','DecimalPoint','Enter','Add','Subtract','Multiply','Divide',
        'ChangeSign','ClearEntry','ClearAll','Swap','RollDown','Display','Advance']);
assert.match(body, /capabilities\s*\{\s*SELF E\s*\}/);
assert.match(body, /private tuples\s*\{/);
for (const field of ['X','Y','Z','T'])
    assert(body.includes(`${field}: Decimal10 = 0;`));
assert(body.includes('Count: U32 = 0;'));
assert(!/\bCALL\b|diagnostic\.Helper|Arithmetic E|PetName|heap\[|Math\.|method (Set|Get)\(/.test(body));
assert.match(body, /method Display\(\) -> Text/);
assert.match(body, /method Advance\(\) -> U32/);
assert.equal([...body.matchAll(/^\s*\.\.\.\s*$/gm)].length,14,
    'Every unimplemented body must be explicitly marked, not an empty successful operation.');
for (const text of ['NOT machine isolation','CALL does not switch CR5',
    'Multiword heap commits can tear','No decimal rounding applies',
    '3 type bits, 5 check bits and 56 payload bits',
    'must Hard Fault, never correct/retry',
    'Binary56, A-Z Key, String and opaque Escape',
    'it is NOT two zero machine words'])
    assert(source.includes(text),text);
const numericContract = fs.readFileSync(
    __dirname + '/../docs/reviews/r1-typed-values.md', 'utf8');
for (const text of ['56 payload bits','not a CM Hard Fault',
    '35 double-bit patterns escape','not correction or authentication',
    'not an atomic 64-bit update','extension-specific validation',
    'three type bits','0xF7000000'])
    assert(numericContract.includes(text),text);
const design = fs.readFileSync(
    __dirname + '/../docs/reviews/pocket-v1-design.md', 'utf8');
for (const text of ['18 digit characters','691 U32 words',
    'ties-to-even','at most 209 result','11 quotient digits total',
    '35 double patterns missed','Stop for review here',
    'does **not** currently declare a','no atomicity, rollback',
    'Eighteen / nineteenth digit','Read-only inspection'])
    assert(design.includes(text), text);
console.log('PASS Pocket outline structure only; no compiler, arithmetic or execution support claimed.');
