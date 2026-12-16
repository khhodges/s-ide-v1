const HP35_UNSUPPORTED_POCKET_OPS = new Set([
    '\u221ax', 'e\u02e3', 'log', 'ln', 'ARC', 'sin', 'cos', 'tan', 'y\u02e3', 'EEX', '\u03c0'
]);

const HP35_MODE_STORAGE_KEY = 'cm-hp35-execution-target';

function hp35LoadPreferredMode() {
    try {
        const mode = window.localStorage.getItem(HP35_MODE_STORAGE_KEY);
        return ['simulator', 'fpga', 'js'].includes(mode) ? mode : 'simulator';
    } catch (_) {
        return 'simulator';
    }
}

const hp35State = {
    mode: hp35LoadPreferredMode(), // 'simulator' | 'fpga' | 'js'
    stack: [0, 0, 0, 0],
    nativeStack: [null, null, null, null], // [hi, lo] Decimal10 pairs in native modes
    memorySlot: 0,
    nativeMemorySlot: null,
    display: '0.',
    inputMode: false,
    hasDecimal: false,
    lastEntry: false,
    arcMode: false,
    busy: false,
    lastEvidence: null,
    lastSuite: null,
    fpgaStatus: null,
    trace: [],
    maxTrace: 50,
    rendered: false
};

