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
    assert(body.includes(`${field}: Decimal10ECC = 0;`));
assert(body.includes('Count: U32 = 0;'));
assert(!/\bCALL\b|diagnostic\.Helper|Arithmetic E|PetName|heap\[|Math\.|method (Set|Get)\(/.test(body));
assert.match(body, /method Display\(\) -> Text/);
assert.match(body, /method Advance\(\) -> U32/);
assert.equal([...body.matchAll(/^\s*\.\.\.\s*$/gm)].length,14,
    'Every unimplemented body must be explicitly marked, not an empty successful operation.');
for (const text of ['NOT machine isolation','CALL does not switch CR5',
    'Multiword heap commits can tear','No decimal rounding applies',
    '56 payload bits plus eight ECC bits','must Hard Fault, never correct/retry',
    'Other declared two-word types may represent strings'])
    assert(source.includes(text),text);
const numericContract = fs.readFileSync(
    __dirname + '/../docs/reviews/decimal10-ecc-v1.md', 'utf8');
for (const text of ['Type and storage are separate','not a type discriminator',
    'cannot detect **all possible**','not authentication','not an atomic 64-bit update',
    'exact parity equations','2,016 double-bit'])
    assert(numericContract.includes(text),text);
console.log('PASS Pocket outline structure only; no compiler, arithmetic or execution support claimed.');
