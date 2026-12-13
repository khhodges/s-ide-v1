// Three Threads, Two UIs — Church Machine FPGA Power & Security Tutorial
// Walks through Boot.Thread, Thread.2 (HP-35), and Thread.3 (Pure Math REPL)
// sharing calculator.Pocket over disjoint CR5 Heaps on the QMTECH Wukong A7 FPGA.

class FpgaThreadsTutorial {
    constructor() {
        this.steps = this._buildSteps();
        this.currentStep = 0;
        this._liveStatusHtml = '';
        this._archModules = this._buildArchModules();
        this._activeArchModal = null;
        this._archPinned = false;
        this._archOpenedAt = 0;
        this._archHideTimer = null;
        this._sourceCache = {};
        this._sourceInFlight = {};
        if (typeof document !== 'undefined' && typeof document.addEventListener === 'function') {
            document.addEventListener('keydown', (e) => {
                if (e && e.key === 'Escape' && this._activeArchModal) {
                    this.hideArchModal(true);
                }
            });
        }
    }

    _buildArchModules() {
        return {
            ui1: {
                id: 'ui1',
                title: 'UI 1 · HP-35 Calculator',
                badge: 'Browser UI → Thread 2 (HP35.Session)',
                accent: '#f3d27a',
                border: '#daa520',
                boundary: 'Dispatches RPN keypad events to Thread 2 · Cannot access Thread 3 or hardware MMIO',
                items: [
                    { label: 'abstraction ui.HP35Keypad', desc: 'Front-end adapter for the HP-35 Reverse Polish Notation keypad (X, Y, Z, T, STO).' },
                    { label: 'capabilities { SELF E, HP35.Session E }', desc: 'C-list (CR6) holds only an Enter-only capability for Thread 2 — zero reference to REPL.Session.' },
                    { label: 'tuples { keyCode: U32; }', desc: 'Minimal per-event input slot passed into the active session.' },
                    { label: 'method PressOp() → CHANGE / CALL', desc: 'Switches to Thread 2 via CHANGE (updating CR5 to HP-35\'s 32-word heap) and invokes HP35.Session through CR6.' }
                ],
                cloomc: `; Well-formed CLOOMC abstraction — UI 1 (HP-35 Keypad Adapter)
abstraction ui.HP35Keypad {
    capabilities { SELF E, HP35.Session E }

    tuples {
        keyCode: U32 = 0;
        pendingDigit: U32 = 0;
    }

    method DispatchKey() {
        .pet sessionCap CR2 ; Loaded E-capability for HP35.Session
        .pet heap       CR5 ; Caller private RW heap
        .pet clist      CR6 ; C-list (ONLY HP35.Session E)
        TPERM  heap, RW              ; Check private heap RW authority
        DREAD  DR1, heap, #0         ; Read encoded keyCode (e.g. ENTER, +, *)
        LOAD   sessionCap, clist, #1 ; Load HP35.Session E-GT from C-list
        TPERM  sessionCap, E         ; Verify Enter-only permission
        CALL   sessionCap, #0        ; Invoke HP35.Session.ExecuteKey()
        RETURN #4095                 ; Return cleanly with capabilities intact
    }
}`
            },
            ui2: {
                id: 'ui2',
                title: 'UI 2 · Pure Math REPL',
                badge: 'Browser UI → Thread 3 (REPL.Session)',
                accent: '#7dd3fc',
                border: '#38bdf8',
                boundary: 'Dispatches algebraic expressions to Thread 3 · Cannot access Thread 2 or hardware MMIO',
                items: [
                    { label: 'abstraction ui.PureMathConsole', desc: 'Front-end adapter for the algebraic REPL (let x = ..., nested expressions, ans).' },
                    { label: 'capabilities { SELF E, REPL.Session E }', desc: 'C-list (CR6) holds only an Enter-only capability for Thread 3 — zero reference to HP35.Session.' },
                    { label: 'tuples { exprOp: U32; varSlot: U32; }', desc: 'Parsed operator selector and target variable slot index (0..23).' },
                    { label: 'method SubmitExpr() → CALL', desc: 'Loads REPL.Session from CR6, checks E permission via TPERM, and dispatches into Thread 3\'s disjoint 64-word CR5 heap.' }
                ],
                cloomc: `; Well-formed CLOOMC abstraction — UI 2 (Pure Math REPL Console)
abstraction ui.PureMathConsole {
    capabilities { SELF E, REPL.Session E }

    tuples {
        exprOp:  U32 = 0;
        varSlot: U32 = 0;
    }

    method SubmitExpr() {
        .pet replCap CR2 ; Loaded E-capability for REPL.Session
        .pet heap    CR5 ; Caller private RW heap
        .pet clist   CR6 ; C-list (ONLY REPL.Session E)
        TPERM  heap, RW           ; Check private heap RW authority
        DREAD  DR1, heap, #0      ; Read parsed operator code
        DREAD  DR2, heap, #1      ; Read target variable slot (0..23)
        LOAD   replCap, clist, #1 ; Load REPL.Session E-GT from C-list
        TPERM  replCap, E         ; Verify Enter-only permission
        CALL   replCap, #0        ; Invoke REPL.Session.Eval()
        RETURN #4095              ; Preserve caller continuation
    }
}`
            },
            thread1: {
                id: 'thread1',
                title: 'Thread 1 · Boot.Thread',
                badge: 'Namespace Slot 1 · Coordinates example.PocketV1 (Slot 3) & ide.SecurityRegulator (Slot 4)',
                accent: '#c4b5fd',
                border: '#a78bfa',
                boundary: 'Latest LUMPs: ide.SecurityRegulator.1.ebf6197a.lump (Slot 4) · example.PocketV1.1.dca1d286.lump (Slot 3)',
                sourceUrl: '/simulator/cloomc/security_regulator.cloomc',
                sourceLabel: 'Real latest LUMP source: simulator/cloomc/security_regulator.cloomc (ide.SecurityRegulator.1.ebf6197a.lump)',
                items: [
                    { label: 'Boot.Thread (Slot 1)', desc: 'Entered by the 3-instruction hardware Boot ROM (LOAD, CHANGE, CALL) with zero OS kernel.' },
                    { label: 'ide.SecurityRegulator (Slot 4)', line: 13, desc: 'Exclusive M_BIT_DEV holder — verifies, localizes, and publishes calculator.Pocket into Lazy Slot 5.' },
                    { label: 'example.PocketV1 (Slot 3)', desc: 'Native-execution caller LUMP demonstrating checked Decimal10 values in Boot.Thread\'s CR5 Heap.' },
                    { label: 'CHANGE to Thread 2 / Thread 3', desc: 'Hands off hardware execution to HP35.Session or REPL.Session, swapping CR5 to each Thread\'s disjoint heap.' }
                ],
                cloomc: `; Loading real latest LUMP source from /simulator/cloomc/security_regulator.cloomc ...`
            },
            thread2: {
                id: 'thread2',
                title: 'Thread 2 · HP35.Session',
                badge: 'Private RPN Stack Context · CR5 Heap: 32 words (disjoint) · Caller of calculator.Pocket',
                accent: '#f3d27a',
                border: '#daa520',
                boundary: 'C-list: calculator.Pocket (E) only · Disjoint 32-word CR5 Heap · Zero access to REPL.Session or MMIO',
                sourceUrl: '/simulator/cloomc/pocket_v1_named_values.cloomc',
                sourceLabel: 'Real latest caller LUMP source: simulator/cloomc/pocket_v1_named_values.cloomc (example.PocketV1.1.dca1d286.lump)',
                items: [
                    { label: 'abstraction example.PocketV1 / HP35.Session', line: 33, desc: 'Hardware-confined Thread backing the HP-35 RPN stack (X, Y, Z, T, STO — 5 Decimal10 slots in 32-word CR5 Heap).' },
                    { label: 'capabilities { SELF E, calculator.Pocket E }', line: 34, desc: 'Only external capability is calculator.Pocket (E) in Slot 5 — zero reference to REPL.Session or board MMIO.' },
                    { label: 'tuples { ... : Decimal10 = 0; }', line: 36, desc: 'Named values live strictly in the caller Thread\'s private CR5 Heap; CALL does not switch CR5.' },
                    { label: 'method Calculate() -> Text', line: 46, desc: 'Calls Add, Subtract, Multiply, Divide, Negate, and Display on calculator.Pocket via CR6.' }
                ],
                cloomc: `; Loading real latest caller LUMP source from /simulator/cloomc/pocket_v1_named_values.cloomc ...`
            },
            thread3: {
                id: 'thread3',
                title: 'Thread 3 · REPL.Session',
                badge: 'Private Variable Context · CR5 Heap: 64 words (disjoint) · Caller of calculator.Pocket',
                accent: '#7dd3fc',
                border: '#38bdf8',
                boundary: 'C-list: calculator.Pocket (E) only · Disjoint 64-word CR5 Heap · Zero access to HP35.Session or MMIO',
                sourceUrl: '/simulator/cloomc/pocket_v1_named_values.cloomc',
                sourceLabel: 'Real latest caller LUMP source: simulator/cloomc/pocket_v1_named_values.cloomc (example.PocketV1.1.dca1d286.lump)',
                items: [
                    { label: 'abstraction REPL.Session / example.PocketV1', line: 33, desc: 'Hardware-confined Thread backing Pure Math REPL (ans + up to 24 named Decimal10 variables in 64-word CR5 Heap).' },
                    { label: 'capabilities { SELF E, calculator.Pocket E }', line: 34, desc: 'Shares the exact same read-only calculator.Pocket (E) LUMP via CR6 — zero access to HP35.Session.' },
                    { label: 'tuples { ... : Decimal10 = 0; }', line: 36, desc: 'Disjoint CR5 Heap variables initialized once as checked typed zeros; clearing REPL cannot touch Thread 2.' },
                    { label: 'method Calculate() -> Text', line: 46, desc: 'Dispatches Add, Subtract, Multiply, Divide, Negate, and Display into calculator.Pocket using Thread 3\'s CR5.' }
                ],
                cloomc: `; Loading real latest caller LUMP source from /simulator/cloomc/pocket_v1_named_values.cloomc ...`
            },
            pocket: {
                id: 'pocket',
                title: 'Shared Read-Only Engine · calculator.Pocket',
                badge: 'Latest LUMP: calculator.Pocket.1.cb5251ef.lump (token cddf744b) · Lazy Slot 5 · 16 KiB · 4,377 lines',
                accent: '#86efac',
                border: '#22c55e',
                boundary: 'capabilities { SELF E } ONLY · Zero MMIO / Device Capabilities · Full Checked R1 Decimal10 Native CLOOMC',
                sourceUrl: '/simulator/cloomc/calculator_pocket_native.cloomc',
                sourceLabel: 'Real latest LUMP source: simulator/cloomc/calculator_pocket_native.cloomc (4,377 lines · calculator.Pocket.1.cb5251ef.lump)',
                items: [
                    { label: 'capabilities { SELF E } (line 3)', line: 3, desc: 'Zero external or MMIO capabilities — cannot touch UART, LEDs, M-bit, or any other Thread.' },
                    { label: 'CR5 Heap scratch tuples — native0 & native1 (lines 4–82)', line: 4, desc: '64+ U32 fields for two 10-significant-digit Decimal10 operands, exponents, signs, rolling/sticky bits, remainder/quotient digits, and formatted text characters.' },
                    { label: 'Add() (lines 84–864, ~780 lines)', line: 84, desc: 'Unpacks and validates the 5-bit R1 check/type encoding (Hard Faulting on invalid encodings), aligns base-10 exponents, adds/subtracts 10-digit mantissas, and rounds to nearest ties-to-even.' },
                    { label: 'Subtract() (lines 865–1649, ~784 lines)', line: 865, desc: 'Full checked R1 Decimal10 subtraction and normalization.' },
                    { label: 'Multiply() (lines 1650–2379, ~729 lines)', line: 1650, desc: 'Full 10-digit × 10-digit decimal multiplication with exponent handling and rounding.' },
                    { label: 'Divide() (lines 2380–3192, ~812 lines)', line: 2380, desc: 'Full decimal long-division with divide-by-zero error status (DR1 != 0) and ties-to-even rounding.' },
                    { label: 'Negate() (lines 3193–3484, ~291 lines)', line: 3193, desc: 'Checked sign flip preserving R1 check bits and zero normalization.' },
                    { label: 'Display() (lines 3485–4376, ~891 lines)', line: 3485, desc: 'Converts a checked Decimal10 value into ASCII text characters natively in CLOOMC.' }
                ],
                cloomc: `; Loading real 4,377-line latest LUMP source from /simulator/cloomc/calculator_pocket_native.cloomc ...`
            }
        };
    }

