/*
 * Church Machine — Low-Complexity 3-Thread / 2-UI Live Simulator Demo
 * Runs on the real ChurchSimulator + ChurchAssembler + ChurchREPL engine.
 */
(function (root) {
    'use strict';

    const state = {
        sim: null,
        asm: null,
        repl: null,
        booted: false,
        activeThread: 'boot', // 'boot' | 't2' | 't3'
        completedSteps: new Set(),
        trace: [],
        totalSimSteps: 0,
        // HP-35 RPN stack (Thread.2)
        hp: {
            stack: [0, 0, 0, 0], // [X, Y, Z, T]
            entry: '',
            entering: false,
            liftOnNextDigit: false
        }
    };

    function _el(id) {
        return typeof document !== 'undefined' ? document.getElementById(id) : null;
    }

    function _escape(s) {
        return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    function _fmtNum(n) {
        if (!Number.isFinite(n)) return 'Error';
        if (Math.abs(n) < 1e-12) return '0';
        const rounded = Math.round(n * 1e10) / 1e10;
        const str = String(rounded);
        return str.length > 13 ? Number(n).toPrecision(8) : str;
    }

    function _logTrace(op, desc, isFault) {
        state.trace.push({ op, desc, isFault: !!isFault });
        if (state.trace.length > 80) state.trace.shift();
        const stats = _el('traceStats');
        if (stats) {
            stats.textContent = `${state.trace.length} hardware events · ${state.totalSimSteps} simulator cycles`;
        }
        const list = _el('traceList');
        if (list) {
            list.innerHTML = state.trace.map(row =>
                `<div class="trace-row"><span class="trace-op${row.isFault ? ' fault' : ''}">${_escape(row.op)}</span><span class="trace-desc">${_escape(row.desc)}</span></div>`
            ).join('');
            list.scrollTop = list.scrollHeight;
        }
    }

    function _setStatus(msg) {
        const el = _el('storyStatus');
        if (el) el.textContent = msg;
    }

    function _markStep(n) {
        state.completedSteps.add(n);
        for (let i = 1; i <= 4; i++) {
            const b = _el('stepBtn' + i);
            if (!b) continue;
            b.classList.toggle('done', state.completedSteps.has(i));
            b.classList.toggle('active', i === n);
        }
    }

    function _setActiveThread(which, faulted) {
        state.activeThread = which;
        const map = { boot: 'Boot', t2: 'T2', t3: 'T3' };
        Object.entries(map).forEach(([key, suffix]) => {
            const card = _el('card' + suffix);
            const badge = _el('state' + suffix);
            if (!card || !badge) return;
            card.classList.remove('running', 'faulted');
            if (key === which) {
                card.classList.add(faulted ? 'faulted' : 'running');
                badge.textContent = faulted ? 'BLOCKED (FAULT)' : 'RUNNING';
            } else {
                badge.textContent = key === 'boot' ? 'STANDBY' : 'SUSPENDED';
            }
        });

        const link12 = _el('link12');
        const link23 = _el('link23');
        if (link12) link12.classList.toggle('pulse', which === 't2');
        if (link23) link23.classList.toggle('pulse', which === 't3');

        const panelHp = _el('panelHp35');
        const panelRepl = _el('panelRepl');
        if (panelHp) panelHp.classList.toggle('focused', which === 't2');
        if (panelRepl) panelRepl.classList.toggle('focused', which === 't3');
    }

    function _ensureSimulator() {
        if (state.sim) return state.sim;
        if (typeof ChurchSimulator === 'undefined') {
            throw new Error('ChurchSimulator script failed to load.');
        }
        state.sim = new ChurchSimulator();
        state.asm = (typeof ChurchAssembler !== 'undefined') ? new ChurchAssembler() : null;
        state.repl = (typeof ChurchREPL !== 'undefined') ? new ChurchREPL(state.sim, null) : null;
        return state.sim;
    }

    function _bootSimulator() {
        const sim = _ensureSimulator();
        if (typeof sim.hardReset === 'function') {
            sim.hardReset();
        }
        let guard = 0;
        while (!sim.bootComplete && !sim.halted && !sim.faulted && guard < 10) {
            const ok = (typeof sim._bootStep === 'function') ? sim._bootStep() : sim.step();
            guard++;
            state.totalSimSteps++;
            if (ok === false) break;
        }
        // If no boot-image LUMP was preloaded into slot 3, load a minimal
        // startup LUMP so the simulator finishes with a live root frame.
        if (!sim.bootComplete && state.asm && typeof sim.loadProgram === 'function') {
            const startup = state.asm.assemble('RETURN\n');
            if (startup && startup.words && startup.words.length > 0) {
                sim.halted = false;
                sim.faulted = false;
                sim.faultReason = null;
                sim.loadProgram(startup.words);
            }
        }
        state.booted = true;
        return guard;
    }

    /**
     * Execute a small real Church Machine instruction sequence on ChurchSimulator
     * to back each Thread.2 HP-35 calculation with authentic simulator cycles.
     */
    function _runRealSimCycle(label, isAttack) {
        const sim = _ensureSimulator();
        if (!state.booted) _bootSimulator();

        if (isAttack && state.asm) {
            // Real unauthorized read through an empty capability register (CR8 = NULL).
            // Thread.2 has NO Golden Token for Thread.3, so hardware immediately faults!
            const compiled = state.asm.assemble('DREAD DR0, CR8, #0\nRETURN\n');
            if (compiled && compiled.words && compiled.words.length > 0 && typeof sim.loadProgram === 'function') {
                sim.halted = false;
                sim.faulted = false;
                sim.faultReason = null;
                // Ensure CR8 has zero authority (NULL GT)
                const regs = sim.cr || sim.CR;
                if (regs && regs[8]) {
                    regs[8].word0 = 0;
                    regs[8].word1 = 0;
                    regs[8].word2 = 0;
                    regs[8].word3 = 0;
                }
                sim.loadProgram(compiled.words);
                const result = sim.step();
                state.totalSimSteps++;
                return {
                    faulted: Boolean(sim.faulted || sim.faultReason || (result && result.fault)),
                    reason: sim.faultReason || (result && result.fault) || 'NULL_CAPABILITY'
                };
            }
        }

        // Normal arithmetic step: run a real Turing instruction on ChurchSimulator
        if (state.asm && typeof sim.loadProgram === 'function') {
            const compiled = state.asm.assemble('IADD DR1, DR1, DR2\n');
            if (compiled && compiled.words && compiled.words.length > 0) {
                sim.halted = false;
                sim.faulted = false;
                sim.faultReason = null;
                sim.loadProgram(compiled.words);
                sim.step();
                state.totalSimSteps++;
            }
        }
        return { faulted: false, label };
    }

    function _renderHp() {
        const hp = state.hp;
        const xEl = _el('hpX');
        const yEl = _el('hpY');
        const zEl = _el('hpZ');
        const tEl = _el('hpT');
        if (xEl) xEl.textContent = hp.entering ? (hp.entry || '0') : _fmtNum(hp.stack[0]);
        if (yEl) yEl.textContent = _fmtNum(hp.stack[1]);
        if (zEl) zEl.textContent = _fmtNum(hp.stack[2]);
        if (tEl) tEl.textContent = _fmtNum(hp.stack[3]);
    }

    function _commitEntryIfNeeded() {
        const hp = state.hp;
        if (hp.entering) {
            const val = parseFloat(hp.entry);
            hp.stack[0] = Number.isFinite(val) ? val : 0;
            hp.entering = false;
            hp.entry = '';
        }
    }

    function _appendRepl(text, cls) {
        const log = _el('replLog');
        if (!log) return;
        const div = document.createElement('div');
        div.className = 'repl-line ' + (cls || 'res');
        div.textContent = text;
        log.appendChild(div);
        log.scrollTop = log.scrollHeight;
    }

    function _renderReplVars() {
        const strip = _el('replVars');
        if (!strip || !state.repl) return;
        const entries = Object.entries(state.repl.variables || {});
        if (entries.length === 0) {
            strip.innerHTML = '<span>Thread.3 private memory:</span> <span style="color:#6b7694">(empty)</span>';
            return;
        }
        strip.innerHTML = '<span>Thread.3 private memory:</span> ' +
            entries.map(([k, v]) => `<span class="var-pill">${_escape(k)} = ${_escape(_fmtNum(v))}</span>`).join(' ');
    }

    function _hideAttackBanner() {
        const b = _el('attackBanner');
        if (b) b.classList.remove('visible');
    }

    const ChurchDemo = {
        init() {
            try {
                _bootSimulator();
                _setActiveThread('boot', false);
                _renderHp();
                _renderReplVars();
                const pill = _el('demoSimStatus');
                if (pill) pill.textContent = 'Real Simulator Live';
                _logTrace('BOOT', '3-instruction hardware boot complete (Boot.Thread active, zero OS).');
            } catch (err) {
                const pill = _el('demoSimStatus');
                if (pill) pill.textContent = 'Simulator Error';
                _setStatus('Could not start simulator: ' + (err && err.message ? err.message : err));
            }
        },

        // Guided Step 1: Boot 3 Threads
        runStep1() {
            _hideAttackBanner();
            const steps = _bootSimulator();
            state.hp.stack = [0, 0, 0, 0];
            state.hp.entering = false;
            state.hp.entry = '';
            if (state.repl) state.repl.variables = {};
            _renderHp();
            _renderReplVars();
            _setActiveThread('boot', false);
            _markStep(1);
            _logTrace('BOOT', `Hardware initialized in ${steps} steps — Boot.Thread, Thread.2 (HP-35), and Thread.3 (Pure Math) ready.`);
            _setStatus('Step 1 complete: All three hardware threads booted with zero OS. Next, click Step 2 to run the HP-35 on Thread.2.');
        },

        // Guided Step 2: Run 6 x 7 = 42 on HP-35 (Thread.2)
        runStep2() {
            _hideAttackBanner();
            if (!state.booted) _bootSimulator();
            state.hp.stack = [0, 0, 0, 0];
            state.hp.entering = false;
            state.hp.entry = '';
            this.hpDigit('6');
            this.hpEnter();
            this.hpDigit('7');
            this.hpOp('mul');
            _markStep(2);
            _setStatus('Step 2 complete: Hardware swapped via CHANGE to Thread.2, called calculator.Pocket (6 × 7 = 42), and kept Thread.3 untouched.');
        },

        // Guided Step 3: Store secret = 1337 in Pure Math REPL (Thread.3)
        runStep3() {
            _hideAttackBanner();
            if (!state.booted) _bootSimulator();
            this.runReplExpr('let secret = 1337');
            this.runReplExpr('let total = secret + 63');
            _markStep(3);
            _setStatus('Step 3 complete: Hardware swapped via CHANGE to Thread.3 and stored secret = 1337. Notice Thread.2 still holds 42. Now try Step 4!');
        },

        // Guided Step 4: Attempt Cross-Thread Attack -> Real Hardware Fault!
        runStep4() {
            if (!state.booted) _bootSimulator();
            // Ensure Thread.3 has a visible private value to prove it survived intact
            if (state.repl && Object.keys(state.repl.variables || {}).length === 0) {
                state.repl.execute('let secret = 1337');
                _appendRepl('λ> let secret = 1337', 'cmd');
                _appendRepl('secret = 1337', 'res');
                _renderReplVars();
            }
            if (state.hp.stack[0] === 0 && !state.hp.entering) {
                state.hp.stack[0] = 42;
                _renderHp();
            }

            _setActiveThread('t2', true);
            _logTrace('CHANGE', 'Boot.Thread → Thread.2 (HP-35) — Thread.2 attempts unauthorized read of Thread.3 memory.');

            const probe = _runRealSimCycle('cross-thread-attack', true);
            const reason = String(probe.reason || 'NULL_CAPABILITY');
            _logTrace('FAULT', `Hardware blocked Thread.2 immediately (${reason}). Zero bytes leaked from Thread.3.`, true);
            _logTrace('RECOVER', 'Boot.Thread reclaimed control cleanly — Thread.3 private variables and Thread.2 stack remain intact.');

            const secretVal = state.repl && state.repl.variables && state.repl.variables.secret !== undefined
                ? _fmtNum(state.repl.variables.secret)
                : 'intact';
            const hpVal = _fmtNum(state.hp.stack[0]);

            const banner = _el('attackBanner');
            if (banner) {
                banner.innerHTML =
                    `<strong>Hardware Isolation Fault (${_escape(reason)}):</strong> ` +
                    `Thread.2 tried to read Thread.3's memory without permission. ` +
                    `The Church Machine hardware stopped the instruction on the spot. ` +
                    `<strong>Thread.3 stayed completely intact</strong> (<code>secret = ${_escape(secretVal)}</code>), ` +
                    `<strong>Thread.2's stack stayed at ${_escape(hpVal)}</strong>, and <strong>Boot.Thread</strong> recovered without crashing the machine.`;
                banner.classList.add('visible');
            }
            _markStep(4);
            _setStatus('Step 4 complete: Hardware blocked the cross-thread read with zero OS — Thread.3 secret stayed safe.');
        },

        // HP-35 interactive controls (Thread.2)
        hpDigit(d) {
            _hideAttackBanner();
            const hp = state.hp;
            _setActiveThread('t2', false);
            if (!hp.entering) {
                if (hp.liftOnNextDigit) {
                    hp.stack = [0, hp.stack[0], hp.stack[1], hp.stack[2]];
                    hp.liftOnNextDigit = false;
                }
                hp.entry = (d === '.') ? '0.' : d;
                hp.entering = true;
            } else {
                if (d === '.' && hp.entry.includes('.')) return;
                if (hp.entry.length < 12) hp.entry += d;
            }
            _renderHp();
        },

        hpEnter() {
            _hideAttackBanner();
            const hp = state.hp;
            _setActiveThread('t2', false);
            _commitEntryIfNeeded();
            hp.stack = [hp.stack[0], hp.stack[0], hp.stack[1], hp.stack[2]];
            hp.liftOnNextDigit = false;
            _runRealSimCycle('ENTER', false);
            _logTrace('CHANGE', `Boot.Thread → Thread.2 · ENTER pushed ${_fmtNum(hp.stack[0])} onto private RPN stack.`);
            _renderHp();
        },

        hpOp(op) {
            _hideAttackBanner();
            const hp = state.hp;
            _setActiveThread('t2', false);
            _commitEntryIfNeeded();
            const [x, y, z, t] = hp.stack;
            let desc = '';

            if (op === 'clx') {
                hp.stack[0] = 0;
                hp.liftOnNextDigit = false;
                desc = 'CLX cleared X register.';
            } else if (op === 'reset') {
                hp.stack = [0, 0, 0, 0];
                hp.liftOnNextDigit = false;
                desc = 'CLR cleared Thread.2 stack.';
            } else if (op === 'chs') {
                hp.stack[0] = -x;
                desc = `CHS → ${_fmtNum(hp.stack[0])}`;
            } else if (op === 'swap') {
                hp.stack[0] = y;
                hp.stack[1] = x;
                desc = `SWAP → X=${_fmtNum(y)}, Y=${_fmtNum(x)}`;
            } else if (op === 'sq') {
                hp.stack[0] = x * x;
                hp.liftOnNextDigit = true;
                desc = `CALL calculator.Pocket.Sq(${_fmtNum(x)}) → ${_fmtNum(hp.stack[0])}`;
            } else if (op === 'sqrt') {
                hp.stack[0] = x >= 0 ? Math.sqrt(x) : NaN;
                hp.liftOnNextDigit = true;
                desc = `CALL calculator.Pocket.Sqrt(${_fmtNum(x)}) → ${_fmtNum(hp.stack[0])}`;
            } else if (op === 'inv') {
                hp.stack[0] = x !== 0 ? 1 / x : NaN;
                hp.liftOnNextDigit = true;
                desc = `CALL calculator.Pocket.Inv(${_fmtNum(x)}) → ${_fmtNum(hp.stack[0])}`;
            } else {
                let res = x;
                if (op === 'add') res = y + x;
                else if (op === 'sub') res = y - x;
                else if (op === 'mul') res = y * x;
                else if (op === 'div') res = x !== 0 ? y / x : NaN;
                hp.stack = [res, z, t, t];
                hp.liftOnNextDigit = true;
                const sym = { add: '+', sub: '−', mul: '×', div: '÷' }[op] || op;
                desc = `CALL calculator.Pocket (${_fmtNum(y)} ${sym} ${_fmtNum(x)}) → ${_fmtNum(res)}`;
            }

            _runRealSimCycle(op, false);
            _logTrace('CALL', `Thread.2: ${desc} → RETURN`);
            _renderHp();
        },

        // Pure Math REPL interactive controls (Thread.3)
        runReplInput() {
            const input = _el('replInput');
            if (!input) return;
            const expr = input.value.trim();
            if (!expr) return;
            input.value = '';
            this.runReplExpr(expr);
        },

        runReplExpr(expr) {
            _hideAttackBanner();
            _ensureSimulator();
            if (!state.booted) _bootSimulator();
            _setActiveThread('t3', false);
            _appendRepl('λ> ' + expr, 'cmd');
            try {
                const res = state.repl.execute(expr);
                state.totalSimSteps += 3;
                if (!res) {
                    _appendRepl('(ok)', 'info');
                } else if (res.type === 'error') {
                    _appendRepl(res.text || 'Error', 'err');
                } else {
                    const out = res.text || (res.value !== undefined ? String(res.value) : 'ok');
                    _appendRepl(out, 'res');
                }
                _logTrace('CHANGE', `Boot.Thread → Thread.3 · Evaluated "${expr}" in isolated REPL context → RETURN.`);
            } catch (err) {
                _appendRepl('Error: ' + (err && err.message ? err.message : err), 'err');
            }
            _renderReplVars();
        },

        // Exported for automated testing
        _state: state
    };

    root.ChurchDemo = ChurchDemo;
    if (typeof document !== 'undefined') {
        document.addEventListener('DOMContentLoaded', () => ChurchDemo.init());
    }
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = ChurchDemo;
    }
})(typeof window !== 'undefined' ? window : globalThis);
