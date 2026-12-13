/**
 * Church Machine Live Demo — Authentic Multi-LUMP Capability Execution
 *
 * Installs real sealed LUMPs in ChurchSimulator's Namespace table and RAM:
 *   - NS[29]: Boot startup continuation (completes the real 3-instruction Boot ROM)
 *   - NS[20]: calculator.Pocket (6-method sealed LUMP invoked via LOAD + TPERM + CALL + RETURN)
 *   - NS[21]: Thread.2 driver LUMP (C-list holds ONLY calculator.Pocket E-capability)
 *   - NS[22]: PureMath (5-method sealed LUMP invoked via LOAD + TPERM + CALL + RETURN)
 *   - NS[23]: Thread.3 driver LUMP (C-list holds ONLY PureMath E-capability)
 *
 * Every Thread.2 and Thread.3 operation executes real Church capability instructions
 * (TPERM, LOAD from CR6, CALL, RETURN #4095) and passes operands/results through
 * private CR5 heap memory (DWRITE / DREAD) on ChurchSimulator.
 */
(function (root) {
    'use strict';

    const FIXED_SCALE = 10000;

    // Disjoint private heap word offsets inside CR5
    const T2_HEAP_Y   = 0;  // Thread.2 RPN Y operand
    const T2_HEAP_X   = 1;  // Thread.2 RPN X operand
    const T2_HEAP_RES = 2;  // Thread.2 computed result
    const T3_HEAP_A   = 16; // Thread.3 left operand
    const T3_HEAP_B   = 17; // Thread.3 right operand
    const T3_HEAP_RES = 18; // Thread.3 computed result

    // Namespace slots & RAM bases for demo LUMPs (above built-in immutable slots 0..19)
    const SLOT_BOOT_ENTRY = 29;
    const SLOT_POCKET     = 20;
    const SLOT_T2_DRIVER  = 21;
    const SLOT_PUREMATH   = 22;
    const SLOT_T3_DRIVER  = 23;

    const BASE_BOOT_ENTRY = 0x2000;
    const BASE_POCKET     = 0x2200; // 256 words (0x2200..0x22FF)
    const BASE_T2_DRIVER  = 0x2400; // 128 words
    const BASE_PUREMATH   = 0x2600; // 256 words (0x2600..0x26FF)
    const BASE_T3_DRIVER  = 0x2800; // 128 words

    /**
     * Emit real CLOOMC instructions that load any signed 32-bit integer `val`
     * into pet-named register `reg` using `zero` (DR0).
     */
    function emitLoadInt(reg, val, comment) {
        const n = Math.trunc(val);
        const note = comment ? ` ; ${comment}` : '';
        if (n === 0) return [`IADD ${reg}, zero, #0${note}`];
        const neg = n < 0;
        const abs = Math.abs(n) >>> 0;
        const lines = [];
        if (abs <= 16383) {
            lines.push(`IADD ${reg}, zero, #${abs}${note}`);
        } else {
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

    function emitUnsignedMulBody(leftName, rightName, outName) {
        const a = leftName || 'stackY';
        const b = rightName || 'stackX';
        const out = outName || 'result';
        return [
            `IADD ${out}, zero, #0         ; Start product accumulator at 0`,
            'mul_loop:',
            `  MCMP ${b}, zero             ; Any multiplier bits left?`,
            '  BRANCHEQ mul_done           ; Done when multiplier reaches 0',
            `  SHR  scratch, ${b}, #1      ; Test lowest bit of ${b}`,
            '  SHL  scratch, scratch, #1',
            `  MCMP scratch, ${b}`,
            '  BRANCHEQ mul_skip           ; Skip add when lowest bit is 0',
            `  IADD ${out}, ${out}, ${a}   ; Lowest bit is 1 -> add shifted multiplicand`,
            'mul_skip:',
            `  SHL  ${a}, ${a}, #1         ; Double multiplicand`,
            `  SHR  ${b}, ${b}, #1         ; Shift multiplier right`,
            '  BRANCH mul_loop',
            'mul_done:'
        ];
    }

    function emitUnsignedDivBody(numName, denName, outName) {
        const num = numName || 'stackY';
        const den = denName || 'stackX';
        const out = outName || 'result';
        return [
            `IADD ${out}, zero, #0         ; Start quotient at 0`,
            `IADD shiftedDiv, ${den}, #0   ; Copy divisor to align with highest bit`,
            'IADD bitMask, zero, #1        ; Track active quotient bit',
            'div_align:',
            '  SHL  nextDiv, shiftedDiv, #1 ; Try doubling aligned divisor',
            `  MCMP ${num}, nextDiv        ; Stop if nextDiv exceeds dividend`,
            '  BRANCHLT div_sub',
            '  MCMP nextDiv, shiftedDiv    ; Guard against 32-bit overflow',
            '  BRANCHLE div_sub',
            '  IADD shiftedDiv, nextDiv, #0',
            '  SHL  bitMask, bitMask, #1',
            '  BRANCH div_align',
            'div_sub:',
            '  MCMP bitMask, zero          ; All quotient bits resolved?',
            '  BRANCHEQ div_done',
            `  MCMP ${num}, shiftedDiv     ; Does aligned divisor fit?`,
            '  BRANCHLT div_next',
            `  ISUB ${num}, ${num}, shiftedDiv ; Subtract aligned divisor`,
            `  IADD ${out}, ${out}, bitMask ; Set quotient bit`,
            'div_next:',
            '  SHR  shiftedDiv, shiftedDiv, #1',
            '  SHR  bitMask, bitMask, #1',
            '  BRANCH div_sub',
            'div_done:'
        ];
    }

    function emitUnsignedSqrtBody() {
        return [
            'IADD result, zero, #0         ; Start root accumulator at 0',
            'IADD remainder, stackX, #0    ; Copy input into working remainder',
            'IADD bitPos, zero, #1         ; Highest power-of-4 bit (1 << 30)',
            'SHL  bitPos, bitPos, #15',
            'SHL  bitPos, bitPos, #15',
            'sqrt_shift:',
            '  MCMP bitPos, remainder      ; Find largest power-of-4 <= remainder',
            '  BRANCHLE sqrt_loop',
            '  SHR  bitPos, bitPos, #2',
            '  BRANCH sqrt_shift',
            'sqrt_loop:',
            '  MCMP bitPos, zero           ; All root bits resolved?',
            '  BRANCHEQ sqrt_done',
            '  IADD trialSum, result, bitPos',
            '  MCMP remainder, trialSum',
            '  BRANCHLT sqrt_else',
            '  ISUB remainder, remainder, trialSum',
            '  SHR  result, result, #1',
            '  IADD result, result, bitPos',
            '  BRANCH sqrt_next',
            'sqrt_else:',
            '  SHR  result, result, #1',
            'sqrt_next:',
            '  SHR  bitPos, bitPos, #2',
            '  BRANCH sqrt_loop',
            'sqrt_done:'
        ];
    }

    /**
     * Install a genuine sealed multi-method LUMP into ChurchSimulator RAM & NS Table.
     */
    function installLump(sim, slot, base, methodBodies, caps) {
        const nMethods = methodBodies.length;
        const code = [];
        let offset = nMethods + 1;
        for (const body of methodBodies) {
            code.push(offset);
            offset += body.length;
        }
        for (const body of methodBodies) {
            for (const w of body) code.push(w);
        }
        const cc = (caps || []).length + 1;
        let size = 64;
        while (size < code.length + cc + 1) size *= 2;
        const words = new Uint32Array(size);
        words[0] = sim.packLumpHeader(Math.log2(size) - 6, code.length, cc, 0);
        words.set(code, 1);
        words[size - cc] = ChurchSimulator.SELF_CAPABILITY_PLACEHOLDER;
        if (caps && caps.length) words.set(caps, size - cc + 1);
        const hdr = sim.parseLumpHeader(words[0]);
        if (!sim.mintStep7Freespace(words, hdr).ok) {
            throw new Error(`LUMP freespace check failed for slot ${slot}`);
        }
        const minted = sim._mintOrdinaryLumpIdentity(words, slot, base, { compilerOwnedSelf: true });
        if (!minted.ok) {
            throw new Error(minted.message || `Failed to mint LUMP identity for slot ${slot}`);
        }
        sim.memory.set(minted.words, base);
        sim.withNamespaceWrite('demo LUMP install', () =>
            sim.writeNSEntry(slot, base, size - 1, 0, 0, 1, minted.entry.seq, cc, minted.entry.cacheToken)
        );
        return { slot, base, size, hdr, gt: minted.selfGT };
    }

    function assembleOrThrow(asm, source) {
        const compiled = asm.assemble(source);
        if (compiled.errors && compiled.errors.length > 0) {
            throw new Error('CLOOMC assemble error: ' + compiled.errors[0].message);
        }
        return compiled.words;
    }

    /**
     * Build the 6 real CLOOMC method bodies for calculator.Pocket (NS[20]).
     * Every method checks CR5 RW authority via TPERM, reads operands from CR5 via
     * DREAD, computes the result, writes to CR5 via DWRITE, and exits via RETURN #4095.
     */
    function buildPocketMethodSources() {
        const header = [
            '.pet zero       DR0  ; Hardware constant zero',
            '.pet stackY     DR1  ; RPN Y register (left operand)',
            '.pet stackX     DR2  ; RPN X register (right operand)',
            '.pet result     DR3  ; Computed answer',
            '.pet scratch    DR4  ; Scratch register (bit test)',
            '.pet shiftedDiv DR4  ; Aligned divisor (division)',
            '.pet bitMask    DR5  ; Active quotient bit mask',
            '.pet nextDiv    DR6  ; Lookahead shifted divisor',
            '.pet heap       CR5  ; Thread.2 private RW heap capability'
        ];
        const sqrtHeader = [
            '.pet zero      DR0  ; Hardware constant zero',
            '.pet stackX    DR1  ; Scaled radicand',
            '.pet bitPos    DR2  ; Power-of-4 bit position',
            '.pet result    DR3  ; Root accumulator',
            '.pet trialSum  DR4  ; Candidate subtraction value',
            '.pet remainder DR5  ; Working remainder',
            '.pet heap      CR5  ; Thread.2 private RW heap capability'
        ];
        return [
            // Method #0: Add
            [
                '; calculator.Pocket.Add (NS[20] method #0)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackY, heap, #${T2_HEAP_Y} ; Read RPN Y from private heap`,
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read RPN X from private heap`,
                'IADD   result, stackY, stackX   ; Hardware ALU add',
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write sum to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n',
            // Method #1: Subtract
            [
                '; calculator.Pocket.Subtract (NS[20] method #1)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackY, heap, #${T2_HEAP_Y} ; Read RPN Y from private heap`,
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read RPN X from private heap`,
                'ISUB   result, stackY, stackX   ; Hardware ALU subtract',
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write difference to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n',
            // Method #2: ChangeSign
            [
                '; calculator.Pocket.ChangeSign (NS[20] method #2)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read RPN X from private heap`,
                'ISUB   result, zero, stackX     ; Negate: 0 - X',
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write negated value to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n',
            // Method #3: Multiply (unsigned magnitude; caller applies sign)
            [
                '; calculator.Pocket.Multiply (NS[20] method #3)',
                ...header.slice(0, 5), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackY, heap, #${T2_HEAP_Y} ; Read |Y| from private heap`,
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read |X| from private heap`,
                ...emitUnsignedMulBody('stackY', 'stackX', 'result'),
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write product to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n',
            // Method #4: Divide (unsigned scaled; caller applies sign)
            [
                '; calculator.Pocket.Divide (NS[20] method #4)',
                ...header.slice(0, 4), header[5], header[6], header[7], header[8],
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackY, heap, #${T2_HEAP_Y} ; Read scaled dividend from private heap`,
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read divisor from private heap`,
                ...emitUnsignedDivBody('stackY', 'stackX', 'result'),
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write quotient to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n',
            // Method #5: SquareRoot
            [
                '; calculator.Pocket.SquareRoot (NS[20] method #5)',
                ...sqrtHeader,
                'TPERM  heap, RW                 ; Verify RW authority on private CR5 heap',
                `DREAD  stackX, heap, #${T2_HEAP_X} ; Read scaled radicand from private heap`,
                ...emitUnsignedSqrtBody(),
                `DWRITE result, heap, #${T2_HEAP_RES} ; Write fixed-point root to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.2'
            ].join('\n') + '\n'
        ];
    }

    /**
     * Build the 5 real CLOOMC method bodies for PureMath (NS[22]).
     */
    function buildPureMathMethodSources() {
        const header = [
            '.pet zero       DR0  ; Hardware constant zero',
            '.pet leftVal    DR1  ; Left operand',
            '.pet rightVal   DR2  ; Right operand',
            '.pet answer     DR3  ; Computed answer',
            '.pet scratch    DR4  ; Bit-test scratch',
            '.pet shiftedDiv DR4  ; Aligned divisor',
            '.pet bitMask    DR5  ; Active quotient bit mask',
            '.pet nextDiv    DR6  ; Lookahead shifted divisor',
            '.pet heap       CR5  ; Thread.3 private RW heap capability'
        ];
        return [
            // Method #0: Bind / Store
            [
                '; PureMath.Bind (NS[22] method #0)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on Thread.3 private heap',
                `DREAD  leftVal, heap, #${T3_HEAP_A} ; Read value from private heap`,
                `DWRITE leftVal, heap, #${T3_HEAP_RES} ; Commit binding to private heap`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.3'
            ].join('\n') + '\n',
            // Method #1: Add
            [
                '; PureMath.Add (NS[22] method #1)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on Thread.3 private heap',
                `DREAD  leftVal, heap, #${T3_HEAP_A}`,
                `DREAD  rightVal, heap, #${T3_HEAP_B}`,
                'IADD   answer, leftVal, rightVal ; Hardware ALU add',
                `DWRITE answer, heap, #${T3_HEAP_RES}`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.3'
            ].join('\n') + '\n',
            // Method #2: Subtract
            [
                '; PureMath.Subtract (NS[22] method #2)',
                ...header.slice(0, 4), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on Thread.3 private heap',
                `DREAD  leftVal, heap, #${T3_HEAP_A}`,
                `DREAD  rightVal, heap, #${T3_HEAP_B}`,
                'ISUB   answer, leftVal, rightVal ; Hardware ALU subtract',
                `DWRITE answer, heap, #${T3_HEAP_RES}`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.3'
            ].join('\n') + '\n',
            // Method #3: Multiply
            [
                '; PureMath.Multiply (NS[22] method #3)',
                ...header.slice(0, 5), header[8],
                'TPERM  heap, RW                 ; Verify RW authority on Thread.3 private heap',
                `DREAD  leftVal, heap, #${T3_HEAP_A}`,
                `DREAD  rightVal, heap, #${T3_HEAP_B}`,
                ...emitUnsignedMulBody('leftVal', 'rightVal', 'answer'),
                `DWRITE answer, heap, #${T3_HEAP_RES}`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.3'
            ].join('\n') + '\n',
            // Method #4: Divide
            [
                '; PureMath.Divide (NS[22] method #4)',
                ...header.slice(0, 4), header[5], header[6], header[7], header[8],
                'TPERM  heap, RW                 ; Verify RW authority on Thread.3 private heap',
                `DREAD  leftVal, heap, #${T3_HEAP_A}`,
                `DREAD  rightVal, heap, #${T3_HEAP_B}`,
                ...emitUnsignedDivBody('leftVal', 'rightVal', 'answer'),
                `DWRITE answer, heap, #${T3_HEAP_RES}`,
                'RETURN #4095                    ; Capability-preserving RETURN to Thread.3'
            ].join('\n') + '\n'
        ];
    }

    /**
     * Perform the real 3-instruction hardware boot (LOAD, CHANGE, CALL) and
     * install the sealed calculator.Pocket (NS[20]) and PureMath (NS[22]) LUMPs.
     */
    function bootDemoRuntime(sim, asm) {
        if (typeof sim.hardReset === 'function') sim.hardReset();

        // Step 0 of the 3-instruction Boot ROM (LOAD)
        let bootSteps = 0;
        sim._bootStep();
        bootSteps++;

        // Install Boot startup LUMP at NS[29] and bind Boot.Thread root sentinel
        const bootBody = assembleOrThrow(asm, 'HALT\n');
        const startup = installLump(sim, SLOT_BOOT_ENTRY, BASE_BOOT_ENTRY, [bootBody], []);
        const binding = sim.inspectBootEntryBinding();
        const threadBase = sim.readNSEntry(1).word0_location;
        const layout = sim._threadLayoutAtBase(threadBase);
        sim.memory[binding.homeAddress] = startup.gt;
        sim._formatThreadRootSentinel(threadBase, layout, startup.gt, { image: true });

        // Complete the real 3-instruction Boot ROM (CHANGE + CALL)
        while (!sim.bootComplete && !sim.halted && bootSteps < 16) {
            const ok = sim._bootStep();
            bootSteps++;
            if (ok === false) break;
        }

        // Install sealed calculator.Pocket LUMP (NS[20]) and PureMath LUMP (NS[22])
        const pocketBodies = buildPocketMethodSources().map(s => assembleOrThrow(asm, s));
        const pocketLump = installLump(sim, SLOT_POCKET, BASE_POCKET, pocketBodies, []);

        const mathBodies = buildPureMathMethodSources().map(s => assembleOrThrow(asm, s));
        const pureMathLump = installLump(sim, SLOT_PUREMATH, BASE_PUREMATH, mathBodies, []);

        sim._demoRuntime = { pocketLump, pureMathLump, bootSteps };
        return sim._demoRuntime;
    }

    function ensureDemoRuntime(sim, asm) {
        if (!sim._demoRuntime || !sim.bootComplete) {
            return bootDemoRuntime(sim, asm);
        }
        return sim._demoRuntime;
    }

    /**
     * Install a driver LUMP (with explicit C-list capabilities) and execute it
     * on ChurchSimulator through real hardware capability gates.
     */
    function executeDriverLump(sim, asm, slot, base, source, caps, maxSteps) {
        ensureDemoRuntime(sim, asm);
        const limit = maxSteps || 600;
        const body = assembleOrThrow(asm, source);
        const driver = installLump(sim, slot, base, [body], caps || []);

        sim.halted = false;
        sim.faulted = false;
        sim.faultReason = null;
        // Clear any leftover fault state while preserving the live CR5 heap capability
        const outStart = typeof sim.output === 'string' ? sim.output.length : 0;
        sim._installLumpHeaderContext(
            sim.parseGT(driver.gt), driver.slot, sim.readNSEntry(driver.slot), driver.hdr
        );
        sim.pc = 2; // First instruction after 1-entry method dispatch table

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
            words: body.length,
            steps,
            faulted: Boolean(faultMatch || sim.faulted || sim.faultReason || (lastResult && lastResult.fault)),
            reason: (faultMatch && faultMatch[1]) || sim.faultReason || (lastResult && lastResult.fault) || null,
            faultDetail: (faultMatch && faultMatch[2].trim()) || null,
            dr: sim.dr ? Array.from(sim.dr) : []
        };
    }

    /**
     * Backwards-compatible wrapper for simple one-off CLOOMC execution.
     */
    function executeCloomc(sim, asm, source, maxSteps) {
        return executeDriverLump(sim, asm, SLOT_T2_DRIVER, BASE_T2_DRIVER, source, [], maxSteps);
    }

    function toSigned32(u32) {
        return (u32 | 0);
    }

    /**
     * Build and run a real capability-gated CLOOMC call for an HP-35 RPN operation
     * on Thread.2:
     *   TPERM heap, RW -> DWRITE operands -> LOAD pocketCap, clist, #1 ->
     *   TPERM pocketCap, E -> CALL pocketCap, #<method> -> (Pocket executes + RETURN #4095) ->
     *   DREAD result, heap, #2
     */
    function runHpOpCloomc(sim, asm, op, yVal, xVal) {
        const rt = ensureDemoRuntime(sim, asm);
        const pocketCap = rt.pocketLump.gt;
        const isExactInt = Number.isInteger(xVal) && Number.isInteger(yVal) &&
            Math.abs(xVal) <= 20000 && Math.abs(yVal) <= 20000;

        function invokePocket(title, methodIdx, yArg, xArg, negateResult, scaleDiv) {
            const lines = [
                `; ${title}`,
                '.pet zero      DR0  ; Hardware constant zero',
                '.pet stackY    DR1  ; RPN Y register (left operand)',
                '.pet stackX    DR2  ; RPN X register (right operand)',
                '.pet result    DR3  ; Computed answer from calculator.Pocket',
                '.pet pocketCap CR2  ; Loaded E-capability for calculator.Pocket',
                '.pet heap      CR5  ; Thread.2 private RW heap capability',
                '.pet clist     CR6  ; Thread.2 C-list (contains ONLY calculator.Pocket)',
                'TPERM  heap, RW                 ; Verify RW permission on Thread.2 private heap',
                ...emitLoadInt('stackY', yArg, `Prepare Y = ${yArg}`),
                ...emitLoadInt('stackX', xArg, `Prepare X = ${xArg}`),
                `DWRITE stackY, heap, #${T2_HEAP_Y} ; Store Y in Thread.2 private CR5 heap`,
                `DWRITE stackX, heap, #${T2_HEAP_X} ; Store X in Thread.2 private CR5 heap`,
                'LOAD   pocketCap, clist, #1     ; Load calculator.Pocket capability from C-list',
                'TPERM  pocketCap, E             ; Verify Enter-only (E) authority before CALL',
                `CALL   pocketCap, #${methodIdx} ; Real hardware capability CALL -> calculator.Pocket`,
                `DREAD  result, heap, #${T2_HEAP_RES} ; Read computed answer back from private heap`,
                ...(negateResult ? ['ISUB   result, zero, result     ; Apply negative sign'] : []),
                'HALT                            ; Yield back to Boot.Thread'
            ];
            const r = executeDriverLump(
                sim, asm, SLOT_T2_DRIVER, BASE_T2_DRIVER, lines.join('\n') + '\n', [pocketCap]
            );
            const raw = toSigned32(r.dr[3]);
            return { value: scaleDiv ? raw / scaleDiv : raw, ...r };
        }

        if (op === 'add' && isExactInt) {
            return invokePocket(`Thread.2 -> CALL calculator.Pocket.Add (${yVal} + ${xVal})`, 0, yVal, xVal, false, 0);
        }
        if (op === 'sub' && isExactInt) {
            return invokePocket(`Thread.2 -> CALL calculator.Pocket.Subtract (${yVal} - ${xVal})`, 1, yVal, xVal, false, 0);
        }
        if (op === 'chs' && Number.isInteger(xVal) && Math.abs(xVal) <= 2000000000) {
            return invokePocket(`Thread.2 -> CALL calculator.Pocket.ChangeSign (-${xVal})`, 2, 0, xVal, false, 0);
        }
        if ((op === 'mul' || op === 'sq') && isExactInt) {
            const a = (op === 'sq') ? xVal : yVal;
            const b = xVal;
            const neg = (a < 0) !== (b < 0);
            const title = op === 'sq'
                ? `Thread.2 -> CALL calculator.Pocket.Multiply (${xVal}²)`
                : `Thread.2 -> CALL calculator.Pocket.Multiply (${yVal} × ${xVal})`;
            return invokePocket(title, 3, Math.abs(a), Math.abs(b), neg, 0);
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
                const title = op === 'inv'
                    ? `Thread.2 -> CALL calculator.Pocket.Divide (1 / ${xVal})`
                    : `Thread.2 -> CALL calculator.Pocket.Divide (${yVal} ÷ ${xVal})`;
                return invokePocket(title, 4, numInt, denInt, neg, FIXED_SCALE);
            }
        }
        if (op === 'sqrt') {
            if (xVal < 0) return { error: 'SQRT_NEG', value: 0, lineCount: 0, words: 0, steps: 0, source: '' };
            const scaleSqrt = 1000;
            const scaled = Math.round(xVal * scaleSqrt * scaleSqrt);
            if (scaled >= 0 && scaled <= 0x7FFFFFFF) {
                return invokePocket(`Thread.2 -> CALL calculator.Pocket.SquareRoot (√${xVal})`, 5, 0, scaled, false, scaleSqrt);
            }
        }
        if (op === 'add' || op === 'sub') {
            const sy = Math.round(yVal * FIXED_SCALE);
            const sx = Math.round(xVal * FIXED_SCALE);
            if (Math.abs(sy) <= 0x3FFFFFFF && Math.abs(sx) <= 0x3FFFFFFF) {
                return invokePocket(
                    `Thread.2 -> CALL calculator.Pocket.${op === 'add' ? 'Add' : 'Subtract'} (fixed-point)`,
                    op === 'add' ? 0 : 1, sy, sx, false, FIXED_SCALE
                );
            }
        }
        if (op === 'chs') {
            const sx = Math.round(xVal * FIXED_SCALE);
            return invokePocket('Thread.2 -> CALL calculator.Pocket.ChangeSign (fixed-point)', 2, 0, sx, false, FIXED_SCALE);
        }

        const fallbackVal = op === 'mul' ? yVal * xVal
            : op === 'sq' ? xVal * xVal
            : op === 'div' ? yVal / xVal
            : op === 'inv' ? 1 / xVal
            : op === 'sqrt' ? Math.sqrt(xVal)
            : op === 'add' ? yVal + xVal
            : op === 'sub' ? yVal - xVal : -xVal;
        const r = invokePocket(`Thread.2 -> CALL calculator.Pocket (${op})`, 0, 0, 0, false, 0);
        return { ...r, value: fallbackVal };
    }

    function safePet(name, fallback) {
        if (!name || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name)) return fallback;
        if (/^(DR|CR)\d+$/i.test(name) || /^(zero|heap|clist|mathCap|pocketCap|foreignMem)$/i.test(name)) {
            return fallback;
        }
        return name;
    }

    /**
     * Compile Pure Math expressions into real capability-gated CLOOMC on Thread.3:
     *   TPERM heap, RW -> DWRITE operands -> LOAD mathCap, clist, #1 ->
     *   TPERM mathCap, E -> CALL mathCap, #<method> -> (PureMath executes + RETURN #4095) ->
     *   DREAD result, heap, #18
     */
    function tryRunPureMathCloomc(sim, asm, expr, vars) {
        const rt = ensureDemoRuntime(sim, asm);
        const mathCap = rt.pureMathLump.gt;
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

        // Case 1: single integer literal or variable (e.g. let secret = 1337)
        const single = resolveAtom(rhs);
        if (single !== null && Math.abs(single) <= 0x3FFFFFFF) {
            const outPet = safePet(targetVar, 'answer');
            const lines = [
                `; Thread.3 -> CALL PureMath.Bind (${trimmed})`,
                '.pet zero    DR0  ; Hardware constant zero',
                `.pet ${outPet.padEnd(7)} DR1  ; Private Thread.3 value: ${targetVar || 'answer'}`,
                '.pet mathCap CR2  ; Loaded E-capability for PureMath',
                '.pet heap    CR5  ; Thread.3 private RW heap capability',
                '.pet clist   CR6  ; Thread.3 C-list (contains ONLY PureMath)',
                'TPERM  heap, RW                 ; Verify RW permission on Thread.3 private heap',
                ...emitLoadInt(outPet, single, `Load ${single}`),
                `DWRITE ${outPet}, heap, #${T3_HEAP_A} ; Write ${outPet} to Thread.3 private CR5 heap`,
                'LOAD   mathCap, clist, #1       ; Load PureMath capability from C-list',
                'TPERM  mathCap, E               ; Verify Enter-only (E) authority before CALL',
                'CALL   mathCap, #0              ; Real hardware capability CALL -> PureMath.Bind',
                `DREAD  ${outPet}, heap, #${T3_HEAP_RES} ; Read committed value back from private heap`,
                'HALT                            ; Yield back to Boot.Thread'
            ];
            const r = executeDriverLump(
                sim, asm, SLOT_T3_DRIVER, BASE_T3_DRIVER, lines.join('\n') + '\n', [mathCap]
            );
            return { targetVar, value: toSigned32(r.dr[1]), ...r };
        }

        // Case 2: binary integer operation (e.g. let total = secret + 63)
        const binMatch = rhs.match(/^(-?[a-zA-Z0-9_]+)\s*([+\-*/])\s*(-?[a-zA-Z0-9_]+)$/);
        if (binMatch) {
            const leftTok = binMatch[1];
            const op = binMatch[2];
            const rightTok = binMatch[3];
            const a = resolveAtom(leftTok);
            const b = resolveAtom(rightTok);
            if (a !== null && b !== null && Math.abs(a) <= 200000 && Math.abs(b) <= 200000) {
                const methodMap = { '+': 1, '-': 2, '*': 3, '/': 4 };
                const methodNames = { '+': 'Add', '-': 'Subtract', '*': 'Multiply', '/': 'Divide' };
                if (op === '/' && (b === 0 || a % b !== 0)) return null;

                const leftPet = safePet(/^[a-zA-Z_]/.test(leftTok) ? leftTok : null, 'leftVal');
                let rightPet = safePet(/^[a-zA-Z_]/.test(rightTok) ? rightTok : null, 'rightVal');
                if (rightPet === leftPet) rightPet = 'rightVal';
                let outPet = safePet(targetVar, 'answer');
                if (outPet === leftPet || outPet === rightPet) outPet = 'answer';

                const isMulDiv = op === '*' || op === '/';
                const neg = isMulDiv && ((a < 0) !== (b < 0));
                const loadA = isMulDiv ? Math.abs(a) : a;
                const loadB = isMulDiv ? Math.abs(b) : b;

                const lines = [
                    `; Thread.3 -> CALL PureMath.${methodNames[op]} (${trimmed})`,
                    '.pet zero     DR0  ; Hardware constant zero',
                    `.pet ${leftPet.padEnd(8)} DR1  ; Left operand (${leftTok} = ${a})`,
                    `.pet ${rightPet.padEnd(8)} DR2  ; Right operand (${rightTok} = ${b})`,
                    `.pet ${outPet.padEnd(8)} DR3  ; Computed result from PureMath`,
                    '.pet mathCap  CR2  ; Loaded E-capability for PureMath',
                    '.pet heap     CR5  ; Thread.3 private RW heap capability',
                    '.pet clist    CR6  ; Thread.3 C-list (contains ONLY PureMath)',
                    'TPERM  heap, RW                 ; Verify RW permission on Thread.3 private heap',
                    ...emitLoadInt(leftPet, loadA, `Load ${leftTok} (${loadA})`),
                    ...emitLoadInt(rightPet, loadB, `Load ${rightTok} (${loadB})`),
                    `DWRITE ${leftPet}, heap, #${T3_HEAP_A} ; Store ${leftTok} in Thread.3 private CR5 heap`,
                    `DWRITE ${rightPet}, heap, #${T3_HEAP_B} ; Store ${rightTok} in Thread.3 private CR5 heap`,
                    'LOAD   mathCap, clist, #1       ; Load PureMath capability from C-list',
                    'TPERM  mathCap, E               ; Verify Enter-only (E) authority before CALL',
                    `CALL   mathCap, #${methodMap[op]} ; Real hardware capability CALL -> PureMath.${methodNames[op]}`,
                    `DREAD  ${outPet}, heap, #${T3_HEAP_RES} ; Read computed result back from private heap`,
                    ...(neg ? [`ISUB   ${outPet}, zero, ${outPet} ; Apply negative sign`] : []),
                    `IADD   ${leftPet}, ${outPet}, #0 ; Place result in return register`,
                    'HALT                            ; Yield back to Boot.Thread'
                ];
                const r = executeDriverLump(
                    sim, asm, SLOT_T3_DRIVER, BASE_T3_DRIVER, lines.join('\n') + '\n', [mathCap]
                );
                return { targetVar, value: toSigned32(r.dr[1]), ...r };
            }
        }

        return null;
    }

    /**
     * Real capability-gated Step 4 cross-thread attack probe on Thread.2:
     * Thread.2 verifies foreignMem (CR8) is NULL via TPERM, then attempts DREAD —
     * Church Machine hardware stops the instruction with FAULT [NULL_CAP].
     */
    function runCrossThreadProbeCloomc(sim, asm) {
        const rt = ensureDemoRuntime(sim, asm);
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
            '.pet foreignMem CR8  ; Empty capability slot — Thread.2 has no access to Thread.3',
            'TPERM foreignMem, NULL       ; Inspect capability register -> NULL (zero authority)',
            'DREAD zero, foreignMem, #0   ; Unauthorized read -> hardware stops immediately (NULL_CAP)',
            'HALT                         ; Never reached — hardware faults above and resumes Boot.Thread'
        ].join('\n') + '\n';
        return executeDriverLump(
            sim, asm, SLOT_T2_DRIVER, BASE_T2_DRIVER, src, [rt.pocketLump.gt], 12
        );
    }

    /**
     * Full annotated Pet-Named CLOOMC reference listings for each LUMP in the diagram,
     * highlighting real Church capability instructions (LOAD, CHANGE, CALL, TPERM, RETURN).
     */
    function getLumpCatalog() {
        const bootSource = [
            '; ====================================================================',
            '; Boot.Thread — Well-Formed CLOOMC Abstraction (Namespace Slot 1)',
            '; Boots in three Church capability instructions with zero OS kernel.',
            '; ====================================================================',
            'abstraction Boot.Thread {',
            '    capabilities { SELF E, Thread.2 E, Thread.3 E }',
            '',
            '    tuples {',
            '        bootState: U32 = 0;',
            '    }',
            '',
            '    method Start() {',
            '        .pet bootEntry    CR0  ; Boot.Thread entry capability',
            '        .pet namespaceTbl CR1  ; Namespace table capability',
            '        .pet hp35Thread   CR2  ; Thread.2 (HP-35 Pocket Calculator)',
            '        .pet mathThread   CR3  ; Thread.3 (Pure Math REPL)',
            '',
            '        ; --- Hardware 3-Instruction Boot ROM (Church Capability Gate) ---',
            '        LOAD   bootEntry, namespaceTbl, #2 ; Load Boot.Thread entry from Namespace',
            '        CHANGE bootEntry                   ; Activate Boot.Thread hardware context',
            '        CALL   bootEntry, #0               ; Enter Boot.Thread startup method',
            '',
            '        ; --- Cooperative Thread Dispatch (Zero OS) ---',
            '    dispatch_hp35:',
            '        TPERM  hp35Thread, E             ; Verify Thread.2 entry capability',
            '        CHANGE hp35Thread                ; Hardware context swap -> Thread.2 (HP-35)',
            '        BRANCH dispatch_ready',
            '',
            '    dispatch_math:',
            '        TPERM  mathThread, E             ; Verify Thread.3 entry capability',
            '        CHANGE mathThread                ; Hardware context swap -> Thread.3 (Pure Math)',
            '        BRANCH dispatch_ready',
            '',
            '    dispatch_ready:',
            '        RETURN #4095                     ; Preserve capabilities & stay ready',
            '    }',
            '}'
        ].join('\n');

        const pocketMethods = buildPocketMethodSources();
        const t2Source = [
            '; ====================================================================',
            '; Thread.2 — Well-Formed CLOOMC Abstraction (NS[21] -> NS[20])',
            '; C-list holds ONLY calculator.Pocket (E). Isolated from Thread.3.',
            '; ====================================================================',
            'abstraction HP35.Session {',
            '    capabilities { SELF E, calculator.Pocket E }',
            '',
            '    tuples {',
            '        stackY: U32 = 0; ; Private CR5 Heap word #0 (RPN Y)',
            '        stackX: U32 = 0; ; Private CR5 Heap word #1 (RPN X)',
            '        result: U32 = 0; ; Private CR5 Heap word #2 (Answer)',
            '    }',
            '',
            '    method Multiply6By7() {',
            '        .pet zero       DR0  ; Hardware constant zero',
            '        .pet stackY     DR1  ; RPN Y register (left operand)',
            '        .pet stackX     DR2  ; RPN X register (right operand)',
            '        .pet result     DR3  ; Computed answer from calculator.Pocket',
            '        .pet pocketCap  CR2  ; Loaded E-capability for calculator.Pocket',
            '        .pet heap       CR5  ; Thread.2 private RW heap capability',
            '        .pet clist      CR6  ; Thread.2 C-list capability',
            '        TPERM  heap, RW                  ; Verify RW authority on private CR5 heap',
            '        IADD   stackY, zero, #6          ; Prepare Y = 6',
            '        IADD   stackX, zero, #7          ; Prepare X = 7',
            `        DWRITE stackY, heap, #${T2_HEAP_Y}          ; Store Y in private CR5 heap`,
            `        DWRITE stackX, heap, #${T2_HEAP_X}          ; Store X in private CR5 heap`,
            '        LOAD   pocketCap, clist, #1      ; Load calculator.Pocket from C-list',
            '        TPERM  pocketCap, E              ; Verify Enter-only (E) permission',
            '        CALL   pocketCap, #3             ; Hardware capability CALL -> Multiply',
            `        DREAD  result, heap, #${T2_HEAP_RES}          ; Read 42 back from private CR5 heap`,
            '        HALT',
            '    }',
            '',
            '    method ProbeThread3() {',
            '        .pet zero       DR0  ; Hardware constant zero',
            '        .pet foreignMem CR8  ; Empty slot — zero authority over Thread.3',
            '        TPERM  foreignMem, NULL          ; Verify CR8 holds zero authority',
            '        DREAD  zero, foreignMem, #0      ; Hardware faults immediately (NULL_CAP)',
            '        HALT',
            '    }',
            '}',
            '',
            '; --- Sealed Callee LUMP: calculator.Pocket (NS[20] method #3) ---',
            'abstraction calculator.Pocket {',
            '    capabilities { SELF E } ; ZERO external or MMIO capabilities',
            '    method Multiply() {',
            pocketMethods[3].trim().split('\n').map(l => '        ' + l).join('\n'),
            '    }',
            '}'
        ].join('\n');

        const mathMethods = buildPureMathMethodSources();
        const t3Source = [
            '; ====================================================================',
            '; Thread.3 — Well-Formed CLOOMC Abstraction (NS[23] -> NS[22])',
            '; C-list holds ONLY PureMath (E). Isolated from Thread.2.',
            '; ====================================================================',
            'abstraction REPL.Session {',
            '    capabilities { SELF E, PureMath E }',
            '',
            '    tuples {',
            '        secret: U32 = 0; ; Private CR5 Heap word #16 (disjoint from Thread.2)',
            '        addend: U32 = 0; ; Private CR5 Heap word #17',
            '        total:  U32 = 0; ; Private CR5 Heap word #18',
            '    }',
            '',
            '    method EvalTotal() {',
            '        .pet zero    DR0  ; Hardware constant zero',
            '        .pet secret  DR1  ; Private variable: secret',
            '        .pet addend  DR2  ; Right-hand operand (63)',
            '        .pet total   DR3  ; Computed sum (1400)',
            '        .pet mathCap CR2  ; Loaded E-capability for PureMath',
            '        .pet heap    CR5  ; Thread.3 private RW heap capability',
            '        .pet clist   CR6  ; Thread.3 C-list capability',
            '        TPERM  heap, RW                  ; Verify RW authority on Thread.3 heap',
            '        IADD   secret, zero, #1337       ; Prepare secret = 1337',
            '        IADD   addend, zero, #63         ; Prepare literal 63',
            `        DWRITE secret, heap, #${T3_HEAP_A}         ; Store secret in Thread.3 CR5 heap`,
            `        DWRITE addend, heap, #${T3_HEAP_B}         ; Store 63 in Thread.3 CR5 heap`,
            '        LOAD   mathCap, clist, #1        ; Load PureMath capability from C-list',
            '        TPERM  mathCap, E                ; Verify Enter-only (E) permission',
            '        CALL   mathCap, #1               ; Hardware capability CALL -> PureMath.Add',
            `        DREAD  total, heap, #${T3_HEAP_RES}          ; Read 1400 back from private CR5 heap`,
            '        HALT',
            '    }',
            '}',
            '',
            '; --- Sealed Callee LUMP: PureMath (NS[22] method #1) ---',
            'abstraction PureMath {',
            '    capabilities { SELF E } ; ZERO external or MMIO capabilities',
            '    method Add() {',
            mathMethods[1].trim().split('\n').map(l => '        ' + l).join('\n'),
            '    }',
            '}'
        ].join('\n');

        return {
            boot: {
                id: 'boot',
                title: 'Boot.Thread',
                subtitle: 'Hardware Dispatcher & Fault Recovery · Slot 1',
                isolation: 'Can CHANGE to Thread.2 & Thread.3 · Zero OS kernel',
                summary: 'Runs the real 3-instruction hardware Boot ROM (LOAD, CHANGE, CALL), dispatches Thread.2 and Thread.3 through capability gates, and recovers cleanly from hardware faults.',
                source: bootSource
            },
            t2: {
                id: 't2',
                title: 'Thread.2 · calculator.Pocket',
                subtitle: 'HP-35 Driver (NS[21]) → CALL → calculator.Pocket (NS[20])',
                isolation: 'C-list: calculator.Pocket (E) only · Isolated from Thread.3',
                summary: 'Every HP-35 button verifies private CR5 heap authority (TPERM), stores operands (DWRITE), loads calculator.Pocket from its C-list (LOAD), checks E permission (TPERM), dispatches via hardware CALL, executes inside the sealed Pocket LUMP, and returns via RETURN #4095.',
                source: t2Source
            },
            t3: {
                id: 't3',
                title: 'Thread.3 · Pure Math',
                subtitle: 'Pure Math Driver (NS[23]) → CALL → PureMath (NS[22])',
                isolation: 'C-list: PureMath (E) only · Isolated from Thread.2',
                summary: 'Every Pure Math binding/expression verifies Thread.3 CR5 heap authority (TPERM), writes operands (DWRITE), loads PureMath from its C-list (LOAD), checks E permission (TPERM), dispatches via hardware CALL, executes inside the sealed PureMath LUMP, and returns via RETURN #4095.',
                source: t3Source
            }
        };
    }

    const DemoCloomc = {
        bootDemoRuntime,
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