    _formatArchCloomc(code) {
        const esc = (s) => String(s)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');
        const lines = String(code || '').split('\n');
        const padWidth = String(lines.length).length;
        // Fast single-pass <pre> rendering handles 4,377+ lines smoothly in milliseconds
        return '<pre style="margin:0;white-space:pre;line-height:1.45;font-family:inherit;">' +
            lines.map((line, i) => {
                const ln = String(i + 1).padStart(padWidth, ' ');
                const trimmed = line.trim();
                const safe = esc(line);
                let styled = safe;
                if (trimmed.startsWith(';') || trimmed.startsWith('//')) {
                    styled = `<span style="color:#7e8cab;">${safe}</span>`;
                } else if (/^(abstraction|capabilities|tuples|method|private\s+method|public\s+method)\b/.test(trimmed)) {
                    styled = `<span style="color:#f3d27a;font-weight:700;">${safe}</span>`;
                } else if (/^\.pet\b/.test(trimmed)) {
                    styled = `<span style="color:#93c5fd;">${safe}</span>`;
                } else if (/^(LOAD|SAVE|CALL|RETURN|RETURNAL|CHANGE|SWITCH|TPERM|LAMBDA|HARDFAULT)\b/.test(trimmed)) {
                    styled = `<span style="color:#6ee7b7;font-weight:700;">${safe}</span>`;
                } else if (/^(DREAD|DWRITE)\b/.test(trimmed)) {
                    styled = `<span style="color:#7dd3fc;">${safe}</span>`;
                }
                return `<span style="color:#475569;user-select:none;">${ln}  </span>${styled}`;
            }).join('\n') +
            '</pre>';
    }

