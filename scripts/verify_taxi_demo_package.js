#!/usr/bin/env node
'use strict';
// Verifies a taxi-model package the way a recipient would: extract it, check every
// hash, rebuild every artifact from its packaged source, regenerate the bindings,
// run the packaged native programs and tests from the packaged sources, and open the
// packaged demo from file:// in a real browser. It never writes outside a temp
// directory and proves that the saved images and hardware sources stayed untouched.
//
//   node scripts/verify_taxi_demo_package.js [archive.zip] [--no-browser]
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {spawnSync} = require('node:child_process');
const Spec = require('./taxi_package_spec');

const {sha, shaFile} = Spec;
// The package's own compiler, simulator and bindings reader do the checking, so the
// archive is judged by the code it ships. Their hashes are compared with the working
// tree separately; an archive whose files were altered fails inventory before any of
// its code is loaded.
const shipped = (root, name) => require(path.join(root, 'source', name));
const args = process.argv.slice(2);
const noBrowser = args.includes('--no-browser');
const zip = path.resolve(args.find(a => !a.startsWith('--')) || path.join(Spec.ROOT, 'generated-artifacts', Spec.NAME + '.zip'));
const failures = [];

async function check(label, fn) {
    const started = Date.now();
    try {
        await fn();
        console.log(`PASS ${label} (${Math.round((Date.now() - started) / 100) / 10} s)`);
    } catch (e) {
        failures.push(label);
        console.error(`FAIL ${label}\n     ${String(e && e.message || e).split('\n').join('\n     ')}`);
    }
}
const read = (...p) => fs.readFileSync(path.join(...p));

function extract(dir) {
    assert(fs.existsSync(zip), `archive not found: ${zip}`);
    const r = spawnSync('unzip', ['-q', zip, '-d', dir], {encoding: 'utf8'});
    assert.equal(r.status, 0, 'unzip failed: ' + (r.stderr || r.stdout));
    assert.deepEqual(fs.readdirSync(dir), [Spec.NAME], 'the archive has exactly one top-level folder');
    return path.join(dir, Spec.NAME);
}

function inventory(root) {
    const listed = new Map();
    for (const line of read(root, 'SHA256SUMS').toString('utf8').trim().split('\n')) {
        const m = /^([0-9a-f]{64}) {2}(.+)$/.exec(line);
        assert(m, `malformed SHA256SUMS line: ${line}`);
        assert(!m[2].startsWith('/') && !m[2].split('/').includes('..'), `unsafe path ${m[2]}`);
        assert(!listed.has(m[2]), `duplicate entry ${m[2]}`);
        listed.set(m[2], m[1]);
    }
    const actual = new Map();
    for (const entry of fs.readdirSync(root, {recursive: true, withFileTypes: true})) {
        const file = path.join(entry.parentPath || entry.path, entry.name);
        const name = path.relative(root, file).split(path.sep).join('/');
        if (entry.isSymbolicLink()) assert.fail(`symbolic link in archive: ${name}`);
        if (entry.isFile() && name !== 'SHA256SUMS') actual.set(name, shaFile(file));
    }
    const extra = [...actual.keys()].filter(f => !listed.has(f)), missing = [...listed.keys()].filter(f => !actual.has(f));
    assert.deepEqual({extra, missing}, {extra: [], missing: []}, 'files differ from SHA256SUMS');
    const wrong = [...listed].filter(([f, h]) => actual.get(f) !== h).map(([f]) => f);
    assert.deepEqual(wrong, [], 'hash mismatch');
    return listed.size;
}

