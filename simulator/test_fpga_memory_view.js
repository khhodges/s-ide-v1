'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const src = fs.readFileSync('simulator/fpga-memory-view.js', 'utf8');

function makeEnv(fetchPayload) {
    const switched = [];
    const bodyEl = { innerHTML: '' };
    const viewEl = { classList: { contains: () => true } };
    const sandbox = {
        console,
        setInterval: () => 1,
        clearInterval: () => {},
        fetch: async () => ({
            ok: true,
            status: 200,
            json: async () => fetchPayload,
        }),
        document: {
            getElementById: id => {
                if (id === 'fpga-memory-body') return bodyEl;
                if (id === 'fpga-memory') return viewEl;
                return null;
            },
        },
        switchView: v => switched.push(v),
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    vm.runInNewContext(src, sandbox, { filename: 'fpga-memory-view.js' });
    return { sandbox, switched, bodyEl };
}

(async () => {
    // 1. Connected FPGA + no explicit hash -> switches default view to fpga-memory
    const env1 = makeEnv({
        connected: true,
        condition: 'confirmed',
        lifecycle: 'running',
        epoch: 4,
        totalWords: 32768,
        totalBytes: 131072,
        namespaceCount: 2,
        image_sha256: 'a'.repeat(64),
        physical_target: { device_uid: 'wukong-1', session_id: 'sess-1', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: { mode: 'genesis', state: 'running' },
        namespaces: [
            { index: 1, role: 'Primary (Boot)', baseByte: 0, endByte: 65536, totalBytes: 65536, slotsTotal: 64, bootEntryByte: 64, tableStartByte: 64512, namespaceIdHex: '01'.repeat(12), entries: [] },
            { index: 2, role: 'Namespace 2', baseByte: 65536, endByte: 131072, totalBytes: 65536, slotsTotal: 64, bootEntryByte: 65600, tableStartByte: 130048, namespaceIdHex: '02'.repeat(12), entries: [] },
        ],
        lazyLoads: [{
            name: 'calculator.Pocket',
            slot: 5,
            namespaceIndex: 1,
            destinationByte: 0x7400,
            destinationWord: 0x1D00,
            endByte: 0xF400,
            endWord: 0x3D00,
            words: 8192,
            bytes: 32768,
            packetSha256: 'b'.repeat(64),
            ramVerified: true,
            status: 'ram-verified',
            epoch: 4,
        }],
        regions: [
            { namespaceIndex: 1, slot: 5, name: 'calculator.Pocket (Lazy)', kind: 'lazy-lump', residency: 'Lazy (RAM-verified)', startWord: 0x1D00, endWord: 0x3D00, startByte: 0x7400, endByte: 0xF400, words: 8192, bytes: 32768 },
        ],
    });
    const r1 = await env1.sandbox.FpgaMemoryView.probeDefaultView({ hasExplicitHash: false });
    assert.strictEqual(r1, true);
    assert.deepStrictEqual(env1.switched, ['fpga-memory']);
    assert(env1.bodyEl.innerHTML.includes('Namespace 1 — Primary (Boot)'));
    assert(env1.bodyEl.innerHTML.includes('Namespace 2 — Namespace 2'));
    assert(env1.bodyEl.innerHTML.includes('0x07400'));
    assert(env1.bodyEl.innerHTML.includes('RAM-verified in FPGA'));

    // 2. Explicit URL hash -> never overrides
    const env2 = makeEnv({ connected: true, condition: 'unconfirmed' });
    const r2 = await env2.sandbox.FpgaMemoryView.probeDefaultView({ hasExplicitHash: true });
    assert.strictEqual(r2, false);
    assert.deepStrictEqual(env2.switched, []);

    // 3. Disconnected FPGA -> keeps normal default view
    const env3 = makeEnv({ connected: false, condition: 'disconnected' });
    const r3 = await env3.sandbox.FpgaMemoryView.probeDefaultView({ hasExplicitHash: false });
    assert.strictEqual(r3, false);
    assert.deepStrictEqual(env3.switched, []);

    // 4. Connected FPGA without correlated install -> opens fpga-memory with truthful unconfirmed notice
    const env4 = makeEnv({
        connected: true,
        condition: 'unconfirmed',
        lifecycle: 'unconfirmed',
        reason: 'FPGA is connected, but no Genesis image install is correlated in this server session.',
        physical_target: { device_uid: 'wukong-1', session_id: 'sess-2', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: { mode: 'genesis', state: 'unconfirmed' },
        namespaceCount: 0,
        namespaces: [],
        lazyLoads: [],
        regions: [],
    });
    const r4 = await env4.sandbox.FpgaMemoryView.probeDefaultView({ hasExplicitHash: false });
    assert.strictEqual(r4, true);
    assert.deepStrictEqual(env4.switched, ['fpga-memory']);
    assert(env4.bodyEl.innerHTML.includes('FPGA Connected — Memory Condition Unconfirmed'));

    // 5. Compact runtime allocations + portable provenance render cleanly
    const env5 = makeEnv({
        connected: true,
        condition: 'confirmed',
        lifecycle: 'running',
        epoch: 12,
        totalWords: 32768,
        totalBytes: 131072,
        namespaceCount: 2,
        image_sha256: 'c'.repeat(64),
        physical_target: { device_uid: 'wukong-1', session_id: 'sess-5', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: { mode: 'genesis', state: 'running' },
        namespaces: [
            {
                index: 1, role: 'Primary (Boot)', baseByte: 0, endByte: 65536, totalBytes: 65536,
                slotsTotal: 64, bootEntryByte: 4160, tableStartByte: 64512, namespaceIdHex: '01'.repeat(12),
                entries: [
                    {
                        slot: 3, name: 'example.PocketV1', kind: 'lump', residency: 'Resident',
                        startWord: 5136, endWord: 5648, startByte: 20544, endByte: 22592,
                        words: 512, bytes: 2048, sequence: 3, sealValid: true,
                        packaging: 'compact-runtime',
                        provenance: {
                            name: 'example.PocketV1',
                            savedFilename: 'example.PocketV1.1.dca1d286.lump',
                            portableBinarySha256: '89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36',
                            bytesSavedVsApiOnly: 6144,
                        },
                    },
                ],
            },
        ],
        lazyLoads: [{
            name: 'calculator.Pocket',
            slot: 5,
            namespaceIndex: 1,
            destinationByte: 0x7400,
            destinationWord: 0x1D00,
            endByte: 0xB400,
            endWord: 0x2D00,
            words: 4096,
            bytes: 16384,
            packetSha256: 'd'.repeat(64),
            packaging: 'compact-runtime',
            provenance: {
                name: 'calculator.Pocket',
                savedFilename: 'calculator.Pocket.1.cb5251ef.lump',
                portableBinarySha256: 'a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544',
                bytesSavedVsApiOnly: 16384,
            },
            ramVerified: true,
            status: 'ram-verified',
            epoch: 12,
        }],
        regions: [],
    });
    const r5 = await env5.sandbox.FpgaMemoryView.probeDefaultView({ hasExplicitHash: false });
    assert.strictEqual(r5, true);
    assert(env5.bodyEl.innerHTML.includes('COMPACT'));
    assert(env5.bodyEl.innerHTML.includes('COMPACT RUNTIME'));
    assert(env5.bodyEl.innerHTML.includes('example.PocketV1.1.dca1d286.lump'));
    assert(env5.bodyEl.innerHTML.includes('calculator.Pocket.1.cb5251ef.lump'));
    assert(env5.bodyEl.innerHTML.includes('saved 16 KiB'));
    assert(env5.bodyEl.innerHTML.includes('saved 6 KiB'));

    console.log('test_fpga_memory_view.js: ALL 5 TESTS PASSED');
})().catch(err => {
    console.error(err);
    process.exit(1);
});