    async _ensureArchSourceLoaded(mod) {
        if (!mod || !mod.sourceUrl) return;
        if (this._sourceCache[mod.sourceUrl]) return;
        if (this._sourceInFlight[mod.sourceUrl]) return this._sourceInFlight[mod.sourceUrl];
        if (typeof fetch !== 'function') return;

        const p = fetch(mod.sourceUrl)
            .then((res) => (res && res.ok ? res.text() : null))
            .then((text) => {
                if (text) {
                    this._sourceCache[mod.sourceUrl] = text;
                    if (this._activeArchModal === mod.id) {
                        const codeBox = typeof document !== 'undefined' ? document.getElementById('fpgaArchCodeBox') : null;
                        const countEl = typeof document !== 'undefined' ? document.getElementById('fpgaArchLineCount') : null;
                        if (codeBox) codeBox.innerHTML = this._formatArchCloomc(text);
                        if (countEl) {
                            const n = text.split('\n').length;
                            countEl.textContent = `${n.toLocaleString()} real CLOOMC lines`;
                        }
                    }
                }
            })
            .catch(() => {})
            .finally(() => {
                delete this._sourceInFlight[mod.sourceUrl];
            });
        this._sourceInFlight[mod.sourceUrl] = p;
        return p;
    }

    jumpToArchLine(lineNum) {
        if (typeof document === 'undefined') return;
        const codeBox = document.getElementById('fpgaArchCodeBox');
        if (!codeBox || !lineNum) return;
        const approxLinePx = 17.4;
        codeBox.scrollTop = Math.max(0, Math.round((lineNum - 1) * approxLinePx));
    }

    _getOrCreateArchModal() {
        if (typeof document === 'undefined') return null;
        let modal = document.getElementById('fpgaArchModal');
        let backdrop = document.getElementById('fpgaArchBackdrop');
        if (!backdrop && document.body && typeof document.createElement === 'function') {
            backdrop = document.createElement('div');
            backdrop.id = 'fpgaArchBackdrop';
            backdrop.style.cssText = 'display:none;position:fixed;inset:0;z-index:99998;background:rgba(6,9,18,0.62);backdrop-filter:blur(3px);align-items:center;justify-content:center;padding:1rem;';
            backdrop.addEventListener('click', (e) => {
                if (e.target === backdrop) this.hideArchModal(true);
            });
            modal = document.createElement('div');
            modal.id = 'fpgaArchModal';
            modal.setAttribute('role', 'dialog');
            modal.setAttribute('aria-modal', 'true');
            modal.setAttribute('aria-label', 'Module CLOOMC Abstraction');
            modal.style.cssText = 'display:none;position:relative;z-index:99999;width:min(780px,92vw);max-height:86vh;overflow-y:auto;background:#101522;border:2px solid #daa520;border-radius:12px;padding:1rem 1.15rem;box-shadow:0 24px 64px rgba(0,0,0,0.85);color:#e2e8f0;';
            modal.addEventListener('mouseenter', () => this.cancelHideArchModal());
            modal.addEventListener('mousemove', () => this.cancelHideArchModal());
            modal.addEventListener('mouseleave', () => {
                if (!this._archPinned) this.scheduleHideArchModal();
            });
            backdrop.appendChild(modal);
            document.body.appendChild(backdrop);
        }
        return modal;
    }

    showArchModal(moduleId, pinned) {
        if (this._archHideTimer) {
            clearTimeout(this._archHideTimer);
            this._archHideTimer = null;
        }
        const mod = this._archModules && this._archModules[moduleId];
        if (!mod) return;
        this._activeArchModal = moduleId;
        if (pinned) this._archPinned = true;
        this._archOpenedAt = Date.now();
        const modal = this._getOrCreateArchModal();
        if (!modal) return;
        const backdrop = typeof document !== 'undefined' ? document.getElementById('fpgaArchBackdrop') : null;

        const liveCode = (mod.sourceUrl && this._sourceCache[mod.sourceUrl]) ? this._sourceCache[mod.sourceUrl] : mod.cloomc;
        const lineCount = liveCode.split('\n').length;

        const itemsHtml = mod.items.map((it, idx) => {
            const jumpBtn = it.line
                ? ` <button type="button" onclick="fpgaThreadsTutorial.jumpToArchLine(${it.line})" style="background:rgba(218,165,32,0.16);border:1px solid rgba(218,165,32,0.4);color:#f3d27a;border-radius:3px;cursor:pointer;padding:0.04rem 0.35rem;font-size:0.7rem;margin-left:0.25rem;">Jump L${it.line}</button>`
                : '';
            return `<li style="margin:0.28rem 0;line-height:1.45;">` +
                `<span style="display:inline-block;min-width:1.15rem;color:${mod.accent};font-weight:700;">${idx + 1}.</span> ` +
                `<code style="color:${mod.accent};background:rgba(255,255,255,0.05);padding:0.06rem 0.3rem;border-radius:3px;font-size:0.78rem;">${it.label}</code>` +
                jumpBtn +
                ` <span style="color:#cbd5e1;">&mdash; ${it.desc}</span>` +
                `</li>`;
        }).join('');

        const sourceHeading = mod.sourceLabel || 'Well-Formed CLOOMC Abstraction';
        const countLabel = (mod.sourceUrl && !this._sourceCache[mod.sourceUrl])
            ? 'Loading full LUMP source…'
            : `${lineCount.toLocaleString()} real CLOOMC lines`;

        modal.innerHTML =
            `<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:0.75rem;border-bottom:1px solid rgba(255,255,255,0.1);padding-bottom:0.5rem;margin-bottom:0.55rem;">` +
            `  <div>` +
            `    <div style="font-size:0.96rem;font-weight:700;color:${mod.accent};">${mod.title}</div>` +
            `    <div style="font-size:0.75rem;color:#94a3b8;margin-top:0.12rem;">${mod.badge}</div>` +
            `  </div>` +
            `  <button type="button" onclick="fpgaThreadsTutorial.hideArchModal(true)" aria-label="Close abstraction preview" style="background:rgba(255,255,255,0.08);border:1px solid rgba(255,255,255,0.16);color:#e2e8f0;border-radius:4px;cursor:pointer;padding:0.1rem 0.45rem;font-size:0.82rem;">&times;</button>` +
            `</div>` +
            `<div style="font-size:0.76rem;color:#86efac;background:rgba(34,197,94,0.08);border:1px solid rgba(34,197,94,0.28);border-radius:5px;padding:0.32rem 0.55rem;margin-bottom:0.6rem;">${mod.boundary}</div>` +
            `<div style="font-size:0.74rem;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:#94a3b8;margin-bottom:0.25rem;">Demo Namespace Abstraction &mdash; Item by Item</div>` +
            `<ul style="list-style:none;padding:0;margin:0 0 0.65rem 0;font-size:0.8rem;">${itemsHtml}</ul>` +
            `<div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;margin-bottom:0.25rem;">` +
            `  <span style="font-size:0.74rem;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:#94a3b8;">${sourceHeading}</span>` +
            `  <span id="fpgaArchLineCount" style="font-size:0.72rem;color:${mod.accent};font-family:monospace;">${countLabel}</span>` +
            `</div>` +
            `<div id="fpgaArchCodeBox" style="background:#090c14;border:1px solid rgba(255,255,255,0.1);border-radius:6px;padding:0.55rem 0.65rem;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:0.75rem;overflow:auto;max-height:300px;color:#e2e8f0;">${this._formatArchCloomc(liveCode)}</div>`;

        modal.style.borderColor = mod.border;
        modal.style.display = 'block';
        if (backdrop) backdrop.style.display = 'flex';

        if (mod.sourceUrl && !this._sourceCache[mod.sourceUrl]) {
            this._ensureArchSourceLoaded(mod);
        }
    }

