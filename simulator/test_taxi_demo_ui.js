'use strict';
// Browser journey for the isolated taxi laboratory. The real page markup, the
// generated browser bundle (native simulator + native task code) and the real
// app.js run inside jsdom. Only time is virtual: timers use a manual clock and
// each executed instruction costs a fixed amount of virtual CPU time, so the
// human-speed behaviour is deterministic. No host-side scheduling is involved.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('jsdom');
const { build } = require('../scripts/build_taxi_demo');

const DIR = path.join(__dirname, 'taxi-demo');
const MS_PER_STEP = 0.1; // virtual CPU cost of one native instruction

async function buildQuietly() {
    const log = console.log;
    console.log = () => {};
    try { await build(); } finally { console.log = log; }
}

function load() {
    const html = fs.readFileSync(path.join(DIR, 'index.html'), 'utf8');
    const dom = new JSDOM(html, {
        runScripts: 'outside-only', url: 'http://localhost/simulator/taxi-demo/index.html',
    });
    const { window } = dom;
    const timers = new Map();
    let nextId = 1, now = 0;
    const add = (fn, ms, repeat) => { const id = nextId++; timers.set(id, { fn, ms, repeat, due: now + ms }); return id; };
    window.setInterval = (fn, ms) => add(fn, ms, true);
    window.setTimeout = (fn, ms) => add(fn, ms, false);
    window.clearInterval = window.clearTimeout = id => { timers.delete(id); };
    Object.defineProperty(window, 'performance', { value: { now: () => now }, configurable: true });
    function fire() {
        let pick = null;
        for (const [id, t] of timers) if (!pick || t.due < pick.t.due) pick = { id, t };
        if (!pick) return false;
        now = Math.max(now, pick.t.due);
        if (pick.t.repeat) pick.t.due += pick.t.ms; else timers.delete(pick.id);
        pick.t.fn();
        return true;
    }
    function clock(ms) { // run every timer due within the next ms of virtual time
        const end = now + ms;
        for (;;) {
            let due = Infinity;
            for (const t of timers.values()) due = Math.min(due, t.due);
            if (due > end) break;
            fire();
        }
        now = Math.max(now, end);
    }
    function until(label, condition, limit = 15000) {
        const end = now + limit;
        while (!condition()) {
            if (now > end || !fire()) assert.fail('timed out waiting for ' + label + ' at virtual ' + Math.round(now) + ' ms');
        }
    }
    const doc = window.document;
    const ui = {
        window, doc, clock, until, timers,
        text: id => doc.getElementById(id).textContent,
        click: selector => {
            const el = doc.querySelector(selector);
            assert(el, 'missing control ' + selector);
            assert(!el.disabled, 'control is disabled: ' + selector);
            el.click();
        },
        row: id => Array.from(doc.querySelectorAll('#tasks tr')[id].children).map(td => td.textContent),
        waiting: () => Array.from(doc.querySelectorAll('#waiting li:not(.empty)')).map(li => li.textContent),
        ready: () => Array.from(doc.querySelectorAll('#ready li:not(.empty)')).map(li => li.textContent),
        busyTaxis: () => doc.querySelectorAll('#taxis .taxi.busy').length,
        quiet: () => ui.waiting().length === 6 && ui.busyTaxis() === 0,
        led: () => doc.getElementById('led').classList.contains('on'),
        steps: () => Number(doc.getElementById('steps').textContent.replace(/[^0-9]/g, '')),
        generation: id => Number(/ev(\d+): gen (\d+)/.exec(
            doc.querySelectorAll('#gens span')[id - 1].textContent)[2]),
    };
    window.eval(fs.readFileSync(path.join(DIR, 'runtime.generated.js'), 'utf8'));
    const real = window.TaxiDemo;
    window.TaxiDemo = Object.freeze({
        create() {
            const controller = real.create();
            return Object.freeze({
                advance(count) { const view = controller.advance(count); now += count * MS_PER_STEP; return view; },
                event: controller.event, snapshot: controller.snapshot,
            });
        },
    });
    window.eval(fs.readFileSync(path.join(DIR, 'app.js'), 'utf8'));
    ui.real = real;
    ui.wrapped = window.TaxiDemo;
    return ui;
}

