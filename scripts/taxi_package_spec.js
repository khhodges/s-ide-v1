'use strict';
// What the downloadable taxi-model package must contain and which evidence it must
// carry. The packager and the verifier both read this file, so a package cannot
// weaken the checks that apply to it.
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const NAME = 'church-machine-taxi-demo';
const DEMO_DIR = 'simulator/taxi-demo';
const DEMO_FILES = ['index.html', 'app.js', 'style.css', 'runtime.generated.js'];
const DOCS = ['docs/taxi-model-guide.md', 'docs/taxi-model-foundation-status.md'];

// Test and trace programs whose output is packaged as evidence. `@TRACE` is replaced
// by the packaged trace path. Every marker must appear in the log of a run that
// exited 0; a test that stops printing a result line fails the package.
const EVIDENCE = [
    {name: 'native-instance-foundation', args: ['simulator/test_taxi_instance_foundation.js'],
        markers: ['PASS native task A -> task B -> task A, private SELF bindings']},
    {name: 'heap-boundary-regression', args: ['simulator/test_taxi_heap_boundary_evidence.js'],
        markers: ['PASS: heap endpoints allowed; stack and saved-frame reads/writes denied']},
    {name: 'taxi-model', args: ['simulator/test_taxi_model.js'], markers: [
        'PASS native priority/FIFO, two taxis, RX/LED/ACK, TX backpressure, TOD and MMI',
        'PASS all transient DRs/CR descriptors/heap reset despite keep-all RETURN',
        'PASS native denial of protected memory and read-only observer writes',
        'PASS device arrival before/during registration and return/cleanup',
        'PASS cleanup fault cuts never release or redispatch the taxi',
        'PASS empty, duplicate, invalid identity and full queue outcomes']},
    {name: 'state-audit', args: ['simulator/test_taxi_state_audit.js'],
        markers: ['PASS exhaustive restricted-profile state audit']},
    {name: 'browser-journey', args: ['simulator/test_taxi_demo_ui.js'],
        markers: ['PASS taxi laboratory browser journey']},
    {name: 'scenario-trace', args: ['scripts/taxi_scenario_trace.js', '--out', '@TRACE'], markers: []},
];
const TRACE = 'trace/taxi-scenario-trace.md';
const TRACE_HEADINGS = ['1. Power-on', '2. Serial command: LED ON', '3. Transmit becomes ready', '4. Serial command: LED OFF',
    '5. TOD tick and button click', '6. Equal priority', '7. A higher priority', '8. A waiting task resumes',
    '9. A device event is never lost', '10. Explicit queue outcomes', '11. Denied access and cleanup faults'];

// Roots of the packaged source tree. Their relative `require` closure is copied
// under `source/` at the same relative paths, so the tests run from the package.
const SOURCE_ENTRIES = [
    'simulator/test_taxi_instance_foundation.js', 'simulator/test_taxi_heap_boundary_evidence.js',
    'simulator/test_taxi_model.js', 'simulator/test_taxi_state_audit.js', 'simulator/test_taxi_demo_ui.js',
    'scripts/taxi_scenario_trace.js', 'scripts/build_taxi_demo.js', 'scripts/taxi_bindings.js',
    'scripts/taxi_package_smoke.js', 'simulator/taxi_browser_entry.js',
];
// Saved images and hardware sources the demonstration must never modify.
const LIVE_FILES = ['server/lumps/manifest.json', 'server/lumps/boot-image.bin', 'server/lumps/ns-state.json',
    'server/boot-config.json'];
const HARDWARE_TREE = 'hardware';

const fs = require('node:fs');
const crypto = require('node:crypto');
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const shaFile = file => sha(fs.readFileSync(file));
const rel = file => path.relative(ROOT, file).split(path.sep).join('/');

function walkFiles(dir, skip = () => false) {
    const found = [];
    for (const entry of fs.readdirSync(dir, {withFileTypes: true}).sort((a, b) => a.name < b.name ? -1 : 1)) {
        const file = path.join(dir, entry.name);
        if (skip(entry, file)) continue;
        if (entry.isDirectory()) found.push(...walkFiles(file, skip));
        else if (entry.isFile()) found.push(file);
    }
    return found;
}

// Hashes of the saved images and hardware sources the demonstration must leave alone.
function guarded() {
    const tree = walkFiles(path.join(ROOT, HARDWARE_TREE),
        e => e.name === '__pycache__' || e.name.endsWith('.pyc'));
    return {files: LIVE_FILES.map(p => ({path: p, sha256: shaFile(path.join(ROOT, p))})),
        hardwareTreeSha256: sha(tree.map(f => `${rel(f)} ${shaFile(f)}`).join('\n'))};
}

module.exports = {ROOT, NAME, DEMO_DIR, DEMO_FILES, DOCS, EVIDENCE, TRACE, TRACE_HEADINGS, SOURCE_ENTRIES,
    LIVE_FILES, HARDWARE_TREE, sha, shaFile, rel, walkFiles, guarded};