    scheduleHideArchModal(ev) {
        if (this._archPinned) return;
        if (Date.now() - (this._archOpenedAt || 0) < 350) return;
        if (ev && ev.relatedTarget && typeof document !== 'undefined') {
            const backdrop = document.getElementById('fpgaArchBackdrop');
            const modal = document.getElementById('fpgaArchModal');
            if ((modal && typeof modal.contains === 'function' && modal.contains(ev.relatedTarget)) ||
                (backdrop && typeof backdrop.contains === 'function' && backdrop.contains(ev.relatedTarget))) {
                return;
            }
        }
        if (this._archHideTimer) clearTimeout(this._archHideTimer);
        this._archHideTimer = setTimeout(() => {
            if (!this._archPinned) this.hideArchModal(true);
        }, 260);
    }

    cancelHideArchModal() {
        if (this._archHideTimer) {
            clearTimeout(this._archHideTimer);
            this._archHideTimer = null;
        }
    }

    hideArchModal(immediate) {
        if (this._archHideTimer) {
            clearTimeout(this._archHideTimer);
            this._archHideTimer = null;
        }
        if (!immediate) {
            this.scheduleHideArchModal();
            return;
        }
        this._activeArchModal = null;
        this._archPinned = false;
        if (typeof document === 'undefined') return;
        const modal = document.getElementById('fpgaArchModal');
        if (modal) modal.style.display = 'none';
        const backdrop = document.getElementById('fpgaArchBackdrop');
        if (backdrop) backdrop.style.display = 'none';
    }