(async () => {
    await buildQuietly();

    // Page shell: labeled as an isolated simulation, with no server or network path.
    const html = fs.readFileSync(path.join(DIR, 'index.html'), 'utf8');
    const app = fs.readFileSync(path.join(DIR, 'app.js'), 'utf8');
    assert(/not live hardware/i.test(html), 'page is labeled as an isolated simulation');
    assert(/What is simulated/.test(html) && /UART\/Ethernet receive/.test(html), 'simulated transport is labeled');
    assert(!/fetch\(|XMLHttpRequest|WebSocket|\/api\//.test(app), 'the page has no network or server control path');
    // An offline, isolated page must not contact anything when it is opened: every
    // script, stylesheet and link is a relative local file (fonts fall back to system fonts).
    const remote = html.match(/(?:src|href)\s*=\s*["']?\s*(?:https?:)?\/\/[^"'\s>]*/gi) || [];
    assert.deepEqual(remote, [], 'the page loads no external resource');
    assert(!/@import|url\(\s*["']?(?:https?:)?\/\//i.test(fs.readFileSync(path.join(DIR, 'style.css'), 'utf8')),
        'the stylesheet loads no external resource');

    const ui = load();

    // 1. Boots on its own and the native tasks each take one trip, then wait.
    assert.equal(ui.text('phase'), 'Initializing');
    assert.equal(ui.doc.getElementById('run').getAttribute('aria-pressed'), 'true');
    ui.until('machine initialized', () => ui.text('phase') === 'Running' && ui.quiet());
    assert.equal(ui.text('tripcount'), '6', 'every native task made its first trip');
    assert.deepEqual(ui.ready(), []);
    assert(ui.doc.querySelector('#ready li.empty'), 'empty ready queue is shown, not invented work');
    assert.equal(ui.doc.querySelectorAll('#taxis .taxi').length, 2);
    assert(!ui.led());
    const idleSteps = ui.steps();
    ui.clock(1000);
    assert(ui.steps() > idleSteps, 'the machine keeps running at the queue');
    assert.equal(ui.text('tripcount'), '6', 'an idle machine runs no extra trips');
    assert(ui.timers.size >= 1);

    // 2. Serial LED ON: native receive task -> LED task; transmit is back-pressured.
    ui.click('[data-ev="3"][data-v="1"]');
    ui.until('LED on with transmit waiting for readiness',
        () => ui.led() && ui.waiting().some(w => /Transmit/.test(w) && /event 5/.test(w)) && ui.busyTaxis() === 0);
    assert.equal(ui.text('ledtxt'), 'output[2] = 1 (on)');
    assert.equal(ui.text('acks'), '0', 'no acknowledgement while transmit is not ready');
    assert.equal(ui.waiting().length, 6, 'back-pressure released both taxis');

    // 3. Transmit ready delivers exactly one acknowledgement carrying the LED value.
    ui.click('#tx');
    assert.equal(ui.doc.getElementById('tx').getAttribute('aria-pressed'), 'true');
    ui.until('first acknowledgement', () => ui.text('acks') === '1' && ui.quiet());
    assert.equal(ui.text('ackled'), '1');
    assert.equal(ui.text('txr'), '1');
    assert.equal(ui.doc.getElementById('tx').textContent, 'Transmit ready: on');

    // 4. Serial LED OFF follows the same path and acknowledges again.
    ui.click('[data-ev="3"][data-v="0"]');
    ui.until('LED off and second acknowledgement', () => !ui.led() && ui.text('acks') === '2' && ui.quiet());
    assert.equal(ui.text('ackled'), '0');

    // 5. TOD tick advances only the TOD task's private state.
    assert.equal(ui.row(0)[7], '0');
    ui.click('[data-ev="1"]');
    ui.until('TOD task state', () => ui.row(0)[7] === '1' && ui.quiet());
    assert.equal(ui.row(1)[7], '0', 'other task state is untouched');

    // 6. Button click toggles the LED through button -> LED -> transmit tasks and
    //    is observed by the native MMI task.
    assert.equal(ui.text('mmi'), '0');
    ui.click('[data-ev="2"]');
    ui.until('button, MMI, LED and acknowledgement', () =>
        ui.text('mmi') === '1' && ui.led() && ui.text('acks') === '3' && ui.quiet());
    assert.equal(ui.text('ackled'), '1');
    assert.equal(ui.row(4)[7], '1');

    // 7. Trip log is bounded and newest first.
    const log = Array.from(ui.doc.querySelectorAll('#log li:not(.empty)'));
    assert(log.length >= 6 && log.length <= 30);
    const stepOf = li => Number(/step ([\d,]+)/.exec(li.textContent)[1].replace(/,/g, ''));
    for (let i = 1; i < log.length; i++) assert(stepOf(log[i - 1]) >= stepOf(log[i]), 'newest first');

    // 8. Pause / single chunk / resume.
    ui.click('#run');
    assert.equal(ui.text('phase'), 'Paused');
    assert.equal(ui.doc.getElementById('run').textContent, 'Run');
    const paused = ui.steps();
    ui.clock(1500);
    assert.equal(ui.steps(), paused, 'a paused machine does not advance');
    ui.click('#chunk');
    assert.equal(ui.steps(), paused + 2500, 'Step 2500 advances exactly one chunk');
    ui.click('#run');
    assert.equal(ui.text('phase'), 'Running');
    ui.until('machine advances after resume', () => ui.steps() > paused + 2500);

    // 9. Auto TOD delivers one native event per second and stops when unchecked.
    const before = Number(ui.row(0)[7]), gen = ui.generation(1);
    const auto = ui.doc.getElementById('autotod');
    auto.checked = true; auto.dispatchEvent(new ui.window.Event('change'));
    ui.until('three TOD ticks processed', () => Number(ui.row(0)[7]) === before + 3);
    auto.checked = false; auto.dispatchEvent(new ui.window.Event('change'));
    ui.clock(3000);
    assert.equal(Number(ui.row(0)[7]), before + 3, 'unchecking stops the TOD source');
    assert.equal(ui.generation(1), gen + 3, 'exactly one device generation per tick');

    // 10. Reset discards the whole simulated machine and starts a fresh one.
    ui.click('#reset');
    assert.equal(ui.text('steps'), '0');
    assert.equal(ui.text('tripcount'), '0');
    assert(!ui.led());
    assert.equal(ui.text('acks'), '0');
    ui.until('fresh machine initialized', () => ui.text('phase') === 'Running' && ui.quiet());
    assert.equal(ui.text('tripcount'), '6');
    assert.equal(ui.row(0)[7], '0', 'private task state did not survive the reset');
    assert.equal(ui.generation(1), 0, 'device generations restart with the machine');

    // 11. A runtime that cannot be created is a visible fault, not a blank page.
    ui.window.TaxiDemo = { create() { throw new Error('runtime unavailable'); } };
    ui.click('#reset');
    assert.equal(ui.doc.getElementById('fault').hidden, false);
    assert(/runtime unavailable/.test(ui.text('fault')));
    assert.equal(ui.text('phase'), 'Fault');
    assert(Array.from(ui.doc.querySelectorAll('button')).every(b => b.id === 'reset' || b.disabled),
        'only Reset remains usable after a fault');
    assert.equal(ui.timers.size, 0, 'no timer keeps running after a fault');

    // 12. A fault raised by the native machine halts the page and is shown verbatim.
    const snapshot = ui.real.create().snapshot;
    ui.window.TaxiDemo = {
        create: () => Object.freeze({
            advance() { throw new Error('native hard fault: injected'); }, event() {}, snapshot,
        }),
    };
    ui.click('#reset');
    ui.clock(300);
    assert.equal(ui.doc.getElementById('fault').hidden, false);
    assert(/native hard fault: injected/.test(ui.text('fault')));
    assert.equal(ui.timers.size, 0);

    // 13. Reset recovers from a fault with a healthy machine.
    ui.window.TaxiDemo = ui.wrapped;
    ui.click('#reset');
    assert.equal(ui.doc.getElementById('fault').hidden, true);
    ui.until('recovered machine initialized', () => ui.text('phase') === 'Running' && ui.quiet());
    assert.equal(ui.text('tripcount'), '6');

    // The page only receives detached snapshots and two actions: advance and event.
    const controller = ui.real.create();
    assert(Object.isFrozen(ui.real) && Object.isFrozen(controller));
    assert.deepEqual(Object.keys(controller).sort(), ['advance', 'event', 'snapshot']);
    assert.throws(() => controller.advance(0), /Invalid step budget/);
    assert.throws(() => controller.advance(30001), /Invalid step budget/);
    assert.throws(() => controller.event(4), /external device event id/);
    assert.throws(() => controller.event(3, 2), /LED command is 0 or 1/);

    console.log('PASS taxi laboratory browser journey: boot, LED/transmit, TOD, button/MMI, pause, reset and fault display');
})().catch(e => { console.error(e); process.exit(1); });
