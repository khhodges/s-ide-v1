#!/usr/bin/env node
'use strict';
// Builds the downloadable taxi-model package. It runs the native tests and the trace
// generator, rebuilds the exact candidate bytes, and assembles artifacts, bindings,
// evidence logs, the offline demo, documentation and the source needed to rerun the
// tests, with SHA-256 sums. Everything is disposable-simulator evidence: nothing here
// installs a LUMP, edits a saved image, or touches hardware, and the run proves that
// by hashing those files before and after.
//
//   node scripts/package_taxi_demo.js          (takes a few minutes; writes
//                                               generated-artifacts/church-machine-taxi-demo.zip)
const fs = require('node:fs');
const path = require('node:path');
const {spawn, spawnSync} = require('node:child_process');
const Spec = require('./taxi_package_spec');
const {build} = require('./build_taxi_demo');
const {bindings} = require('./taxi_bindings');

const {ROOT} = Spec;
const OUT = path.join(ROOT, 'generated-artifacts');
const STAGE_ROOT = path.join(OUT, 'taxi-demo-package');
const STAGE = path.join(STAGE_ROOT, Spec.NAME);
const ZIP = path.join(OUT, Spec.NAME + '.zip');
const BUILT = path.join(OUT, 'taxi-demo');
const CONCURRENCY = 3;

const {sha, shaFile, rel, walkFiles, guarded} = Spec;
const put = (to, bytes) => {
    const file = path.join(STAGE, to);
    fs.mkdirSync(path.dirname(file), {recursive: true});
    fs.writeFileSync(file, bytes);
};
const copy = (from, to) => put(to, fs.readFileSync(path.join(ROOT, from)));

// Relative-require closure of the entry files, restricted to repository sources.
function closure(entries) {
    const seen = new Set();
    const visit = file => {
        if (seen.has(file)) return;
        seen.add(file);
        if (!file.endsWith('.js')) return;
        for (const m of fs.readFileSync(file, 'utf8').matchAll(/require\(\s*['"](\.[^'"]+)['"]\s*\)/g)) {
            const base = path.resolve(path.dirname(file), m[1]);
            const found = [base, base + '.js', base + '.json', path.join(base, 'index.js')]
                .find(c => fs.existsSync(c) && fs.statSync(c).isFile());
            if (!found) throw new Error(`Unresolved require '${m[1]}' in ${rel(file)}`);
            // Built output is packaged under artifacts/, not as source.
            if (!rel(found).startsWith('generated-artifacts/')) visit(found);
        }
    };
    entries.forEach(e => visit(path.join(ROOT, e)));
    return [...seen].map(rel).sort();
}

function runJob(job, logFile) {
    const args = job.args.map(a => a === '@TRACE' ? path.join(STAGE, Spec.TRACE) : a);
    const shown = 'node ' + job.args.map(a => a === '@TRACE' ? Spec.TRACE : a).join(' ');
    return new Promise(resolve => {
        const started = Date.now(), chunks = [];
        const child = spawn(process.execPath, args, {cwd: ROOT, env: {...process.env, NO_COLOR: '1'}});
        child.stdout.on('data', d => chunks.push(d));
        child.stderr.on('data', d => chunks.push(d));
        child.on('close', code => {
            const output = Buffer.concat(chunks).toString('utf8');
            const seconds = Math.round((Date.now() - started) / 100) / 10;
            fs.mkdirSync(path.dirname(logFile), {recursive: true});
            fs.writeFileSync(logFile, `$ ${shown}\n${output}${output.endsWith('\n') || !output ? '' : '\n'}exit code ${code} (${seconds} s)\n`);
            resolve({job, shown, code, seconds, output});
        });
    });
}

async function pool(items, limit, fn) {
    const results = [];
    let next = 0;
    await Promise.all(Array.from({length: Math.min(limit, items.length)}, async () => {
        for (;;) {
            const i = next++;
            if (i >= items.length) return;
            results[i] = await fn(items[i]);
        }
    }));
    return results;
}

