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
    console.log('PASS bridge pairing defaults: Genesis default, Board 1 prefill, single guarded PowerShell block with Python fallback');
})().catch(err => { console.error(err); process.exitCode = 1; });
