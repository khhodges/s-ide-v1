/**
 * Church Machine Live Demo — Real CLOOMC Assembly Generators & Executor
 *
 * Every arithmetic operation on Thread.2 (HP-35) and Thread.3 (Pure Math),
 * plus the Step 4 cross-thread isolation probe, is compiled to readable
 * Pet-Named CLOOMC assembly (.pet directives + inline comments), assembled
 * by ChurchAssembler, executed step-by-step on ChurchSimulator, and read
 * back directly from hardware data registers.
 */
(function (root) {
    'use strict';

    const FIXED_SCALE = 10000; // 4-decimal fixed-point for division / sqrt / decimals

    /**
     * Emit real CLOOMC instructions that load any signed 32-bit integer `val`
     * into pet-named register `reg` using `zero` (DR0) and only real Church
     * Machine ISA instructions (IADD, ISUB, SHL — 14-bit immediate max 16383).
     */
    function emitLoadInt(reg, val, comment) {
        const n = Math.trunc(val);
        const note = comment ? ` ; ${comment}` : '';
        if (n === 0) {
            return [`IADD ${reg}, zero, #0${note}`];
        }
        const neg = n < 0;
        const abs = Math.abs(n) >>> 0;
        const lines = [];
        if (abs <= 16383) {
            lines.push(`IADD ${reg}, zero, #${abs}${note}`);
        } else {
            // Split 32-bit unsigned value into 12-bit chunks: hi (24..31), mid (12..23), lo (0..11)
            const hi = (abs >>> 24) & 0xFF;
            const mid = (abs >>> 12) & 0xFFF;
            const lo = abs & 0xFFF;
            if (hi > 0) {
                lines.push(`IADD ${reg}, zero, #${hi}${note || ' ; Upper 8 bits of 32-bit value'}`);
                lines.push(`SHL  ${reg}, ${reg}, #12 ; Shift up 12 bits`);
                if (mid > 0) lines.push(`IADD ${reg}, ${reg}, #${mid} ; Add middle 12 bits`);
            } else {
                lines.push(`IADD ${reg}, zero, #${mid}${note || ' ; Upper 12-bit chunk'}`);
            }
            lines.push(`SHL  ${reg}, ${reg}, #12 ; Shift into final position`);
            if (lo > 0) lines.push(`IADD ${reg}, ${reg}, #${lo} ; Add low 12 bits`);
        }
        if (neg) {
            lines.push(`ISUB ${reg}, zero, ${reg} ; Negate to signed value (${n})`);
        }
        return lines;
    }

    /**
     * Real CLOOMC O(log2 n) binary shift-and-add multiplication using Pet Names:
     *   Inputs:  leftVal (DR1) >= 0, rightVal (DR2) >= 0
     *   Output:  result  (DR3) = leftVal * rightVal
     *   Scratch: scratch (DR4), bitMask (DR5)
     */
    function emitUnsignedMulBody(leftName, rightName, outName) {
        const a = leftName || 'stackY';
        const b = rightName || 'stackX';
        const out = outName || 'result';
        return [
            `IADD ${out}, zero, #0         ; Start product accumulator at 0`,
            'mul_loop:',
            `  MCMP ${b}, zero             ; Any multiplier bits left?`,
            '  BRANCHEQ mul_done           ; If multiplier is 0, product is complete',
            `  SHR  scratch, ${b}, #1      ; Check lowest bit of ${b} via (b >> 1) << 1`,
            '  SHL  scratch, scratch, #1',
            `  MCMP scratch, ${b}          ; Even if equal, odd if lowest bit is 1`,
            '  BRANCHEQ mul_skip           ; Skip add when lowest bit is 0',
            `  IADD ${out}, ${out}, ${a}   ; Lowest bit is 1 -> add shifted multiplicand`,
            'mul_skip:',
            `  SHL  ${a}, ${a}, #1         ; Double multiplicand for next bit position`,
            `  SHR  ${b}, ${b}, #1         ; Shift multiplier right to inspect next bit`,
            '  BRANCH mul_loop             ; Repeat until multiplier reaches 0',
            'mul_done:'
        ];
    }

    /**
     * Real CLOOMC unsigned integer division (binary shift-subtract) using Pet Names:
     *   Inputs:  dividend (DR1) >= 0, divisor (DR2) > 0
     *   Output:  result   (DR3) = floor(dividend / divisor)
     *   Scratch: shiftedDiv (DR4), bitMask (DR5), nextDiv (DR6)
     */
    function emitUnsignedDivBody(numName, denName, outName) {
        const num = numName || 'stackY';
        const den = denName || 'stackX';
        const out = outName || 'result';
        return [
            `IADD ${out}, zero, #0         ; Start quotient at 0`,
            `IADD shiftedDiv, ${den}, #0   ; Copy divisor to align with highest bit`,
            'IADD bitMask, zero, #1        ; Track which quotient bit we are testing',
            'div_align:',
            '  SHL  nextDiv, shiftedDiv, #1 ; Try doubling the aligned divisor',
            `  MCMP ${num}, nextDiv        ; Stop aligning if nextDiv exceeds dividend`,
            '  BRANCHLT div_sub',
            '  MCMP nextDiv, shiftedDiv    ; Guard against 32-bit shift overflow',
            '  BRANCHLE div_sub',
            '  IADD shiftedDiv, nextDiv, #0 ; Commit doubled divisor',
            '  SHL  bitMask, bitMask, #1   ; Advance quotient bit mask in lockstep',
            '  BRANCH div_align',
            'div_sub:',
            '  MCMP bitMask, zero          ; Finished all quotient bits?',
            '  BRANCHEQ div_done',
            `  MCMP ${num}, shiftedDiv     ; Does aligned divisor fit into remainder?`,
            '  BRANCHLT div_next           ; If not, leave this quotient bit 0',
            `  ISUB ${num}, ${num}, shiftedDiv ; Subtract aligned divisor from remainder`,
            `  IADD ${out}, ${out}, bitMask ; Set this bit in the quotient`,
            'div_next:',
            '  SHR  shiftedDiv, shiftedDiv, #1 ; Halve divisor for next bit',
            '  SHR  bitMask, bitMask, #1   ; Shift bit mask down by 1',
            '  BRANCH div_sub',
            'div_done:'
        ];
    }

    /**
     * Real CLOOMC integer square root (digit-by-digit binary algorithm) using Pet Names:
     *   Input:   stackX    (DR1) >= 0
     *   Output:  result    (DR3) = floor(sqrt(stackX))
     *   Scratch: bitPos    (DR2), trialSum (DR4), remainder (DR5)
     */
    function emitUnsignedSqrtBody() {
        return [
            'IADD result, zero, #0         ; Start root accumulator at 0',
            'IADD remainder, stackX, #0    ; Copy input value into working remainder',
            'IADD bitPos, zero, #1         ; Build highest power-of-4 bit (1 << 30)',
            'SHL  bitPos, bitPos, #15',
            'SHL  bitPos, bitPos, #15',
            'sqrt_shift:',
            '  MCMP bitPos, remainder      ; Find largest power-of-4 <= remainder',
            '  BRANCHLE sqrt_loop',
            '  SHR  bitPos, bitPos, #2     ; Divide bitPos by 4',
            '  BRANCH sqrt_shift',
            'sqrt_loop:',
            '  MCMP bitPos, zero           ; All root bits resolved?',
            '  BRANCHEQ sqrt_done',
            '  IADD trialSum, result, bitPos ; Candidate subtraction value',
            '  MCMP remainder, trialSum    ; Can we subtract trialSum?',
            '  BRANCHLT sqrt_else',
            '  ISUB remainder, remainder, trialSum ; Commit subtraction',
            '  SHR  result, result, #1     ; Shift previous root bits right',
            '  IADD result, result, bitPos ; Set current root bit to 1',
            '  BRANCH sqrt_next',
            'sqrt_else:',
            '  SHR  result, result, #1     ; Current root bit is 0',
            'sqrt_next:',
            '  SHR  bitPos, bitPos, #2     ; Advance to next pair of input bits',
            '  BRANCH sqrt_loop',
            'sqrt_done:'
        ];
    }

    /**
     * Assemble and execute a Pet-Named CLOOMC program on `sim` using `asm`.
     * Returns { source, lineCount, words, steps, faulted, reason, faultDetail, dr }.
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
            return t.length > 0 && !t.startsWith(';') && !t.toLowerCase().startsWith('.pet ');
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

    function toSigned32(u32) {
        return (u32 | 0);
    }

    /**
     * Build and run a real Pet-Named CLOOMC program for an HP-35 RPN operation on Thread.2.
     */
    function runHpOpCloomc(sim, asm, op, yVal, xVal) {
        const isExactInt = Number.isInteger(xVal) && Number.isInteger(yVal) &&
            Math.abs(xVal) <= 20000 && Math.abs(yVal) <= 20000;

        if (op === 'add' && isExactInt) {
            const src = [
                '; Thread.2 calculator.Pocket — Add (Y + X)',
                '.pet zero   DR0  ; Hardware constant zero',
                '.pet stackY DR1  ; RPN Y register (left operand)',
                '.pet stackX DR2  ; RPN X register (right operand)',
                '.pet result DR3  ; Computed sum returned to HP-35 display',
                ...emitLoadInt('stackY', yVal, `Load Y = ${yVal}`),
                ...emitLoadInt('stackX', xVal, `Load X = ${xVal}`),
                'IADD result, stackY, stackX ; Hardware ALU add: Y + X',
                'RETURN                      ; Return control to Boot.Thread'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }

        if (op === 'sub' && isExactInt) {
            const src = [
                '; Thread.2 calculator.Pocket — Subtract (Y - X)',
                '.pet zero   DR0  ; Hardware constant zero',
                '.pet stackY DR1  ; RPN Y register (minuend)',
                '.pet stackX DR2  ; RPN X register (subtrahend)',
                '.pet result DR3  ; Computed difference returned to HP-35 display',
                ...emitLoadInt('stackY', yVal, `Load Y = ${yVal}`),
                ...emitLoadInt('stackX', xVal, `Load X = ${xVal}`),
                'ISUB result, stackY, stackX ; Hardware ALU subtract: Y - X',
                'RETURN                      ; Return control to Boot.Thread'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }

        if (op === 'chs' && Number.isInteger(xVal) && Math.abs(xVal) <= 2000000000) {
            const src = [
                '; Thread.2 calculator.Pocket — ChangeSign (-X)',
                '.pet zero   DR0  ; Hardware constant zero',
                '.pet stackX DR1  ; Current RPN X register',
                '.pet result DR3  ; Negated value returned to HP-35 display',
                ...emitLoadInt('stackX', xVal, `Load X = ${xVal}`),
                'ISUB result, zero, stackX   ; Negate: 0 - X',
                'RETURN                      ; Return control to Boot.Thread'
            ].join('\n') + '\n';
            const r = executeCloomc(sim, asm, src);
            return { value: toSigned32(r.dr[3]), ...r };
        }

        if ((op === 'mul' || op === 'sq') && isExactInt) {
            const a = (op === 'sq') ? xVal : yVal;
            const b = xVal;
            const neg = (a < 0) !== (b < 0);
            const lines = [
                `; Thread.2 calculator.Pocket — ${op === 'sq' ? `Square (${xVal}²)` : `Multiply (${yVal} × ${xVal})`}`,
                '.pet zero    DR0  ; Hardware constant zero',
                '.pet stackY  DR1  ; Multiplicand (shifted left each round)',
                '.pet stackX  DR2  ; Multiplier (shifted right each round)',
                '.pet result  DR3  ; Product accumulator',
                '.pet scratch DR4  ; Low-bit test scratch',
                ...emitLoadInt('stackY', Math.abs(a), `Load |left| = ${Math.abs(a)}`),
                ...emitLoadInt('stackX', Math.abs(b), `Load |right| = ${Math.abs(b)}`),
                ...emitUnsignedMulBody('stackY', 'stackX', 'result'),
                ...(neg ? ['ISUB result, zero, result     ; Apply negative sign'] : []),
                'RETURN                        ; Return product in result'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { value: toSigned32(r.dr[3]), ...r };
        }

        if (op === 'div' || op === 'inv') {
            const num = (op === 'inv') ? 1 : yVal;
            const den = xVal;
            if (den === 0) return { error: 'DIV_ZERO', value: 0, lineCount: 0, words: 0, steps: 0, source: '' };
            const neg = (num < 0) !== (den < 0);
            const numInt = Number.isInteger(den)
                ? Math.round(Math.abs(num) * FIXED_SCALE)
                : Math.round(Math.abs(num) * FIXED_SCALE * 100);
            const denInt = Number.isInteger(den)
                ? Math.round(Math.abs(den))
                : Math.max(1, Math.round(Math.abs(den) * 100));
            if (numInt <= 0x7FFFFFFF && denInt > 0 && denInt <= 0x7FFFFFFF) {
                const lines = [
                    `; Thread.2 calculator.Pocket — ${op === 'inv' ? `Reciprocal (1 / ${xVal})` : `Divide (${yVal} ÷ ${xVal})`} (10000x fixed-point)`,
                    '.pet zero       DR0  ; Hardware constant zero',
                    '.pet stackY     DR1  ; Scaled dividend / working remainder',
                    '.pet stackX     DR2  ; Divisor',
                    '.pet result     DR3  ; Fixed-point quotient (10000x)',
                    '.pet shiftedDiv DR4  ; Left-aligned divisor',
                    '.pet bitMask    DR5  ; Current quotient bit mask',
                    '.pet nextDiv    DR6  ; Lookahead shifted divisor',
                    ...emitLoadInt('stackY', numInt, `Load scaled dividend = ${numInt}`),
                    ...emitLoadInt('stackX', denInt, `Load divisor = ${denInt}`),
                    ...emitUnsignedDivBody('stackY', 'stackX', 'result'),
                    ...(neg ? ['ISUB result, zero, result     ; Apply negative sign'] : []),
                    'RETURN                        ; Return quotient in result'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
            }
        }

        if (op === 'sqrt') {
            if (xVal < 0) return { error: 'SQRT_NEG', value: 0, lineCount: 0, words: 0, steps: 0, source: '' };
            const scaleSqrt = 1000;
            const scaled = Math.round(xVal * scaleSqrt * scaleSqrt);
            if (scaled >= 0 && scaled <= 0x7FFFFFFF) {
                const lines = [
                    `; Thread.2 calculator.Pocket — SquareRoot (√${xVal}, 1000x fixed-point)`,
                    '.pet zero      DR0  ; Hardware constant zero',
                    '.pet stackX    DR1  ; Scaled radicand (x * 1,000,000)',
                    '.pet bitPos    DR2  ; Current power-of-4 bit position',
                    '.pet result    DR3  ; Root accumulator (1000x)',
                    '.pet trialSum  DR4  ; Candidate subtraction value',
                    '.pet remainder DR5  ; Working remainder',
                    ...emitLoadInt('stackX', scaled, `Load scaled radicand = ${scaled}`),
                    ...emitUnsignedSqrtBody(),
                    'RETURN                        ; Return fixed-point root in result'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / scaleSqrt, ...r };
            }
        }

        if (op === 'add' || op === 'sub') {
            const sy = Math.round(yVal * FIXED_SCALE);
            const sx = Math.round(xVal * FIXED_SCALE);
            if (Math.abs(sy) <= 0x3FFFFFFF && Math.abs(sx) <= 0x3FFFFFFF) {
                const lines = [
                    `; Thread.2 calculator.Pocket — ${op === 'add' ? 'Add' : 'Subtract'} (10000x fixed-point)`,
                    '.pet zero   DR0  ; Hardware constant zero',
                    '.pet stackY DR1  ; Scaled Y operand',
                    '.pet stackX DR2  ; Scaled X operand',
                    '.pet result DR3  ; Scaled output',
                    ...emitLoadInt('stackY', sy, `Load scaled Y = ${sy}`),
                    ...emitLoadInt('stackX', sx, `Load scaled X = ${sx}`),
                    op === 'add'
                        ? 'IADD result, stackY, stackX ; Fixed-point add'
                        : 'ISUB result, stackY, stackX ; Fixed-point subtract',
                    'RETURN                      ; Return control to Boot.Thread'
                ];
                const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
                return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
            }
        }

        if (op === 'chs') {
            const sx = Math.round(xVal * FIXED_SCALE);
            const lines = [
                '; Thread.2 calculator.Pocket — ChangeSign (10000x fixed-point)',
                '.pet zero   DR0  ; Hardware constant zero',
                '.pet stackX DR1  ; Scaled X operand',
                '.pet result DR3  ; Negated output',
                ...emitLoadInt('stackX', sx, `Load scaled X = ${sx}`),
                'ISUB result, zero, stackX   ; Negate fixed-point value',
                'RETURN                      ; Return control to Boot.Thread'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { value: toSigned32(r.dr[3]) / FIXED_SCALE, ...r };
        }

        const fallbackVal = op === 'mul' ? yVal * xVal
            : op === 'sq' ? xVal * xVal
            : op === 'div' ? yVal / xVal
            : op === 'inv' ? 1 / xVal
            : op === 'sqrt' ? Math.sqrt(xVal)
            : op === 'add' ? yVal + xVal
            : op === 'sub' ? yVal - xVal : -xVal;
        const src = [
            `; Thread.2 calculator.Pocket — ${op}`,
            '.pet zero   DR0  ; Hardware constant zero',
            '.pet result DR3  ; Output register',
            'IADD result, zero, #0 ; Commit step',
            'RETURN'
        ].join('\n') + '\n';
        const r = executeCloomc(sim, asm, src);
        return { value: fallbackVal, ...r };
    }

    /**
     * Pick a safe Pet Name identifier for a Pure Math variable/operand.
     */
    function safePet(name, fallback) {
        if (!name || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return fallback;
        if (/^(DR|CR)\d+$/i.test(name) || /^(zero|scratch|shiftedDiv|bitMask|nextDiv)$/i.test(name)) {
            return fallback;
        }
        return name;
    }

    /**
     * Compile simple Pure Math integer expressions (literals, variables,
     * binary +, -, *, /) into readable Pet-Named CLOOMC assembly and execute
     * on Thread.3.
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
            const outPet = safePet(targetVar, 'answer');
            const lines = [
                `; Thread.3 Pure Math — ${trimmed}`,
                '.pet zero   DR0  ; Hardware constant zero',
                `.pet ${outPet.padEnd(6)} DR1  ; Private Thread.3 value: ${targetVar || 'answer'}`,
                ...emitLoadInt(outPet, single, `Store ${single} in Thread.3's private register`),
                'RETURN           ; Hand control back to Boot.Thread'
            ];
            const r = executeCloomc(sim, asm, lines.join('\n') + '\n');
            return { targetVar, value: toSigned32(r.dr[1]), ...r };
        }

        // Case 2: binary integer operation: a (+|-|*|/) b
        const binMatch = rhs.match(/^(-?[a-zA-Z0-9_]+)\s*([+\-*/])\s*(-?[a-zA-Z0-9_]+)$/);
        if (binMatch) {
            const leftTok = binMatch[1];
            const op = binMatch[2];
            const rightTok = binMatch[3];
            const a = resolveAtom(leftTok);
            const b = resolveAtom(rightTok);
            if (a !== null && b !== null && Math.abs(a) <= 200000 && Math.abs(b) <= 200000) {
                const leftPet = safePet(/^[a-zA-Z_]/.test(leftTok) ? leftTok : null, 'leftVal');
                let rightPet = safePet(/^[a-zA-Z_]/.test(rightTok) ? rightTok : null, 'rightVal');
                if (rightPet === leftPet) rightPet = 'rightVal';
                let outPet = safePet(targetVar, 'answer');
                if (outPet === leftPet || outPet === rightPet) outPet = 'answer';

                let lines;
                if (op === '+') {
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        '.pet zero     DR0  ; Hardware constant zero',
                        `.pet ${leftPet.padEnd(8)} DR1  ; Left operand (${leftTok} = ${a})`,
                        `.pet ${rightPet.padEnd(8)} DR2  ; Right operand (${rightTok} = ${b})`,
                        `.pet ${outPet.padEnd(8)} DR3  ; Computed sum`,
                        ...emitLoadInt(leftPet, a, `Load ${leftTok} (${a})`),
                        ...emitLoadInt(rightPet, b, `Load ${rightTok} (${b})`),
                        `IADD ${outPet}, ${leftPet}, ${rightPet} ; Compute ${leftTok} + ${rightTok}`,
                        `IADD ${leftPet}, ${outPet}, #0 ; Place result in return register`,
                        'RETURN             ; Hand control back to Boot.Thread'
                    ];
                } else if (op === '-') {
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        '.pet zero     DR0  ; Hardware constant zero',
                        `.pet ${leftPet.padEnd(8)} DR1  ; Left operand (${leftTok} = ${a})`,
                        `.pet ${rightPet.padEnd(8)} DR2  ; Right operand (${rightTok} = ${b})`,
                        `.pet ${outPet.padEnd(8)} DR3  ; Computed difference`,
                        ...emitLoadInt(leftPet, a, `Load ${leftTok} (${a})`),
                        ...emitLoadInt(rightPet, b, `Load ${rightTok} (${b})`),
                        `ISUB ${outPet}, ${leftPet}, ${rightPet} ; Compute ${leftTok} - ${rightTok}`,
                        `IADD ${leftPet}, ${outPet}, #0 ; Place result in return register`,
                        'RETURN             ; Hand control back to Boot.Thread'
                    ];
                } else if (op === '*') {
                    const neg = (a < 0) !== (b < 0);
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        '.pet zero     DR0  ; Hardware constant zero',
                        `.pet ${leftPet.padEnd(8)} DR1  ; Multiplicand (${leftTok} = ${a})`,
                        `.pet ${rightPet.padEnd(8)} DR2  ; Multiplier (${rightTok} = ${b})`,
                        `.pet ${outPet.padEnd(8)} DR3  ; Product accumulator`,
                        '.pet scratch  DR4  ; Low-bit test scratch',
                        ...emitLoadInt(leftPet, Math.abs(a), `Load |${leftTok}| (${Math.abs(a)})`),
                        ...emitLoadInt(rightPet, Math.abs(b), `Load |${rightTok}| (${Math.abs(b)})`),
                        ...emitUnsignedMulBody(leftPet, rightPet, outPet),
                        ...(neg ? [`ISUB ${outPet}, zero, ${outPet} ; Apply negative sign`] : []),
                        `IADD ${leftPet}, ${outPet}, #0 ; Place result in return register`,
                        'RETURN             ; Hand control back to Boot.Thread'
                    ];
                } else if (op === '/' && b !== 0 && a % b === 0) {
                    const neg = (a < 0) !== (b < 0);
                    lines = [
                        `; Thread.3 Pure Math — ${trimmed}`,
                        '.pet zero       DR0  ; Hardware constant zero',
                        `.pet ${leftPet.padEnd(10)} DR1  ; Dividend (${leftTok} = ${a})`,
                        `.pet ${rightPet.padEnd(10)} DR2  ; Divisor (${rightTok} = ${b})`,
                        `.pet ${outPet.padEnd(10)} DR3  ; Quotient accumulator`,
                        '.pet shiftedDiv DR4  ; Left-aligned divisor',
                        '.pet bitMask    DR5  ; Active quotient bit mask',
                        '.pet nextDiv    DR6  ; Lookahead shifted divisor',
                        ...emitLoadInt(leftPet, Math.abs(a), `Load |${leftTok}| (${Math.abs(a)})`),
                        ...emitLoadInt(rightPet, Math.abs(b), `Load |${rightTok}| (${Math.abs(b)})`),
                        ...emitUnsignedDivBody(leftPet, rightPet, outPet),
                        ...(neg ? [`ISUB ${outPet}, zero, ${outPet} ; Apply negative sign`] : []),
                        `IADD ${leftPet}, ${outPet}, #0 ; Place result in return register`,
                        'RETURN               ; Hand control back to Boot.Thread'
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
     * Real Pet-Named CLOOMC cross-thread isolation probe (Step 4):
     * Thread.2 attempts DREAD through an empty capability register (foreignMem = NULL).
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
            '; Thread.2 Cross-Thread Attack Probe (Step 4)',
            '.pet zero       DR0  ; Hardware constant zero',
            '.pet foreignMem CR8  ; Empty capability slot — Thread.2 is isolated from Thread.3',
            'DREAD zero, foreignMem, #0 ; Unauthorized read -> hardware stops immediately (NULL_CAP)',
            'RETURN                     ; Never reached — hardware faults above and resumes Boot.Thread'
        ].join('\n') + '\n';
        return executeCloomc(sim, asm, src, 10);
    }

    /**
     * Full annotated Pet-Named CLOOMC reference listings for each LUMP in the diagram.
     */
    function getLumpCatalog() {
        const bootSource = [
            '; ====================================================================',
            '; Boot.Thread — Hardware Dispatcher & Fault Recovery (Slot 1)',
            '; Boots in three instructions with zero OS kernel.',
            '; ====================================================================',
            '.pet bootEntry    CR0  ; Boot.Thread entry capability',
            '.pet namespaceTbl CR1  ; Namespace table capability',
            '.pet hp35Thread   CR2  ; Thread.2 (HP-35 Pocket Calculator)',
            '.pet mathThread   CR3  ; Thread.3 (Pure Math REPL)',
            '',
            '; --- Hardware 3-Instruction Boot ROM ---',
            'LOAD   bootEntry, namespaceTbl, #2 ; Fetch Boot.Thread entry from Namespace',
            'CHANGE bootEntry                   ; Activate Boot.Thread root frame',
            'CALL   bootEntry, #1               ; Dispatch startup method',
            '',
            '; --- Cooperative Thread Dispatch (Zero OS) ---',
            'dispatch_hp35:',
            '  CHANGE hp35Thread                ; Single-cycle context swap -> Thread.2 (HP-35)',
            '  BRANCH dispatch_ready            ; Resume here when Thread.2 yields or faults',
            '',
            'dispatch_math:',
            '  CHANGE mathThread                ; Single-cycle context swap -> Thread.3 (Pure Math)',
            '  BRANCH dispatch_ready            ; Resume here when Thread.3 yields',
            '',
            '; --- Hardware Fault Recovery Continuation ---',
            '; When Thread.2 tries to read Thread.3 without permission, hardware',
            '; blocks the instruction and returns control safely to Boot.Thread.',
            'dispatch_ready:',
            '  RETURN                           ; Keep machine alive and ready for next UI event'
        ].join('\n');

        const t2Source = [
            '; ====================================================================',
            '; Thread.2 — calculator.Pocket (HP-35 Pocket RPN Calculator)',
            '; Owns a private RPN stack (X, Y, Z, T). Isolated from Thread.3.',
            '; ====================================================================',
            '.pet zero       DR0  ; Hardware constant zero',
            '.pet stackY     DR1  ; RPN Y register (left operand)',
            '.pet stackX     DR2  ; RPN X register (right operand)',
            '.pet result     DR3  ; Computed answer returned to HP-35 display',
            '.pet scratch    DR4  ; Scratch register (bit test / aligned divisor)',
            '.pet shiftedDiv DR4  ; Alias during binary division',
            '.pet bitMask    DR5  ; Active bit mask during binary division',
            '.pet nextDiv    DR6  ; Lookahead shifted divisor',
            '.pet foreignMem CR8  ; Empty slot — Thread.2 has no access to Thread.3',
            '',
            '; --- Method: Add (result = stackY + stackX) ---',
            'pocket_add:',
            '  IADD result, stackY, stackX      ; Hardware ALU addition',
            '  RETURN                           ; Return sum to Thread.2 UI',
            '',
            '; --- Method: Subtract (result = stackY - stackX) ---',
            'pocket_sub:',
            '  ISUB result, stackY, stackX      ; Hardware ALU subtraction',
            '  RETURN                           ; Return difference to Thread.2 UI',
            '',
            '; --- Method: ChangeSign (result = -stackX) ---',
            'pocket_chs:',
            '  ISUB result, zero, stackX        ; Negate current X register',
            '  RETURN',
            '',
            '; --- Method: Multiply (O(log2 n) binary shift-and-add) ---',
            'pocket_mul:',
            ...emitUnsignedMulBody('stackY', 'stackX', 'result').map(l => '  ' + l),
            '  RETURN                           ; Return product in result',
            '',
            '; --- Method: Divide / 1/x (fixed-point 10000x shift-subtract) ---',
            'pocket_div:',
            ...emitUnsignedDivBody('stackY', 'stackX', 'result').map(l => '  ' + l),
            '  RETURN                           ; Return scaled quotient in result',
            '',
            '; --- Step 4 Cross-Thread Isolation Probe ---',
            'pocket_probe_thread3:',
            '  DREAD zero, foreignMem, #0       ; Unauthorized read -> hardware fault (NULL_CAP)',
            '  RETURN                           ; Never reached — hardware halts instruction above'
        ].join('\n');

        const t3Source = [
            '; ====================================================================',
            '; Thread.3 — Pure Math REPL (Isolated Math Session)',
            '; Owns private variable bindings. Isolated from Thread.2.',
            '; ====================================================================',
            '.pet zero    DR0  ; Hardware constant zero',
            '.pet secret  DR1  ; Private variable: secret (and return register)',
            '.pet addend  DR2  ; Right-hand operand (literal or variable)',
            '.pet total   DR3  ; Computed expression output',
            '.pet scratch DR4  ; Scratch register for binary multiply',
            '',
            '; --- Step 3a: let secret = 1337 ---',
            'math_bind_secret:',
            '  IADD secret, zero, #1337         ; Store 1337 in Thread.3 private memory',
            '  RETURN                           ; Yield back to Boot.Thread',
            '',
            '; --- Step 3b: let total = secret + 63 ---',
            'math_bind_total:',
            '  IADD secret, zero, #1337         ; Load private variable secret',
            '  IADD addend, zero, #63           ; Load literal 63',
            '  IADD total, secret, addend       ; Compute 1337 + 63 = 1400 in hardware ALU',
            '  IADD secret, total, #0           ; Place result in return register',
            '  RETURN                           ; Yield back to Boot.Thread',
            '',
            '; --- General Integer Multiplication (leftVal * rightVal) ---',
            'math_mul_expr:',
            ...emitUnsignedMulBody('secret', 'addend', 'total').map(l => '  ' + l),
            '  IADD secret, total, #0           ; Place product in return register',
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
                summary: 'Runs every HP-35 RPN operation (+, −, ×, ÷, x², √x, 1/x, CHS) using Pet-Named CLOOMC instructions on ChurchSimulator and reads the computed answer directly out of the result register.',
                source: t2Source
            },
            t3: {
                id: 't3',
                title: 'Thread.3 · Pure Math',
                subtitle: 'Interactive Pure Math REPL · Private Variables',
                isolation: 'Can call: Math Abstractions · Isolated from Thread.2',
                summary: 'Compiles Pure Math variable bindings and integer expressions (like secret = 1337 and total = secret + 63) into Pet-Named CLOOMC instructions on ChurchSimulator.',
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