function readme(manifest) {
    return `# Church Machine native taxi demonstration

Isolated simulator demonstration of the taxi model: two Threads ("taxis") each run a native
root Amoeba, one native prioritized queue hands out task E-GTs, tasks register event waits and
release their taxi, and every trip ends with a native cleanup before the next one starts.

**Status:** disposable simulator only. Nothing here is installed in the live Namespace, saved
as a LUMP in the IDE, written to a boot image, built into a bitstream, or run on hardware. The
UART/Ethernet, TOD, button and LED inputs are simulated and labeled as such.

## Contents

| Path | What it is |
|---|---|
| \`docs/taxi-model-guide.md\` | Start here: model, events, authority, policies, UI guide, limits, next steps |
| \`docs/taxi-model-foundation-status.md\` | Acceptance status, cleanup inventory, correction record |
| \`artifacts/\` | The exact candidate bytes: ${manifest.artifacts.length} \`.lump\` files with their \`.cloomc\` source and \`.api.json\`, \`programs.json\`, \`manifest.json\` |
| \`bindings.json\` | Namespace slots, every C-list row, the two Thread objects and initial scheduler state |
| \`trace/taxi-scenario-trace.md\` | Readable trace of priority, FIFO, waits, wakeups, faults and denied access |
| \`evidence/\` | Output of every test run for this package, each exiting 0 |
| \`demo/index.html\` | Offline browser demonstration (open the file directly; no server, no network) |
| \`source/\` | The test, fixture, compiler and simulator sources that produced the evidence |
| \`package-manifest.json\`, \`SHA256SUMS\` | File inventory with hashes; \`sha256sum -c SHA256SUMS\` checks every file |

## Re-running

\`\`\`
cd source
node simulator/test_taxi_instance_foundation.js
node simulator/test_taxi_heap_boundary_evidence.js
node simulator/test_taxi_model.js          # about 1.5 minutes
node simulator/test_taxi_state_audit.js
node scripts/taxi_package_smoke.js ../artifacts/programs.json
\`\`\`

The browser-journey test and the build script also need \`esbuild\` and \`jsdom\`; they are included
for reading and run from the repository checkout.

From the repository, \`node scripts/verify_taxi_demo_package.js generated-artifacts/${Spec.NAME}.zip\`
extracts this archive and checks hashes, bytes, bindings, a native run and the offline demo.
`;
}