    _buildSteps() {
        return [
            {
                title: 'One FPGA, Three Threads, Two User Interfaces',
                subtitle: 'How the Church Machine runs two independent calculator interfaces on a single Artix-7 FPGA with hardware-enforced isolation',
                type: 'intro',
                content: `<p>On a conventional computer, running two separate user interfaces safely on top of one shared math engine requires an operating system kernel, MMU page tables, system calls, and thousands of lines of privileged glue code.</p>
<p>On the <strong>Church Machine FPGA</strong> (QMTECH Wukong Artix-7), <strong>the hardware itself</strong> enforces isolation between Threads and checks capabilities on every memory access and call — with no OS kernel in the middle.</p>

<style>
  .fpga-arch-node { cursor: pointer; pointer-events: all; }
  .fpga-arch-node text { pointer-events: none; user-select: none; }
  .fpga-arch-node rect { transition: filter 0.15s ease, stroke-width 0.15s ease; }
  .fpga-arch-node:hover rect, .fpga-arch-node:focus rect { filter: brightness(1.35); stroke-width: 2.3; }
</style>
<div class="sr-key-concept" style="position:relative;">
  <div class="sr-concept-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.4rem;">
    <span>Architecture at a Glance — 3 Threads · 2 UIs · 1 Shared Engine</span>
    <span style="font-size:0.74rem;font-weight:500;color:#f3d27a;">Hover or click any module below to inspect its real CLOOMC LUMP source</span>
  </div>
  <svg viewBox="0 0 760 250" width="100%" style="max-width:760px;display:block;margin:0.6rem auto;background:rgba(10,12,18,0.65);border:1px solid rgba(218,165,32,0.28);border-radius:8px;" role="img" aria-label="Three Church Machine Threads and Two User Interfaces sharing calculator.Pocket">
    <!-- Top UI row -->
    <g class="fpga-arch-node" data-arch-module="ui1" tabindex="0" role="button" pointer-events="all" aria-label="Inspect UI 1 HP-35 Calculator CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('ui1', false)" onclick="fpgaThreadsTutorial.showArchModal('ui1', true)">
      <rect x="260" y="14" width="210" height="40" rx="6" fill="rgba(218,165,32,0.14)" stroke="#daa520" stroke-width="1.3"/>
      <text x="365" y="31" text-anchor="middle" fill="#f3d27a" font-size="12" font-weight="700" font-family="system-ui,sans-serif">UI 1 · HP-35 Calculator</text>
      <text x="365" y="46" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">RPN Keypad (X, Y, Z, T, STO)</text>
    </g>

    <g class="fpga-arch-node" data-arch-module="ui2" tabindex="0" role="button" pointer-events="all" aria-label="Inspect UI 2 Pure Math REPL CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('ui2', false)" onclick="fpgaThreadsTutorial.showArchModal('ui2', true)">
      <rect x="510" y="14" width="225" height="40" rx="6" fill="rgba(56,189,248,0.14)" stroke="#38bdf8" stroke-width="1.3"/>
      <text x="622" y="31" text-anchor="middle" fill="#7dd3fc" font-size="12" font-weight="700" font-family="system-ui,sans-serif">UI 2 · Pure Math REPL</text>
      <text x="622" y="46" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">Algebraic Console (let x = ..., ans)</text>
    </g>

    <!-- Arrows UI -> Threads -->
    <line x1="365" y1="54" x2="365" y2="76" stroke="#daa520" stroke-width="1.4" stroke-dasharray="3,2"/>
    <line x1="622" y1="54" x2="622" y2="76" stroke="#38bdf8" stroke-width="1.4" stroke-dasharray="3,2"/>

    <!-- Three Threads row -->
    <g class="fpga-arch-node" data-arch-module="thread1" tabindex="0" role="button" pointer-events="all" aria-label="Inspect Thread 1 Boot.Thread CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('thread1', false)" onclick="fpgaThreadsTutorial.showArchModal('thread1', true)">
      <rect x="22" y="78" width="205" height="78" rx="7" fill="rgba(167,139,250,0.12)" stroke="#a78bfa" stroke-width="1.4"/>
      <text x="124" y="98" text-anchor="middle" fill="#c4b5fd" font-size="12" font-weight="700" font-family="system-ui,sans-serif">Thread 1 · Boot.Thread</text>
      <text x="124" y="114" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">Genesis Boot &amp; System Entry</text>
      <text x="124" y="130" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="monospace">CR5 Heap: Boot / PocketV1</text>
      <text x="124" y="145" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="monospace">Lazy load via SecurityRegulator</text>
    </g>

    <g class="fpga-arch-node" data-arch-module="thread2" tabindex="0" role="button" pointer-events="all" aria-label="Inspect Thread 2 HP35.Session CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('thread2', false)" onclick="fpgaThreadsTutorial.showArchModal('thread2', true)">
      <rect x="260" y="78" width="210" height="78" rx="7" fill="rgba(218,165,32,0.12)" stroke="#daa520" stroke-width="1.4"/>
      <text x="365" y="98" text-anchor="middle" fill="#f3d27a" font-size="12" font-weight="700" font-family="system-ui,sans-serif">Thread 2 · HP35.Session</text>
      <text x="365" y="114" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">Private RPN Stack Context</text>
      <text x="365" y="130" text-anchor="middle" fill="#fbbf24" font-size="9.5" font-family="monospace">CR5 Heap: 32 words (disjoint)</text>
      <text x="365" y="145" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="monospace">5 Decimal10 slots (X,Y,Z,T,STO)</text>
    </g>

    <g class="fpga-arch-node" data-arch-module="thread3" tabindex="0" role="button" pointer-events="all" aria-label="Inspect Thread 3 REPL.Session CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('thread3', false)" onclick="fpgaThreadsTutorial.showArchModal('thread3', true)">
      <rect x="510" y="78" width="225" height="78" rx="7" fill="rgba(56,189,248,0.12)" stroke="#38bdf8" stroke-width="1.4"/>
      <text x="622" y="98" text-anchor="middle" fill="#7dd3fc" font-size="12" font-weight="700" font-family="system-ui,sans-serif">Thread 3 · REPL.Session</text>
      <text x="622" y="114" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">Private Variable Context</text>
      <text x="622" y="130" text-anchor="middle" fill="#38bdf8" font-size="9.5" font-family="monospace">CR5 Heap: 64 words (disjoint)</text>
      <text x="622" y="145" text-anchor="middle" fill="#94a3b8" font-size="9.5" font-family="monospace">ans + up to 24 named variables</text>
    </g>

    <!-- CHANGE arrows between threads -->
    <text x="244" y="121" text-anchor="middle" fill="#94a3b8" font-size="9" font-family="monospace">⇄</text>
    <text x="490" y="121" text-anchor="middle" fill="#94a3b8" font-size="9" font-family="monospace">⇄</text>

    <!-- Arrows Threads -> Shared Engine -->
    <line x1="124" y1="156" x2="260" y2="184" stroke="#a78bfa" stroke-width="1.3"/>
    <line x1="365" y1="156" x2="365" y2="184" stroke="#daa520" stroke-width="1.3"/>
    <line x1="622" y1="156" x2="475" y2="184" stroke="#38bdf8" stroke-width="1.3"/>

    <!-- Shared calculator.Pocket bar -->
    <g class="fpga-arch-node" data-arch-module="pocket" tabindex="0" role="button" pointer-events="all" aria-label="Inspect Shared Read-Only Engine calculator.Pocket CLOOMC abstraction" onmouseenter="fpgaThreadsTutorial.showArchModal('pocket', false)" onclick="fpgaThreadsTutorial.showArchModal('pocket', true)">
      <rect x="85" y="185" width="590" height="50" rx="7" fill="rgba(34,197,94,0.12)" stroke="#22c55e" stroke-width="1.5"/>
      <text x="380" y="205" text-anchor="middle" fill="#86efac" font-size="12.5" font-weight="700" font-family="system-ui,sans-serif">Shared Read-Only Engine · calculator.Pocket (Lazy Slot 5 · 16 KiB)</text>
      <text x="380" y="223" text-anchor="middle" fill="#cbd5e1" font-size="10" font-family="system-ui,sans-serif">Entered via CALL through CR6 · Zero MMIO / Device Capabilities · Hardware Bounds &amp; Permission Checks</text>
    </g>
  </svg>
</div>

<p>In the next steps you will see how the three Threads stay strictly separated, how switching between <strong>HP-35</strong> and <strong>Pure Math REPL</strong> preserves each private heap, and how the <strong>Wukong Artix-7 FPGA</strong> enforces these rules directly in silicon.</p>`
            },
            {
                title: 'Meet the Three Threads',
                subtitle: 'The Thread is the Church Machine confinement unit — each Thread owns its own CR5 Heap',
                type: 'threads',
                content: `<p>Every running task on the Church Machine lives inside a <strong>Thread</strong>. Rather than scattering writable global buffers across memory, ordinary application data lives in the active Thread's <strong>CR5 Heap</strong>. Switching Threads swaps the active <code>CR5</code> bounds, so one Thread cannot address another Thread's private heap.</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">The Three Threads in the Pocket / Math Environment</div>
  <table class="sr-table">
    <tr><th>Thread</th><th>Primary Role</th><th>Private CR5 Heap</th><th>What It Can &amp; Cannot Touch</th></tr>
    <tr>
      <td><strong>1. Boot.Thread</strong></td>
      <td>Starts the Namespace, runs <code>example.PocketV1</code> / <code>calculator.System</code>, and coordinates Genesis Lazy loading.</td>
      <td>Boot &amp; system scratch (<code>example.PocketV1</code> + <code>calculator.Pocket</code> scratch reservations)</td>
      <td>Coordinates startup; delegates privileged Lazy publication to <code>ide.SecurityRegulator</code> (Slot 4).</td>
    </tr>
    <tr>
      <td><strong>2. Thread.2 · HP-35</strong><br><span style="color:#94a3b8;font-size:0.8em;">(HP35.Session)</span></td>
      <td>Backs the <strong>HP-35 RPN Calculator</strong> keypad interface.</td>
      <td><strong>32 words</strong> (disjoint): 5 Decimal10 slots — stack <code>X, Y, Z, T</code> plus <code>STO</code> memory.</td>
      <td>Calls <code>calculator.Pocket</code> via <code>CR6</code>; cannot read or overwrite REPL variables or board MMIO.</td>
    </tr>
    <tr>
      <td><strong>3. Thread.3 · REPL</strong><br><span style="color:#94a3b8;font-size:0.8em;">(REPL.Session)</span></td>
      <td>Backs the <strong>Pure Math REPL</strong> algebraic expression interface.</td>
      <td><strong>64 words</strong> (disjoint): <code>ans</code> plus up to 24 named Decimal10 variables.</td>
      <td>Calls the same <code>calculator.Pocket</code> via <code>CR6</code>; cannot read or overwrite HP-35's RPN stack or board MMIO.</td>
    </tr>
  </table>
</div>

<div class="sr-key-concept">
  <div class="sr-concept-title">Why Heap-First Thread Confinement Matters</div>
  <p>Cooperating abstractions inside a single Thread share that Thread's trust domain. When you need true isolation — like keeping two user sessions or mutually distrusting components apart — you place them in <strong>separate Threads</strong> with separate <code>CR5</code> Heaps. Hardware bounds checks on every <code>LOAD</code> and <code>STORE</code> keep each Thread inside its own heap.</p>
</div>

<div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-top:0.8rem;">
  <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openHp35()">Open HP-35 UI (Thread 2) &rarr;</button>
  <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openRepl()">Open Pure Math REPL (Thread 3) &rarr;</button>
  <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openDashboard()">Inspect Thread Strip on Dashboard &rarr;</button>
</div>`
            },
            {
                title: 'Two User Interfaces, One Live Machine (CHANGE)',
                subtitle: 'Watch HP-35 and Pure Math REPL switch Threads without losing a single value',
                type: 'change',
                content: `<p>Most web demos fake multiple apps with separate browser tabs or JavaScript objects. Here, switching between <strong>HP-35</strong> and <strong>Pure Math REPL</strong> (or clicking any Thread in the top <strong>Thread Strip</strong>) triggers a <code>CHANGE</code> Thread switch that updates <code>CR5</code> to that session's private heap.</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">Hands-On Experiment — Prove Isolation in 30 Seconds</div>
  <div class="sr-security-list">
    <div class="sr-sec-item"><span class="sr-sec-num">1</span><strong>Compute in HP-35 (Thread 2):</strong> Open HP-35 and press <code>2</code>, <strong>ENTER &uarr;</strong>, <code>3</code>, <strong>+</strong>. Result <code>5</code> is stored in <code>HP35.Session</code>'s private CR5 Heap.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">2</span><strong>Switch to Pure Math REPL (Thread 3):</strong> Click <strong>Pure Math</strong> (or click <code>Thread.3 · REPL</code> in the top Thread Strip). Type <code>let tax = 1.08</code> and then <code>25 * tax</code>. Result <code>27</code> and variable <code>tax</code> are stored in <code>REPL.Session</code>'s disjoint CR5 Heap.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">3</span><strong>Clear the REPL:</strong> Type <code>clear</code> in the REPL. Its private variable heap resets to empty — and reports that <code>HP35.Session</code> was untouched.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">4</span><strong>Switch back to HP-35:</strong> Your RPN stack still shows <code>5</code>! Even clearing Thread 3 could not disturb Thread 2's heap.</div>
  </div>
</div>

<div class="sr-key-concept" id="fpgaTutLiveSessionBox">
  <div class="sr-concept-title">Live Session State Right Now</div>
  <div id="fpgaTutLiveSessionBody" style="font-size:0.86rem;line-height:1.6;color:#cbd5e1;">Checking live Thread session state…</div>
  <div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-top:0.65rem;">
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.refreshLiveStatus()">Refresh Live State</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openHp35()">Try Step 1: HP-35 &rarr;</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openRepl()">Try Step 2: Pure Math REPL &rarr;</button>
  </div>
</div>`
            },
            {
                title: 'Shared Power: One calculator.Pocket Engine',
                subtitle: 'How two completely different UIs share one compiled Decimal10 LUMP safely',
                type: 'shared',
                content: `<p>Notice how different the two interfaces feel to a human:</p>
<ul style="margin:0.4rem 0 0.9rem 1.25rem;line-height:1.7;">
  <li><strong>HP-35</strong> is a postfix Reverse Polish Notation (RPN) calculator with a 4-register stack (<code>X, Y, Z, T</code>) and instant keystroke execution.</li>
  <li><strong>Pure Math REPL</strong> is an infix algebraic console with named variables (<code>let rate = 0.05</code>), nested expressions, and a running <code>ans</code> binding.</li>
</ul>
<p>Yet underneath, <strong>both UIs invoke the exact same compiled <code>calculator.Pocket</code> LUMP</strong> (Decimal10 arithmetic) via capability-gated <code>CALL</code> instructions through <code>CR6</code>.</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">Why Sharing Code Does Not Share State</div>
  <table class="sr-table">
    <tr><th>Property</th><th>How the Church Machine Enforces It</th></tr>
    <tr><td><strong>Read-Only Code (X / RX)</strong></td><td><code>calculator.Pocket</code> is entered through an Execute-only capability (<code>E-GT</code>). Neither UI can patch or modify its instructions.</td></tr>
    <tr><td><strong>Caller-Supplied Heap (CR5)</strong></td><td>When <code>Thread.2</code> calls <code>calculator.Pocket</code>, <code>CR5</code> points to HP-35's heap. When <code>Thread.3</code> calls it, <code>CR5</code> points to REPL's heap. The engine has no shared mutable global state.</td></tr>
    <tr><td><strong>Explicit C-List Only (CR6)</strong></td><td>Inside a called abstraction, <code>CR6</code> exposes only that abstraction's own declared C-List — never the caller's private capabilities.</td></tr>
    <tr><td><strong>Clean Epilogue (RETURN)</strong></td><td><code>RETURN</code> clears working capability registers according to its return mask and restores the caller's continuation from the protected Thread stack.</td></tr>
  </table>
</div>

<p>The result: <strong>zero duplicated math code</strong> in FPGA block RAM, and <strong>zero cross-session data leakage</strong> between the two user interfaces.</p>`
            },
            {
                title: 'Security in Silicon: Golden Tokens & Hardware Gates',
                subtitle: 'What the QMTECH Wukong Artix-7 FPGA checks on every instruction',
                type: 'security',
                content: `<p>Traditional CPUs treat pointers as raw integers — any code that can guess or corrupt an address can read or overwrite memory unless an OS intervenes. On the Church Machine FPGA, code never dereferences raw addresses. Every access goes through a <strong>32-bit Golden Token (GT)</strong> held in a Capability Register (<code>CR0–CR15</code>).</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">Hardware Checks Enforced by the Church Machine Core</div>
  <div class="sr-security-list">
    <div class="sr-sec-item"><span class="sr-sec-num">1</span><strong>Type, Version &amp; Integrity Checks:</strong> Every capability lookup validates the GT's type, 9-bit version/sequence counter, and the Namespace entry's <code>integrity32</code> word. A stale or revoked version faults immediately — hardware never silently rewrites versions.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">2</span><strong>Bounds &amp; Permission Gates:</strong> Every <code>LOAD</code>, <code>STORE</code>, <code>CALL</code>, and instruction fetch checks the active CR's base, limit, and permission bits (<code>R/W/X/L/S/E</code>). Crossing a heap boundary or invoking without permission triggers a hardware <strong>Hard Fault</strong>.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">3</span><strong>Zero MMIO Authority for Math Code:</strong> In <code>PocketFPGACompactCandidate</code>, both <code>calculator.Pocket</code> (Slot 5) and <code>example.PocketV1</code> (Slot 3) hold <strong>zero device/MMIO capabilities</strong>. Even if a math routine had a bug, it has no token for UART, LEDs, or board peripherals.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">4</span><strong>Strict Separation of Privilege:</strong> <code>calculator.System</code> (Slot 7) holds the bound UART text observer (<code>ARTIX7_MMIO_V1</code>) with <strong>no M-bit authority</strong>, while <code>ide.SecurityRegulator</code> (Slot 4) is the <strong>exclusive <code>M_BIT_DEV</code> holder</strong> that verifies, localizes, and publishes Lazy LUMPs.</div>
  </div>
</div>

<div class="sr-key-concept">
  <div class="sr-concept-title">Honest Scope of Security Evidence</div>
  <p>These capability, bounds, version, permission, and zero-MMIO checks are implemented and tested in the simulator and Artix-7 RTL paths (they are not a formal proof of total system isolation). Also note that the current <strong>FW=2 USB-Serial bridge</strong> carries plaintext frames between your PC and the Wukong board — authenticated encrypted transport (<strong>FW=3</strong>) is planned separately.</p>
</div>`
            },
            {
                title: 'FPGA Power: Compact Footprint & Lazy Load',
                subtitle: 'Inside PocketFPGACompactCandidate on the 25 MHz Artix-7 (XC7A100T)',
                type: 'fpga',
                content: `<p>Running on an FPGA means every kilobyte of on-chip Block RAM counts — and you don't want to resynthesize a bitstream every time software changes. <code>PocketFPGACompactCandidate</code> demonstrates how the Church Machine solves both problems at once.</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">PocketFPGACompactCandidate — Real Hardware Footprint</div>
  <table class="sr-table">
    <tr><th>Metric</th><th>Value</th><th>Why It Matters on FPGA</th></tr>
    <tr><td><strong>Target Board</strong></td><td>QMTECH Wukong V3 (Artix-7 XC7A100T · 25 MHz)</td><td>Maintained physical hardware release target; no bitstream change needed to load new software images.</td></tr>
    <tr><td><strong>Total RAM Envelope</strong></td><td>128 KiB (primary 64 KiB + idle peer 64 KiB)</td><td>Cleanly fits two Namespace regions inside on-chip FPGA memory.</td></tr>
    <tr><td><strong>Live at Boot</strong></td><td><strong>23.6 KiB</strong> (Boot.NS, Boot.Thread, calculator.System, ide.SecurityRegulator, example.PocketV1)</td><td>Leaves 25.5 KiB of free primary headroom even after reserving 16 KiB for Lazy load.</td></tr>
    <tr><td><strong>Compaction Savings</strong></td><td><strong>18 KiB</strong> vs 40 KiB API-only (<strong>22.5 KiB saved</strong>)</td><td>Stripping embedded source/metadata frames keeps runtime LUMPs lean without weakening runtime checks.</td></tr>
    <tr><td><strong>Lazy Delivery (DRX1)</strong></td><td><code>calculator.Pocket</code> (16 KiB) loaded on demand into Slot 5</td><td>Math engine isn't even present at boot — <code>ide.SecurityRegulator</code> verifies, localizes, and publishes it at runtime!</td></tr>
  </table>
</div>

<div class="sr-key-concept">
  <div class="sr-concept-title">Genesis Boot &amp; Direct Reception Custody</div>
  <p>When you click <strong>Load Pocket Image</strong> on the HP-35 view, the IDE verifies the bundled <code>PocketFPGACompactCandidate</code> image digest and its <code>DRX1</code> Lazy packet, uploads the 128 KiB image via Genesis framing over UART (~24 seconds at 115200 baud), and starts execution. During Lazy delivery, the FPGA enforces direct-reception custody so CPU code cannot read, write, or execute the staging region until <code>ide.SecurityRegulator</code> finishes verification and releases it.</p>
</div>`
            },
            {
                title: 'Try It Live on Your Wukong A7 FPGA',
                subtitle: 'Run the exact same calculator in the software Simulator or on physical Artix-7 silicon',
                type: 'live',
                content: `<p>You can experience the three-Thread, two-UI architecture immediately in the browser Simulator — and if your <strong>Wukong A7 FPGA</strong> is plugged in, you can switch HP-35 to <strong>Wukong FPGA</strong> and watch all three status dots turn green.</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">Live Wukong FPGA Status</div>
  <div id="fpgaTutHardwareStatus" style="font-size:0.86rem;line-height:1.65;color:#cbd5e1;">Checking Wukong FPGA bridge status…</div>
  <div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-top:0.7rem;">
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.refreshLiveStatus()">Refresh Board Status</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openHp35Fpga()">Open HP-35 in FPGA Mode &rarr;</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openRepl()">Open Pure Math REPL &rarr;</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openBuilderTesting()">Open Builder &rarr; Testing &rarr;</button>
  </div>
</div>

<div class="sr-key-concept">
  <div class="sr-concept-title">What the Three Green Dots on HP-35 Prove</div>
  <div class="sr-security-list">
    <div class="sr-sec-item"><span class="sr-sec-num">1</span><strong>Image load (green):</strong> Board RAM matches the verified <code>PocketFPGACompactCandidate</code> digest (<code>e2d021507637…</code>).</div>
    <div class="sr-sec-item"><span class="sr-sec-num">2</span><strong>Bridge setup (green):</strong> Authenticated USB-Serial bridge is connected to your physical Board UID in Genesis mode.</div>
    <div class="sr-sec-item"><span class="sr-sec-num">3</span><strong>Connection (green):</strong> End-to-end path is live, no Hard Fault, and the board is ready to execute Pocket calculator commands.</div>
  </div>
</div>`
            },
            {
                title: 'Summary — Why a Church Machine FPGA Changes the Game',
                subtitle: 'Hardware-enforced capability security without an operating system',
                type: 'summary',
                content: `<p>With just <strong>three Threads</strong>, <strong>two user interfaces</strong>, and <strong>one shared math LUMP</strong>, you have seen the core thesis of the Church Machine running on real Artix-7 silicon:</p>

<div class="sr-key-concept">
  <div class="sr-concept-title">Traditional CPU + OS vs. Church Machine FPGA</div>
  <table class="sr-table">
    <tr><th>Dimension</th><th>Traditional CPU + OS</th><th>Church Machine FPGA</th></tr>
    <tr><td><strong>UI / Session Isolation</strong></td><td>Heavy processes, virtual memory page tables, kernel context switches</td><td>Lightweight Threads with disjoint <code>CR5</code> Heaps switched via <code>CHANGE</code></td></tr>
    <tr><td><strong>Shared Libraries</strong></td><td>Dynamic linker + shared address space risks</td><td>Read-only <code>E-GT</code> LUMP (<code>calculator.Pocket</code>) called through <code>CR6</code> with zero shared mutable state</td></tr>
    <tr><td><strong>Hardware / MMIO Access</strong></td><td>Kernel drivers + ambient root privileges</td><td>Explicit capability tokens only — math engine has <strong>zero</strong> MMIO tokens; <code>ide.SecurityRegulator</code> alone holds <code>M_BIT_DEV</code></td></tr>
    <tr><td><strong>Memory Footprint</strong></td><td>Megabytes of kernel + runtime overhead</td><td><strong>23.6 KiB</strong> live at boot + <strong>16 KiB</strong> Lazy-loaded math engine inside a 128 KiB FPGA RAM envelope</td></tr>
    <tr><td><strong>Software Updates</strong></td><td>Full firmware reflash or OS package stack</td><td>Genesis whole-image load or verified <code>DRX1</code> Lazy packets — <strong>zero FPGA bitstream changes</strong></td></tr>
  </table>
</div>

<div class="sr-key-concept">
  <div class="sr-concept-title">Explore Next</div>
  <div style="display:flex;flex-wrap:wrap;gap:0.5rem;margin-top:0.5rem;">
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openHp35()">Launch HP-35 &rarr;</button>
    <button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.openRepl()">Launch Pure Math REPL &rarr;</button>
    <button class="btn btn-tutorial" onclick="selectTutorial('thread')">Threads Deep Dive &rarr;</button>
    <button class="btn btn-tutorial" onclick="selectTutorial('security')">Security Tutorial &rarr;</button>
    <button class="btn btn-tutorial" onclick="selectTutorial('namespace')">Namespace Tutorial &rarr;</button>
  </div>
</div>`
            }
        ];
    }

