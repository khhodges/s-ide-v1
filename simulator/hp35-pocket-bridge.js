/* HP-35 Native Pocket Bridge — Church Machine Simulator & Wukong A7 FPGA
 *
 * Drives the HP-35 calculator view natively through the saved calculator.Pocket
 * LUMP (Decimal10 R1 typed values + CR5 heap scratch) on ChurchSimulator, and
 * exposes live Wukong A7 FPGA status and authorized Genesis handoff without
 * ever faking hardware results or sending unapproved board commands.
 */
(function (root) {
    'use strict';

    const POCKET_DESIGN_ID = '38c5f121d62f43c89c86735b6c6f904e';
    const POCKET_PROFILE = 'ascending';
    const METHOD_INDEX = Object.freeze({
        Add: 0,
        Subtract: 1,
        Multiply: 2,
        Divide: 3,
        Negate: 4,
        Display: 5
    });
    const STATUS_TEXT = Object.freeze({
        0: 'OK',
        1: 'Invalid digit',
        2: 'Entry full',
        3: 'Divide by zero',
        4: 'Numeric overflow',
        5: 'Numeric underflow',
        6: 'Counter overflow'
    });

    // ── Exact R1 CRC-5 + Decimal10 / String codecs ──────────────────────────
    function crc5Remainder(type3, payload56) {
        let v = ((BigInt(type3 & 7) << 56n) | (payload56 & 0x00ffffffffffffffn)) << 5n;
        for (let bit = 63n; bit >= 5n; bit--) {
            if (v & (1n << bit)) v ^= 0x25n << (bit - 5n);
        }
        return Number(v & 0x1fn);
    }

    function verifyR1(hi, lo, expectedType) {
        const uHi = hi >>> 0;
        const uLo = lo >>> 0;
        const type3 = (uHi >>> 29) & 7;
        const check5 = (uHi >>> 24) & 0x1f;
        const payload = (BigInt(uHi & 0x00ffffff) << 32n) | BigInt(uLo);
        const expected = crc5Remainder(type3, payload);
        if (type3 !== expectedType) return { ok: false, reason: `R1 type mismatch (${type3} != ${expectedType})` };
        if (check5 !== expected) return { ok: false, reason: `R1 CRC-5 mismatch (${check5} != ${expected})` };
        return { ok: true, payload };
    }

    function encodeDecimal10(text) {
        if (!root.PocketValues || typeof root.PocketValues.literal !== 'function') {
            throw new Error('PocketValues codec is not loaded.');
        }
        const cleaned = String(text == null ? '0' : text).trim();
        const normalized = cleaned === '' || cleaned === '-' || cleaned === '+' || cleaned === '.' || cleaned === '-.'
            ? '0'
            : cleaned.replace(/\.$/, '');
        return root.PocketValues.literal(normalized);
    }

    function decodeBcdDigits(valBig, count) {
        let out = '';
        for (let i = count - 1; i >= 0; i--) {
            const nib = Number((valBig >> BigInt(i * 4)) & 0xfn);
            if (nib > 9) return null;
            out += String(nib);
        }
        return out;
    }

    function decodeDecimal10(hi, lo) {
        const check = verifyR1(hi, lo, 1);
        if (!check.ok) return { ok: false, error: check.reason };
        const p = check.payload;
        const negative = Boolean((p >> 52n) & 1n);
        const expNeg = Boolean((p >> 48n) & 1n);
        const expStr = decodeBcdDigits((p >> 40n) & 0xffn, 2);
        const manStr = decodeBcdDigits(p & 0xffffffffffn, 10);
        if (expStr === null || manStr === null) return { ok: false, error: 'Invalid BCD nibble in Decimal10' };
        const exponent = (expNeg ? -1 : 1) * Number(expStr);
        const isZero = /^0+$/.test(manStr);
        if (isZero) {
            return { ok: true, negative: false, mantissa: 0n, exponent: 0, text: '0', value: 0 };
        }
        const trimmed = manStr.replace(/0+$/, '');
        const sig = trimmed || '0';
        const sign = negative ? '-' : '';
        let text;
        if (exponent >= 0 && exponent <= 9) {
            const intLen = exponent + 1;
            if (sig.length <= intLen) {
                text = sign + sig + '0'.repeat(intLen - sig.length);
            } else {
                text = sign + sig.slice(0, intLen) + '.' + sig.slice(intLen);
            }
        } else if (exponent < 0 && exponent >= -3) {
            text = sign + '0.' + '0'.repeat(-exponent - 1) + sig;
        } else {
            const frac = sig.length > 1 ? '.' + sig.slice(1) : '';
            text = `${sign}${sig[0]}${frac}e${exponent >= 0 ? '+' : ''}${exponent}`;
        }
        const numVal = Number(`${sign}${manStr[0]}.${manStr.slice(1)}e${exponent}`);
        return { ok: true, negative, mantissa: BigInt(manStr), exponent, text, value: numVal };
    }

    function decodeDisplayText(dr) {
        const len = dr[8] >>> 0;
        if (len < 1 || len > 16) return { ok: false, error: `Invalid Display length ${len}` };
        const bytes = [];
        for (let chunk = 0; chunk < 3; chunk++) {
            const hi = dr[2 + chunk * 2] >>> 0;
            const lo = dr[3 + chunk * 2] >>> 0;
            const check = verifyR1(hi, lo, 4);
            if (!check.ok) return { ok: false, error: `Chunk ${chunk}: ${check.reason}` };
            const p = check.payload;
            for (let b = 6; b >= 0; b--) {
                const ch = Number((p >> BigInt(b * 8)) & 0xffn);
                if (ch !== 0) bytes.push(ch);
            }
        }
        if (bytes.length < len) return { ok: false, error: `Display text shorter than DR8 (${bytes.length} < ${len})` };
        return { ok: true, text: String.fromCharCode(...bytes.slice(0, len)) };
    }

    function hex32(w) {
        return '0x' + (w >>> 0).toString(16).toUpperCase().padStart(8, '0');
    }

    // ── Cached Approved PocketLab Image for Private Native Simulator Runs ────
    let cachedBaseline = null;
    let loadingPromise = null;

    async function fetchJson(url, opts) {
        const res = await fetch(url, opts);
        const text = await res.text();
        let data;
        try { data = JSON.parse(text); } catch (_) { data = { ok: false, error: text || res.statusText }; }
        if (!res.ok) throw new Error(data.error || data.message || `HTTP ${res.status}`);
        return data;
    }

    function getSimClass() {
        if (typeof ChurchSimulator === 'function') return ChurchSimulator;
        if (root && typeof root.ChurchSimulator === 'function') return root.ChurchSimulator;
        if (root && root.sim && root.sim.constructor) return root.sim.constructor;
        return null;
    }

    async function ensurePocketBaseline(forceReload) {
        if (cachedBaseline && !forceReload) return cachedBaseline;
        if (loadingPromise && !forceReload) return loadingPromise;

        loadingPromise = (async () => {
            const SimClass = getSimClass();
            if (!SimClass || typeof SimClass.fromAscendingNamespaceImage !== 'function') {
                throw new Error('ChurchSimulator is not loaded.');
            }

            let imageWords = null;
            let imageHash = null;
            let configurationHash = null;
            let slotCount = 64;
            let pocketSlot = 4;
            let pocketHeapStart = 24;
            let pocketHeapWords = 78;

            // Prefer the read-only SHA-256-verified retained PocketLab baseline so
            // HP-35 never depends on re-preparing example.PocketV1 compiler attestations.
            try {
                const pre = await fetchJson('/api/hp35/pocket-baseline', { cache: 'no-store' });
                if (pre && pre.ok && Array.isArray(pre.words) && pre.words.length > 0) {
                    imageWords = pre.words;
                    imageHash = pre.imageHash || null;
                    configurationHash = pre.configurationHash || null;
                    slotCount = Number(pre.slotCount) || 64;
                    pocketSlot = Number(pre.pocketSlot) || 4;
                    pocketHeapStart = Number(pre.pocketHeapStart) || 0;
                    pocketHeapWords = Number(pre.pocketHeapWords) || 78;
                }
            } catch (_) {
                // Fall back to live design preparation below if the endpoint is unavailable.
            }

            if (!imageWords) {
                const designRes = await fetchJson(
                    `/api/namespace/design-v1?profile=${encodeURIComponent(POCKET_PROFILE)}&design=${encodeURIComponent(POCKET_DESIGN_ID)}&binding_preview=1`,
                    { cache: 'no-store', headers: { 'X-Requested-With': 'NamespaceDesign' } }
                );
                if (!designRes || !designRes.fingerprint) {
                    throw new Error('Could not load saved PocketLab Namespace design.');
                }
                const rows = (designRes.document && designRes.document.rows) || [];
                const pocketRow = rows.find(r => r && r.kind === 'lump' && /calculator\.Pocket/i.test(r.name || ''));
                if (!pocketRow) {
                    throw new Error('Saved PocketLab design does not contain calculator.Pocket.');
                }
                const qs = `design=${encodeURIComponent(POCKET_DESIGN_ID)}`;
                const simApiBase = `/api/simulation/design/${encodeURIComponent(POCKET_PROFILE)}`;
                const headers = { 'Content-Type': 'application/json', 'X-Requested-With': 'NamespaceDesign' };
                const prep = await fetchJson(`${simApiBase}/prepare?${qs}`, {
                    method: 'POST', headers,
                    body: JSON.stringify({ namespaceFingerprint: designRes.fingerprint })
                });
                const body = { preparationId: prep.preparationId, configurationHash: prep.configurationHash };
                await fetchJson(`${simApiBase}/approve?${qs}`, {
                    method: 'POST', headers, body: JSON.stringify(body)
                });
                const act = await fetchJson(`${simApiBase}/activate?${qs}`, {
                    method: 'POST', headers, body: JSON.stringify(body)
                });
                if (!Array.isArray(act.words) || !act.words.length) {
                    throw new Error('Activation returned empty PocketLab image.');
                }

                // Locate calculator.Pocket's native0.active offset from bindingReport if present
                pocketHeapStart = 0;
                pocketHeapWords = 78;
                const lists = (designRes.bindingReport && designRes.bindingReport.lists) || [];
                const pocketList = lists.find(l => l && l.slot === pocketRow.slot);
                if (pocketList && pocketList.tuples && Array.isArray(pocketList.tuples.ranges) && pocketList.tuples.ranges.length) {
                    const sorted = pocketList.tuples.ranges.slice().sort((a, b) => (a.offset || 0) - (b.offset || 0));
                    pocketHeapStart = Number(sorted[0].offset) || 0;
                    const last = sorted[sorted.length - 1];
                    pocketHeapWords = (Number(last.offset) || 0) + (Number(last.words) || 1) - pocketHeapStart;
                }
                imageWords = act.words;
                imageHash = prep.imageHash;
                configurationHash = prep.configurationHash;
                slotCount = prep.slotCount;
                pocketSlot = pocketRow.slot;
            }

            // Boot a clean instance once to verify Pocket slot & capture post-boot baseline
            const sim = SimClass.fromAscendingNamespaceImage(new Uint32Array(imageWords), {
                word0: 0x02000001, word1: 0, word2: slotCount * 4 - 1, word3: 0, m: 1
            });
            sim.beginBoot({ clearNonBootThreads: true, freshThreadSlots: [] });
            for (let i = 0; i < 8 && !sim.bootComplete; i++) sim._bootStep();
            if (!sim.bootComplete) throw new Error('PocketLab image did not complete boot.');

            const pocketNs = sim.readNSEntry(pocketSlot);
            const callerNs = sim.readNSEntry(3);
            if (!pocketNs || !callerNs) throw new Error('Expected NS[3] and calculator.Pocket NS slot.');
            const callerBase = callerNs.word0_location;
            const callerHdr = sim.parseLumpHeader(sim.memory[callerBase]);
            if (!callerHdr || !callerHdr.valid || callerHdr.cc < 2) {
                throw new Error('Caller slot NS[3] lacks a valid C-list for Pocket invocation.');
            }

            cachedBaseline = {
                designId: POCKET_DESIGN_ID,
                profile: POCKET_PROFILE,
                imageHash,
                configurationHash,
                slotCount,
                pocketSlot,
                pocketHeapStart,
                pocketHeapWords,
                callerBase,
                callerLumpSize: callerHdr.lumpSize,
                callerCc: callerHdr.cc,
                words: new Uint32Array(imageWords)
            };
            return cachedBaseline;
        })().finally(() => { loadingPromise = null; });

        return loadingPromise;
    }

    function getAssemblerClass() {
        if (typeof Assembler === 'function') return Assembler;
        if (root && typeof root.Assembler === 'function') return root.Assembler;
        return null;
    }

    // Assemble the 3-instruction private HP-35 harness caller:
    //   LOAD CR1, CR6, #1   (row 1 in NS[3] C-list is calculator.Pocket E-GT)
    //   CALL CR1, #<idx>
    //   HALT
    function buildCallerHarnessWords(idx) {
        const Asm = getAssemblerClass();
        if (Asm) {
            const res = new Asm().assemble(`LOAD CR1, CR6, #1\nCALL CR1, #${idx}\nHALT`);
            if (res && (!res.errors || !res.errors.length) && Array.isArray(res.words) && res.words.length === 3) {
                return res.words.map(w => w >>> 0);
            }
        }
        return [0x070b0010, (0x17080000 | ((idx + 1) & 0x7fff)) >>> 0, 0x00000000];
    }

    async function invokeNativeMethod(methodName, aWords, bWords) {
        const idx = METHOD_INDEX[methodName];
        if (idx === undefined) throw new Error(`Unsupported native Pocket method: ${methodName}`);
        const base = await ensurePocketBaseline(false);
        const SimClass = getSimClass();
        const sim = SimClass.fromAscendingNamespaceImage(new Uint32Array(base.words), {
            word0: 0x02000001, word1: 0, word2: base.slotCount * 4 - 1, word3: 0, m: 1
        });
        sim.beginBoot({ clearNonBootThreads: true, freshThreadSlots: [] });
        for (let i = 0; i < 8 && !sim.bootComplete; i++) sim._bootStep();

        // Private headless execution: skip per-instruction UI/trace serialization
        // (full-memory getState(), auditPipeline, embedded API JSON re-parsing) while
        // preserving exact ISA execution, capability checks, and fault logging.
        sim.getState = () => null;
        sim.emit = () => {};
        sim._auditPipeline = () => [];
        sim._finishExecutionEvidence = () => {};
        sim._captureFaultRoute = () => { sim._faultRoute = { transfer: null }; };

        // Install the 3-instruction harness in private RAM at NS[3] words 1..3
        // (NS[3] C-list row 1 already holds the exact localized E-only GT for calculator.Pocket)
        const harness = buildCallerHarnessWords(idx);
        sim.memory[base.callerBase + 1] = harness[0];
        sim.memory[base.callerBase + 2] = harness[1];
        sim.memory[base.callerBase + 3] = harness[2];

        // Clear calculator.Pocket's CR5 workspace so each operation starts clean
        const heapBase = sim.cr[5].word1;
        for (let i = 0; i < base.pocketHeapWords; i++) {
            sim.memory[heapBase + base.pocketHeapStart + i] = 0;
        }

        sim.dr.fill(0);
        sim._writeDR(1, 0xdead);
        sim._writeDR(2, aWords[0] >>> 0);
        sim._writeDR(3, aWords[1] >>> 0);
        if (bWords) {
            sim._writeDR(4, bWords[0] >>> 0);
            sim._writeDR(5, bWords[1] >>> 0);
        }

        sim.pc = 0;
        sim.halted = false;
        sim.running = false;
        sim.faultLog = [];
        sim.stepCount = 0;
        sim.output = '';

        let steps = 0, calls = 0, returns = 0;
        const maxSteps = 500000;
        while (!sim.halted && steps < maxSteps) {
            const s = typeof sim._stepExecution === 'function' ? sim._stepExecution() : sim.step();
            steps++;
            if (s && s.instr) {
                if (s.instr.opcode === 2) calls++;
                if (s.instr.opcode === 3) returns++;
            }
            if (!(steps % 1024)) sim.output = '';
        }

        const fault = sim.faultLog && sim.faultLog.length ? sim.faultLog[0] : null;
        return {
            halted: sim.halted,
            status: sim.dr[1] >>> 0,
            statusText: STATUS_TEXT[sim.dr[1] >>> 0] || `Status ${sim.dr[1] >>> 0}`,
            dr: Array.from(sim.dr, v => v >>> 0),
            steps,
            calls,
            returns,
            fault,
            imageHash: base.imageHash,
            pocketSlot: base.pocketSlot
        };
    }

    async function runSimOp(methodName, aWords, bWords) {
        const res = await invokeNativeMethod(methodName, aWords, bWords);
        if (res.fault) {
            return {
                ok: false,
                method: methodName,
                fault: res.fault.type || res.fault.message || 'Hard Fault',
                status: res.status,
                statusText: `FAULT: ${res.fault.type || res.fault.message || 'Hard Fault'}`,
                steps: res.steps,
                calls: res.calls,
                returns: res.returns,
                imageHash: res.imageHash,
                pocketSlot: res.pocketSlot
            };
        }
        if (!res.halted) {
            return {
                ok: false,
                method: methodName,
                fault: 'Step watchdog exceeded',
                status: res.status,
                statusText: 'Watchdog timeout',
                steps: res.steps,
                calls: res.calls,
                returns: res.returns,
                imageHash: res.imageHash,
                pocketSlot: res.pocketSlot
            };
        }
        if (res.status !== 0) {
            return {
                ok: false,
                method: methodName,
                status: res.status,
                statusText: res.statusText,
                steps: res.steps,
                calls: res.calls,
                returns: res.returns,
                imageHash: res.imageHash,
                pocketSlot: res.pocketSlot
            };
        }
        const resultWords = [res.dr[2], res.dr[3]];
        const decoded = decodeDecimal10(resultWords[0], resultWords[1]);
        if (!decoded.ok) {
            return {
                ok: false,
                method: methodName,
                fault: decoded.error,
                status: res.status,
                statusText: decoded.error,
                resultWords,
                steps: res.steps,
                calls: res.calls,
                returns: res.returns,
                imageHash: res.imageHash,
                pocketSlot: res.pocketSlot
            };
        }

        // Also run native calculator.Pocket.Display (method 5) on the returned Decimal10 words
        let displayText = decoded.text;
        let displaySteps = 0;
        let displaySource = 'Decimal10';
        try {
            const disp = await invokeNativeMethod('Display', resultWords, null);
            if (!disp.fault && disp.halted && disp.status === 0) {
                const txt = decodeDisplayText(disp.dr);
                if (txt.ok) {
                    displayText = txt.text;
                    displaySteps = disp.steps;
                    displaySource = 'Pocket.Display';
                }
            }
        } catch (_) {
            // Fall back to decoded Decimal10 if Display is unavailable in a given LUMP
        }

        return {
            ok: true,
            method: methodName,
            status: 0,
            statusText: 'OK',
            resultWords,
            decoded,
            displayText,
            displaySource,
            steps: res.steps,
            displaySteps,
            calls: res.calls,
            returns: res.returns,
            imageHash: res.imageHash,
            pocketSlot: res.pocketSlot
        };
    }

    async function runSimSelfTest() {
        const vectors = [
            { label: '3 + 4', op: 'Add', a: '3', b: '4', expectStatus: 0, expectText: '7' },
            { label: '10 − 3', op: 'Subtract', a: '10', b: '3', expectStatus: 0, expectText: '7' },
            { label: '6 × 7', op: 'Multiply', a: '6', b: '7', expectStatus: 0, expectText: '42' },
            { label: '20 ÷ 4', op: 'Divide', a: '20', b: '4', expectStatus: 0, expectText: '5' },
            { label: 'CHS(42)', op: 'Negate', a: '42', b: null, expectStatus: 0, expectText: '-42' },
            { label: '1 ÷ 0', op: 'Divide', a: '1', b: '0', expectStatus: 3, expectText: null }
        ];
        const results = [];
        for (const v of vectors) {
            const aW = encodeDecimal10(v.a);
            const bW = v.b !== null ? encodeDecimal10(v.b) : null;
            const r = await runSimOp(v.op, aW, bW);
            const passed = v.expectStatus === 0
                ? (r.ok && r.status === 0 && (r.displayText === v.expectText || (r.decoded && r.decoded.text === v.expectText)))
                : (!r.ok && !r.fault && r.status === v.expectStatus);
            results.push({ ...v, passed, result: r });
        }
        const passedCount = results.filter(x => x.passed).length;
        return {
            ok: passedCount === results.length,
            passed: passedCount,
            total: results.length,
            imageHash: cachedBaseline ? cachedBaseline.imageHash : null,
            results
        };
    }

    // ── Live Wukong A7 FPGA Status & Authorized Handoff ─────────────────────
    const KNOWN_POCKET_IMAGES = Object.freeze({
        'e2d0215076375933b00ecc1486cafaeeb1f7c13482c430c4aec5e6b1d59eb6d5': 'PocketFPGACompactCandidate',
        '6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55': 'PocketFPGACandidate'
    });

    function classifyLoadedImage(imageSha256, bridgeConnected, genesisState) {
        const sha = typeof imageSha256 === 'string' ? imageSha256.trim().toLowerCase() : '';
        const shortSha = sha ? sha.slice(0, 12) : null;
        if (!bridgeConnected) {
            return {
                match: 'unknown',
                label: null,
                shortSha: shortSha,
                expectedLabel: 'PocketFPGACompactCandidate',
                detail: 'Connect the bridge to check which image is loaded on the FPGA.'
            };
        }
        if (!sha) {
            return {
                match: 'unconfirmed',
                label: null,
                shortSha: null,
                expectedLabel: 'PocketFPGACompactCandidate',
                detail: 'Not loaded yet — click Load Pocket Image to install PocketFPGACompactCandidate onto your board via Genesis.'
            };
        }
        const knownName = KNOWN_POCKET_IMAGES[sha];
        if (knownName) {
            return {
                match: 'pocket',
                label: knownName,
                shortSha: shortSha,
                expectedLabel: knownName,
                detail: `${knownName} confirmed (${shortSha}\u2026)${genesisState && genesisState !== 'unconfirmed' ? ` \u00b7 Genesis ${genesisState}` : ''}.`
            };
        }
        return {
            match: 'other',
            label: `Unrecognized image (${shortSha}\u2026)`,
            shortSha: shortSha,
            expectedLabel: 'PocketFPGACompactCandidate',
            detail: `Loaded image (${shortSha}\u2026) is not a Pocket calculator image. Click Load Pocket Image to install PocketFPGACompactCandidate via Genesis.`
        };
    }

    function _ownerAuthHeaders() {
        if (root.BuildApprovalView && typeof root.BuildApprovalView._authHeaders === 'function') {
            try { return root.BuildApprovalView._authHeaders() || {}; } catch (_) {}
        }
        return {};
    }

    async function fetchFpgaStatus() {
        const [statusRes, logRes, reconnectRes] = await Promise.all([
            fetch('/hardware/wukong/status', { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
            fetch('/api/device/callhome-log?limit=8', { cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null),
            fetch('/api/bridge-pairing/reconnect', { cache: 'no-store', headers: _ownerAuthHeaders() })
                .then(r => r.ok ? r.json() : null)
                .catch(() => null)
        ]);
        const s = statusRes || {};
        const target = s.physical_target || {};
        const hc = s.hardware_controls || {};
        const entries = (logRes && Array.isArray(logRes.entries)) ? logRes.entries : [];
        const bridgeConnected = Boolean(s.bridge_connected);
        const live = Boolean(target.live && bridgeConnected);
        const genesisState = hc.state || 'unconfirmed';
        const imageSha256 = hc.image_sha256 || null;
        const hardFault = Boolean(hc.hard_fault);
        const interruptedUpload = Boolean(hc.interrupted_upload);
        const imageCheck = classifyLoadedImage(imageSha256, bridgeConnected, genesisState);
        const pendingReconnects = (reconnectRes && Array.isArray(reconnectRes.requests))
            ? reconnectRes.requests.filter(r => r && r.request_id && r.device_uid)
            : [];
        const connectionReady = Boolean(
            bridgeConnected && live && imageCheck.match === 'pocket' && !hardFault && !interruptedUpload
        );
        return {
            reachable: !!statusRes,
            bridgeConnected,
            live,
            deviceUid: target.device_uid || null,
            sessionId: target.session_id || null,
            genesisMode: hc.mode || 'legacy',
            genesisState,
            imageSha256,
            imageCheck,
            hardFault,
            interruptedUpload,
            restartAvailable: Boolean(hc.restart_available),
            haltState: s.halt && s.halt.state ? s.halt.state : 'unknown',
            pendingReconnects,
            connectionReady,
            checkedAt: Date.now(),
            recentEntries: entries.slice(0, 6)
        };
    }

    async function installGenesisPocketImage(target) {
        if (!target || !target.deviceUid || !target.sessionId) {
            throw new Error('No live board session selected. Refresh status and try again.');
        }
        const res = await fetch('/api/hp35/genesis-pocket-install', {
            method: 'POST',
            headers: { ..._ownerAuthHeaders(), 'Content-Type': 'application/json' },
            body: JSON.stringify({
                genesis_approved: true,
                target_device_uid: target.deviceUid,
                target_session_id: target.sessionId
            })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
            throw new Error(data.error || `Genesis Pocket install failed (HTTP ${res.status}).`);
        }
        return data;
    }

    async function startGenesisPocketImage(target) {
        if (!target || !target.deviceUid || !target.sessionId) {
            throw new Error('No live board session selected.');
        }
        const res = await fetch('/api/namespace-image/genesis-start', {
            method: 'POST',
            headers: { ..._ownerAuthHeaders(), 'Content-Type': 'application/json' },
            body: JSON.stringify({
                genesis_approved: true,
                target_device_uid: target.deviceUid,
                target_session_id: target.sessionId
            })
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.ok) {
            throw new Error(data.error || `Genesis START failed (HTTP ${res.status}).`);
        }
        return data;
    }

    async function approveWaitingReconnect(row) {
        if (!row || !row.request_id || !row.device_uid) {
            throw new Error('No waiting bridge selected.');
        }
        const res = await fetch('/api/bridge-pairing/reconnect', {
            method: 'POST',
            headers: { ..._ownerAuthHeaders(), 'Content-Type': 'application/json' },
            body: JSON.stringify(row)
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
            throw new Error(data.error || `Reconnect failed (HTTP ${res.status}).`);
        }
        return data;
    }

    function openFpgaTestingPanel() {
        if (typeof root.switchView === 'function') {
            try { root.switchView('builder'); } catch (_) {}
        }
        if (typeof root.switchBuilderViewTab === 'function') {
            try { root.switchBuilderViewTab('testing'); return; } catch (_) {}
        }
        const testingTab = typeof document !== 'undefined'
            ? document.querySelector('#builderViewTab-testing, [data-builder-tab="testing"], #builderTabTesting')
            : null;
        if (testingTab && typeof testingTab.click === 'function') {
            testingTab.click();
        }
    }

    function openPocketImageLoader() {
        if (typeof root.switchView === 'function') {
            try { root.switchView('builder'); } catch (_) {}
        }
        if (typeof root.switchBuilderViewTab === 'function') {
            try { root.switchBuilderViewTab('build'); } catch (_) {}
        } else {
            const buildTab = typeof document !== 'undefined'
                ? document.querySelector('#builderViewTab-build, [data-builder-tab="build"]')
                : null;
            if (buildTab && typeof buildTab.click === 'function') {
                buildTab.click();
            }
        }
        if (root.BuildApprovalView && typeof root.BuildApprovalView.preselectNamespaceByName === 'function') {
            try {
                root.BuildApprovalView.preselectNamespaceByName(['PocketFPGACompactCandidate', 'PocketLab'], ' for HP-35');
            } catch (_) {}
        }
    }

    function openBridgeSetup() {
        if (typeof root.switchView === 'function') {
            try { root.switchView('builder'); } catch (_) {}
        }
        if (typeof root.switchBuilderViewTab === 'function') {
            try { root.switchBuilderViewTab('build'); } catch (_) {}
        }
        if (root.BuildApprovalView && typeof root.BuildApprovalView.openBridgePairing === 'function') {
            root.BuildApprovalView.openBridgePairing();
        }
    }

    root.HP35PocketBridge = Object.freeze({
        POCKET_DESIGN_ID,
        KNOWN_POCKET_IMAGES,
        METHOD_INDEX,
        STATUS_TEXT,
        encodeDecimal10,
        decodeDecimal10,
        decodeDisplayText,
        hex32,
        classifyLoadedImage,
        ensurePocketBaseline,
        runSimOp,
        runSimSelfTest,
        fetchFpgaStatus,
        installGenesisPocketImage,
        startGenesisPocketImage,
        approveWaitingReconnect,
        openFpgaTestingPanel,
        openPocketImageLoader,
        openBridgeSetup
    });
})(typeof window !== 'undefined' ? window : globalThis);
