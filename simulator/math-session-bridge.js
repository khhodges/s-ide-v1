// Shared Math Session Bridge — Two Parallel Church Machine Thread Sessions
// (HP35.Session & REPL.Session) with disjoint CR5 Heaps sharing calculator.Pocket.
// Switching between HP-35 and Pure Math REPL performs a real Thread session switch
// while preserving each session's private Decimal10 Heap state independently.
(function (root) {
    'use strict';

    // Disjoint CR5 Heap layout inside the PocketLab simulator memory:
    //   calculator.Pocket scratch sits at [pocketHeapStart .. pocketHeapStart + pocketHeapWords - 1].
    //   We place two non-overlapping private session heaps right after Pocket's scratch:
    //     - HP35.Session (Thread 1): 32 words (X, Y, Z, T, STO memory = 5 Decimal10 slots = 10 words + metadata)
    //     - REPL.Session (Thread 2): 64 words (ans + up to 24 named Decimal10 variables = 50 words + metadata)
    const HP35_HEAP_OFFSET_AFTER_SCRATCH = 16;
    const HP35_HEAP_WORDS = 32;
    const REPL_HEAP_OFFSET_AFTER_HP35 = 16;
    const REPL_HEAP_WORDS = 64;

    const HP35_SLOTS = ['x', 'y', 'z', 't', 'mem'];

    const state = {
        mode: 'sim',              // 'sim' | 'fpga' | 'js'
        activeSession: 'hp35',    // 'hp35' | 'repl'
        changeCount: 0,
        lastChangeNote: 'Booted into HP35.Session',
        listeners: [],
        // Live persistent simulator backing both session heaps (lazily booted)
        liveSim: null,
        baseInfo: null,
        hp35HeapAddr: 0,
        replHeapAddr: 0,
        // Variable directory for REPL.Session (maps variable name -> slot index 0..23 inside REPL private CR5 Heap)
        replVarSlots: {},
        replNextSlot: 1,          // slot 0 reserved for 'ans'
        replLastEvidence: null,
        fpgaStatus: null
    };

    function emit() {
        for (const fn of state.listeners) {
            try { fn(getSnapshot()); } catch (_) {}
        }
    }

    function subscribe(fn) {
        if (typeof fn === 'function') state.listeners.push(fn);
        return () => {
            const idx = state.listeners.indexOf(fn);
            if (idx >= 0) state.listeners.splice(idx, 1);
        };
    }

    function getBridge() {
        return root.HP35PocketBridge || null;
    }

    function getSimClass() {
        if (typeof ChurchSimulator === 'function') return ChurchSimulator;
        if (root && typeof root.ChurchSimulator === 'function') return root.ChurchSimulator;
        return null;
    }

    async function ensureLiveSessionSim() {
        if (state.liveSim && state.baseInfo) return state.liveSim;
        const bridge = getBridge();
        if (!bridge) throw new Error('HP35PocketBridge is not loaded.');
        const base = await bridge.ensurePocketBaseline(false);
        const SimClass = getSimClass();
        if (!SimClass) throw new Error('ChurchSimulator is not loaded.');

        const sim = SimClass.fromAscendingNamespaceImage(new Uint32Array(base.words), {
            word0: 0x02000001, word1: 0, word2: base.slotCount * 4 - 1, word3: 0, m: 1
        });
        sim.beginBoot({ clearNonBootThreads: true, freshThreadSlots: [] });
        for (let i = 0; i < 8 && !sim.bootComplete; i++) sim._bootStep();

        const cr5Base = sim.cr[5].word1 >>> 0;
        const scratchEnd = base.pocketHeapStart + base.pocketHeapWords;
        state.hp35HeapAddr = cr5Base + scratchEnd + HP35_HEAP_OFFSET_AFTER_SCRATCH;
        state.replHeapAddr = state.hp35HeapAddr + HP35_HEAP_WORDS + REPL_HEAP_OFFSET_AFTER_HP35;
        state.baseInfo = base;
        state.liveSim = sim;

        // Zero both private session heaps cleanly and seed zero Decimal10 values
        const zero = bridge.encodeDecimal10('0');
        for (let i = 0; i < HP35_HEAP_WORDS; i++) sim.memory[state.hp35HeapAddr + i] = 0;
        for (let i = 0; i < REPL_HEAP_WORDS; i++) sim.memory[state.replHeapAddr + i] = 0;
        for (let i = 0; i < HP35_SLOTS.length; i++) {
            sim.memory[state.hp35HeapAddr + i * 2] = zero[0] >>> 0;
            sim.memory[state.hp35HeapAddr + i * 2 + 1] = zero[1] >>> 0;
        }
        // Slot 0 of REPL heap = ans = 0
        sim.memory[state.replHeapAddr] = zero[0] >>> 0;
        sim.memory[state.replHeapAddr + 1] = zero[1] >>> 0;
        state.replVarSlots = { ans: 0 };
        state.replNextSlot = 1;

        // Attach this live booted simulator to the IDE's global `sim` so the top
        // Thread Strip, CR12/CR14 panels, and Dashboard reflect the live sessions.
        sim.simulationConfiguration = {
            profile: base.profile || 'ascending',
            designId: base.designId,
            imageHash: base.imageHash,
            slotCount: base.slotCount
        };
        applySessionToLiveSim();
        if (typeof root._attachMathSessionSimulator === 'function') {
            root._attachMathSessionSimulator(sim);
        }

        emit();
        return sim;
    }

    function applySessionToLiveSim() {
        const sim = state.liveSim;
        if (!sim || !state.baseInfo) return;
        const isHp35 = state.activeSession === 'hp35';
        const isRepl = state.activeSession === 'repl';
        if (sim.cr && sim.cr[5]) {
            if (isHp35) {
                sim.cr[5].word1 = state.hp35HeapAddr >>> 0;
                sim.cr[5].word2 = HP35_HEAP_WORDS;
            } else if (isRepl) {
                sim.cr[5].word1 = state.replHeapAddr >>> 0;
                sim.cr[5].word2 = REPL_HEAP_WORDS;
            }
        }
        if (typeof root.updateThreadControl === 'function') root.updateThreadControl();
        if (typeof root.updateDashboard === 'function') root.updateDashboard();
    }

    function threadDisplay() {
        if (!state.liveSim || !state.baseInfo) return null;
        const sim = state.liveSim;
        const pocketNs = sim.readNSEntry ? sim.readNSEntry(state.baseInfo.pocketSlot) : null;
        const pocketBase = pocketNs ? (pocketNs.word0_location >>> 0) : 0;
        const callerBase = state.baseInfo.callerBase >>> 0;
        const flags = sim.flags || { N: false, Z: false, C: false, V: false };
        const hp35X = readHp35HeapSummary().x || '0';
        const replSummary = readReplHeapSummary();
        const replAns = replSummary.ans ? replSummary.ans.text : '0';

        // Discover actual configured thread slots from NamespaceDesignV1 if available
        const docRows = (root.NamespaceDesignV1?.state?.document?.rows || []).filter(r => r && r.kind === 'thread');
        const bootSlot = (docRows[0] && docRows[0].slot) || 2;
        const t2Slot = (docRows[1] && docRows[1].slot) || 5;
        const t3Slot = (docRows[2] && docRows[2].slot) || 6;

        return {
            current: true,
            label: `Simulation · CHANGE ×${state.changeCount}`,
            rows: [
                {
                    slot: bootSlot,
                    name: 'Boot.Thread',
                    sessionKey: 'boot',
                    active: state.activeSession === 'boot',
                    lifecycleStatus: state.activeSession === 'boot' ? 'running' : 'ready',
                    runtimeUnavailable: false,
                    nia: 0,
                    physicalAddress: callerBase + 1,
                    gtPetName: 'example.PocketV1',
                    indicatorFlags: { ...flags }
                },
                {
                    slot: t2Slot,
                    name: `Thread.2 · HP-35 (X=${hp35X})`,
                    sessionKey: 'hp35',
                    active: state.activeSession === 'hp35',
                    lifecycleStatus: state.activeSession === 'hp35' ? 'running' : 'ready',
                    runtimeUnavailable: false,
                    nia: 1,
                    physicalAddress: pocketBase + 1,
                    gtPetName: 'calculator.Pocket',
                    indicatorFlags: { ...flags }
                },
                {
                    slot: t3Slot,
                    name: `Thread.3 · REPL (ans=${replAns})`,
                    sessionKey: 'repl',
                    active: state.activeSession === 'repl',
                    lifecycleStatus: state.activeSession === 'repl' ? 'running' : 'ready',
                    runtimeUnavailable: false,
                    nia: 1,
                    physicalAddress: pocketBase + 1,
                    gtPetName: 'calculator.Pocket',
                    indicatorFlags: { ...flags }
                }
            ]
        };
    }

    async function selectThreadFromStrip(row) {
        if (!row) return false;
        const rowName = String(row.name || '');
        let targetSession = row.sessionKey || null;
        if (!targetSession) {
            if (/Thread\.2|HP-35/i.test(rowName)) targetSession = 'hp35';
            else if (/Thread\.3|REPL/i.test(rowName)) targetSession = 'repl';
            else if (/Boot\.Thread/i.test(rowName)) targetSession = 'boot';
        }
        if (!targetSession) return false;

        await ensureLiveSessionSim();
        switchSession(targetSession);

        if (targetSession === 'hp35') {
            if (typeof root.switchView === 'function') root.switchView('repl');
            if (typeof root.switchMathMode === 'function') root.switchMathMode('hp35');
        } else if (targetSession === 'repl') {
            if (typeof root.switchView === 'function') root.switchView('repl');
            if (typeof root.switchMathMode === 'function') root.switchMathMode('interactive');
        } else if (targetSession === 'boot') {
            if (typeof root.switchView === 'function') root.switchView('dashboard');
        }
        return true;
    }

    // Write HP-35 stack [X, Y, Z, T] + memory into HP35.Session's private CR5 Heap
    async function syncHp35Heap(stackWords, memWords) {
        const bridge = getBridge();
        if (!bridge) return;
        const sim = await ensureLiveSessionSim();
        const zero = bridge.encodeDecimal10('0');
        for (let i = 0; i < 4; i++) {
            const pair = (stackWords && stackWords[i]) || zero;
            sim.memory[state.hp35HeapAddr + i * 2] = pair[0] >>> 0;
            sim.memory[state.hp35HeapAddr + i * 2 + 1] = pair[1] >>> 0;
        }
        const m = memWords || zero;
        sim.memory[state.hp35HeapAddr + 8] = m[0] >>> 0;
        sim.memory[state.hp35HeapAddr + 9] = m[1] >>> 0;
        emit();
    }

    function readHp35HeapSummary() {
        const bridge = getBridge();
        if (!state.liveSim || !bridge) return { x: '0', y: '0', z: '0', t: '0', mem: '0' };
        const out = {};
        for (let i = 0; i < HP35_SLOTS.length; i++) {
            const hi = state.liveSim.memory[state.hp35HeapAddr + i * 2] >>> 0;
            const lo = state.liveSim.memory[state.hp35HeapAddr + i * 2 + 1] >>> 0;
            const dec = bridge.decodeDecimal10(hi, lo);
            out[HP35_SLOTS[i]] = dec ? dec.text : '0';
        }
        return out;
    }

    function writeReplVarToHeap(name, words) {
        if (!state.liveSim) return;
        let slot = state.replVarSlots[name];
        if (slot === undefined) {
            if (state.replNextSlot >= 24) throw new Error('REPL.Session CR5 Heap variable table full (max 24 variables).');
            slot = state.replNextSlot++;
            state.replVarSlots[name] = slot;
        }
        state.liveSim.memory[state.replHeapAddr + slot * 2] = words[0] >>> 0;
        state.liveSim.memory[state.replHeapAddr + slot * 2 + 1] = words[1] >>> 0;
    }

    function readReplVarFromHeap(name) {
        if (!state.liveSim) return null;
        const slot = state.replVarSlots[name];
        if (slot === undefined) return null;
        return [
            state.liveSim.memory[state.replHeapAddr + slot * 2] >>> 0,
            state.liveSim.memory[state.replHeapAddr + slot * 2 + 1] >>> 0
        ];
    }

    function readReplHeapSummary() {
        const bridge = getBridge();
        if (!state.liveSim || !bridge) return {};
        const out = {};
        for (const [name, slot] of Object.entries(state.replVarSlots)) {
            const hi = state.liveSim.memory[state.replHeapAddr + slot * 2] >>> 0;
            const lo = state.liveSim.memory[state.replHeapAddr + slot * 2 + 1] >>> 0;
            const dec = bridge.decodeDecimal10(hi, lo);
            out[name] = {
                slot,
                addr: state.replHeapAddr + slot * 2,
                text: dec ? dec.text : '0',
                words: [hi, lo]
            };
        }
        return out;
    }

    function switchSession(targetSession) {
        const normalized = targetSession === 'boot' ? 'boot'
            : (targetSession === 'interactive' || targetSession === 'repl') ? 'repl' : 'hp35';
        if (state.activeSession !== normalized) {
            const labelOf = (k) => k === 'boot' ? 'Boot.Thread' : k === 'repl' ? 'REPL.Session' : 'HP35.Session';
            const prev = labelOf(state.activeSession);
            const next = labelOf(normalized);
            state.activeSession = normalized;
            state.changeCount++;
            state.lastChangeNote = `CHANGE #${state.changeCount}: ${prev} → ${next} (heaps isolated)`;
            applySessionToLiveSim();
            emit();
        } else if (state.liveSim) {
            applySessionToLiveSim();
        }
        return getSnapshot();
    }

    function setMode(mode) {
        const normalized = mode === 'simulator' ? 'sim' : mode;
        if (normalized !== 'sim' && normalized !== 'fpga' && normalized !== 'js') return;
        state.mode = normalized;
        if (typeof root.hp35State === 'object' && root.hp35State) {
            const hpMode = normalized === 'sim' ? 'simulator' : normalized;
            if (root.hp35State.mode !== hpMode) {
                root.hp35State.mode = hpMode;
                if (typeof root.renderHP35Display === 'function') root.renderHP35Display();
            }
        }
        if (normalized === 'fpga') {
            refreshFpgaStatus();
        }
        emit();
    }

    async function refreshFpgaStatus() {
        const bridge = getBridge();
        if (!bridge) return null;
        state.fpgaStatus = { loading: true };
        emit();
        const st = await bridge.fetchFpgaStatus();
        state.fpgaStatus = st;
        if (typeof root.hp35State === 'object' && root.hp35State) {
            root.hp35State.fpgaStatus = st;
            if (typeof root.renderHP35Display === 'function') root.renderHP35Display();
        }
        emit();
        return st;
    }

    function getSnapshot() {
        return {
            mode: state.mode,
            activeSession: state.activeSession,
            activeThreadName: state.activeSession === 'hp35' ? 'HP35.Session (Thread 1)' : 'REPL.Session (Thread 2)',
            changeCount: state.changeCount,
            lastChangeNote: state.lastChangeNote,
            hp35HeapAddr: state.hp35HeapAddr,
            replHeapAddr: state.replHeapAddr,
            hp35Heap: readHp35HeapSummary(),
            replHeap: readReplHeapSummary(),
            replLastEvidence: state.replLastEvidence,
            fpgaStatus: state.fpgaStatus,
            imageHash: state.baseInfo ? state.baseInfo.imageHash : null
        };
    }

    // ── Recursive-descent arithmetic parser for REPL native Pocket evaluation ──
    // Supports: numbers (including decimals), variables (from REPL.Session CR5 Heap),
    // parentheses, unary +/-, binary +, -, *, /.
    function tokenize(expr) {
        const tokens = [];
        let i = 0;
        while (i < expr.length) {
            const ch = expr[i];
            if (/\s/.test(ch)) { i++; continue; }
            if (/[0-9.]/.test(ch)) {
                let num = '';
                while (i < expr.length && /[0-9.]/.test(expr[i])) num += expr[i++];
                tokens.push({ type: 'num', value: num });
                continue;
            }
            if (/[a-zA-Z_]/.test(ch)) {
                let id = '';
                while (i < expr.length && /[a-zA-Z0-9_]/.test(expr[i])) id += expr[i++];
                tokens.push({ type: 'id', value: id });
                continue;
            }
            if ('+-*/()'.includes(ch)) {
                tokens.push({ type: 'op', value: ch });
                i++;
                continue;
            }
            if (ch === '\u00d7') { tokens.push({ type: 'op', value: '*' }); i++; continue; }
            if (ch === '\u00f7') { tokens.push({ type: 'op', value: '/' }); i++; continue; }
            if (ch === '\u2212') { tokens.push({ type: 'op', value: '-' }); i++; continue; }
            throw new Error(`Unsupported token "${ch}" in calculator.Pocket v1 — switch to JS Preview for extended syntax.`);
        }
        return tokens;
    }

    async function evalNativeExpression(expr) {
        const bridge = getBridge();
        if (!bridge) throw new Error('HP35PocketBridge is not loaded.');
        await ensureLiveSessionSim();

        const tokens = tokenize(expr);
        if (!tokens.length) throw new Error('Empty expression.');
        let pos = 0;
        const calls = [];
        let totalSteps = 0;

        const peek = () => tokens[pos] || null;
        const next = () => tokens[pos++] || null;

        async function runOp(method, aWords, bWords) {
            const res = await bridge.runSimOp(method, aWords, bWords);
            totalSteps += (res.steps || 0) + (res.displaySteps || 0);
            calls.push({ method, ok: res.ok, status: res.status, statusText: res.statusText, displayText: res.displayText, steps: res.steps });
            if (!res.ok) {
                throw new Error(`calculator.Pocket.${method} returned DR1=${res.status} (${res.statusText})`);
            }
            return res;
        }

        async function parsePrimary() {
            const tok = peek();
            if (!tok) throw new Error('Unexpected end of expression.');
            if (tok.type === 'op' && tok.value === '+') { next(); return parsePrimary(); }
            if (tok.type === 'op' && tok.value === '-') {
                next();
                const inner = await parsePrimary();
                const res = await runOp('Negate', inner.words, null);
                return { words: res.resultWords, text: res.displayText };
            }
            if (tok.type === 'op' && tok.value === '(') {
                next();
                const val = await parseAddSub();
                const close = next();
                if (!close || close.value !== ')') throw new Error('Missing closing parenthesis ")".');
                return val;
            }
            if (tok.type === 'num') {
                next();
                const words = bridge.encodeDecimal10(tok.value);
                const dec = bridge.decodeDecimal10(words[0], words[1]);
                return { words, text: dec ? dec.text : tok.value };
            }
            if (tok.type === 'id') {
                next();
                // Check if function call like sin(x), log(x), sqrt(x)
                if (peek() && peek().value === '(') {
                    throw new Error(`"${tok.value}(...)" is not in calculator.Pocket v1 — switch to JS Preview for scientific functions.`);
                }
                const stored = readReplVarFromHeap(tok.value);
                if (!stored) {
                    throw new Error(`Variable "${tok.value}" is not defined in REPL.Session CR5 Heap.`);
                }
                const dec = bridge.decodeDecimal10(stored[0], stored[1]);
                return { words: stored, text: dec ? dec.text : '0' };
            }
            throw new Error(`Unexpected token "${tok.value}".`);
        }

        async function parseMulDiv() {
            let left = await parsePrimary();
            while (peek() && peek().type === 'op' && (peek().value === '*' || peek().value === '/')) {
                const op = next().value;
                const right = await parsePrimary();
                const res = await runOp(op === '*' ? 'Multiply' : 'Divide', left.words, right.words);
                left = { words: res.resultWords, text: res.displayText };
            }
            return left;
        }

        async function parseAddSub() {
            let left = await parseMulDiv();
            while (peek() && peek().type === 'op' && (peek().value === '+' || peek().value === '-')) {
                const op = next().value;
                const right = await parseMulDiv();
                const res = await runOp(op === '+' ? 'Add' : 'Subtract', left.words, right.words);
                left = { words: res.resultWords, text: res.displayText };
            }
            return left;
        }

        const result = await parseAddSub();
        if (pos < tokens.length) {
            throw new Error(`Unexpected token "${tokens[pos].value}".`);
        }
        return { words: result.words, text: result.text, calls, totalSteps };
    }

    async function executeReplCommand(rawCommand) {
        const command = String(rawCommand || '').trim();
        if (!command) return null;
        switchSession('repl');

        const upper = command.toUpperCase();
        const bridge = getBridge();

        if (upper === 'VARS') {
            await ensureLiveSessionSim();
            const vars = readReplHeapSummary();
            const entries = Object.entries(vars).map(([k, v]) => `${k} = ${v.text} (CR5+0x${v.addr.toString(16)})`);
            return {
                type: 'info',
                text: entries.length
                    ? `REPL.Session private CR5 Heap variables:\n  ${entries.join('\n  ')}`
                    : 'No variables in REPL.Session CR5 Heap yet.'
            };
        }
        if (upper === 'RESET') {
            if (state.liveSim && bridge) {
                const zero = bridge.encodeDecimal10('0');
                for (let i = 0; i < REPL_HEAP_WORDS; i++) state.liveSim.memory[state.replHeapAddr + i] = 0;
                state.liveSim.memory[state.replHeapAddr] = zero[0] >>> 0;
                state.liveSim.memory[state.replHeapAddr + 1] = zero[1] >>> 0;
                state.replVarSlots = { ans: 0 };
                state.replNextSlot = 1;
                emit();
            }
            return { type: 'info', text: 'REPL.Session CR5 Heap cleared (HP35.Session Heap untouched).' };
        }
        if (upper === 'CLEAR' || upper === 'HELP' || upper === 'EXIT' || upper === 'QUIT') {
            return null; // let existing repl.js handle built-in UI commands
        }

        if (state.mode === 'fpga') {
            const st = state.fpgaStatus && !state.fpgaStatus.loading ? state.fpgaStatus : await refreshFpgaStatus();
            if (!st || !st.bridgeConnected) {
                state.replLastEvidence = {
                    ok: false,
                    target: 'fpga',
                    summary: 'Wukong FPGA offline — no board command sent. Connect board & bridge, or switch to Simulator (Pocket).'
                };
                emit();
                return {
                    type: 'error',
                    text: 'Wukong FPGA offline — bridge not connected. No board command sent and no simulated result substituted.'
                };
            }
        }

        try {
            let assignName = null;
            let expr = command;
            if (/^let\s+/i.test(command)) {
                const rest = command.replace(/^let\s+/i, '').trim();
                const eqIdx = rest.indexOf('=');
                if (eqIdx < 0) return { type: 'error', text: 'Syntax: let name = expression' };
                assignName = rest.slice(0, eqIdx).trim();
                expr = rest.slice(eqIdx + 1).trim();
                if (!/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(assignName)) {
                    return { type: 'error', text: `Invalid variable name: ${assignName}` };
                }
            }

            const evalRes = await evalNativeExpression(expr);
            if (assignName) writeReplVarToHeap(assignName, evalRes.words);
            writeReplVarToHeap('ans', evalRes.words);

            const hexPair = `${bridge.hex32(evalRes.words[0])} ${bridge.hex32(evalRes.words[1])}`;
            const methodChain = evalRes.calls.length
                ? evalRes.calls.map(c => `Pocket.${c.method}`).join(' → ')
                : 'Decimal10 literal';

            state.replLastEvidence = {
                ok: true,
                target: state.mode,
                session: 'REPL.Session',
                assignName,
                displayText: evalRes.text,
                hexPair,
                methodChain,
                totalSteps: evalRes.totalSteps,
                heapAddr: state.replHeapAddr + (assignName ? state.replVarSlots[assignName] * 2 : 0)
            };
            emit();

            const prefix = assignName ? `${assignName} = ` : '= ';
            return {
                type: 'result',
                text: `${prefix}${evalRes.text}   [REPL.Session · ${methodChain} · ${evalRes.totalSteps.toLocaleString()} steps · Decimal10 ${hexPair}]`,
                value: parseFloat(evalRes.text),
                variable: assignName,
                churchSteps: evalRes.calls.map(c =>
                    `CALL calculator.Pocket.${c.method} → "${c.displayText}" (DR1=${c.status} ${c.statusText}, ${(c.steps || 0).toLocaleString()} steps)`
                ),
                nativeEvidence: state.replLastEvidence
            };
        } catch (err) {
            state.replLastEvidence = {
                ok: false,
                target: state.mode,
                summary: err.message || String(err)
            };
            emit();
            return { type: 'error', text: err.message || String(err) };
        }
    }

    // Render the shared Target & Thread Session bar into the Pure Math REPL container
    function renderReplTargetPanel() {
        const container = document.getElementById('replTargetPanel');
        if (!container) return;
        const snap = getSnapshot();
        const isSim = snap.mode === 'sim';
        const isFpga = snap.mode === 'fpga';
        const isJs = snap.mode === 'js';

        const btnStyle = (active) =>
            `padding:0.24rem 0.6rem;font-size:0.74rem;font-weight:600;border-radius:5px;cursor:pointer;` +
            `border:1px solid ${active ? 'var(--church-gold, #f5b942)' : 'rgba(255,255,255,0.16)'};` +
            `background:${active ? 'rgba(245,185,66,0.18)' : 'rgba(255,255,255,0.04)'};` +
            `color:${active ? '#ffd97d' : '#b8c4d4'};`;

        const replVarNames = Object.keys(snap.replHeap || {});
        const replHeapStr = replVarNames.length
            ? replVarNames.map(k => `${k}=${snap.replHeap[k].text}`).join(', ')
            : 'empty';
        const hp35X = snap.hp35Heap ? snap.hp35Heap.x : '0';

        let detailHtml = '';
        if (isFpga) {
            const st = snap.fpgaStatus;
            if (!st || st.loading) {
                detailHtml = `<div style="color:#9ec5fe;">Checking Wukong A7 FPGA bridge status…</div>`;
            } else if (!st.bridgeConnected) {
                detailHtml = `<div style="color:#ffb74d;font-weight:600;">Wukong FPGA offline — bridge not connected. No board command sent.</div>`;
            } else {
                detailHtml = `<div style="color:#6ee7b7;font-weight:600;">Wukong FPGA connected (${st.boardName || 'Wukong A7'})</div>`;
            }
        } else if (isJs) {
            detailHtml = `<div style="color:#b8c4d4;">JS Preview — full symbolic math &amp; lambda calculus in browser JavaScript.</div>`;
        } else {
            const ev = snap.replLastEvidence;
            if (ev && ev.ok) {
                detailHtml =
                    `<div style="color:#6ee7b7;font-weight:600;">${ev.methodChain} → "${ev.displayText}" · DR1=0 (OK)</div>` +
                    `<div style="color:#94a3b8;font-family:monospace;font-size:0.7rem;">${ev.totalSteps.toLocaleString()} steps · CR5+0x${ev.heapAddr.toString(16)} · Decimal10 [${ev.hexPair}]</div>`;
            } else if (ev && !ev.ok) {
                detailHtml = `<div style="color:#f87171;">${ev.summary}</div>`;
            } else {
                detailHtml = `<div style="color:#94a3b8;">Type <code>let a = 10 + 5</code> or <code>a * 3</code> — runs natively on <b>calculator.Pocket</b> in <b>REPL.Session</b>'s private CR5 Heap.</div>`;
            }
        }

        container.innerHTML =
            `<div style="display:flex;align-items:center;gap:0.4rem;flex-wrap:wrap;margin-bottom:0.35rem;">` +
                `<button type="button" data-mode="sim" onclick="window.MathSessionBridge.setMode('sim')" style="${btnStyle(isSim)}">Simulator (Pocket)</button>` +
                `<button type="button" data-mode="fpga" onclick="window.MathSessionBridge.setMode('fpga')" style="${btnStyle(isFpga)}">Wukong FPGA</button>` +
                `<button type="button" data-mode="js" onclick="window.MathSessionBridge.setMode('js')" style="${btnStyle(isJs)}">JS Preview</button>` +
                `<span style="margin-left:auto;font-size:0.71rem;font-family:monospace;color:#ffd97d;background:rgba(245,185,66,0.12);border:1px solid rgba(245,185,66,0.3);border-radius:4px;padding:0.15rem 0.45rem;">` +
                    `${snap.activeThreadName} · CHANGE ×${snap.changeCount}` +
                `</span>` +
            `</div>` +
            `<div style="font-size:0.72rem;font-family:monospace;color:#93c5fd;margin-bottom:0.3rem;">` +
                `Parallel Heaps — <b>HP35.Session</b> [X=${hp35X}] &nbsp;|&nbsp; <b>REPL.Session</b> [${replHeapStr}]` +
            `</div>` +
            `<div id="replTargetStatus" style="font-size:0.74rem;line-height:1.4;">${detailHtml}</div>`;
    }

    subscribe(() => {
        renderReplTargetPanel();
    });

    root.MathSessionBridge = {
        ensureLiveSessionSim,
        syncHp35Heap,
        switchSession,
        selectThreadFromStrip,
        threadDisplay,
        setMode,
        refreshFpgaStatus,
        executeReplCommand,
        renderReplTargetPanel,
        getSnapshot,
        subscribe
    };
})(typeof window !== 'undefined' ? window : globalThis);
