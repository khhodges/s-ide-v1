'use strict';
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');

const src = fs.readFileSync('simulator/fpga-memory-view.js', 'utf8');

function makeEnv(fetchPayloadOrHandler, extra) {
    const switched = [];
    const requests = [];
    const bodyEl = { innerHTML: '' };
    const viewEl = { classList: { contains: () => true } };
    const fetchFn = typeof fetchPayloadOrHandler === 'function'
        ? async (url, opts) => {
            requests.push({ url, opts: opts || {} });
            return fetchPayloadOrHandler(url, opts || {});
        }
        : async (url, opts) => {
            requests.push({ url, opts: opts || {} });
            return {
                ok: true,
                status: 200,
                json: async () => fetchPayloadOrHandler,
            };
        };
    const sandbox = Object.assign({
        console,
        setInterval: () => 1,
        clearInterval: () => {},
        setTimeout: (fn) => { fn(); return 1; },
        fetch: fetchFn,
        document: {
            getElementById: id => {
                if (id === 'fpga-memory-body') return bodyEl;
                if (id === 'fpga-memory') return viewEl;
                return null;
            },
        },
        switchView: v => switched.push(v),
    }, extra || {});
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;
    vm.runInNewContext(src, sandbox, { filename: 'fpga-memory-view.js' });
    return { sandbox, switched, bodyEl, requests };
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
    assert(env5.bodyEl.innerHTML.includes('id="fmvInspectBtn"'));
    assert(!env5.bodyEl.innerHTML.includes('id="fmvLiveHeaderCard"'));

    // 6. Inspect Live Header button hidden on disconnected or legacy bridge
    const env6Disc = makeEnv({ connected: false, condition: 'disconnected' });
    await env6Disc.sandbox.FpgaMemoryView.render();
    assert(!env6Disc.bodyEl.innerHTML.includes('id="fmvInspectBtn"'));

    const env6Legacy = makeEnv({
        connected: true,
        condition: 'unconfirmed',
        lifecycle: 'unconfirmed',
        physical_target: { device_uid: 'wukong-legacy', session_id: 'sess-legacy', live: true },
        bridge: { protocol: 'legacy', serial_port: 'COM3' },
        hardware_controls: { mode: 'legacy', state: 'unconfirmed' },
        namespaceCount: 0,
        namespaces: [],
        lazyLoads: [],
        regions: [],
    });
    await env6Legacy.sandbox.FpgaMemoryView.render();
    assert(!env6Legacy.bodyEl.innerHTML.includes('id="fmvInspectBtn"'));

    // 7. Inspect Live Header button calls POST /api/namespace-image/genesis-inspect and renders live_header_only
    const unconfirmedGenesis = {
        connected: true,
        condition: 'unconfirmed',
        lifecycle: 'unconfirmed',
        reason: 'FPGA is connected, but no Genesis image install is correlated in this server session.',
        physical_target: { device_uid: 'board-next', session_id: 'session-next', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: { mode: 'genesis', state: 'unconfirmed', hard_fault: false, last_inspect: null },
        namespaceCount: 0,
        namespaces: [],
        lazyLoads: [],
        regions: [],
    };
    const liveHeaderOnlyPayload = {
        connected: true,
        condition: 'live_header_only',
        lifecycle: 'running',
        epoch: 3,
        evidence_source: 'live_uart_inspect',
        reason: 'Live FPGA RAM header read over UART (RUNNING, epoch 3); no full 128 KiB image bytes are retained in this server session.',
        physical_target: { device_uid: 'board-next', session_id: 'session-next', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: {
            mode: 'genesis',
            state: 'unconfirmed',
            hard_fault: false,
            last_inspect: {
                id: 7,
                state: 'running',
                epoch: 3,
                hard_fault: false,
                received_ts: 1700000000,
            },
        },
        live_header: {
            binding_valid: true,
            header_tag_valid: true,
            root_base: 0x0000,
            total_words: 8192,
            total_bytes: 32768,
            slots: 64,
            table_offset_words: 7936,
            boot_entry_byte: 0x0040,
            lazy_verified: true,
            receiver_owned: false,
            last_lazy_base: 0x10000,
            last_lazy_words: 64,
            last_lazy_bytes: 256,
            last_lazy_slot: 6,
        },
        namespaceCount: 1,
        namespaces: [],
        lazyLoads: [],
        regions: [],
    };
    let getCount7 = 0;
    const env7 = makeEnv(async (url, opts) => {
        if (url === '/api/namespace-image/genesis-inspect') {
            assert.strictEqual(opts.method, 'POST');
            assert.strictEqual(opts.headers.Authorization, 'Bearer secret-test-token');
            assert.deepStrictEqual(JSON.parse(opts.body), {
                target_device_uid: 'board-next',
                target_session_id: 'session-next',
            });
            return {
                ok: true,
                status: 200,
                json: async () => ({ ok: true, queued: true, id: 7, action: 'inspect' }),
            };
        }
        if (url === '/hardware/wukong/memory-condition') {
            getCount7 += 1;
            // First GET is initial render (unconfirmed), second GET simulates bridge still busy, third returns live_header_only
            const payload = getCount7 <= 2 ? unconfirmedGenesis : liveHeaderOnlyPayload;
            return { ok: true, status: 200, json: async () => payload };
        }
        throw new Error('Unexpected fetch URL: ' + url);
    }, {
        sessionStorage: { getItem: (k) => (k === 'ba_build_token' ? 'secret-test-token' : null) },
    });
    await env7.sandbox.FpgaMemoryView.render();
    assert(env7.bodyEl.innerHTML.includes('id="fmvInspectBtn"'));
    assert(env7.bodyEl.innerHTML.includes('Inspect Live Header'));

    const inspResult = await env7.sandbox.FpgaMemoryView.inspectLiveHeader({ pollIntervalMs: 0, maxAttempts: 5 });
    assert.strictEqual(inspResult.condition, 'live_header_only');
    assert.strictEqual(env7.requests.filter(r => r.url === '/api/namespace-image/genesis-inspect').length, 1);
    assert(env7.bodyEl.innerHTML.includes('FPGA Connected · Live Header (RUNNING)'));
    assert(env7.bodyEl.innerHTML.includes('id="fmvLiveHeaderCard"'));
    assert(env7.bodyEl.innerHTML.includes('NSH2 VALID'));
    assert(env7.bodyEl.innerHTML.includes('Hard Fault: None'));
    assert(env7.bodyEl.innerHTML.includes('0x00000'));
    assert(env7.bodyEl.innerHTML.includes('8,192 words (32 KiB)'));
    assert(env7.bodyEl.innerHTML.includes('64'));
    assert(env7.bodyEl.innerHTML.includes('0x00040'));
    assert(env7.bodyEl.innerHTML.includes('Slot 6 · 0x10000 – 0x100FF (64 w · 256 B)'));
    assert(env7.bodyEl.innerHTML.includes('Live RAM Header Only (As Found)'));
    assert(env7.bodyEl.innerHTML.includes('(live NSH2 header)'));

    // 8. live_header_only with latched Hard Fault renders LATCHED badge
    const env8 = makeEnv({
        ...liveHeaderOnlyPayload,
        hardware_controls: {
            ...liveHeaderOnlyPayload.hardware_controls,
            hard_fault: true,
            last_inspect: { ...liveHeaderOnlyPayload.hardware_controls.last_inspect, hard_fault: true },
        },
    });
    await env8.sandbox.FpgaMemoryView.render();
    assert(env8.bodyEl.innerHTML.includes('Hard Fault: LATCHED'));
    assert(env8.bodyEl.innerHTML.includes('Latched'));

    // 9. confirmed state with matching live_header renders BOTH live header card and RAM map/namespaces
    const env9 = makeEnv({
        connected: true,
        condition: 'confirmed',
        lifecycle: 'running',
        epoch: 3,
        totalWords: 32768,
        totalBytes: 131072,
        namespaceCount: 1,
        image_sha256: 'e'.repeat(64),
        physical_target: { device_uid: 'board-next', session_id: 'session-next', live: true },
        bridge: { protocol: 'genesis-framed-v1', serial_port: 'COM4' },
        hardware_controls: { mode: 'genesis', state: 'running', hard_fault: false },
        live_header: liveHeaderOnlyPayload.live_header,
        namespaces: [
            { index: 1, role: 'Primary (Boot)', baseByte: 0, endByte: 32768, totalBytes: 32768, slotsTotal: 64, bootEntryByte: 64, tableStartByte: 31744, namespaceIdHex: '01'.repeat(12), entries: [] },
        ],
        lazyLoads: [],
        regions: [
            { namespaceIndex: 1, slot: null, name: 'Namespace 1 Header (NSH2)', kind: 'ns-header', residency: 'Resident', startWord: 0, endWord: 16, startByte: 0, endByte: 64, words: 16, bytes: 64 },
        ],
    });
    await env9.sandbox.FpgaMemoryView.render();
    assert(env9.bodyEl.innerHTML.includes('id="fmvLiveHeaderCard"'));
    assert(env9.bodyEl.innerHTML.includes('128 KiB Physical RAM Map'));
    assert(env9.bodyEl.innerHTML.includes('Namespace 1 — Primary (Boot)'));
    assert(!env9.bodyEl.innerHTML.includes('Live RAM Header Only (As Found)'));

    // 10. Auth denied (401) and conflict (409) show actionable errors without leaking secrets
    const env10 = makeEnv(async (url) => {
        if (url === '/api/namespace-image/genesis-inspect') {
            return {
                ok: false,
                status: 401,
                json: async () => ({ ok: false, error: 'secret-leak-should-not-appear' }),
            };
        }
        return { ok: true, status: 200, json: async () => unconfirmedGenesis };
    });
    await env10.sandbox.FpgaMemoryView.render();
    const denied = await env10.sandbox.FpgaMemoryView.inspectLiveHeader({ pollIntervalMs: 0, maxAttempts: 1 });
    assert.strictEqual(denied, null);
    assert(env10.bodyEl.innerHTML.includes('Inspect Live Header denied (HTTP 401)'));
    assert(!env10.bodyEl.innerHTML.includes('secret-leak-should-not-appear'));

    const env10b = makeEnv(async (url) => {
        if (url === '/api/namespace-image/genesis-inspect') {
            return {
                ok: false,
                status: 409,
                json: async () => ({ ok: false, error: 'Another hardware command is pending' }),
            };
        }
        return { ok: true, status: 200, json: async () => unconfirmedGenesis };
    });
    await env10b.sandbox.FpgaMemoryView.render();
    const conflict = await env10b.sandbox.FpgaMemoryView.inspectLiveHeader({ pollIntervalMs: 0, maxAttempts: 1 });
    assert.strictEqual(conflict, null);
    assert(env10b.bodyEl.innerHTML.includes('Another hardware command is pending'));

    console.log('test_fpga_memory_view.js: ALL 10 TESTS PASSED');
})().catch(err => {
    console.error(err);
    process.exit(1);
});
