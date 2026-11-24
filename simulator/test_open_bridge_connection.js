'use strict';
// Pure UI behavior: no live IDE, credentials, serial port or board operations.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(__dirname + '/app-build-approval.js', 'utf8');
const opening = source.slice(source.indexOf('    async openBridgePairing()'),
    source.indexOf('    async refreshBridgeReconnect()'));
const creation = source.slice(source.indexOf('    async createBridgePairing()'),
    source.indexOf('    async copyBridgePairing()'));

function setup({open = true, uid = '', port = 'COM4', protocol = 'ucv4'} = {}) {
    const nodes = new Map();
    const node = id => {
        if (!nodes.has(id)) nodes.set(id, {value: '', hidden: false, textContent: '',
            showModal() { this.open = true; }});
        return nodes.get(id);
    };
    node('baPairUid').value = uid;
    node('baPairPort').value = port;
    node('baPairProtocol').value = protocol;
    const requests = [];
    const context = {
        document: {getElementById: node},
        location: {origin: 'https://test.invalid'},
        window: {TargetState: {resolve: () => ({deviceUid: uid}), select() {}}},
        clearInterval() {},
        setInterval() { throw Error('Open mode must not poll pairing approvals'); },
        fetch: async url => {
            requests.push(url);
            assert.equal(url, '/api/bridge-connection');
            return {ok: true, json: async () => ({security_disabled: open})};
        },
    };
    const api = vm.runInNewContext('({' + opening + creation + '})', context);
    api._authHeaders = () => { throw Error('Open mode must not need a token'); };
    api.closeBridgePairing = () => {};
    return {api, node, requests};
}

(async () => {
    for (const protocol of ['auto', 'ucv4', 'genesis']) {
        const {api, node, requests} = setup({protocol});
        await api.openBridgePairing();
        assert.equal(api._bridgeSecurityDisabled, true);
        assert.equal(node('baPairCreate').disabled, false);
        assert.equal(node('baBridgeStartDetails').open, true);
        assert.equal(node('baReconnectList').hidden, true);
        assert.match(node('baBridgeSecurityNotice').textContent, /TEMPORARY OPEN/);
        await api.createBridgePairing();
        const command = node('baPairCommand').value;
        assert.match(command, /Invoke-WebRequest.*\/dl\/wukong-bridge/);
        assert(command.includes(`--protocol '${protocol}'`));
        assert.match(command, /--ide 'https:\/\/test.invalid'/);
        assert.doesNotMatch(command, /--pair-code|--device-uid|REPORT_TOKEN/);
        assert.equal(node('baPairCommand').hidden, false);
        assert.deepEqual(requests, ['/api/bridge-connection']);
    }
    const identified = setup({uid: 'optional-board-label'});
    await identified.api.openBridgePairing();
    await identified.api.createBridgePairing();
    assert.match(identified.node('baPairCommand').value, /--device-uid 'optional-board-label'/);

    const invalid = setup({port: "COM4'; unsafe"});
    await invalid.api.openBridgePairing();
    await invalid.api.createBridgePairing();
    assert.equal(invalid.node('baPairCommand').value, '');
    assert.match(invalid.node('baPairStatus').textContent, /Windows port/);

    const unchecked = setup();
    await unchecked.api.createBridgePairing();
    assert.equal(unchecked.node('baPairCommand').value, '');
    assert.match(unchecked.node('baPairStatus').textContent, /Reopen Connect bridge/);
    console.log('PASS open bridge UI: no token/pairing/known UID, all protocols, explicit UID, invalid input');
})().catch(error => { console.error(error); process.exitCode = 1; });
