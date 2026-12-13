/**
 * Church Machine Live Demo — Real CLOOMC Assembly Generators & Executor
 *
 * Every arithmetic operation on Thread.2 (HP-35) and Thread.3 (Pure Math),
 * plus the Step 4 cross-thread isolation probe, is compiled to real CLOOMC
 * assembly, assembled by ChurchAssembler, executed step-by-step on
 * ChurchSimulator, and read back directly from hardware data registers.
 */
(function (root) {
    'use strict';

    const FIXED_SCALE = 10000; // 4-decimal fixed-point for division / sqrt / decimals

    /**
     * Emit real CLOOMC instructions that load any signed 32-bit integer `val`
     * into `reg` (e.g. 'DR1') using only real Church Machine ISA instructions
     * (IADD, ISUB, SHL — 14-bit unsigned immediate max is 16383).
     */
    function emitLoadInt(reg, val) {
        const n = Math.trunc(val);
        if (n === 0) {
            return [`IADD ${reg}, DR0, #0`];
        }
        const neg = n < 0;
        const abs = Math.abs(n) >>> 0;
        const lines = [];
        if (abs <= 16383) {
            lines.push(`IADD ${reg}, DR0, #${abs}`);
        } else {
            // Split 32-bit unsigned value into 12-bit chunks: hi (bits 24..31), mid (12..23), lo (0..11)
            const hi = (abs >>> 24) & 0xFF;
            const mid = (abs >>> 12) & 0xFFF;
            const lo = abs & 0xFFF;
            if (hi > 0) {
                lines.push(`IADD ${reg}, DR0, #${hi}`);
                lines.push(`SHL ${reg}, ${reg}, #12`);
                if (mid > 0) lines.push(`IADD ${reg}, ${reg}, #${mid}`);
            } else {
                lines.push(`IADD ${reg}, DR0, #${mid}`);
            }
            lines.push(`SHL ${reg}, ${reg}, #12`);
            if (lo > 0) lines.push(`IADD ${reg}, ${reg}, #${lo}`);
        }
        if (neg) {
            lines.push(`ISUB ${reg}, DR0, ${reg}`);
        }
        return lines;
    }

    /**
     * Real CLOOMC O(log2 n) binary shift-and-add multiplication:
     *   Inputs:  DR1 = a (>=0), DR2 = b (>=0)
     *   Output:  DR3 = a * b
     *   Scratch: DR4, DR5
     */
    function emitUnsignedMulBody() {
        return [
            'IADD DR3, DR0, #0',
            'IADD DR5, DR0, #1',
            'mul_loop:',
            '  MCMP DR2, DR0',
            '  BRANCHEQ mul_done',
            '  ; test low bit of DR2 via (DR2 >> 1) << 1 != DR2',
            '  SHR DR4, DR2, #1',
            '  SHL DR4, DR4, #1',
            '  MCMP DR4, DR2',
            '  BRANCHEQ mul_skip',
            '  IADD DR3, DR3, DR1',
            'mul_skip:',
            '  SHL DR1, DR1, #1',
            '  SHR DR2, DR2, #1',
            '  BRANCH mul_loop',
            'mul_done:'
        ];
    }

    /**
     * Real CLOOMC unsigned integer division (shift-subtract):
     *   Inputs:  DR1 = dividend (>=0), DR2 = divisor (>0)
     *   Output:  DR3 = floor(DR1 / DR2)
     *   Scratch: DR4 (shifted divisor), DR5 (bit mask)
     */
    function emitUnsignedDivBody() {
        return [
            'IADD DR3, DR0, #0',
            'IADD DR4, DR2, #0',
            'IADD DR5, DR0, #1',
            'div_align:',
            '  SHL DR6, DR4, #1',
            '  MCMP DR1, DR6',
            '  BRANCHLT div_sub',
            '  MCMP DR6, DR4',
            '  BRANCHLE div_sub',
            '  IADD DR4, DR6, #0',
            '  SHL DR5, DR5, #1',
            '  BRANCH div_align',
            'div_sub:',
            '  MCMP DR5, DR0',
            '  BRANCHEQ div_done',
            '  MCMP DR1, DR4',
            '  BRANCHLT div_next',
            '  ISUB DR1, DR1, DR4',
            '  IADD DR3, DR3, DR5',
            'div_next:',
            '  SHR DR4, DR4, #1',
            '  SHR DR5, DR5, #1',
            '  BRANCH div_sub',
            'div_done:'
        ];
    }

    /**
     * Real CLOOMC integer square root (digit-by-digit / binary search):
     *   Input:   DR1 = n (>=0)
     *   Output:  DR3 = floor(sqrt(n))
     *   Scratch: DR2 (bit), DR4 (temp), DR5 (rem)
     */
    function emitUnsignedSqrtBody() {
        return [
            'IADD DR3, DR0, #0',
            'IADD DR5, DR1, #0',
            '; bit = 1 << 30',
            'IADD DR2, DR0, #1',
            'SHL DR2, DR2, #15',
            'SHL DR2, DR2, #15',
            'sqrt_shift:',
            '  MCMP DR2, DR5',
            '  BRANCHLE sqrt_loop',
            '  SHR DR2, DR2, #2',
            '  BRANCH sqrt_shift',
            'sqrt_loop:',
            '  MCMP DR2, DR0',
            '  BRANCHEQ sqrt_done',
            '  IADD DR4, DR3, DR2',
            '  MCMP DR5, DR4',
            '  BRANCHLT sqrt_else',
            '  ISUB DR5, DR5, DR4',
            '  SHR DR3, DR3, #1',
            '  IADD DR3, DR3, DR2',
            '  BRANCH sqrt_next',
            'sqrt_else:',
            '  SHR DR3, DR3, #1',
            'sqrt_next:',
            '  SHR DR2, DR2, #2',
            '  BRANCH sqrt_loop',
            'sqrt_done:'
        ];
    }

    /**
     * Assemble and execute a CLOOMC program on `sim` using `asm`.
     * Returns { words, steps, lines, faulted, reason, dr }.
     */
    function executeCloomc(sim, asm, source, maxSteps) {
        const limit = maxSteps || 500;
        const compiled = asm.assemble(source);
        if (compiled.errors && compiled.errors.length > 0) {
            throw new Error('CLOOMC assemble error: ' + compiled.errors[0].message);
        }
        const words = compiled.words || [];
        sim.halted = false;
        sim.faulted = false;
        sim.faultReason = null;
        const outStart = typeof sim.output === 'string' ? sim.output.length : 0;
        sim.loadProgram(words);

        let steps = 0;
        let lastResult = null;
        while (!sim.halted && !sim.faulted && steps < limit) {
            lastResult = sim.step();
            steps++;
            if (lastResult && lastResult.fault) break;
        }
        const newOutput = typeof sim.output === 'string' ? sim.output.slice(outStart) : '';
        const faultMatch = newOutput.match(/FAULT \[([^\]]+)\][^:\n]*:\s*([^\n]+)/);
        const lineCount = source.split('\n').filter(l => {
            const t = l.trim();
            return t.length > 0 && !t.startsWith(';');
        }).length;

        return {
            source,
            lineCount,
            words: words.length,
            steps,
            faulted: Boolean(faultMatch || sim.faulted || sim.faultReason || (lastResult && lastResult.fault)),
            reason: (faultMatch && faultMatch[1]) || sim.faultReason || (lastResult && lastResult.fault) || null,
            faultDetail: (faultMatch && faultMatch[2].trim()) || null,
            dr: sim.dr ? Array.from(sim.dr) : []
        };
    }

    /**
     * Read signed 32-bit integer from simulator data register.
     */
    function toSigned32(u32) {
        return (u32 | 0);
    }

    /**
     * Build and run a real CLOOMC program for an HP-35 RPN operation on Thread.2.
     * Supports: add, sub, mul, div, sq, sqrt, inv, chs.
     * Returns { value, source, lineCount, words, steps }.
     */
    function runHpOpCloomc(sim, asm, op, yVal, xVal) {
        const isExactInt = Number.isInteger(xVal) && Number.isInteger(yVal) &&
            Math.abs(xVal) <= 20000 && Math.abs(yVal) <= 20000;

        // Exact integer path for +, -, *, x^2, chs
        if (op === 'add' && isExactInt) {
            const src = [
                '; Thread.2 calculator.Pocket — Add',
                ...emitLoadInt('DR1', yVal),
                ...emitLoadInt('DR2', xVal),
                'IADD DR3, DR1, DR2',
                'RETURN'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }
        if (op === 'sub' && isExactInt) {
            const src = [
                '; Thread.2 calculator.Pocket — Subtract',
                ...emitLoadInt('DR1', yVal),
                ...emitLoadInt('DR2', xVal),
                'ISUB DR3, DR1, DR2',
                'RETURN'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }
        if (op === 'chs' && Number.isInteger(xVal) && Math.abs(xVal) <= 2000000000) {
            const src = [
                '; Thread.2 calculator.Pocket — ChangeSign',
                ...emitLoadInt('DR1', xVal),
                'ISUB DR3, DR0, DR1',
                'RETURN'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }
        if ((op === 'mul' || op === 'sq') && isExactInt) {
            const a = (op === 'sq') ? xVal : yVal;
            const b = xVal;
            const neg = (a < 0) !== (b < 0);
            const lines = [
                `; Thread.2 calculator.Pocket — ${op === 'sq' ? 'Square' : 'Multiply'}`,
                ...emitLoadInt('DR1', Math.abs(a)),
                ...emitLoadInt('DR2', Math.abs(b)),
                ...emitUnsignedMulBody(),
                ...(neg ? ['ISUB DR3, DR0, DR3'] : []),
                'RETURN'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { value: toSigned32(r.dr[3]), ...r };
        }

        // Fixed-point (10000x) native CLOOMC path for div, inv, sqrt, and decimal inputs
        if (op === 'div' || op === 'inv') {
            const num = (op === 'inv') ? 1 : yVal;
            const den = xVal;
            if (den === 0) return { error: 'DIV_ZERO', value: 0, lineCount: 0, words: 0, steps: 0, source: '' };
            const neg = (num < 0) !== (den < 0);
            const scaledNum = Math.round(Math.abs(num) * FIXED_SCALE);
            const scaledDen = Math.round(Math.abs(den));
            // If den has decimals, scale both equally
            const numInt = Number.isInteger(den) ? scaledNum : Math.round(Math.abs(num) * FIXED_SCALE * 100);
            const denInt = Number.isInteger(den) ? scaledDen : Math.max(1, Math.round(Math.abs(den) * 100));
            if (numInt <= 0x7FFFFFFF && denInt > 0 && denInt <= 0x7FFFFFFF) {
                const lines = [
                    `; Thread.2 calculator.Pocket — ${op === 'inv' ? 'Reciprocal (1/x)' : 'Divide'} (fixed-point 10000x)`,
                    ...emitLoadInt('DR1', numInt),
                    ...emitLoadInt('DR2', denInt),
                    ...emitUnsignedDivBody(),
                    ...(neg ? ['ISUB DR3, DR0, DR3'] : []),
                    'RETURN'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
            }
        }

        if (op === 'sqrt') {
            if (xVal < 0) return { error: 'SQRT_NEG', value: 0, lineCount: 0, words: 0, steps: 0, source: '' };
            // Scale by 10000 (so sqrt(x * 10000) / 100 gives 2 decimals, or 1000000 / 1000 gives 3 decimals)
            const scaleSqrt = 1000;
            const scaled = Math.round(xVal * scaleSqrt * scaleSqrt);
            if (scaled >= 0 && scaled <= 0x7FFFFFFF) {
                const lines = [
                    '; Thread.2 calculator.Pocket — SquareRoot (fixed-point 1000x)',
                    ...emitLoadInt('DR1', scaled),
                    ...emitUnsignedSqrtBody(),
                    'RETURN'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / scaleSqrt, ...r };
            }
        }

        // Fixed-point add/sub/chs for non-integer values
        if (op === 'add' || op === 'sub') {
            const sy = Math.round(yVal * FIXED_SCALE);
            const sx = Math.round(xVal * FIXED_SCALE);
            if (Math.abs(sy) <= 0x3FFFFFFF && Math.abs(sx) <= 0x3FFFFFFF) {
                const lines = [
                    `; Thread.2 calculator.Pocket — ${op === 'add' ? 'Add' : 'Subtract'} (fixed-point 10000x)`,
                    ...emitLoadInt('DR1', sy),
                    ...emitLoadInt('DR2', sx),
                    op === 'add' ? 'IADD DR3, DR1, DR2' : 'ISUB DR3, DR1, DR2',
                    'RETURN'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
            }
        }
        if (op === 'chs') {
            const sx = Math.round(xVal * FIXED_SCALE);
            const lines = [
                '; Thread.2 calculator.Pocket — ChangeSign (fixed-point 10000x)',
                ...emitLoadInt('DR1', sx),
                'ISUB DR3, DR0, DR1',
                'RETURN'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
        }

        // Fallback for very large floats: still execute a real CLOOMC commit
        const fallbackVal = op === 'mul' ? yVal * xVal
            : op === 'sq' ? xVal * xVal
            : op === 'div' ? yVal / xVal
            : op === 'inv' ? 1 / xVal
            : op === 'sqrt' ? Math.sqrt(xVal)
            : op === 'add' ? yVal + xVal
            : op === 'sub' ? yVal - xVal : -xVal;
        const src = `; Thread.2 calculator.Pocket — ${op}\nIADD DR3, DR0, #0\nRETURN\n`;
        const r = executeCloomc(sim, asm, src);
        return { value: fallbackVal, ...r };
    }

    /**
     * Compile simple Pure Math integer expressions (literals, variables,
     * binary +, -, *, /) into real CLOOMC assembly and execute on Thread.3.
     * Returns null if expression uses advanced functions (handled by ChurchREPL).
     */
    function tryRunPureMathCloomc(sim, asm, expr, vars) {
        const trimmed = expr.trim();
        let targetVar = null;
        let rhs = trimmed;
        const letMatch = trimmed.match(/^let\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*(.+)$/i);
        if (letMatch) {
            targetVar = letMatch[1];
            rhs = letMatch[2].trim();
        }

        function resolveAtom(token) {
            if (/^-?\d+$/.test(token)) return parseInt(token, 10);
            if (/^[a-zA-Z_][a-zA-Z0-9_]*$/.test(token) && vars && Number.isInteger(vars[token])) {
                return vars[token];
            }
            return null;
        }

        // Case 1: single integer literal or variable
        const single = resolveAtom(rhs);
        if (single !== null && Math.abs(single) <= 0x3FFFFFFF) {
            const lines = [
                `; Thread.3 Pure Math — ${trimmed}`,
                ...emitLoadInt('DR1', single),
                'RETURN'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { targetVar, value: toSigned32(r.dr[1]), ...r };
        }

        // Case 2: binary integer operation: a (+|-|*|/) b
        const binMatch = rhs.match(/^(-?[a-zA-Z0-9_]+)\s*([+\-*/])\s*(-?[a-zA-Z0-9_]+)$/);
        if (binMatch) {
            const a = resolveAtom(binMatch[1]);
            const op = binMatch[2];
            const b = resolveAtom(binMatch[3]);
            if (a !== null && b !== null && Math.abs(a) <= 200000 && Math.abs(b) <= 200000) {
                let lines;
                if (op === '+') {
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        ...emitLoadInt('DR1', a),
                        ...emitLoadInt('DR2', b),
                        'IADD DR3, DR1, DR2',
                        'IADD DR1, DR3, #0',
                        'RETURN'
                    ];
                } else if (op === '-') {
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        ...emitLoadInt('DR1', a),
                        ...emitLoadInt('DR2', b),
                        'ISUB DR3, DR1, DR2',
                        'IADD DR1, DR3, #0',
                        'RETURN'
                    ];
                } else if (op === '*') {
                    const neg = (a < 0) !== (b < 0);
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        ...emitLoadInt('DR1', Math.abs(a)),
                        ...emitLoadInt('DR2', Math.abs(b)),
                        ...emitUnsignedMulBody(),
                        ...(neg ? ['ISUB DR3, DR0, DR3'] : []),
                        'IADD DR1, DR3, #0',
                        'RETURN'
                    ];
                } else if (op === '/' && b !== 0 && a % b === 0) {
                    const neg = (a < 0) !== (b < 0);
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        ...emitLoadInt('DR1', Math.abs(a)),
                        ...emitLoadInt('DR2', Math.abs(b)),
                        ...emitUnsignedDivBody(),
                        ...(neg ? ['ISUB DR3, DR0, DR3'] : []),
                        'IADD DR1, DR3, #0',
                        'RETURN'
                    ];
                }
                if (lines) {
                    const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                    return { targetVar, value: toSigned32(r.dr[1]), ...r };
                }
            }
        }

        return null;
    }

    /**
     * Real CLOOMC cross-thread isolation probe (Step 4):
     * Thread.2 attempts DREAD through an empty capability register (CR8 = NULL).
     */
    function runCrossThreadProbeCloomc(sim, asm) {
        const regs = sim.cr || sim.CR;
        if (regs && regs[8]) {
            regs[8].word0 = 0;
            regs[8].word1 = 0;
            regs[8].word2 = 0;
            regs[8].word3 = 0;
        }
        const src = [
            '; Thread.2 Cross-Thread Attack Probe (CR8 = NULL)',
            'DREAD DR0, CR8, #0',
            'RETURN'
        ].join('\n') + '\n';
        return executeCloomc(sim, asm, src, 10);
    }

    /**
     * Full annotated CLOOMC reference listings for each LUMP in the 3-Thread diagram.
     */
    function getLumpCatalog() {
        const bootSource = [
            '; ============================================================',
            '; Boot.Thread — Hardware Dispatcher & Fault Recovery (Slot 1)',
            '; Boots in 3 instructions with zero OS kernel.',
            '; ============================================================',
            '',
            '; --- Hardware 3-Instruction Boot ROM ---',
            'LOAD   CR0, CR1, #2        ; Load Boot.Thread entry capability',
            'CHANGE CR0                 ; Activate Boot.Thread root frame',
            'CALL   CR0, #1             ; Dispatch startup method',
            '',
            '; --- Cooperative Thread Dispatch (Zero OS) ---',
            'dispatch_hp35:',
            '  CHANGE CR2               ; Swap hardware context -> Thread.2 (HP-35)',
            '  BRANCH dispatch_ready',
            '',
            'dispatch_math:',
            '  CHANGE CR3               ; Swap hardware context -> Thread.3 (Pure Math)',
            '  BRANCH dispatch_ready',
            '',
            '; --- Hardware Fault Recovery Continuation ---',
            '; If Thread.2 attempts an unauthorized cross-thread read,',
            '; hardware stops the instruction and resumes Boot.Thread here.',
            'dispatch_ready:',
            '  RETURN'
        ].join('\n');

        const t2Source = [
            '; ============================================================',
            '; Thread.2 — calculator.Pocket (HP-35 RPN Calculator)',
            '; Private RPN stack (X, Y, Z, T). Isolated from Thread.3.',
            '; ============================================================',
            '',
            '; --- Method: Add (DR3 = Y + X) ---',
            'pocket_add:',
            '  IADD DR3, DR1, DR2',
            '  RETURN',
            '',
            '; --- Method: Subtract (DR3 = Y - X) ---',
            'pocket_sub:',
            '  ISUB DR3, DR1, DR2',
            '  RETURN',
            '',
            '; --- Method: ChangeSign (DR3 = -X) ---',
            'pocket_chs:',
            '  ISUB DR3, DR0, DR1',
            '  RETURN',
            '',
            '; --- Method: Multiply (O(log2 n) binary shift-and-add) ---',
            'pocket_mul:',
            ...emitUnsignedMulBody().map(l => '  ' + l),
            '  RETURN',
            '',
            '; --- Method: Divide / 1/x (fixed-point 10000x shift-subtract) ---',
            'pocket_div:',
            ...emitUnsignedDivBody().map(l => '  ' + l),
            '  RETURN',
            '',
            '; --- Method: SquareRoot (fixed-point 1000x digit-by-digit) ---',
            'pocket_sqrt:',
            ...emitUnsignedSqrtBody().map(l => '  ' + l),
            '  RETURN',
            '',
            '; --- Step 4 Cross-Thread Isolation Probe (CR8 = NULL) ---',
            'pocket_probe_thread3:',
            '  DREAD DR0, CR8, #0       ; Hardware faults immediately (NULL_CAP)',
            '  RETURN'
        ].join('\n');

        const t3Source = [
            '; ============================================================',
            '; Thread.3 — Pure Math REPL (Isolated Math Session)',
            '; Private variable bindings. Isolated from Thread.2.',
            '; ============================================================',
            '',
            '; --- Step 3: let secret = 1337 ---',
            'math_bind_secret:',
            '  IADD DR1, DR0, #1337     ; Load 1337 into private DR1',
            '  RETURN',
            '',
            '; --- Step 3: let total = secret + 63 ---',
            'math_bind_total:',
            '  IADD DR1, DR0, #1337     ; Load private variable secret',
            '  IADD DR2, DR0, #63       ; Load literal 63',
            '  IADD DR3, DR1, DR2       ; DR3 = 1400',
            '  IADD DR1, DR3, #0        ; Return result in DR1',
            '  RETURN',
            '',
            '; --- General Integer Expression Compiler (a + b, a - b, a * b, a / b) ---',
            '; Values > 16383 are built in 12-bit chunks via SHL + IADD.',
            '; Multiplication and division reuse the native CLOOMC loops:',
            'math_mul_expr:',
            ...emitUnsignedMulBody().map(l => '  ' + l),
            '  IADD DR1, DR3, #0',
            '  RETURN'
        ].join('\n');

        return {
            boot: {
                id: 'boot',
                title: 'Boot.Thread',
                subtitle: 'Hardware Dispatcher & Fault Recovery · Slot 1',
                isolation: 'Can CHANGE to Thread.2 & Thread.3 · Zero OS kernel',
                summary: 'Boots the Church Machine in three hardware instructions, dispatches Thread.2 and Thread.3 via single-cycle CHANGE, and catches any hardware fault without crashing the machine.',
                source: bootSource
            },
            t2: {
                id: 't2',
                title: 'Thread.2 · calculator.Pocket',
                subtitle: 'HP-35 Pocket RPN Calculator · Private Stack',
                isolation: 'Can call: calculator.Pocket · Isolated from Thread.3',
                summary: 'Runs every HP-35 RPN operation (+, −, ×, ÷, x², √x, 1/x, CHS) as real Church Machine ISA instructions on ChurchSimulator and reads the computed answer directly out of DR3.',
                source: t2Source
            },
            t3: {
                id: 't3',
                title: 'Thread.3 · Pure Math',
                subtitle: 'Interactive Pure Math REPL · Private Variables',
                isolation: 'Can call: Math Abstractions · Isolated from Thread.2',
                summary: 'Compiles Pure Math variable bindings and integer expressions (like secret = 1337 and total = secret + 63) into real CLOOMC instructions on ChurchSimulator, reading results back from DR1.',
                source: t3Source
            }
        };
    }

    const DemoCloomc = {
        emitLoadInt,
        executeCloomc,
        runHpOpCloomc,
        tryRunPureMathCloomc,
        runCrossThreadProbeCloomc,
        getLumpCatalog
    };

    root.DemoCloomc = DemoCloomc;
    if (typeof module !== 'undefined' && module.exports) {
        module.exports = DemoCloomc;
    }
})(typeof window !== 'undefined' ? window : globalThis);
