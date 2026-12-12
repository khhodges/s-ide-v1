'use strict';
// Verifies simplified Genesis-first defaults and guarded PowerShell command.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync(__dirname + '/index.html', 'utf8');
const source = fs.readFileSync(__dirname + '/app-build-approval.js', 'utf8');

// 1. Protocol selector defaults to Genesis in index.html.
const protoSelect = html.slice(
    html.indexOf('<select id="baPairProtocol"'),
    html.indexOf('</select>', html.indexOf('<select id="baPairProtocol"'))
);
assert.match(protoSelect, /<option value="genesis" selected>/,
    'Protocol selector defaults to genesis');

// 2. Authenticated mode pre-fills Board 1 UID and emits one guarded & { ... } command
//    with a Python HTTPS download fallback.
const opening = source.slice(
    source.indexOf('    async openBridgePairing()'),
    source.indexOf('    async refreshBridgeReconnect()')
);
const creation = source.slice(
    source.indexOf('    async createBridgePairing()'),
    source.indexOf('    async copyBridgePairing()')
);

const nodes = new Map();
const node = id => {
    if (!nodes.has(id)) {
        nodes.set(id, {
            value: '', hidden: false, textContent: '', disabled: false,
            showModal() { this.open = true; },
            focus() {}, select() {},
        });
    }
    return nodes.get(id);
};
node('baPairPort').value = 'auto';
node('baPairProtocol').value = 'genesis';

const storage = new Map();
const context = {
    document: { getElementById: node },
    location: { origin: 'https://preview.test' },
    window: {
        TargetState: { resolve: () => ({ deviceUid: null }), select() {} },
        localStorage: {
            getItem: k => storage.has(k) ? storage.get(k) : null,
            setItem: (k, v) => storage.set(k, String(v)),
        },
    },
    clearInterval() {},
    setInterval() { return 1; },
    fetch: async url => {
        if (url === '/api/bridge-connection') {
            return { ok: true, json: async () => ({ security_disabled: false }) };
        }
        if (url === '/api/bridge-pairing') {
            return { ok: true, json: async () => ({ code: 'one-time-test-code', expires_in: 300 }) };
        }
        throw new Error('Unexpected fetch: ' + url);
    },
};

(async () => {
    const api = vm.runInNewContext('({' + opening + creation + '})', context);
    api._refreshOperatorAuth = async () => ({ authenticated: true, replit_auth_available: true });
    api._authHeaders = () => ({});
    api.refreshBridgeReconnect = async () => {};
    api.closeBridgePairing = () => {};

    await api.openBridgePairing();
    assert.equal(node('baPairUid').value, '20250619ac5c01',
        'Defaults to Board 1 UID when authenticated and none is selected');
    assert.equal(node('baPairDevHostNotice').hidden, false,
        'Shows temporary dev preview warning when not on lab.cloomc.org');
    assert.match(node('baPairServer').textContent, /\(temporary dev preview\)/);

    // On official lab.cloomc.org, the dev-host warning stays hidden.
    context.location.origin = 'https://lab.cloomc.org';
    context.location.hostname = 'lab.cloomc.org';
    await api.openBridgePairing();
    assert.equal(node('baPairDevHostNotice').hidden, true,
        'Hides dev preview warning on official lab.cloomc.org');
    assert.match(node('baPairServer').textContent, /\(official IDE\)/);

    // Restore preview.test for the command generation assertion below.
    context.location.origin = 'https://preview.test';
    context.location.hostname = 'preview.test';

    await api.createBridgePairing();
    const cmd = node('baPairCommand').value;
    assert.ok(cmd.startsWith('& {\r\n') && cmd.endsWith('\r\n}'),
        'PowerShell command is wrapped in a single & { ... } block');
    assert.match(cmd, /\$ErrorActionPreference = 'Stop'/);
    assert.match(cmd, /Invoke-WebRequest -UseBasicParsing -Uri 'https:\/\/preview\.test\/dl\/wukong-bridge'/);
    assert.match(cmd, /urllib\.request\.urlretrieve/);
    assert.match(cmd, /--protocol 'genesis'/);
    assert.match(cmd, /--device-uid '20250619ac5c01'/);
    assert.match(cmd, /--pair-code 'one-time-test-code'/);
    assert.equal(storage.get('church_lastBridgeUid'), '20250619ac5c01');

    // 3. Test on FPGA launcher popup exists in menu + HTML and routes all 4 actions.
    assert.match(html, /id="hamItem-fpga-launcher"[^>]*openFpgaLauncher\(\)/);
    assert.match(html, /<dialog id="fpgaQuickLauncher"/);
    const launcherSlice = source.slice(
        source.indexOf('    async openFpgaLauncher()'),
        source.indexOf('    async createBridgePairing()')
    );
    const calls = [];
    const lNodes = new Map([
        ['fpgaQuickLauncher', { open: false, showModal() { this.open = true; }, close() { this.open = false; } }],
        ['fpgaLauncherStatus', { textContent: '', style: {} }],
    ]);
    const launcherCtx = {
        document: { getElementById: id => lNodes.get(id) || null },
        window: {
            switchView: v => calls.push(['view', v]),
            switchMathMode: m => calls.push(['math', m]),
            hp35SetMode: m => calls.push(['hp35', m]),
            switchBuilderViewTab: t => calls.push(['tab', t]),
        },
        fetch: async () => ({
            ok: true,
            json: async () => ({
                bridge_connected: true,
                physical_target: { live: true, device_uid: '20250619ac5c01' },
                bridge: { serial_port: 'COM4', protocol: 'genesis-framed-v1' },
            }),
        }),
    };
    const launcherApi = vm.runInNewContext('({' + launcherSlice + '})', launcherCtx);
    launcherApi.openBridgePairing = () => calls.push(['pair']);
    await launcherApi.openFpgaLauncher();
    assert.match(lNodes.get('fpgaLauncherStatus').textContent, /Connected: Board 20250619ac5c01 on COM4 \(Genesis\)/);
    launcherApi.chooseFpgaAction('hp35');
    launcherApi.chooseFpgaAction('load-image');
    launcherApi.chooseFpgaAction('threads');
    launcherApi.chooseFpgaAction('connect');
    assert.deepEqual(calls, [
        ['view', 'repl'], ['math', 'hp35'], ['hp35', 'fpga'],
        ['view', 'builder'], ['tab', 'build'],
        ['view', 'builder'], ['tab', 'testing'],
        ['pair'],
    ]);
    console.log('PASS bridge pairing defaults & FPGA launcher popup');
})().catch(err => { console.error(err); process.exitCode = 1; });