function hp35EscHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => (
        { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
}

function hp35ZeroWords() {
    if (typeof window !== 'undefined' && window.HP35PocketBridge) {
        try { return window.HP35PocketBridge.encodeDecimal10('0'); } catch (_) {}
    }
    return [0x32000000, 0x00000000];
}

function hp35EnsureNativeWords(idx) {
    if (hp35State.nativeStack[idx]) return hp35State.nativeStack[idx];
    const v = hp35State.stack[idx];
    const str = (idx === 0 && hp35State.inputMode) ? hp35State.display : String(v || 0);
    if (typeof window !== 'undefined' && window.HP35PocketBridge) {
        try {
            const w = window.HP35PocketBridge.encodeDecimal10(str);
            hp35State.nativeStack[idx] = w;
            return w;
        } catch (_) {}
    }
    return hp35ZeroWords();
}

function hp35TraceLog(lambdaExpr, desc) {
    hp35State.trace.unshift({ lambda: lambdaExpr, desc: desc, time: Date.now() });
    if (hp35State.trace.length > hp35State.maxTrace) hp35State.trace.pop();
}

function hp35StackLift() {
    hp35State.stack[3] = hp35State.stack[2];
    hp35State.stack[2] = hp35State.stack[1];
    hp35State.stack[1] = hp35State.stack[0];
    hp35State.nativeStack[3] = hp35State.nativeStack[2];
    hp35State.nativeStack[2] = hp35State.nativeStack[1];
    hp35State.nativeStack[1] = hp35State.nativeStack[0];
}

function hp35StackDrop() {
    hp35State.stack[0] = hp35State.stack[1];
    hp35State.stack[1] = hp35State.stack[2];
    hp35State.stack[2] = hp35State.stack[3];
    hp35State.nativeStack[0] = hp35State.nativeStack[1];
    hp35State.nativeStack[1] = hp35State.nativeStack[2];
    hp35State.nativeStack[2] = hp35State.nativeStack[3];
}

function hp35SetMode(mode) {
    if (!['simulator', 'fpga', 'js'].includes(mode)) return;
    hp35State.mode = mode;
    try { window.localStorage.setItem(HP35_MODE_STORAGE_KEY, mode); } catch (_) {}
    hp35State.arcMode = false;
    if (window.MathSessionBridge && typeof window.MathSessionBridge.setMode === 'function') {
        const mapped = mode === 'simulator' ? 'sim' : mode;
        if (window.MathSessionBridge.getSnapshot().mode !== mapped) {
            window.MathSessionBridge.setMode(mapped);
        }
    }
    hp35TraceLog(
        `TARGET(${mode.toUpperCase()})`,
        mode === 'simulator'
            ? 'Switched to Simulator (Pocket): operations run natively on calculator.Pocket via ChurchSimulator'
            : mode === 'fpga'
                ? 'Switched to Wukong FPGA: checks live board status and verifies via calculator.Pocket'
                : 'Switched to JS Preview: full 35-key JavaScript scientific calculator'
    );
    if (mode === 'fpga') {
        hp35RefreshFpgaStatus();
        hp35StartFpgaPoll();
    } else {
        hp35StopFpgaPoll();
    }
    renderHP35Display();
}

let hp35FpgaPollTimer = null;
function hp35StartFpgaPoll() {
    hp35StopFpgaPoll();
    hp35FpgaPollTimer = setInterval(() => {
        if (hp35State.mode !== 'fpga') { hp35StopFpgaPoll(); return; }
        if (!hp35State.busy && !(hp35State.fpgaStatus && (hp35State.fpgaStatus.reconnecting || hp35State.fpgaStatus.installingPocket))) {
            hp35RefreshFpgaStatus(true);
        }
    }, 5000);
}
function hp35StopFpgaPoll() {
    if (hp35FpgaPollTimer) { clearInterval(hp35FpgaPollTimer); hp35FpgaPollTimer = null; }
}

async function hp35RefreshFpgaStatus(silent) {
    if (!window.HP35PocketBridge) return;
    if (!silent) {
        hp35State.fpgaStatus = { loading: true };
        renderHP35Display();
    }
    try {
        hp35State.fpgaStatus = await window.HP35PocketBridge.fetchFpgaStatus();
    } catch (e) {
        hp35State.fpgaStatus = { reachable: false, error: e.message || String(e) };
    }
    renderHP35Display();
}

async function hp35StartPocketImageOnFpga() {
    const bridge = window.HP35PocketBridge;
    if (!bridge || typeof bridge.startGenesisPocketImage !== 'function') return;
    const fp = hp35State.fpgaStatus && !hp35State.fpgaStatus.loading
        ? hp35State.fpgaStatus
        : await bridge.fetchFpgaStatus();
    if (!fp || !fp.bridgeConnected || !fp.deviceUid || !fp.sessionId) {
        hp35State.fpgaStatus = { ...(fp || {}), reconnectError: 'Board bridge is not connected.' };
        renderHP35Display();
        return;
    }
    hp35State.fpgaStatus = {
        ...fp,
        installingPocket: true,
        reconnectNote: `Sending Genesis START to Board ${fp.deviceUid}…`,
        reconnectError: ''
    };
    renderHP35Display();
    try {
        await bridge.startGenesisPocketImage({ deviceUid: fp.deviceUid, sessionId: fp.sessionId });
        const deadline = Date.now() + 20000;
        while (Date.now() < deadline) {
            await new Promise(r => setTimeout(r, 1000));
            const fresh = await bridge.fetchFpgaStatus();
            if (fresh && fresh.genesisState === 'running') {
                hp35State.fpgaStatus = {
                    ...fresh,
                    installingPocket: false,
                    reconnectNote: `PocketFPGACompactCandidate is running on Board ${fresh.deviceUid}.`,
                    reconnectError: ''
                };
                renderHP35Display();
                return;
            }
        }
        const finalSt = await bridge.fetchFpgaStatus();
        hp35State.fpgaStatus = { ...finalSt, installingPocket: false, reconnectNote: 'Genesis START sent. Click Refresh Status if still starting.' };
    } catch (e) {
        const latest = await bridge.fetchFpgaStatus().catch(() => hp35State.fpgaStatus || {});
        hp35State.fpgaStatus = { ...latest, installingPocket: false, reconnectNote: '', reconnectError: e.message || String(e) };
    }
    renderHP35Display();
}

async function hp35LoadPocketImageOnFpga() {
    const bridge = window.HP35PocketBridge;
    if (!bridge || typeof bridge.installGenesisPocketImage !== 'function') return;
    const fp = hp35State.fpgaStatus && !hp35State.fpgaStatus.loading
        ? hp35State.fpgaStatus
        : await bridge.fetchFpgaStatus();
    hp35State.fpgaStatus = fp;
    if (!fp || !fp.bridgeConnected || !fp.deviceUid || !fp.sessionId) {
        hp35State.fpgaStatus = { ...(fp || {}), reconnectError: 'Board bridge is not connected. Connect or reconnect the bridge first.' };
        renderHP35Display();
        return;
    }
    const ok = typeof window.confirm === 'function'
        ? window.confirm(`Install PocketFPGACompactCandidate onto Board ${fp.deviceUid} via Genesis?\n\nThis replaces board RAM (~25 seconds over UART) and starts the calculator image.`)
        : true;
    if (!ok) return;

    const target = { deviceUid: fp.deviceUid, sessionId: fp.sessionId };
    hp35State.fpgaStatus = {
        ...fp,
        installingPocket: true,
        reconnectNote: `Uploading 128 KiB PocketFPGACompactCandidate to Board ${fp.deviceUid} over UART (~25 seconds)…`,
        reconnectError: ''
    };
    renderHP35Display();

    try {
        await bridge.installGenesisPocketImage(target);
        let startSent = false;
        const deadline = Date.now() + 75000;
        while (Date.now() < deadline) {
            await new Promise(r => setTimeout(r, 1000));
            const fresh = await bridge.fetchFpgaStatus();
            if (!fresh || !fresh.bridgeConnected) {
                // Bridge pauses command polls for ~24s while streaming 128 KiB over 115200-baud UART.
                hp35State.fpgaStatus = {
                    ...(fresh || fp),
                    installingPocket: true,
                    reconnectNote: `Streaming 128 KiB over UART to Board ${fp.deviceUid} (bridge pauses polling during transfer — ~25s)…`,
                    reconnectError: ''
                };
                renderHP35Display();
                continue;
            }
            if (fresh.hardFault || fresh.interruptedUpload) {
                throw new Error(fresh.interruptedUpload
                    ? 'Genesis upload was interrupted before completion.'
                    : 'Board reported a Hard Fault while loading Pocket image.');
            }
            if (fresh.imageCheck && fresh.imageCheck.match === 'pocket' && fresh.genesisState === 'running') {
                hp35State.fpgaStatus = {
                    ...fresh,
                    installingPocket: false,
                    reconnectNote: `PocketFPGACompactCandidate is loaded and running on Board ${fresh.deviceUid}.`,
                    reconnectError: ''
                };
                renderHP35Display();
                return;
            }
            if (fresh.imageCheck && fresh.imageCheck.match === 'pocket' && fresh.genesisState === 'ready' && !startSent) {
                startSent = true;
                hp35State.fpgaStatus = {
                    ...fresh,
                    installingPocket: true,
                    reconnectNote: `Image confirmed READY on Board ${fresh.deviceUid} — sending Genesis START…`,
                    reconnectError: ''
                };
                renderHP35Display();
                await bridge.startGenesisPocketImage({ deviceUid: fresh.deviceUid, sessionId: fresh.sessionId });
                continue;
            }
            hp35State.fpgaStatus = {
                ...fresh,
                installingPocket: true,
                reconnectNote: startSent
                    ? `Waiting for Board ${fresh.deviceUid} to confirm Genesis START…`
                    : `Uploading PocketFPGACompactCandidate to Board ${fresh.deviceUid} (Genesis ${fresh.genesisState})…`,
                reconnectError: ''
            };
            renderHP35Display();
        }
        const finalSt = await bridge.fetchFpgaStatus();
        hp35State.fpgaStatus = {
            ...finalSt,
            installingPocket: false,
            reconnectNote: finalSt.connectionReady ? `PocketFPGACompactCandidate confirmed on Board ${finalSt.deviceUid}.` : '',
            reconnectError: finalSt.connectionReady ? '' : 'Timed out waiting for Genesis READY/START confirmation. Click Refresh Status to check the board.'
        };
    } catch (e) {
        const latest = await bridge.fetchFpgaStatus().catch(() => hp35State.fpgaStatus || {});
        hp35State.fpgaStatus = {
            ...latest,
            installingPocket: false,
            reconnectNote: '',
            reconnectError: e.message || String(e)
        };
    }
    renderHP35Display();
}

async function hp35ReconnectWaitingBridge(idx) {
    const bridge = window.HP35PocketBridge;
    const fp = hp35State.fpgaStatus;
    const list = (fp && Array.isArray(fp.pendingReconnects)) ? fp.pendingReconnects : [];
    const row = list[idx || 0];
    if (!bridge || typeof bridge.approveWaitingReconnect !== 'function' || !row) return;
    hp35State.fpgaStatus = { ...fp, reconnecting: true, reconnectNote: `Approving running bridge for ${row.device_uid}\u2026` };
    renderHP35Display();
    try {
        await bridge.approveWaitingReconnect(row);
        hp35TraceLog('BRIDGE_RECONNECT', `Approved running bridge for board ${row.device_uid}; waiting for next retry.`);
        hp35State.fpgaStatus = {
            ...fp,
            reconnecting: false,
            pendingReconnects: list.filter((_, i) => i !== (idx || 0)),
            reconnectNote: `Access restored for ${row.device_uid}. Leave PowerShell running \u2014 refreshing status shortly\u2026`
        };
        renderHP35Display();
        setTimeout(() => { if (hp35State.mode === 'fpga') hp35RefreshFpgaStatus(true); }, 2500);
    } catch (e) {
        const fresh = await bridge.fetchFpgaStatus().catch(() => null);
        if (fresh && fresh.bridgeConnected) {
            hp35State.fpgaStatus = fresh;
        } else {
            hp35State.fpgaStatus = {
                ...(fresh || fp),
                reconnecting: false,
                reconnectError: e.message || String(e)
            };
        }
        renderHP35Display();
    }
}

async function hp35RunPocketSuite() {
    if (!window.HP35PocketBridge || hp35State.busy) return;
    hp35State.busy = true;
    hp35State.lastSuite = { running: true };
    renderHP35Display();
    try {
        const suite = await window.HP35PocketBridge.runSimSelfTest();
        hp35State.lastSuite = suite;
        hp35TraceLog(
            `POCKET_SUITE(${suite.passed}/${suite.total})`,
            `Native calculator.Pocket suite: ${suite.passed}/${suite.total} passed` +
            (suite.imageHash ? ` · image ${suite.imageHash.slice(0, 12)}` : '')
        );
    } catch (e) {
        hp35State.lastSuite = { ok: false, error: e.message || String(e) };
        hp35TraceLog('POCKET_SUITE_ERR', `Suite error: ${e.message || e}`);
    } finally {
        hp35State.busy = false;
        renderHP35Display();
    }
}

function hp35UpdateDisplay(overrideText) {
    if (typeof overrideText === 'string') {
        hp35State.display = overrideText;
    } else if (hp35State.inputMode) {
        hp35State.display = hp35State.display;
    } else {
        const val = hp35State.stack[0];
        if (val === 0) {
            hp35State.display = '0.';
        } else if (Math.abs(val) >= 1e10 || (Math.abs(val) < 0.001 && val !== 0)) {
            hp35State.display = val.toExponential(9).replace('e+', ' ').replace('e-', ' -').replace('e', ' ');
        } else {
            let s = val.toPrecision(10);
            if (s.indexOf('.') === -1) s += '.';
            hp35State.display = s;
        }
    }
    renderHP35Display();
}

function hp35PressDigit(d) {
    if (hp35State.busy) return;
    if (!hp35State.inputMode) {
        if (hp35State.lastEntry) {
            hp35State.lastEntry = false;
        } else {
            hp35StackLift();
        }
        hp35State.display = '';
        hp35State.inputMode = true;
        hp35State.hasDecimal = false;
    }
    if (d === '.' && hp35State.hasDecimal) return;
    if (d === '.') hp35State.hasDecimal = true;
    hp35State.display += d;
    hp35State.stack[0] = parseFloat(hp35State.display) || 0;
    try {
        if (window.HP35PocketBridge) {
            hp35State.nativeStack[0] = window.HP35PocketBridge.encodeDecimal10(hp35State.display);
        }
    } catch (_) {
        hp35State.nativeStack[0] = null;
    }

    const churchDigit = d === '.' ? 'DECIMAL' : `SUCC^${d}(ZERO)`;
    hp35TraceLog(`DIGIT(${churchDigit})`, `Key: ${d} \u2192 display "${hp35State.display}"`);
    hp35UpdateDisplay();
}

function hp35PressEnter() {
    if (hp35State.busy) return;
    if (hp35State.mode !== 'js') {
        hp35EnsureNativeWords(0);
    }
    hp35State.inputMode = false;
    hp35StackLift();
    hp35State.lastEntry = true;
    hp35TraceLog('PUSH X \u2192 PAIR(X, PAIR(Y, PAIR(Z, T)))', `ENTER: X=${hp35State.stack[0]} pushed, stack lifted`);
    hp35UpdateDisplay();
}

async function hp35RunNativeOp(opSymbol, methodName, isUnary) {
    if (!window.HP35PocketBridge) {
        hp35TraceLog('ERR', 'HP35PocketBridge is not loaded.');
        renderHP35Display();
        return;
    }
    if (hp35State.busy) return;

    if (hp35State.mode === 'fpga') {
        const status = hp35State.fpgaStatus && !hp35State.fpgaStatus.loading
            ? hp35State.fpgaStatus
            : await window.HP35PocketBridge.fetchFpgaStatus();
        hp35State.fpgaStatus = status;
        if (!status || !status.bridgeConnected) {
            const hasWaiting = status && Array.isArray(status.pendingReconnects) && status.pendingReconnects.length > 0;
            const msg = hasWaiting
                ? `Bridge waiting for reconnect approval (${status.pendingReconnects[0].device_uid}). Click Reconnect Bridge above. No board command sent.`
                : 'Wukong FPGA offline \u2014 bridge not connected. Connect the bridge and verify the Pocket image first. No board command sent.';
            hp35State.lastEvidence = {
                target: 'fpga',
                ok: false,
                method: methodName,
                statusText: msg
            };
            hp35TraceLog(`FPGA_OFFLINE(${methodName})`, msg);
            renderHP35Display();
            return;
        }
        const imgCheck = status.imageCheck || (window.HP35PocketBridge.classifyLoadedImage
            ? window.HP35PocketBridge.classifyLoadedImage(status.imageSha256, status.bridgeConnected, status.genesisState)
            : { match: 'unconfirmed', detail: 'Loaded FPGA image could not be verified.' });
        if (imgCheck.match !== 'pocket') {
            const msg = `Image load check failed \u2014 ${imgCheck.detail} No board command sent.`;
            hp35State.lastEvidence = {
                target: 'fpga',
                ok: false,
                method: methodName,
                statusText: msg
            };
            hp35TraceLog(`FPGA_IMAGE_REQUIRED(${methodName})`, msg);
            renderHP35Display();
            return;
        }
        if (status.hardFault || status.interruptedUpload) {
            const msg = status.interruptedUpload
                ? 'Previous FPGA image upload was interrupted. Reload PocketFPGACompactCandidate in Builder \u2192 Testing first. No board command sent.'
                : 'FPGA reported a Hard Fault. Inspect or reload PocketFPGACompactCandidate in Builder \u2192 Testing first. No board command sent.';
            hp35State.lastEvidence = {
                target: 'fpga',
                ok: false,
                method: methodName,
                statusText: msg
            };
            hp35TraceLog(`FPGA_FAULT_BLOCK(${methodName})`, msg);
            renderHP35Display();
            return;
        }
    }

    hp35State.busy = true;
    hp35State.inputMode = false;
    renderHP35Display();

    try {
        let aWords, bWords;
        if (opSymbol === 'x\u00b2') {
            aWords = hp35EnsureNativeWords(0);
            bWords = aWords;
        } else if (opSymbol === '1/x') {
            aWords = window.HP35PocketBridge.encodeDecimal10('1');
            bWords = hp35EnsureNativeWords(0);
        } else if (isUnary) {
            aWords = hp35EnsureNativeWords(0);
            bWords = null;
        } else {
            aWords = hp35EnsureNativeWords(1); // Y
            bWords = hp35EnsureNativeWords(0); // X
        }

        const res = await window.HP35PocketBridge.runSimOp(methodName, aWords, bWords);
        hp35State.lastEvidence = {
            target: hp35State.mode,
            ...res,
            aWords,
            bWords
        };

        if (!res.ok) {
            hp35State.display = `ERR ${res.status}: ${res.statusText}`;
            hp35TraceLog(
                `CALL calculator.Pocket.${methodName} \u2192 DR1=${res.status}`,
                `${res.statusText} (${res.steps.toLocaleString()} steps · stack unchanged)`
            );
            renderHP35Display();
            return;
        }

        if (!isUnary && opSymbol !== 'x\u00b2' && opSymbol !== '1/x') {
            hp35StackDrop();
        }
        hp35State.stack[0] = res.decoded ? res.decoded.value : parseFloat(res.displayText) || 0;
        hp35State.nativeStack[0] = res.resultWords;
        hp35State.lastEntry = false;
        if (window.MathSessionBridge && typeof window.MathSessionBridge.syncHp35Heap === 'function') {
            window.MathSessionBridge.syncHp35Heap(hp35State.nativeStack, hp35State.nativeMemorySlot).catch(() => {});
        }

        const hexPair = `${window.HP35PocketBridge.hex32(res.resultWords[0])} ${window.HP35PocketBridge.hex32(res.resultWords[1])}`;
        hp35TraceLog(
            `CALL calculator.Pocket.${methodName} \u2192 "${res.displayText}"`,
            `DR1=0 OK · ${res.steps.toLocaleString()} steps` +
            (res.displaySteps ? ` (+${res.displaySteps.toLocaleString()} Display)` : '') +
            ` · Decimal10 [${hexPair}]`
        );
        hp35UpdateDisplay(res.displayText);
    } catch (e) {
        const errMsg = (e && e.message) ? String(e.message) : String(e);
        hp35State.lastEvidence = {
            target: hp35State.mode,
            ok: false,
            method: methodName,
            statusText: errMsg
        };
        hp35State.display = 'ERR';
        hp35TraceLog(`ERR(${methodName})`, errMsg);
        renderHP35Display();
    } finally {
        hp35State.busy = false;
        renderHP35Display();
    }
}

function hp35BinaryOp(name, fn, lambdaExpr) {
    hp35State.inputMode = false;
    const x = hp35State.stack[0];
    const y = hp35State.stack[1];
    const result = fn(y, x);
    if (!isFinite(result)) {
        hp35TraceLog(`${lambdaExpr}(${y}, ${x})`, `FAULT: ${name} \u2192 not finite`);
        return;
    }
    hp35StackDrop();
    hp35State.stack[0] = result;
    hp35State.nativeStack[0] = null;
    hp35TraceLog(`${lambdaExpr}(${y}, ${x}) = ${result}`, `${name}: ${y} ${name} ${x} = ${result}`);
    hp35UpdateDisplay();
}

function hp35UnaryOp(name, fn, lambdaExpr) {
    hp35State.inputMode = false;
    const x = hp35State.stack[0];
    const result = fn(x);
    if (!isFinite(result)) {
        hp35TraceLog(`${lambdaExpr}(${x})`, `FAULT: ${name} \u2192 not finite`);
        return;
    }
    hp35State.stack[0] = result;
    hp35State.nativeStack[0] = null;
    hp35TraceLog(`${lambdaExpr}(${x}) = ${result}`, `${name}: f(${x}) = ${result}`);
    hp35UpdateDisplay();
}

function hp35PressOp(op) {
    if (hp35State.busy) return;

    if (hp35State.mode !== 'js') {
        if (HP35_UNSUPPORTED_POCKET_OPS.has(op)) {
            hp35TraceLog(`UNSUPPORTED(${op})`, `"${op}" is not in calculator.Pocket v1 — switch to JS Preview for scientific functions.`);
            renderHP35Display();
            return;
        }
        switch (op) {
            case '+': hp35RunNativeOp('+', 'Add', false); return;
            case '-': hp35RunNativeOp('-', 'Subtract', false); return;
            case '\u00d7': hp35RunNativeOp('\u00d7', 'Multiply', false); return;
            case '\u00f7': hp35RunNativeOp('\u00f7', 'Divide', false); return;
            case 'x\u00b2': hp35RunNativeOp('x\u00b2', 'Multiply', true); return;
            case '1/x': hp35RunNativeOp('1/x', 'Divide', true); return;
            case 'CHS':
                if (hp35State.inputMode) {
                    hp35State.display = hp35State.display.startsWith('-')
                        ? hp35State.display.slice(1)
                        : '-' + hp35State.display;
                    hp35State.stack[0] = parseFloat(hp35State.display) || 0;
                    try { hp35State.nativeStack[0] = window.HP35PocketBridge.encodeDecimal10(hp35State.display); } catch (_) {}
                    hp35TraceLog('ENTRY_CHS', `Entry sign toggled \u2192 "${hp35State.display}"`);
                    hp35UpdateDisplay();
                } else {
                    hp35RunNativeOp('CHS', 'Negate', true);
                }
                return;
        }
    }

    switch (op) {
        case '+': hp35BinaryOp('+', (a, b) => a + b, 'CHURCH_ADD'); break;
        case '-': hp35BinaryOp('-', (a, b) => a - b, 'CHURCH_SUB'); break;
        case '\u00d7': hp35BinaryOp('\u00d7', (a, b) => a * b, 'CHURCH_MUL'); break;
        case '\u00f7': hp35BinaryOp('\u00f7', (a, b) => b === 0 ? Infinity : a / b, 'CHURCH_DIV'); break;
        case 'y\u02e3': hp35BinaryOp('y\u02e3', (a, b) => Math.pow(a, b), 'CHURCH_POW'); break;
        case '\u221ax': hp35UnaryOp('\u221ax', Math.sqrt, 'Y(\u03bbf.\u03bbg. IF(LEQ(MUL g g) x)(f(SUCC g))(PRED g)) 0'); break;
        case 'sin':
            if (hp35State.arcMode) {
                hp35UnaryOp('arcsin', Math.asin, 'ARC(SIN_TAYLOR)');
                hp35State.arcMode = false;
            } else {
                hp35UnaryOp('sin', Math.sin, 'SIN_TAYLOR(x - x\u00b3/3! + x\u2075/5! - ...)');
            }
            break;
        case 'cos':
            if (hp35State.arcMode) {
                hp35UnaryOp('arccos', Math.acos, 'ARC(COS_TAYLOR)');
                hp35State.arcMode = false;
            } else {
                hp35UnaryOp('cos', Math.cos, 'COS_TAYLOR(1 - x\u00b2/2! + x\u2074/4! - ...)');
            }
            break;
        case 'tan':
            if (hp35State.arcMode) {
                hp35UnaryOp('arctan', Math.atan, 'ARC(DIV(SIN,COS))');
                hp35State.arcMode = false;
            } else {
                hp35UnaryOp('tan', Math.tan, 'DIV(SIN_TAYLOR, COS_TAYLOR)');
            }
            break;
        case 'log': hp35UnaryOp('log\u2081\u2080', Math.log10, 'DIV(LN_SERIES(x), LN_SERIES(10))'); break;
        case 'ln': hp35UnaryOp('ln', Math.log, 'Y(\u03bbf.\u03bbx. LN_SERIES(x))'); break;
        case 'e\u02e3': hp35UnaryOp('e\u02e3', Math.exp, 'EXP_TAYLOR(1 + x + x\u00b2/2! + x\u00b3/3! + ...)'); break;
        case '1/x': hp35UnaryOp('1/x', x => x === 0 ? Infinity : 1 / x, 'CHURCH_DIV(SUCC ZERO, x)'); break;
        case 'x\u00b2': hp35UnaryOp('x\u00b2', x => x * x, 'CHURCH_MUL(x, x)'); break;
        case '\u03c0':
            hp35State.inputMode = false;
            hp35StackLift();
            hp35State.stack[0] = Math.PI;
            hp35State.nativeStack[0] = null;
            hp35TraceLog('CALL Constants(GT_PI) \u2192 DR0', `\u03c0 = ${Math.PI}`);
            hp35UpdateDisplay();
            break;
        case 'CHS':
            hp35State.stack[0] = -hp35State.stack[0];
            if (hp35State.inputMode && hp35State.display.startsWith('-')) {
                hp35State.display = hp35State.display.slice(1);
            } else if (hp35State.inputMode) {
                hp35State.display = '-' + hp35State.display;
            }
            hp35TraceLog('PAIR(NOT(FST sign), SND magnitude)', `CHS: ${-hp35State.stack[0]} \u2192 ${hp35State.stack[0]}`);
            hp35UpdateDisplay();
            break;
        case 'CLX':
            hp35State.stack[0] = 0;
            hp35State.nativeStack[0] = hp35ZeroWords();
            hp35State.display = '0.';
            hp35State.inputMode = false;
            hp35TraceLog('PAIR(ZERO, SND stack)', 'CLX: clear X register');
            hp35UpdateDisplay();
            break;
        case 'CLR':
            hp35State.stack = [0, 0, 0, 0];
            hp35State.nativeStack = [hp35ZeroWords(), hp35ZeroWords(), hp35ZeroWords(), hp35ZeroWords()];
            hp35State.display = '0.';
            hp35State.inputMode = false;
            hp35State.hasDecimal = false;
            hp35State.lastEntry = false;
            hp35State.lastEvidence = null;
            hp35TraceLog('FALSE \u2014 empty stack', 'CLR: clear all registers');
            hp35UpdateDisplay();
            break;
        case 'x\u21c4y': {
            const tmp = hp35State.stack[0];
            hp35State.stack[0] = hp35State.stack[1];
            hp35State.stack[1] = tmp;
            const nTmp = hp35State.nativeStack[0];
            hp35State.nativeStack[0] = hp35State.nativeStack[1];
            hp35State.nativeStack[1] = nTmp;
            hp35State.inputMode = false;
            hp35TraceLog('PAIR(FST(SND s))(PAIR(FST s)(SND(SND s)))', `SWAP: X=${hp35State.stack[0]}, Y=${hp35State.stack[1]}`);
            hp35UpdateDisplay();
            break;
        }
        case 'R\u2193': {
            const t0 = hp35State.stack[0];
            hp35State.stack[0] = hp35State.stack[1];
            hp35State.stack[1] = hp35State.stack[2];
            hp35State.stack[2] = hp35State.stack[3];
            hp35State.stack[3] = t0;
            const n0 = hp35State.nativeStack[0];
            hp35State.nativeStack[0] = hp35State.nativeStack[1];
            hp35State.nativeStack[1] = hp35State.nativeStack[2];
            hp35State.nativeStack[2] = hp35State.nativeStack[3];
            hp35State.nativeStack[3] = n0;
            hp35State.inputMode = false;
            hp35TraceLog('ROTATE_DOWN(stack)', `R\u2193: X=${hp35State.stack[0]} Y=${hp35State.stack[1]} Z=${hp35State.stack[2]} T=${hp35State.stack[3]}`);
            hp35UpdateDisplay();
            break;
        }
        case 'STO':
            hp35State.memorySlot = hp35State.stack[0];
            hp35State.nativeMemorySlot = hp35EnsureNativeWords(0);
            hp35TraceLog('SAVE(X, LocalData)', `STO: stored ${hp35State.stack[0]}`);
            renderHP35Display();
            break;
        case 'RCL':
            hp35State.inputMode = false;
            hp35StackLift();
            hp35State.stack[0] = hp35State.memorySlot || 0;
            hp35State.nativeStack[0] = hp35State.nativeMemorySlot || hp35ZeroWords();
            hp35TraceLog('LOAD(LocalData) \u2192 X', `RCL: recalled ${hp35State.stack[0]}`);
            hp35UpdateDisplay();
            break;
        case 'EEX':
            hp35State.inputMode = false;
            hp35TraceLog('MUL(x, POW(10, e))', 'EEX: enter exponent mode');
            break;
        case 'ARC':
            hp35State.arcMode = !hp35State.arcMode;
            hp35TraceLog('TOGGLE(arc_mode)', `ARC: ${hp35State.arcMode ? 'ON' : 'OFF'} \u2014 next trig uses inverse`);
            renderHP35Display();
            break;
    }
}

function renderHP35TargetPanel(container) {
    const panel = container.querySelector('#hp35TargetPanel');
    if (!panel) return;
    const mode = hp35State.mode;
    const bridge = window.HP35PocketBridge;

    panel.querySelectorAll('.hp35-mode-btn').forEach(btn => {
        const active = btn.dataset.mode === mode;
        btn.classList.toggle('active', active);
        btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    const statusEl = panel.querySelector('#hp35TargetStatus');
    if (!statusEl) return;

    if (mode === 'js') {
        statusEl.innerHTML = `<div class="hp35-ev-line" style="color:#9ca3af;">JavaScript scientific preview (all 35 keys active). Switch to <strong>Simulator (Pocket)</strong> or <strong>Wukong FPGA</strong> to execute on calculator.Pocket.</div>`;
        return;
    }

    if (mode === 'fpga') {
        const fp = hp35State.fpgaStatus;
        let fpgaHtml = '';
        if (!fp || fp.loading) {
            fpgaHtml = `<div class="hp35-ev-line" style="color:#f0c040;">Checking loaded image, bridge setup, and Wukong A7 FPGA connection…</div>`;
        } else {
            const imgCheck = fp.imageCheck || (bridge && bridge.classifyLoadedImage
                ? bridge.classifyLoadedImage(fp.imageSha256, fp.bridgeConnected, fp.genesisState)
                : { match: 'unknown', detail: 'Image status unavailable.' });
            const waiting = Array.isArray(fp.pendingReconnects) ? fp.pendingReconnects : [];
            const checkedStr = fp.checkedAt ? new Date(fp.checkedAt).toLocaleTimeString([], { hour12: false }) : '';

            // 1. Image Load (checked first)
            let imgDot = 'idle', imgTone = '#94a3b8', imgText = imgCheck.detail;
            if (imgCheck.match === 'pocket') {
                imgDot = 'ok'; imgTone = '#4ade80';
                imgText = `<strong>${hp35EscHtml(imgCheck.label)}</strong> loaded (${hp35EscHtml(imgCheck.shortSha)}…)`;
            } else if (imgCheck.match === 'other') {
                imgDot = 'warn'; imgTone = '#f59e0b';
                imgText = `<strong>Different image loaded</strong> (${hp35EscHtml(imgCheck.shortSha)}…) — click <strong>Load Pocket Image</strong> below to install <strong>PocketFPGACompactCandidate</strong> directly via Genesis.`;
            } else if (imgCheck.match === 'unconfirmed') {
                imgDot = 'warn'; imgTone = '#f59e0b';
                imgText = `<strong>Not loaded yet (no problem)</strong> — connecting the bridge never overwrites the board automatically. Click <strong>Load Pocket Image</strong> below to install <strong>PocketFPGACompactCandidate</strong> right here via Genesis.`;
            } else {
                imgDot = 'idle'; imgTone = '#94a3b8';
                imgText = `Cannot verify loaded image while bridge is offline.`;
            }

            // 2. Bridge & Board Setup
            let brDot = 'err', brTone = '#f59e0b', brText = '';
            if (fp.bridgeConnected && fp.live) {
                brDot = 'ok'; brTone = '#4ade80';
                brText = `<strong>Connected</strong> · Board ${hp35EscHtml(fp.deviceUid || 'unknown')} · Genesis ${hp35EscHtml(fp.genesisState)} · Halt: ${hp35EscHtml(fp.haltState)}`;
            } else if (fp.bridgeConnected) {
                brDot = 'warn'; brTone = '#f59e0b';
                brText = `<strong>Bridge connected</strong> (${hp35EscHtml(fp.deviceUid || 'unknown')}), waiting for live board response.`;
            } else if (waiting.length > 0) {
                brDot = 'warn'; brTone = '#f0c040';
                brText = `<strong>Waiting bridge detected</strong> for board ${hp35EscHtml(waiting[0].device_uid)} — click <strong>Reconnect Bridge</strong> below (no PowerShell restart needed).`;
            } else if (!fp.reachable) {
                brDot = 'err'; brTone = '#f87171';
                brText = `<strong>Server status unreachable</strong>${fp.error ? ` (${hp35EscHtml(fp.error)})` : ''}.`;
            } else {
                brDot = 'err'; brTone = '#f59e0b';
                brText = `<strong>Bridge offline</strong> — click <strong>Connect Bridge</strong> to pair or reconnect your Windows PowerShell bridge.`;
            }

            // 3. Working Connection Summary
            let connDot = 'idle', connTone = '#94a3b8', connText = '';
            if (fp.connectionReady) {
                connDot = 'ok'; connTone = '#4ade80';
                connText = `<strong>Working connection verified</strong> — bridge, board, and Pocket calculator image are ready.` +
                    (checkedStr ? ` <span style="color:#64748b;">(checked ${hp35EscHtml(checkedStr)})</span>` : '');
            } else if (fp.interruptedUpload) {
                connDot = 'err'; connTone = '#f87171';
                connText = `<strong>Interrupted upload</strong> — reload PocketFPGACompactCandidate in Builder → Testing.`;
            } else if (fp.hardFault) {
                connDot = 'err'; connTone = '#f87171';
                connText = `<strong>Board Hard Fault</strong> — inspect or reload image in Builder → Testing.`;
            } else if (fp.bridgeConnected) {
                connDot = 'warn'; connTone = '#f59e0b';
                connText = `<strong>Almost ready</strong> — your bridge is connected. Load <strong>PocketFPGACompactCandidate</strong> and all three dots will turn green.` +
                    (checkedStr ? ` <span style="color:#64748b;">(checked ${hp35EscHtml(checkedStr)})</span>` : '');
            } else {
                connDot = 'idle'; connTone = '#94a3b8';
                connText = `<strong>Not connected</strong> — no board command sent. Switch to Simulator (Pocket) to run locally.` +
                    (checkedStr ? ` <span style="color:#64748b;">(checked ${hp35EscHtml(checkedStr)})</span>` : '');
            }

            fpgaHtml = `<div class="hp35-check-list">` +
                `<div class="hp35-check-row"><span class="hp35-check-dot ${imgDot}" aria-hidden="true"></span><span class="hp35-check-label">1. Image load</span><span class="hp35-check-text" style="color:${imgTone};">${imgText}</span></div>` +
                `<div class="hp35-check-row"><span class="hp35-check-dot ${brDot}" aria-hidden="true"></span><span class="hp35-check-label">2. Bridge setup</span><span class="hp35-check-text" style="color:${brTone};">${brText}</span></div>` +
                `<div class="hp35-check-row"><span class="hp35-check-dot ${connDot}" aria-hidden="true"></span><span class="hp35-check-label">3. Connection</span><span class="hp35-check-text" style="color:${connTone};">${connText}</span></div>` +
                `</div>`;

            if (fp.reconnectNote) {
                fpgaHtml += `<div class="hp35-ev-sub" style="color:#4ade80;">${hp35EscHtml(fp.reconnectNote)}</div>`;
            }
            if (fp.reconnectError) {
                fpgaHtml += `<div class="hp35-ev-sub" style="color:#f87171;">${hp35EscHtml(fp.reconnectError)}</div>`;
            }
            if (waiting.length > 0 && !fp.bridgeConnected) {
                fpgaHtml += `<div class="hp35-ev-actions">` +
                    `<button type="button" class="hp35-ev-btn hp35-ev-btn-primary" onclick="hp35ReconnectWaitingBridge(0)"${fp.reconnecting ? ' disabled' : ''}>${fp.reconnecting ? 'Reconnecting…' : `Reconnect Bridge (${hp35EscHtml(waiting[0].device_uid)})`}</button>` +
                    `</div>`;
            }
        }
        if (hp35State.busy) {
            fpgaHtml += `<div class="hp35-ev-line" style="color:#f0c040;margin-top:6px;">Executing calculator.Pocket…</div>`;
        } else if (hp35State.lastEvidence && hp35State.lastEvidence.target === 'fpga') {
            const ev = hp35State.lastEvidence;
            if (ev.ok) {
                const hexPair = bridge && ev.resultWords
                    ? `${bridge.hex32(ev.resultWords[0])} ${bridge.hex32(ev.resultWords[1])}` : '';
                fpgaHtml += `<div class="hp35-ev-line" style="color:#4ade80;margin-top:6px;"><strong>CALL calculator.Pocket.${hp35EscHtml(ev.method)}</strong> → "${hp35EscHtml(ev.displayText)}" · DR1=0 (OK)</div>` +
                    `<div class="hp35-ev-sub">${ev.steps.toLocaleString()} steps` +
                    (ev.displaySteps ? ` + ${ev.displaySteps.toLocaleString()} Display` : '') +
                    ` · NS[${ev.pocketSlot}] · Decimal10 [${hexPair}]</div>`;
            } else {
                fpgaHtml += `<div class="hp35-ev-line" style="color:#f87171;margin-top:6px;"><strong>calculator.Pocket.${hp35EscHtml(ev.method || 'Op')}</strong> → ${hp35EscHtml(ev.statusText || 'Error')}</div>`;
            }
        }
        const needsPocketImage = Boolean(fp && fp.bridgeConnected && (!fp.imageCheck || fp.imageCheck.match !== 'pocket'));
        const readyToStart = Boolean(fp && fp.bridgeConnected && fp.imageCheck && fp.imageCheck.match === 'pocket' && fp.genesisState === 'ready');
        const installingPocket = Boolean(fp && fp.installingPocket);
        fpgaHtml += `<div class="hp35-ev-actions">` +
            (readyToStart && !installingPocket
                ? `<button type="button" class="hp35-ev-btn hp35-ev-btn-primary" onclick="hp35StartPocketImageOnFpga()">Start Pocket on FPGA</button>`
                : '') +
            (needsPocketImage || installingPocket
                ? `<button type="button" class="hp35-ev-btn hp35-ev-btn-primary" onclick="hp35LoadPocketImageOnFpga()"${installingPocket ? ' disabled' : ''}>${installingPocket ? 'Loading Pocket Image…' : 'Load Pocket Image'}</button>`
                : '') +
            `<button type="button" class="hp35-ev-btn" onclick="hp35RefreshFpgaStatus()">Refresh Status</button>` +
            `<button type="button" class="hp35-ev-btn" onclick="window.HP35PocketBridge && window.HP35PocketBridge.openBridgeSetup()">Connect Bridge</button>` +
            `<button type="button" class="hp35-ev-btn" onclick="window.HP35PocketBridge && window.HP35PocketBridge.openFpgaTestingPanel()">Open FPGA Testing</button>` +
            `<button type="button" class="hp35-ev-btn" onclick="hp35SetMode('simulator')">Switch to Simulator</button>` +
            `</div>`;
        statusEl.innerHTML = fpgaHtml;
        return;
    }

    // Simulator (Pocket) mode
    let html = '';
    if (hp35State.busy) {
        html += `<div class="hp35-ev-line" style="color:#f0c040;">Executing natively on ChurchSimulator (calculator.Pocket)…</div>`;
    } else if (hp35State.lastEvidence) {
        const ev = hp35State.lastEvidence;
        if (ev.ok) {
            const hexPair = bridge && ev.resultWords
                ? `${bridge.hex32(ev.resultWords[0])} ${bridge.hex32(ev.resultWords[1])}` : '';
            html += `<div class="hp35-ev-line" style="color:#4ade80;"><strong>CALL calculator.Pocket.${hp35EscHtml(ev.method)}</strong> → "${hp35EscHtml(ev.displayText)}" · DR1=0 (OK)</div>` +
                `<div class="hp35-ev-sub">${ev.steps.toLocaleString()} steps` +
                (ev.displaySteps ? ` + ${ev.displaySteps.toLocaleString()} Display` : '') +
                ` · NS[${ev.pocketSlot}] · Decimal10 [${hexPair}]</div>`;
        } else {
            html += `<div class="hp35-ev-line" style="color:#f87171;"><strong>calculator.Pocket.${hp35EscHtml(ev.method || 'Op')}</strong> → ${hp35EscHtml(ev.statusText || 'Error')}</div>`;
        }
    } else {
        html += `<div class="hp35-ev-line" style="color:#cbd5e1;"><strong>Simulator (Pocket)</strong> ready — press digits, ENTER, and +, −, ×, ÷, CHS, x², 1/x to run natively on calculator.Pocket.</div>`;
    }

    if (hp35State.lastSuite) {
        const st = hp35State.lastSuite;
        if (st.running) {
            html += `<div class="hp35-ev-sub" style="color:#f0c040;">Running 6-vector native Pocket test suite…</div>`;
        } else if (st.error) {
            html += `<div class="hp35-ev-sub" style="color:#f87171;">Suite error: ${hp35EscHtml(st.error)}</div>`;
        } else {
            const color = st.ok ? '#4ade80' : '#f87171';
            const badges = (st.results || []).map(r =>
                `<span class="hp35-suite-pill ${r.passed ? 'pass' : 'fail'}">${hp35EscHtml(r.label)} ${r.passed ? '✓' : '✗'}</span>`
            ).join(' ');
            html += `<div class="hp35-ev-sub" style="color:${color};margin-top:4px;"><strong>Pocket Suite: ${st.passed}/${st.total} ${st.ok ? 'PASS' : 'FAIL'}</strong> ${badges}</div>`;
        }
    }

    html += `<div class="hp35-ev-actions">` +
        `<button type="button" class="hp35-ev-btn" id="hp35RunSuiteBtn" onclick="hp35RunPocketSuite()"${hp35State.busy ? ' disabled' : ''}>Run Pocket Test Suite (6 vectors)</button>` +
        `</div>`;
    if (window.MathSessionBridge && typeof window.MathSessionBridge.getSnapshot === 'function') {
        const snap = window.MathSessionBridge.getSnapshot();
        const replVarNames = Object.keys(snap.replHeap || {});
        const replHeapStr = replVarNames.length
            ? replVarNames.map(k => `${k}=${snap.replHeap[k].text}`).join(', ')
            : 'empty';
        const hp35X = snap.hp35Heap ? snap.hp35Heap.x : hp35State.display;
        html += `<div class="hp35-ev-sub" id="hp35SessionStrip" style="margin-top:5px;color:#93c5fd;font-family:monospace;font-size:0.71rem;">` +
            `<span style="color:#ffd97d;">${hp35EscHtml(snap.activeThreadName)} · CHANGE ×${snap.changeCount}</span> · ` +
            `Parallel Heaps — <strong>HP35</strong> [X=${hp35EscHtml(String(hp35X))}] | <strong>REPL</strong> [${hp35EscHtml(replHeapStr)}]` +
            `</div>`;
    }
    statusEl.innerHTML = html;
}

function renderHP35Display() {
    const container = document.getElementById('hp35Container');
    if (!container) return;

    const displayEl = container.querySelector('.hp35-screen-value');
    if (displayEl) displayEl.textContent = hp35State.display;

    const arcIndicator = container.querySelector('.hp35-arc-indicator');
    if (arcIndicator) arcIndicator.style.visibility = hp35State.arcMode ? 'visible' : 'hidden';

    const modeBadge = container.querySelector('.hp35-mode-badge');
    if (modeBadge) {
        modeBadge.textContent = hp35State.mode === 'simulator' ? 'SIM · POCKET'
            : hp35State.mode === 'fpga' ? 'FPGA · POCKET' : 'JS';
    }

    // Dim/disable keys not in Pocket v1 when running in native Simulator or FPGA mode
    const nativeMode = hp35State.mode !== 'js';
    container.querySelectorAll('[data-pocket-unsupported="1"]').forEach(btn => {
        btn.disabled = nativeMode;
        btn.style.opacity = nativeMode ? '0.28' : '';
        btn.style.cursor = nativeMode ? 'not-allowed' : '';
    });

    renderHP35TargetPanel(container);

    const sidebar = document.getElementById('sidebarTraceContent');

    for (let i = 0; i < 4; i++) {
        const el = sidebar ? sidebar.querySelector(`.hp35-stack-reg[data-reg="${i}"]`) : null;
        if (el) {
            const labels = ['X', 'Y', 'Z', 'T'];
            const val = hp35State.stack[i];
            let valStr;
            if (i === 0 && hp35State.inputMode) {
                valStr = hp35State.display;
            } else if (Math.abs(val) >= 1e10 || (Math.abs(val) < 0.001 && val !== 0)) {
                valStr = val.toExponential(6);
            } else {
                valStr = val.toPrecision(10);
            }
            el.innerHTML = `<span class="hp35-reg-label">${labels[i]}:</span> <span class="hp35-reg-value">${valStr}</span>`;
        }
    }

    const traceEl = sidebar ? sidebar.querySelector('.hp35-trace-area') : null;
    if (traceEl) {
        let traceHtml = '';
        hp35State.trace.forEach((t, idx) => {
            traceHtml += `<div class="hp35-trace-entry ${idx === 0 ? 'hp35-trace-latest' : ''}">`;
            traceHtml += `<div class="hp35-trace-lambda">${hp35EscHtml(t.lambda)}</div>`;
            traceHtml += `<div class="hp35-trace-desc">${hp35EscHtml(t.desc)}</div>`;
            traceHtml += '</div>';
        });
        traceEl.innerHTML = traceHtml;
    }
}

function renderHP35Calculator() {
    const container = document.getElementById('hp35Container');
    if (!container) return;

    container.innerHTML = `
        <style>
            .hp35-target-panel{margin-bottom:6px;padding:6px 8px;border-radius:8px;background:#111827;border:1px solid rgba(240,192,64,0.28);font-size:0.74rem;}
            .hp35-mode-bar{display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-bottom:4px;}
            .hp35-mode-btn{padding:3px 8px;border-radius:5px;border:1px solid #334155;background:#1e293b;color:#cbd5e1;font-size:0.72rem;cursor:pointer;}
            .hp35-mode-btn.active{background:rgba(240,192,64,0.18);border-color:#f0c040;color:#fde68a;font-weight:600;}
            .hp35-ev-line{line-height:1.3;}
            .hp35-ev-sub{font-family:monospace;font-size:0.69rem;color:#94a3b8;margin-top:2px;word-break:break-word;}
            .hp35-ev-actions{display:flex;gap:5px;flex-wrap:wrap;margin-top:4px;}
            .hp35-ev-btn{padding:2px 7px;border-radius:4px;border:1px solid #475569;background:#1e293b;color:#e2e8f0;font-size:0.7rem;cursor:pointer;}
            .hp35-ev-btn:hover:not(:disabled){border-color:#f0c040;color:#fde68a;}
            .hp35-ev-btn-primary{border-color:#f0c040;background:rgba(240,192,64,0.18);color:#fde68a;font-weight:600;}
            .hp35-check-list{display:flex;flex-direction:column;gap:3px;margin:2px 0 4px;}
            .hp35-check-row{display:flex;align-items:baseline;gap:6px;line-height:1.3;font-size:0.72rem;}
            .hp35-check-dot{display:inline-block;width:7px;height:7px;border-radius:50%;flex:0 0 7px;transform:translateY(-1px);}
            .hp35-check-dot.ok{background:#4ade80;box-shadow:0 0 5px rgba(74,222,128,0.6);}
            .hp35-check-dot.warn{background:#f59e0b;}
            .hp35-check-dot.err{background:#f87171;}
            .hp35-check-dot.idle{background:#64748b;}
            .hp35-check-label{color:#cbd5e1;font-weight:600;min-width:86px;flex:0 0 86px;}
            .hp35-check-text{flex:1;word-break:break-word;}
            .hp35-suite-pill{display:inline-block;padding:1px 5px;border-radius:3px;font-size:0.66rem;margin:1px 2px;}
            .hp35-suite-pill.pass{background:rgba(34,197,94,0.15);color:#4ade80;border:1px solid rgba(34,197,94,0.35);}
            .hp35-suite-pill.fail{background:rgba(248,113,113,0.15);color:#f87171;border:1px solid rgba(248,113,113,0.35);}
            .hp35-mode-badge{font-size:0.64rem;padding:1px 5px;border-radius:3px;background:rgba(240,192,64,0.16);color:#f0c040;letter-spacing:0.04em;margin-left:auto;}
            #hp35Container .hp35-body{padding:12px 14px 14px;}
            #hp35Container .hp35-brand{padding:0 6px 6px;}
            #hp35Container .hp35-screen{padding:8px 12px 6px;margin-bottom:10px;min-height:38px;}
            #hp35Container .hp35-keys{gap:4px;}
            #hp35Container .hp35-key{padding:5px 2px;min-height:28px;font-size:0.76rem;}
        </style>
        <div class="hp35-tile-grid">
          <div class="hp35-tile-left">
            <div class="hp35-target-panel" id="hp35TargetPanel">
                <div class="hp35-mode-bar" role="group" aria-label="HP-35 Execution Target">
                    <button type="button" class="hp35-mode-btn" data-mode="simulator" onclick="hp35SetMode('simulator')">Simulator (Pocket)</button>
                    <button type="button" class="hp35-mode-btn" data-mode="fpga" onclick="hp35SetMode('fpga')">Wukong FPGA</button>
                    <button type="button" class="hp35-mode-btn" data-mode="js" onclick="hp35SetMode('js')">JS Preview</button>
                </div>
                <div id="hp35TargetStatus"></div>
            </div>
            <div class="hp35-tile hp35-tile-calc">
                <div class="hp35-body">
                    <div class="hp35-brand" style="display:flex;align-items:center;gap:6px;">
                        <span class="hp35-hp-logo">HEWLETT \u00b7 PACKARD</span>
                        <span class="hp35-model">35</span>
                        <span class="hp35-mode-badge">SIM · POCKET</span>
                    </div>
                    <div class="hp35-screen">
                        <div class="hp35-arc-indicator" style="visibility:hidden">ARC</div>
                        <div class="hp35-screen-value">${hp35State.display}</div>
                    </div>
                    <div class="hp35-keys">
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('x\u00b2')" data-tooltip="x\u00b2 \u2014 Square (native Pocket.Multiply): multiplies X by itself. Try: 5 x\u00b2 = 25">x\u00b2</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('\u221ax')" data-tooltip="\u221ax \u2014 Square Root (JS Preview only; not in Pocket v1)">\u221ax</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('e\u02e3')" data-tooltip="e\u02e3 \u2014 Exponential (JS Preview only; not in Pocket v1)">e\u02e3</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('log')" data-tooltip="LOG \u2014 Common Logarithm (JS Preview only; not in Pocket v1)">LOG</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('ln')" data-tooltip="LN \u2014 Natural Logarithm (JS Preview only; not in Pocket v1)">LN</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('ARC')" data-tooltip="ARC \u2014 Inverse trig (JS Preview only; not in Pocket v1)">ARC</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('sin')" data-tooltip="SIN \u2014 Sine (JS Preview only; not in Pocket v1)">SIN</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('cos')" data-tooltip="COS \u2014 Cosine (JS Preview only; not in Pocket v1)">COS</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('tan')" data-tooltip="TAN \u2014 Tangent (JS Preview only; not in Pocket v1)">TAN</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('1/x')" data-tooltip="1/x \u2014 Reciprocal (native Pocket.Divide): 1 divided by X. Try: 4 1/x = 0.25">1/x</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('x\u21c4y')" data-tooltip="x\u21c4y \u2014 Swap: exchanges X and Y registers">x\u21c4y</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('R\u2193')" data-tooltip="R\u2193 \u2014 Roll Down: rotates T\u2192Z\u2192Y\u2192X\u2192T">R\u2193</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('STO')" data-tooltip="STO \u2014 Store X to memory">STO</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('RCL')" data-tooltip="RCL \u2014 Recall stored value to X">RCL</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('y\u02e3')" data-tooltip="y\u02e3 \u2014 Power (JS Preview only; not in Pocket v1)">y\u02e3</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-enter" onclick="hp35PressEnter()" data-tooltip="ENTER \u2014 Push X onto the RPN stack. Try: 3 ENTER 4 +">ENTER \u2191</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('CHS')" data-tooltip="CHS \u2014 Change Sign (native Pocket.Negate). Try: 5 CHS = -5">CHS</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('EEX')" data-tooltip="EEX \u2014 Enter Exponent (JS Preview only; not in Pocket v1)">EEX</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('CLX')" data-tooltip="CLX \u2014 Clear X register">CLX</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('7')" data-tooltip="7 \u2014 Digit">7</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('8')" data-tooltip="8 \u2014 Digit">8</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('9')" data-tooltip="9 \u2014 Digit">9</button>
                            <button class="hp35-key hp35-key-op" onclick="hp35PressOp('+')" data-tooltip="+ \u2014 Add (native Pocket.Add). In RPN: 3 ENTER 4 + = 7">+</button>
                            <button class="hp35-key hp35-key-fn" data-pocket-unsupported="1" onclick="hp35PressOp('\u03c0')" data-tooltip="\u03c0 \u2014 Pi (JS Preview only; not in Pocket v1)">\u03c0</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('4')" data-tooltip="4 \u2014 Digit">4</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('5')" data-tooltip="5 \u2014 Digit">5</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('6')" data-tooltip="6 \u2014 Digit">6</button>
                            <button class="hp35-key hp35-key-op" onclick="hp35PressOp('-')" data-tooltip="\u2212 \u2014 Subtract (native Pocket.Subtract). In RPN: 10 ENTER 3 \u2212 = 7">\u2212</button>
                            <button class="hp35-key hp35-key-fn" onclick="hp35PressOp('CLR')" data-tooltip="CLR \u2014 Clear all registers">CLR</button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('1')" data-tooltip="1 \u2014 Digit">1</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('2')" data-tooltip="2 \u2014 Digit">2</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('3')" data-tooltip="3 \u2014 Digit">3</button>
                            <button class="hp35-key hp35-key-op" onclick="hp35PressOp('\u00d7')" data-tooltip="\u00d7 \u2014 Multiply (native Pocket.Multiply). In RPN: 6 ENTER 7 \u00d7 = 42">\u00d7</button>
                            <button class="hp35-key" style="visibility:hidden"></button>
                        </div>
                        <div class="hp35-key-row">
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('0')" data-tooltip="0 \u2014 Digit">0</button>
                            <button class="hp35-key hp35-key-digit" onclick="hp35PressDigit('.')" data-tooltip=". \u2014 Decimal Point">.</button>
                            <button class="hp35-key" style="visibility:hidden"></button>
                            <button class="hp35-key hp35-key-op" onclick="hp35PressOp('\u00f7')" data-tooltip="\u00f7 \u2014 Divide (native Pocket.Divide). In RPN: 20 ENTER 4 \u00f7 = 5">\u00f7</button>
                            <button class="hp35-key" style="visibility:hidden"></button>
                        </div>
                    </div>
                </div>
            </div>
          </div>
        </div>
    `;

    hp35State.rendered = true;
    hp35UpdateDisplay();
    if (hp35State.mode === 'fpga') {
        hp35RefreshFpgaStatus(true);
        hp35StartFpgaPoll();
    }
}
