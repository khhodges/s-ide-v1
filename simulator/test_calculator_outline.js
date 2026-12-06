'use strict';
// Structural review checks only: these do not compile or execute the outline.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const source = fs.readFileSync(__dirname + '/cloomc/Calculator.cloomc', 'utf8');
assert.match(source, /^\/\/ Language: cloomc/);
assert.match(source, /SOURCE OUTLINE/);
assert.match(source, /abstraction Calculator \{/);
const body = source.replace(/\/\/[^\n]*/g, '');
assert.deepEqual([...body.matchAll(/\bmethod\s+(\w+)\(/g)].map(m => m[1]),
    ['Set', 'Get', 'Add', 'Subtract', 'Multiply', 'Divide', 'Negate', 'Advance']);
assert.match(body, /capabilities\s*\{\s*SELF E\s*\}/);
assert(!/\bCALL\b|\btuples\b|diagnostic\.Helper|Math\./.test(body));
assert(!/heap\.(?:X|Y|Z|T)\b/.test(body));
assert.match(body, /method Set\(name: PetName, value: Number\)\s*\{\s*heap\[name\] = value/);
assert.match(body, /method Get\(name: PetName\) -> Number\s*\{\s*value = heap\[name\]/);
for (const [method, operator] of [['Add', '+'], ['Subtract', '-'], ['Multiply', '*'], ['Divide', '/']]) {
    const methodBody = body.split(`method ${method}(`)[1].split('\n    }')[0];
    assert(methodBody.indexOf('a = heap[left]') < methodBody.indexOf('heap[destination] = result'));
    assert(methodBody.indexOf('b = heap[right]') < methodBody.indexOf('heap[destination] = result'));
    assert(methodBody.includes(`result = a ${operator} b`));
}
assert.match(body, /method Advance[\s\S]*result = value \+ 1[\s\S]*return\(result\)/);
console.log('PASS Calculator outline structure only; compiler and execution support are not claimed.');
