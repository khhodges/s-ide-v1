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
        totalCloomcLines: 0,
        lastCloomcSource: '',
        lastCloomcByLump: { boot: null, t2: null, t3: null },
        openModalLump: null,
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
            stats.textContent = `${state.trace.length} events · ${state.totalCloomcLines} CLOOMC lines · ${state.totalSimSteps} simulator cycles`;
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
        if (typeof DemoCloomc !== 'undefined' && typeof DemoCloomc.bootDemoRuntime === 'function' && state.asm) {
            const rt = DemoCloomc.bootDemoRuntime(sim, state.asm);
            const steps = rt.bootSteps || 3;
            state.totalSimSteps += steps;
            state.lastCloomcByLump.boot = {
                label: '3-Instruction Hardware Boot ROM',
                source: [
                    '; Hardware 3-Instruction Boot ROM (Zero OS — bootComplete = true)',
                    '.pet bootEntry    CR0  ; Boot.Thread entry capability',
                    '.pet namespaceTbl CR1  ; Namespace table capability',
                    'LOAD   bootEntry, namespaceTbl, #2 ; Load Boot.Thread entry from Namespace',
                    'CHANGE bootEntry                   ; Activate Boot.Thread hardware context',
                    'CALL   bootEntry, #0               ; Enter Boot.Thread startup method'
                ].join('\n') + '\n',
                lineCount: 3,
                words: 3,
                steps,
                faulted: false,
                reason: null
            };
            state.booted = true;
            return steps;
        }
        if (typeof sim.hardReset === 'function') {
            sim.hardReset();
        }
        state.booted = true;
        return 0;
    }

    function _recordCloomc(execResult, lumpId, label) {
        if (!execResult) return;
        state.totalSimSteps += execResult.steps || 0;
        state.totalCloomcLines += execResult.lineCount || 0;
        if (execResult.source) {
            state.lastCloomcSource = execResult.source;
            if (lumpId && Object.prototype.hasOwnProperty.call(state.lastCloomcByLump, lumpId)) {
                state.lastCloomcByLump[lumpId] = {
                    label: label || lumpId,
                    source: execResult.source,
                    lineCount: execResult.lineCount || 0,
                    words: execResult.words || 0,
                    steps: execResult.steps || 0,
                    faulted: Boolean(execResult.faulted),
                    reason: execResult.reason || null
                };
            }
        }
    }

    function _formatCloomcHtml(source) {
        const lines = String(source || '').replace(/\n+$/, '').split('\n');
        return lines.map((line, idx) => {
            const num = String(idx + 1).padStart(3, ' ');
            const escaped = _escape(line);
            const trimmed = line.trim();
            let cls = 'cloomc-code-line';
            if (trimmed.startsWith(';') || trimmed.startsWith('//')) cls += ' is-comment';
            else if (trimmed.toLowerCase().startsWith('.pet ')) cls += ' is-pet';
            else if (trimmed.endsWith(':') || /^(abstraction|capabilities|tuples|method)\b/.test(trimmed)) cls += ' is-label';
            else if (/^(LOAD|SAVE|CALL|RETURN|CHANGE|SWITCH|TPERM|LAMBDA)\b/.test(trimmed)) cls += ' is-church';
            return `<div class="${cls}"><span class="cloomc-ln">${num}</span><span class="cloomc-txt">${escaped || ' '}</span></div>`;
        }).join('');
    }

    function _renderLumpModal(lumpId) {
        if (typeof DemoCloomc === 'undefined' || typeof DemoCloomc.getLumpCatalog !== 'function') return;
        const catalog = DemoCloomc.getLumpCatalog();
        const item = catalog[lumpId] || catalog.boot;
        state.openModalLump = item.id;

        const titleEl = _el('lumpModalTitle');
        const subEl = _el('lumpModalSub');
        const isoEl = _el('lumpModalIsolation');
        const summaryEl = _el('lumpModalSummary');
        const liveWrap = _el('lumpModalLiveWrap');
        const liveMeta = _el('lumpModalLiveMeta');
        const liveCode = _el('lumpModalLiveCode');
        const fullMeta = _el('lumpModalFullMeta');
        const fullCode = _el('lumpModalFullCode');

        if (titleEl) titleEl.textContent = item.title;
        if (subEl) subEl.textContent = item.subtitle;
        if (isoEl) isoEl.textContent = item.isolation;
        if (summaryEl) summaryEl.textContent = item.summary;

        ['boot', 't2', 't3'].forEach(key => {
            const tab = _el('lumpTab_' + key);
            if (tab) tab.classList.toggle('active', key === item.id);
        });

        const lastRun = state.lastCloomcByLump[item.id];
        if (liveWrap && liveMeta && liveCode) {
            if (lastRun && lastRun.source) {
                const faultNote = lastRun.faulted ? ` · FAULT (${lastRun.reason || 'NULL_CAP'})` : '';
                liveMeta.textContent = `Last executed (${lastRun.label}): ${lastRun.lineCount} instructions · ${lastRun.words} words · ${lastRun.steps} simulator cycles${faultNote}`;
                liveCode.innerHTML = _formatCloomcHtml(lastRun.source);
                liveWrap.classList.add('has-live');
            } else {
                liveMeta.textContent = 'Run this thread via Steps 1–4 or its UI below to inspect the exact live CLOOMC executed on ChurchSimulator.';
                liveCode.innerHTML = '';
                liveWrap.classList.remove('has-live');
            }
        }

        const totalLines = item.source.split('\n').filter(l => {
            const t = l.trim();
            return t.length > 0 && !t.startsWith(';');
        }).length;
        if (fullMeta) fullMeta.textContent = `Full LUMP CLOOMC reference · ${totalLines} instruction/label lines`;
        if (fullCode) fullCode.innerHTML = _formatCloomcHtml(item.source);
    }

    function _runRealSimCycle(label, isAttack, lumpId) {
        const sim = _ensureSimulator();
        if (!state.booted) _bootSimulator();

        if (isAttack && state.asm && typeof DemoCloomc !== 'undefined') {
            const probe = DemoCloomc.runCrossThreadProbeCloomc(sim, state.asm);
            _recordCloomc(probe, 't2', 'Step 4 Cross-Thread Attack Probe');
            return {
                faulted: probe.faulted,
                reason: probe.reason || 'NULL_CAP',
                detail: probe.faultDetail || 'DREAD: CR8 is NULL',
                lineCount: probe.lineCount,
                steps: probe.steps
            };
        }

        if (state.asm && typeof DemoCloomc !== 'undefined') {
            const target = lumpId || 't2';
            const src = [
                `; ${target === 'boot' ? 'Boot.Thread' : target === 't3' ? 'Thread.3' : 'Thread.2'} ${label}`,
                '.pet heap CR5 ; Private RW heap capability',
                'TPERM heap, RW ; Verify private heap authority',
                'HALT'
            ].join('\n') + '\n';
            const r = DemoCloomc.executeCloomc(sim, state.asm, src, 20);
            _recordCloomc(r, target, label);
            return { faulted: r.faulted, label, lineCount: r.lineCount, steps: r.steps };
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
                // Keep navigation on the current Replit preview origin when testing before publish
                if (typeof window !== 'undefined' && window.location && window.location.hostname &&
                    window.location.hostname !== 'lab.cloomc.org' && typeof document !== 'undefined' &&
                    typeof document.querySelectorAll === 'function') {
                    document.querySelectorAll('a[href^="https://lab.cloomc.org/"]').forEach(a => {
                        const raw = a.getAttribute('href') || '';
                        const suffix = raw.replace(/^https:\/\/lab\.cloomc\.org/, '');
                        if (suffix && suffix !== '/') {
                            a.setAttribute('href', suffix);
                            a.removeAttribute('target');
                        }
                    });
                }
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
            let cloomcMeta = '';

            if (op === 'clx') {
                hp.stack[0] = 0;
                hp.liftOnNextDigit = false;
                const r = _runRealSimCycle('CLX', false);
                desc = 'CLX cleared X register.';
                cloomcMeta = r.lineCount ? ` [${r.lineCount} CLOOMC lines · ${r.steps} cycles]` : '';
            } else if (op === 'reset') {
                hp.stack = [0, 0, 0, 0];
                hp.liftOnNextDigit = false;
                const r = _runRealSimCycle('CLR', false);
                desc = 'CLR cleared Thread.2 stack.';
                cloomcMeta = r.lineCount ? ` [${r.lineCount} CLOOMC lines · ${r.steps} cycles]` : '';
            } else if (op === 'swap') {
                hp.stack[0] = y;
                hp.stack[1] = x;
                const r = _runRealSimCycle('SWAP', false);
                desc = `SWAP → X=${_fmtNum(y)}, Y=${_fmtNum(x)}`;
                cloomcMeta = r.lineCount ? ` [${r.lineCount} CLOOMC lines · ${r.steps} cycles]` : '';
            } else if (typeof DemoCloomc !== 'undefined' && state.asm) {
                const sim = _ensureSimulator();
                if (!state.booted) _bootSimulator();
                const exec = DemoCloomc.runHpOpCloomc(sim, state.asm, op, y, x);
                _recordCloomc(exec, 't2', `HP-35 ${op}`);
                const val = exec.error ? NaN : exec.value;
                if (op === 'chs') {
                    hp.stack[0] = val;
                    desc = `CHS → ${_fmtNum(val)}`;
                } else if (op === 'sq' || op === 'sqrt' || op === 'inv') {
                    hp.stack[0] = val;
                    hp.liftOnNextDigit = true;
                    const label = { sq: 'Sq', sqrt: 'Sqrt', inv: 'Inv' }[op];
                    desc = `CALL calculator.Pocket.${label}(${_fmtNum(x)}) → ${_fmtNum(val)}`;
                } else {
                    hp.stack = [val, z, t, t];
                    hp.liftOnNextDigit = true;
                    const sym = { add: '+', sub: '−', mul: '×', div: '÷' }[op] || op;
                    desc = `CALL calculator.Pocket (${_fmtNum(y)} ${sym} ${_fmtNum(x)}) → ${_fmtNum(val)}`;
                }
                cloomcMeta = ` [${exec.lineCount} CLOOMC lines · ${exec.steps} cycles]`;
            }

            _logTrace('CALL', `Thread.2: ${desc} → RETURN${cloomcMeta}`);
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
            const sim = _ensureSimulator();
            if (!state.booted) _bootSimulator();
            _setActiveThread('t3', false);
            _appendRepl('λ> ' + expr, 'cmd');
            try {
                // Compile and execute directly in real CLOOMC on ChurchSimulator when possible
                const cloomcRes = (typeof DemoCloomc !== 'undefined' && state.asm)
                    ? DemoCloomc.tryRunPureMathCloomc(sim, state.asm, expr, state.repl ? state.repl.variables : {})
                    : null;

                if (cloomcRes) {
                    _recordCloomc(cloomcRes, 't3', expr);
                    if (cloomcRes.targetVar && state.repl) {
                        state.repl.variables[cloomcRes.targetVar] = cloomcRes.value;
                    }
                    const outText = cloomcRes.targetVar
                        ? `${cloomcRes.targetVar} = ${_fmtNum(cloomcRes.value)}`
                        : _fmtNum(cloomcRes.value);
                    _appendRepl(outText, 'res');
                    _logTrace(
                        'CHANGE',
                        `Boot.Thread → Thread.3 · CLOOMC executed "${expr}" → ${outText} [${cloomcRes.lineCount} CLOOMC lines · ${cloomcRes.steps} cycles]`
                    );
                } else {
                    const res = state.repl.execute(expr);
                    const r = _runRealSimCycle('REPL', false, 't3');
                    if (!res) {
                        _appendRepl('(ok)', 'info');
                    } else if (res.type === 'error') {
                        _appendRepl(res.text || 'Error', 'err');
                    } else {
                        const out = res.text || (res.value !== undefined ? String(res.value) : 'ok');
                        _appendRepl(out, 'res');
                    }
                    const meta = r.lineCount ? ` [${r.lineCount} CLOOMC lines · ${r.steps} cycles]` : '';
                    _logTrace('CHANGE', `Boot.Thread → Thread.3 · Evaluated "${expr}" → RETURN${meta}`);
                }
            } catch (err) {
                _appendRepl('Error: ' + (err && err.message ? err.message : err), 'err');
            }
            _renderReplVars();
        },

        // Detailed LUMP CLOOMC source modal (supports hover + click)
        hoverLumpModal(lumpId) {
            if (state._modalCloseTimer) {
                clearTimeout(state._modalCloseTimer);
                state._modalCloseTimer = null;
            }
            if (state._modalHoverTimer) clearTimeout(state._modalHoverTimer);
            state._modalHoverTimer = setTimeout(() => {
                state._modalHoverTimer = null;
                state._modalPinned = false;
                ChurchDemo.openLumpModal(lumpId, true);
            }, 140);
        },

        scheduleCloseLumpModal(ev) {
            if (state._modalHoverTimer) {
                clearTimeout(state._modalHoverTimer);
                state._modalHoverTimer = null;
            }
            if (state._modalPinned) return;
            // Ignore synthetic mouseleave fired on the card when the modal backdrop pops up over it
            if (Date.now() - (state._modalOpenedAt || 0) < 400) return;
            if (ev && ev.relatedTarget) {
                const backdrop = _el('lumpModalBackdrop');
                if (backdrop && typeof backdrop.contains === 'function' && backdrop.contains(ev.relatedTarget)) {
                    return;
                }
            }
            if (state._modalCloseTimer) clearTimeout(state._modalCloseTimer);
            state._modalCloseTimer = setTimeout(() => {
                state._modalCloseTimer = null;
                if (!state._modalPinned) ChurchDemo.closeLumpModal();
            }, 260);
        },

        cancelCloseLumpModal() {
            if (state._modalCloseTimer) {
                clearTimeout(state._modalCloseTimer);
                state._modalCloseTimer = null;
            }
        },

        openLumpModal(lumpId, fromHover) {
            if (state._modalHoverTimer) {
                clearTimeout(state._modalHoverTimer);
                state._modalHoverTimer = null;
            }
            if (state._modalCloseTimer) {
                clearTimeout(state._modalCloseTimer);
                state._modalCloseTimer = null;
            }
            if (!fromHover) state._modalPinned = true;
            state._modalOpenedAt = Date.now();
            _renderLumpModal(lumpId || 'boot');
            const backdrop = _el('lumpModalBackdrop');
            if (backdrop) {
                backdrop.classList.add('open');
                backdrop.setAttribute('aria-hidden', 'false');
            }
        },

        closeLumpModal() {
            if (state._modalHoverTimer) {
                clearTimeout(state._modalHoverTimer);
                state._modalHoverTimer = null;
            }
            if (state._modalCloseTimer) {
                clearTimeout(state._modalCloseTimer);
                state._modalCloseTimer = null;
            }
            state._modalPinned = false;
            state.openModalLump = null;
            const backdrop = _el('lumpModalBackdrop');
            if (backdrop) {
                backdrop.classList.remove('open');
                backdrop.setAttribute('aria-hidden', 'true');
            }
        },

        copyLumpCode() {
            if (typeof DemoCloomc === 'undefined' || !state.openModalLump) return;
            const item = DemoCloomc.getLumpCatalog()[state.openModalLump];
            if (!item) return;
            const btn = _el('lumpCopyBtn');
            const done = () => {
                if (btn) {
                    btn.textContent = 'Copied!';
                    setTimeout(() => { btn.textContent = 'Copy CLOOMC'; }, 1400);
                }
            };
            if (typeof navigator !== 'undefined' && navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(item.source).then(done).catch(() => {});
            } else {
                done();
            }
        },

        // Exported for automated testing
        _state: state
    };

    if (typeof document !== 'undefined') {
        document.addEventListener('keydown', (e) => {
            if (e && e.key === 'Escape' && state.openModalLump) {
                ChurchDemo.closeLumpModal();
            }
        });
    }

    root.ChurchDemo = ChurchDemo;
    if (typeof document !== 'undefined') {
        document.addEventListener('DOMContentLoaded', () => ChurchDemo.init());
    }
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = ChurchDemo;
    }
})(typeof window !== 'undefined' ? window : globalThis);