async function main() {
    const before = guarded();
    fs.rmSync(STAGE_ROOT, {recursive: true, force: true});
    fs.mkdirSync(STAGE, {recursive: true});

    // 1. Evidence: run everything first, longest jobs first, a few at a time.
    const order = ['taxi-model', 'scenario-trace', 'browser-journey', 'state-audit', 'heap-boundary-regression',
        'native-instance-foundation'];
    const jobs = order.map(name => Spec.EVIDENCE.find(j => j.name === name));
    if (jobs.some(j => !j) || jobs.length !== Spec.EVIDENCE.length) throw new Error('Job order must list every evidence job');
    console.log(`Running ${jobs.length} evidence jobs (${CONCURRENCY} at a time)...`);
    const results = await pool(jobs, CONCURRENCY, async job => {
        const result = await runJob(job, path.join(STAGE, 'evidence', job.name + '.log'));
        console.log(`  ${result.code === 0 ? 'ok  ' : 'FAIL'} ${job.name} (${result.seconds} s)`);
        return result;
    });
    const failures = [];
    for (const r of results) {
        if (r.code !== 0) failures.push(`${r.job.name} exited ${r.code}`);
        for (const marker of r.job.markers)
            if (!r.output.includes(marker)) failures.push(`${r.job.name} did not print: ${marker}`);
    }
    if (failures.length) {
        for (const r of results.filter(x => x.code !== 0)) console.error(`--- ${r.job.name}\n${r.output.slice(-3000)}`);
        throw new Error('Evidence failed:\n  ' + failures.join('\n  '));
    }

    // 2. Exact candidate bytes. The browser-journey test rebuilds them too; building
    // again here guarantees the packaged copy is the final, complete output.
    const log = console.log;
    console.log = () => {};
    try { await build(); } finally { console.log = log; }
    const built = JSON.parse(fs.readFileSync(path.join(BUILT, 'manifest.json'), 'utf8'));
    const expected = new Set(['manifest.json', 'programs.json']);
    for (const a of built.artifacts) [a.filename, a.key + '.cloomc', a.key + '.api.json'].forEach(f => expected.add(f));
    const present = fs.readdirSync(BUILT);
    const stale = present.filter(f => !expected.has(f)), missing = [...expected].filter(f => !present.includes(f));
    if (stale.length || missing.length) throw new Error(`Build directory mismatch; extra: ${stale}; missing: ${missing}`);
    for (const name of [...expected].sort()) put('artifacts/' + name, fs.readFileSync(path.join(BUILT, name)));

    // 3. Bindings, read back from the packaged bytes.
    const programs = JSON.parse(fs.readFileSync(path.join(BUILT, 'programs.json'), 'utf8'));
    const apis = Object.fromEntries(Object.keys(programs).map(k =>
        [k, JSON.parse(fs.readFileSync(path.join(BUILT, k + '.api.json'), 'utf8'))]));
    put('bindings.json', JSON.stringify(bindings(programs, apis), null, 2) + '\n');

    // 4. Demo, documentation and source, recording where each repository file came from.
    const origin = [];
    const take = (from, to) => { copy(from, to); origin.push({path: to, from, sha256: shaFile(path.join(ROOT, from))}); };
    for (const f of Spec.DEMO_FILES) take(`${Spec.DEMO_DIR}/${f}`, 'demo/' + f);
    for (const f of Spec.DOCS) take(f, 'docs/' + path.basename(f));
    const sources = closure(Spec.SOURCE_ENTRIES);
    for (const f of sources) take(f, 'source/' + f);
    const trace = fs.readFileSync(path.join(STAGE, Spec.TRACE), 'utf8');
    for (const heading of Spec.TRACE_HEADINGS)
        if (!trace.includes(heading)) throw new Error(`Trace lacks section "${heading}"`);

    // 5. Nothing guarded may have changed while the demonstration ran.
    const after = guarded();
    if (JSON.stringify(before) !== JSON.stringify(after))
        throw new Error('A live saved image or a hardware source changed during packaging');

    const manifest = {
        package: Spec.NAME, status: 'isolated-native-demonstration', installed: false,
        qualification: 'Disposable simulator only. Not live adoption, not a boot image, and not physical UART/Ethernet, FPGA or board qualification.',
        node: process.version,
        artifacts: built.artifacts,
        evidence: results.map(r => ({name: r.job.name, command: r.shown, exitCode: r.code, seconds: r.seconds,
            log: `evidence/${r.job.name}.log`})),
        trace: Spec.TRACE,
        guarded: {changedDuringPackaging: false, ...after},
        tooling: ['scripts/package_taxi_demo.js', 'scripts/taxi_package_spec.js']
            .map(p => ({path: p, sha256: shaFile(path.join(ROOT, p))})),
        files: origin,
    };
    put('package-manifest.json', JSON.stringify(manifest, null, 2) + '\n');
    put('README.md', readme(manifest));

    // 6. Sums over every file, then the archive.
    const all = walkFiles(STAGE).map(f => path.relative(STAGE, f).split(path.sep).join('/')).sort();
    put('SHA256SUMS', all.map(f => `${shaFile(path.join(STAGE, f))}  ${f}`).join('\n') + '\n');
    fs.rmSync(ZIP, {force: true});
    const list = walkFiles(STAGE).map(f => Spec.NAME + '/' + path.relative(STAGE, f).split(path.sep).join('/')).sort().join('\n');
    const zipped = spawnSync('zip', ['-X', '-q', ZIP, '-@'], {cwd: STAGE_ROOT, input: list + '\n', encoding: 'utf8'});
    if (zipped.status !== 0) throw new Error('zip failed: ' + (zipped.stderr || zipped.stdout));
    console.log(`Package: ${rel(ZIP)} (${fs.statSync(ZIP).size.toLocaleString('en-US')} bytes, ${all.length + 1} files)`);

    // 7. Verify the archive exactly as a recipient would.
    const verified = spawnSync(process.execPath, [path.join(__dirname, 'verify_taxi_demo_package.js'), ZIP],
        {cwd: ROOT, stdio: 'inherit'});
    if (verified.status !== 0) throw new Error('Package verification failed');
}

if (require.main === module) main().catch(e => { console.error(e.message || e); process.exitCode = 1; });
module.exports = {closure};
