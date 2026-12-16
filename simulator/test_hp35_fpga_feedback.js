'use strict';

const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const bridgeSrc = fs.readFileSync(path.join(__dirname, 'hp35-pocket-bridge.js'), 'utf8');

function loadBridge(mockFetch, extras = {}) {
    const sandbox = {
        window: {},
        fetch: mockFetch,
        Date,
        Promise,
        Object,
        Array,
        BigInt,
        Number,
        String,
        Boolean,
        Error,
        Uint32Array,
        encodeURIComponent,
        ...extras
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    vm.runInNewContext(bridgeSrc, sandbox, { filename: 'hp35-pocket-bridge.js' });
    return sandbox.HP35PocketBridge;
}

async function run() {
    const compactSha = 'e2d0215076375933b00ecc1486cafaeeb1f7c13482c430c4aec5e6b1d59eb6d5';
    const fullSha = '6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55';

    // 1. classifyLoadedImage checks
    const b0 = loadBridge(async () => ({ ok: false, json: async () => ({}) }));
    assert.strictEqual(b0.classifyLoadedImage(null, false, 'unconfirmed').match, 'unknown');
    assert.strictEqual(b0.classifyLoadedImage(null, true, 'unconfirmed').match, 'unconfirmed');
    const c1 = b0.classifyLoadedImage(compactSha, true, 'ready');
    assert.strictEqual(c1.match, 'pocket');
    assert.strictEqual(c1.label, 'PocketFPGACompactCandidate');
    const c2 = b0.classifyLoadedImage(fullSha, true, 'running');
    assert.strictEqual(c2.match, 'pocket');
    assert.strictEqual(c2.label, 'PocketFPGACandidate');
    const c3 = b0.classifyLoadedImage('deadbeef'.repeat(8), true, 'ready');
    assert.strictEqual(c3.match, 'other');

    // 2. Offline with waiting reconnect detected
    const bWaiting = loadBridge(async (url) => {
        if (url.startsWith('/hardware/wukong/status')) {
            return { ok: true, json: async () => ({ bridge_connected: false, physical_target: {}, hardware_controls: {} }) };
        }
        if (url.startsWith('/api/bridge-pairing/reconnect')) {
            return {
                ok: true,
                json: async () => ({ requests: [{ request_id: 'req1', device_uid: '20250619ac5c01', expires_at: 9999999999 }] })
            };
        }
        return { ok: true, json: async () => ({ entries: [] }) };
    });
    const stWaiting = await bWaiting.fetchFpgaStatus();
    assert.strictEqual(stWaiting.bridgeConnected, false);
    assert.strictEqual(stWaiting.connectionReady, false);
    assert.strictEqual(stWaiting.imageCheck.match, 'unknown');
    assert.strictEqual(stWaiting.pendingReconnects.length, 1);
    assert.strictEqual(stWaiting.pendingReconnects[0].device_uid, '20250619ac5c01');

    // 3. Connected & live with PocketFPGACompactCandidate -> connectionReady = true
    const bReady = loadBridge(async (url) => {
        if (url.startsWith('/hardware/wukong/status')) {
            return {
                ok: true,
                json: async () => ({
                    bridge_connected: true,
                    physical_target: { live: true, device_uid: '20250619ac5c01', session_id: 's1' },
                    hardware_controls: { mode: 'genesis', state: 'ready', hard_fault: false, interrupted_upload: false, image_sha256: compactSha },
                    halt: { state: 'running' }
                })
            };
        }
        return { ok: true, json: async () => ({ entries: [], requests: [] }) };
    });
    const stReady = await bReady.fetchFpgaStatus();
    assert.strictEqual(stReady.connectionReady, true);
    assert.strictEqual(stReady.imageCheck.match, 'pocket');
    assert.strictEqual(stReady.imageCheck.label, 'PocketFPGACompactCandidate');

    // 4. Connected & live with different image -> connectionReady = false
    const bWrong = loadBridge(async (url) => {
        if (url.startsWith('/hardware/wukong/status')) {
            return {
                ok: true,
                json: async () => ({
                    bridge_connected: true,
                    physical_target: { live: true, device_uid: '20250619ac5c01' },
                    hardware_controls: { mode: 'genesis', state: 'ready', image_sha256: '11111111'.repeat(8) }
                })
            };
        }
        return { ok: true, json: async () => ({ entries: [], requests: [] }) };
    });
    const stWrong = await bWrong.fetchFpgaStatus();
    assert.strictEqual(stWrong.connectionReady, false);
    assert.strictEqual(stWrong.imageCheck.match, 'other');

    // 5. Navigation helpers hit the real Builder tabs
    const calls = [];
    const bNav = loadBridge(async () => ({ ok: false, json: async () => ({}) }), {
        switchView: (v) => calls.push(['view', v]),
        switchBuilderViewTab: (t) => calls.push(['tab', t]),
        BuildApprovalView: {
            openBridgePairing: () => calls.push(['pair']),
            preselectNamespaceByName: (name) => calls.push(['preselect', Array.isArray(name) ? Array.from(name) : name])
        }
    });
    bNav.openFpgaTestingPanel();
    bNav.openPocketImageLoader();
    bNav.openBridgeSetup();
    assert.deepStrictEqual(calls, [
        ['view', 'builder'], ['tab', 'testing'],
        ['view', 'builder'], ['tab', 'build'], ['preselect', ['PocketFPGACompactCandidate', 'PocketLab']],
        ['view', 'builder'], ['tab', 'build'], ['pair']
    ]);

    // 6. Direct Genesis Pocket install & start helpers
    const reqs = [];
    const bGenesis = loadBridge(async (url, opts) => {
        reqs.push([url, JSON.parse(opts.body)]);
        return { ok: true, json: async () => ({ ok: true, queued: true, id: 42 }) };
    });
    const instRes = await bGenesis.installGenesisPocketImage({ deviceUid: '20250619ac5c01', sessionId: 'sess-1' });
    assert.strictEqual(instRes.queued, true);
    const startRes = await bGenesis.startGenesisPocketImage({ deviceUid: '20250619ac5c01', sessionId: 'sess-1' });
    assert.strictEqual(startRes.queued, true);
    assert.strictEqual(reqs[0][0], '/api/hp35/genesis-pocket-install');
    assert.strictEqual(reqs[0][1].genesis_approved, true);
    assert.strictEqual(reqs[0][1].target_device_uid, '20250619ac5c01');
    assert.strictEqual(reqs[1][0], '/api/namespace-image/genesis-start');
    assert.strictEqual(reqs[1][1].genesis_approved, true);

    // 7. hp35.js surfaces exceptions on display and renders lastEvidence in FPGA mode
    const hp35Src = fs.readFileSync(path.join(__dirname, 'hp35.js'), 'utf8');
    assert.ok(hp35Src.includes("hp35State.display = 'ERR'"), 'hp35RunNativeOp catch must surface ERR on display');
    assert.ok(hp35Src.includes("hp35State.lastEvidence.target === 'fpga'"), 'FPGA evidence panel must render lastEvidence');

    // 8. hp35-pocket-bridge.js prefers /api/hp35/pocket-baseline before design prepare
    assert.ok(bridgeSrc.includes("'/api/hp35/pocket-baseline'"), 'Bridge must prefer verified /api/hp35/pocket-baseline');

    console.log('test_hp35_fpga_feedback: ALL PASSED');
}

run().catch((err) => {
    console.error(err);
    process.exit(1);
});