    openHp35() {
        if (typeof switchView === 'function') switchView('repl');
        if (typeof switchMathMode === 'function') switchMathMode('hp35');
    }

    openHp35Fpga() {
        if (typeof switchView === 'function') switchView('repl');
        if (typeof switchMathMode === 'function') switchMathMode('hp35');
        if (typeof hp35SetMode === 'function') hp35SetMode('fpga');
    }

    openRepl() {
        if (typeof switchView === 'function') switchView('repl');
        if (typeof switchMathMode === 'function') switchMathMode('interactive');
    }

    openDashboard() {
        if (typeof switchView === 'function') switchView('dashboard');
    }

    openBuilderTesting() {
        if (typeof switchView === 'function') switchView('builder');
        if (typeof switchBuilderViewTab === 'function') switchBuilderViewTab('testing');
    }

    async refreshLiveStatus() {
        const sessEl = typeof document !== 'undefined' ? document.getElementById('fpgaTutLiveSessionBody') : null;
        if (sessEl) {
            const mb = typeof window !== 'undefined' ? window.MathSessionBridge : null;
            if (mb && typeof mb.getSnapshot === 'function') {
                const snap = mb.getSnapshot();
                const hp35X = snap.hp35Heap ? snap.hp35Heap.x : '0';
                const replVars = snap.replHeap ? Object.keys(snap.replHeap) : [];
                const replAns = snap.replHeap && snap.replHeap.ans ? snap.replHeap.ans.text : '0';
                sessEl.innerHTML =
                    `<div><strong>Active Thread:</strong> ${snap.activeThreadName || snap.activeSession} &middot; <strong>CHANGE switches:</strong> ${snap.changeCount || 0}</div>` +
                    `<div><strong>HP35.Session CR5 Heap:</strong> <code>X = ${hp35X}</code> &nbsp;|&nbsp; <strong>REPL.Session CR5 Heap:</strong> <code>ans = ${replAns}</code> (${replVars.length} slot${replVars.length === 1 ? '' : 's'})</div>` +
                    `<div style="color:#94a3b8;font-size:0.8rem;margin-top:0.2rem;">${snap.lastChangeNote || 'Ready'}</div>`;
            } else {
                sessEl.innerHTML = 'Open <strong>HP-35</strong> or <strong>Pure Math REPL</strong> to boot the live three-Thread session simulator.';
            }
        }

        const hwEl = typeof document !== 'undefined' ? document.getElementById('fpgaTutHardwareStatus') : null;
        if (hwEl) {
            const bridge = typeof window !== 'undefined' ? window.HP35PocketBridge : null;
            if (bridge && typeof bridge.fetchFpgaStatus === 'function') {
                try {
                    const fp = await bridge.fetchFpgaStatus();
                    if (fp && fp.connectionReady) {
                        hwEl.innerHTML =
                            `<span style="color:#4ade80;font-weight:700;">&#9679; Connected &amp; Ready</span> &mdash; Board <strong>${fp.deviceUid || 'Wukong A7'}</strong> has <strong>${fp.imageCheck ? fp.imageCheck.label : 'PocketFPGACompactCandidate'}</strong> loaded (Genesis ${fp.genesisState || 'ready'}).`;
                    } else if (fp && fp.bridgeConnected) {
                        hwEl.innerHTML =
                            `<span style="color:#fbbf24;font-weight:700;">&#9679; Bridge Connected</span> &mdash; Board <strong>${fp.deviceUid || 'Wukong A7'}</strong> is online (${fp.imageCheck ? fp.imageCheck.detail : 'image not loaded yet'}). Open <strong>HP-35 in FPGA Mode</strong> and click <strong>Load Pocket Image</strong>.`;
                    } else {
                        hwEl.innerHTML =
                            `<span style="color:#94a3b8;font-weight:700;">&#9679; No physical board connected right now</span> &mdash; You can run the full three-Thread demo in <strong>Simulator (Pocket)</strong> mode, or connect your Wukong A7 bridge to run on real silicon.`;
                    }
                } catch (_) {
                    hwEl.innerHTML = 'Could not query board bridge status right now. Try <strong>Refresh Board Status</strong> or use Simulator mode.';
                }
            } else {
                hwEl.innerHTML = 'Open <strong>HP-35</strong> to inspect live Wukong A7 FPGA status.';
            }
        }
    }

