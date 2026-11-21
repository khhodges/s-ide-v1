#!/usr/bin/env node
'use strict';
// Runs packaged native programs (artifacts/programs.json) in the isolated simulator:
// power-on order, one LED command, transmit backpressure, and release. Device events
// are the only host input; every queue, task and cleanup decision is native code.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {fixture} = require('../simulator/taxi_fixture');

const file = process.argv[2];
assert(file, 'usage: node taxi_package_smoke.js <programs.json>');
const f = fixture({artifacts: JSON.parse(fs.readFileSync(file, 'utf8'))});
const settle = () => { f.run(26000); assert.equal(f.fault, null, JSON.stringify(f.fault)); };

settle();
assert.deepEqual(f.trips.map(t => t.task), [0, 1, 2, 3, 4, 5], 'power-on claims follow priority then publication order');
assert.deepEqual(f.trips.map(t => t.thread), [0, 1, 0, 1, 0, 1], 'the two taxis alternate');
assert(f.snapshot().tasks.every(t => t.status === 3 && !t.busy), 'every task waits and both taxis are free');
f.event(3, 1);
settle();
let s = f.snapshot();
assert.equal(s.output[2], 1, 'serial command turns the LED on');
assert.equal(s.acknowledgements, 0, 'transmit waits while the transport is not ready');
f.event(5, 1);
settle();
s = f.snapshot();
assert.equal(s.acknowledgements, 1, 'transmit readiness releases exactly one acknowledgement');
assert.equal(s.ackLed, 1, 'the acknowledgement carries the LED state');
assert(s.tasks.every(t => t.status === 3 && !t.busy), 'the machine returns to idle');
console.log('PASS packaged programs: power-on order, LED command, transmit backpressure and release');