function evidence(root, manifest) {
    assert.equal(manifest.installed, false);
    assert.equal(manifest.status, 'isolated-native-demonstration');
    assert.equal(manifest.guarded.changedDuringPackaging, false);
    assert.deepEqual(manifest.evidence.map(e => e.name).sort(), Spec.EVIDENCE.map(e => e.name).sort(), 'evidence set');
    for (const job of Spec.EVIDENCE) {
        const entry = manifest.evidence.find(e => e.name === job.name);
        assert.equal(entry.exitCode, 0, `${job.name} exit code`);
        const log = read(root, entry.log).toString('utf8');
        assert(/\nexit code 0 \(/.test(log), `${job.name}: log does not end with a successful exit`);
        for (const marker of job.markers) assert(log.includes(marker), `${job.name}: log lacks "${marker}"`);
    }
}

function trace(root) {
    const text = read(root, Spec.TRACE).toString('utf8');
    for (const heading of Spec.TRACE_HEADINGS) assert(text.includes(heading), `trace lacks section "${heading}"`);
    assert(/Violations: 0\./.test(text), 'trace safety sampling reports violations');
    assert(!/inline data constant/.test(text), 'a denial probe faulted as inline data, not as the access it names');
    assert(/Legal controls/.test(text), 'trace lacks positive controls for its denial probes');
    for (const type of ['PRIV_REG', 'RANGE', 'PERMISSION', 'INVALID_OP']) assert(text.includes(type + ':'), `trace shows no ${type} fault`);
}

function artifacts(root, manifest) {
    const {compileSource} = shipped(root, 'scripts/build_amoeba_flag');
    const dir = path.join(root, 'artifacts');
    const programs = JSON.parse(read(dir, 'programs.json'));
    assert.deepEqual(Object.keys(programs).sort(), manifest.artifacts.map(a => a.key).sort());
    for (const row of manifest.artifacts) {
        const bytes = read(dir, row.filename);
        const source = read(dir, row.key + '.cloomc').toString('utf8');
        const api = JSON.parse(read(dir, row.key + '.api.json'));
        assert.equal(sha(bytes), row.sha256, `${row.key}: lump hash`);
        assert.equal(sha(source), row.source_sha256, `${row.key}: source hash`);
        assert.equal(row.filename, `${api.name}.1.${sha(Buffer.concat([Buffer.from(api.name), bytes])).slice(0, 8)}.lump`,
            `${row.key}: canonical file name`);
        const rebuilt = compileSource(source);
        assert(rebuilt.bytes.equals(bytes), `${row.key}: recompiling the packaged source does not reproduce the packaged bytes`);
        assert.deepEqual(JSON.parse(JSON.stringify(rebuilt.api)), api, `${row.key}: API definition`);
        const words = Array.from({length: bytes.length / 4}, (_, i) => bytes.readUInt32BE(i * 4));
        const cw = (words[0] >>> 10) & 8191, cc = words[0] & 255;
        assert.equal(words.length, row.words);
        assert.equal(1 << (((words[0] >>> 23) & 15) + 6), words.length, `${row.key}: allocation size`);
        assert(words.slice(-cc).every(w => w === 0), `${row.key}: portable artifact carries bound authority`);
        let p = 1 + cw;
        const frame = words[p++];
        assert.equal(frame >>> 24, 0xab, `${row.key}: self-defining frame marker`);
        const apiLength = frame & 0xffff;
        assert.deepEqual(JSON.parse(bytes.subarray(p * 4, p * 4 + apiLength).toString('utf8')), api, `${row.key}: embedded API`);
        p += Math.ceil(apiLength / 4);
        const length = words[p++];
        assert.equal(bytes.subarray(p * 4, p * 4 + length).toString('utf8'), source, `${row.key}: embedded source`);
        assert(p + Math.ceil(length / 4) <= words.length - cc, `${row.key}: embedded frame overlaps the C-list`);
        assert.deepEqual(programs[row.key].words, words, `${row.key}: programs.json differs from the packaged bytes`);
        assert.equal(programs[row.key].cc, cc);
        assert.equal(programs[row.key].cw, cw);
    }
    return programs;
}

function bindingsMatch(root, manifest, programs) {
    const {bindings} = shipped(root, 'scripts/taxi_bindings');
    const apis = Object.fromEntries(manifest.artifacts.map(a => [a.key, JSON.parse(read(root, 'artifacts', a.key + '.api.json'))]));
    const packaged = JSON.parse(read(root, 'bindings.json'));
    assert.deepEqual(packaged, JSON.parse(JSON.stringify(bindings(programs, apis))), 'bindings.json is not what the packaged bytes provision');
    assert.equal(packaged.installed, false);
    for (const p of packaged.programs) {
        assert.equal(p.clist[0].bound.slot, p.slot, `${p.key}: C-list row 0 is its own Enter identity`);
        for (const row of p.clist) if (row.bound) assert(row.bound.role, `${p.key} row ${row.row} targets an unknown slot`);
    }
}

function repositoryCopies(root, manifest) {
    let compared = 0;
    for (const entry of manifest.files) {
        assert.equal(shaFile(path.join(root, entry.path)), entry.sha256, `${entry.path}: manifest hash`);
        const original = path.join(Spec.ROOT, entry.from);
        if (!fs.existsSync(original)) continue;
        assert.equal(shaFile(original), entry.sha256,
            `${entry.from} changed after this package was built; regenerate the package`);
        compared++;
    }
    return compared;
}

function node(label, cwd, script, ...rest) {
    const r = spawnSync(process.execPath, [script, ...rest], {cwd, encoding: 'utf8', env: {...process.env, NO_COLOR: '1'}});
    assert.equal(r.status, 0, `${label} exited ${r.status}\n${(r.stdout + r.stderr).slice(-2000)}`);
    return r.stdout;
}

async function browserJourney(root) {
    const {chromium} = require('playwright');
    const which = spawnSync('which', ['chromium'], {encoding: 'utf8'});
    const executablePath = process.env.TAXI_CHROMIUM || (which.status === 0 ? which.stdout.trim() : '/repl/tools/bin/chromium');
    const browser = await chromium.launch({executablePath, args: ['--no-sandbox']});
    try {
        const page = await browser.newPage({viewport: {width: 1280, height: 1100}});
        const problems = [], requests = [];
        page.on('pageerror', e => problems.push('pageerror: ' + e.message));
        page.on('console', m => { if (m.type() === 'error') problems.push('console: ' + m.text()); });
        page.on('request', r => requests.push(r.url()));
        await page.goto(pathToFileURL(path.join(root, 'demo/index.html')).href, {waitUntil: 'domcontentloaded'});
        const state = () => page.evaluate(() => ({
            phase: document.getElementById('phase').textContent, trips: document.getElementById('tripcount').textContent,
            led: document.getElementById('led').className, acks: document.getElementById('acks').textContent,
            ackled: document.getElementById('ackled').textContent,
            waiting: document.querySelectorAll('#waiting li:not(.empty)').length,
            busy: document.querySelectorAll('.taxi.busy').length,
            fault: document.getElementById('fault').hidden ? '' : document.getElementById('fault').textContent,
        }));
        const until = async (label, ok, limit = 90000) => {
            const end = Date.now() + limit;
            for (;;) {
                const s = await state();
                assert.equal(s.fault, '', 'the page reported a fault: ' + s.fault);
                if (ok(s)) return s;
                assert(Date.now() < end, `timed out waiting for ${label}: ${JSON.stringify(s)}`);
                await page.waitForTimeout(200);
            }
        };
        await until('power-on', s => s.phase === 'Running' && s.trips === '6' && s.waiting === 6 && !s.busy);
        await page.click('text=Serial: LED ON');
        await until('LED on', s => /\bon\b/.test(s.led) && s.waiting === 6 && !s.busy);
        await page.click('#tx');
        const s = await until('acknowledgement', s => s.acks === '1' && s.waiting === 6 && !s.busy);
        assert.equal(s.ackled, '1', 'the acknowledgement carries the LED state');
        assert.deepEqual(problems, [], 'the page logged errors');
        assert.deepEqual(requests.filter(u => !/^(file|data|blob|about):/.test(u)), [], 'the page contacted something outside the package');
    } finally { await browser.close(); }
}

async function main() {
    const guardedBefore = Spec.guarded();
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'taxi-package-'));
    try {
        const root = extract(tmp);
        const files = inventory(root);
        console.log(`PASS archive inventory: ${files} files match SHA256SUMS exactly, none extra or missing`);
        const manifest = JSON.parse(read(root, 'package-manifest.json'));
        let programs;
        await check('every evidence log exited 0 and printed its result lines', () => evidence(root, manifest));
        await check('trace covers all eleven scenarios, zero violations, real fault types, positive controls', () => trace(root));
        await check('artifacts: hashes, canonical names, exact recompilation, embedded source/API, no bound authority',
            () => { programs = artifacts(root, manifest); });
        await check('bindings.json equals the provisioning of the packaged bytes', () => bindingsMatch(root, manifest, programs));
        await check('repository copies still match their originals', () => {
            const n = repositoryCopies(root, manifest);
            console.log(`     ${n} of ${manifest.files.length} packaged files compared with the working tree`);
        });
        await check('packaged simulator runs the packaged programs natively', () =>
            node('packaged smoke run', path.join(root, 'source'), 'scripts/taxi_package_smoke.js', path.join(root, 'artifacts/programs.json')));
        await check('packaged sources rerun the foundation and heap-boundary tests', () => {
            const src = path.join(root, 'source');
            assert(node('foundation', src, 'simulator/test_taxi_instance_foundation.js').includes('PASS native task A'));
            assert(node('heap boundary', src, 'simulator/test_taxi_heap_boundary_evidence.js').includes('PASS: heap endpoints allowed'));
        });
        if (noBrowser) console.log('SKIP packaged demo in a browser (--no-browser)');
        else await check('packaged demo runs offline from file:// in Chromium', () => browserJourney(root));
        await check('saved images and hardware sources unchanged by verification', () =>
            assert.deepEqual(Spec.guarded(), guardedBefore));
    } catch (e) {
        failures.push('setup');
        console.error('FAIL ' + (e && e.message || e));
    } finally {
        fs.rmSync(tmp, {recursive: true, force: true});
    }
    if (failures.length) {
        console.error(`\nVERIFICATION FAILED: ${failures.length} check(s): ${failures.join('; ')}`);
        process.exitCode = 1;
    } else console.log(`\nVERIFIED ${path.relative(Spec.ROOT, zip)}`);
}

main();