    goToStep(idx) {
        if (idx < 0 || idx >= this.steps.length) return;
        this.currentStep = idx;
        this.render('tutorialView');
    }

    render(containerId) {
        const container = document.getElementById(containerId);
        if (!container) return;

        const stepIdx = Math.max(0, Math.min(this.currentStep, this.steps.length - 1));
        this.currentStep = stepIdx;
        const step = this.steps[stepIdx];

        let html = '<div class="sr-wrapper">';
        html += '<div class="sr-header">';
        html += '<h2>Three Threads &amp; Two UIs &mdash; FPGA Power &amp; Security</h2>';
        html += '<p class="sr-tagline">Boot.Thread &middot; Thread.2 (HP-35) &middot; Thread.3 (Pure Math REPL) on the Church Machine Artix-7 FPGA</p>';
        html += '<div class="sr-controls">';
        html += `<button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.stepBack()" ${stepIdx <= 0 ? 'disabled' : ''}>&laquo; Back</button>`;
        html += `<span class="tutorial-progress">${stepIdx + 1} / ${this.steps.length}</span>`;
        html += `<button class="btn btn-tutorial" onclick="fpgaThreadsTutorial.stepForward()">${stepIdx >= this.steps.length - 1 ? 'Restart' : 'Next &raquo;'}</button>`;
        html += '</div>';

        // Clickable step navigation pills
        html += '<div data-tut-own-pills="1" style="display:flex;flex-wrap:wrap;gap:0.3rem;margin-top:0.65rem;justify-content:center;">';
        this.steps.forEach((s, i) => {
            const active = i === stepIdx;
            html += `<button onclick="fpgaThreadsTutorial.goToStep(${i})" style="padding:0.2rem 0.55rem;font-size:0.74rem;border-radius:4px;cursor:pointer;border:1px solid ${active ? '#daa520' : 'rgba(218,165,32,0.28)'};background:${active ? 'rgba(218,165,32,0.24)' : 'rgba(0,0,0,0.22)'};color:${active ? '#f8e3a3' : '#9ca3af'};">${i + 1}. ${s.title.split('—')[0].split(':')[0].trim()}</button>`;
        });
        html += '</div>';
        html += '</div>';

        html += '<div class="sr-body">';
        html += `<div class="sr-step-container sr-type-${step.type}">`;
        html += `<div class="sr-step-title">${step.title}</div>`;
        if (step.subtitle) html += `<div class="sr-step-subtitle">${step.subtitle}</div>`;
        html += `<div class="sr-step-content">${step.content}</div>`;
        html += '</div>';
        html += '</div>';
        html += '</div>';

        container.innerHTML = html;

        if (typeof container.querySelectorAll === 'function') {
            container.querySelectorAll('.fpga-arch-node[data-arch-module]').forEach((node) => {
                const modId = node.getAttribute('data-arch-module');
                node.addEventListener('mouseenter', () => this.showArchModal(modId, false));
                node.addEventListener('mouseleave', (e) => this.scheduleHideArchModal(e));
                node.addEventListener('focus', () => this.showArchModal(modId, false));
                node.addEventListener('click', (e) => {
                    if (e && e.stopPropagation) e.stopPropagation();
                    this.showArchModal(modId, true);
                });
            });
        }

        if (step.type === 'change' || step.type === 'live') {
            this.refreshLiveStatus();
        }
    }

    stepForward() {
        if (this.currentStep >= this.steps.length - 1) {
            this.currentStep = 0;
        } else {
            this.currentStep++;
        }
        this.render('tutorialView');
    }

    stepBack() {
        if (this.currentStep <= 0) return;
        this.currentStep--;
        this.render('tutorialView');
    }

    reset() {
        this.currentStep = 0;
        this.render('tutorialView');
    }
}

if (typeof window !== 'undefined') {
    window.FpgaThreadsTutorial = FpgaThreadsTutorial;
}
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { FpgaThreadsTutorial };
}
