'use strict';

// Build CLOOMC source, never evaluate calculator operations on the host.
// All runtime arithmetic, validation, rounding and formatting is emitted CM
// code. Scalar CR5 reservations avoid destination addresses in portable code.
const Native = require('../simulator/r1_native');

function buildSource() {
    const fields = new Set(), methods = [];
    for (const method of ['Add','Subtract','Multiply','Divide','Negate','Display']) {
        const lines = [], helpers = new Map();
        let serial = 0;
        const p = (...text) => lines.push(...text.map(line =>
            line.replace(/^IADD(\w*) (DR\d+), (DR\d+), #-(\d+)$/,
                'ISUB$1 $2, $3, #$4')));
        const label = stem => `${method}_${stem}`;
        const fresh = stem => label(`${stem}_${++serial}`);
        const mark = name => p(`${label(name)}:`);
        const jump = (name, condition = '') => p(`BRANCH${condition} ${label(name)}`);
        const symbol = name => {
            fields.add(name);
            return `native${Math.floor([...fields].indexOf(name)/64)}.${name}`;
        };
        const r = (reg, name) => p(`DREAD DR${reg}, ${symbol(name)}`);
        const w = (reg, name) => p(`DWRITE DR${reg}, ${symbol(name)}`);
        const c = (reg, value) => {
            value >>>= 0;
            if (value <= 16383) { p(`IADD DR${reg}, DR0, #${value}`); return; }
            p(`IADD DR${reg}, DR0, #${value >>> 22}`);
            for (const shift of [11,0])
                p(`SHL DR${reg}, DR${reg}, #11`, `IADD DR${reg}, DR${reg}, #${(value >>> shift) & 2047}`);
        };
        const set = (name, value) => { c(2,value); w(2,name); };
        const copy = (to, from) => { r(2,from); w(2,to); };
        const inc = (name, amount = 1) => { r(2,name); p(`IADD DR2, DR2, #${amount}`); w(2,name); };
        function call(name) {
            const sites = helpers.get(name) || [];
            helpers.set(name,sites);
            const continuation = fresh('resume');
            sites.push(continuation);
            p(`IADD DR10, DR0, #${sites.length}`);
            w(10,`${name}Return`);
            jump(name); p(`${continuation}:`);
        }
        function ret(name) {
            r(10,`${name}Return`);
            for (const [i,site] of helpers.get(name).entries())
                p(`ISUB DR0, DR10, #${i+1}`, `BRANCHEQ ${site}`);
            p('HARDFAULT POCKET_CONTINUATION');
        }
        function decimalExponent(operand) {
            r(2,`${operand}0`);
            p('BFEXT DR3, DR2, #12, #4','SHL DR4, DR3, #3',
                'SHL DR3, DR3, #1','IADD DR3, DR3, DR4',
                'BFEXT DR4, DR2, #8, #4','IADD DR3, DR3, DR4',
                'BFEXT DR4, DR2, #16, #4','MCMP DR4, DR0',
                'ISUBNE DR3, DR0, DR3');
            w(3,`${operand}e`);
            p('BFEXT DR3, DR2, #20, #1'); w(3,`${operand}s`);
        }
        function digit(operand, position) {
            set('which', operand === 'a' ? 0 : 1);
            if (typeof position === 'number') set('digitPosition',position);
            else copy('digitPosition',position);
            call('digit'); // DR2 = digit, or zero outside [0,9].
        }
        function zeroTest(operand, destination) {
            r(2,`${operand}0`); p('BFEXT DR2, DR2, #0, #8');
            r(3,`${operand}1`); p('MCMP DR2, DR0');
            const nonzero = fresh('nonzero'), done = fresh('zero_done');
            p(`BRANCHNE ${nonzero}`, 'MCMP DR3, DR0', `BRANCHNE ${nonzero}`,
                'IADD DR2, DR0, #1', `BRANCH ${done}`, `${nonzero}:`,
                'IADD DR2, DR0, #0', `${done}:`); w(2,destination);
        }
        // All methods share one explicitly localized, non-reentrant workspace.
        // No CALL selects an instance heap. Faults do not implicitly unlock it.
        r(10,'active'); p('MCMP DR10, DR0'); jump('activeFault','NE');
        p('IADD DR10, DR0, #1'); w(10,'active');
        w(2,'a0'); w(3,'a1'); w(4,'b0'); w(5,'b1');
        p(Native.emitR1Validation({expectedType:1,prefix:label('validateA')}).source);
        if (!['Negate','Display'].includes(method)) {
            r(2,'b0'); r(3,'b1');
            p(Native.emitR1Validation({expectedType:1,prefix:label('validateB')}).source);
        }
        decimalExponent('a');
        zeroTest('a','az');
        if (!['Negate','Display'].includes(method)) {
            decimalExponent('b'); zeroTest('b','bz');
        }
        if (method === 'Negate') {
            r(2,'a0'); r(3,'a1'); r(4,'az'); p('MCMP DR4, DR0'); jump('encode','NE');
            r(4,'as'); p('IADD DR5, DR0, #1','ISUB DR4, DR5, DR4',
                'BFINS DR2, DR4, #20, #1'); jump('encode');
        } else if (method === 'Display') {
            display();
        } else if (method === 'Divide') {
            divide();
        } else {
            set('rollingHi',0); set('rollingLo',0); set('sticky',0);
            set('resultHi',0); set('resultLo',0); set('resultSticky',0);
            set('resultExponent',0);
            if (method === 'Multiply') multiply();
            else addSubtract();
            jump('round');
        }
        if (!['Negate','Display'].includes(method)) {
            mark('round');
            // resultHi/Lo contain eleven leading BCD digits; low digit is
            // guard. resultSticky records ALL still-lower nonzero digits.
            r(2,'resultHi'); r(3,'resultLo');
            p('BFEXT DR4, DR3, #0, #4','SHR DR3, DR3, #4',
                'BFEXT DR5, DR2, #0, #4','BFINS DR3, DR5, #28, #4','SHR DR2, DR2, #4',
                'ISUB DR0, DR4, #5'); jump('rounded','LO'); jump('increment','HI');
            r(5,'resultSticky'); p('MCMP DR5, DR0'); jump('increment','NE');
            p('BFEXT DR5, DR3, #0, #1','MCMP DR5, DR0'); jump('rounded','EQ');
            mark('increment');
            for (let i=0;i<10;i++) {
                const reg = i<8 ? 3 : 2, shift=(i%8)*4;
                p(`BFEXT DR4, DR${reg}, #${shift}, #4`, 'ISUB DR0, DR4, #9');
                jump(`increment${i}`,'NE');
                p(`BFINS DR${reg}, DR0, #${shift}, #4`);
            }
            // 9.999999999 rounds into the next exponent.
            p('IADD DR2, DR0, #16','IADD DR3, DR0, #0');
            w(2,'roundedHi'); w(3,'roundedLo'); inc('resultExponent');
            r(2,'roundedHi'); r(3,'roundedLo'); jump('rounded');
            for (let i=0;i<10;i++) {
                mark(`increment${i}`); p('IADD DR4, DR4, #1',
                    `BFINS DR${i<8?3:2}, DR4, #${(i%8)*4}, #4`); jump('rounded');
            }
            mark('rounded'); w(2,'roundedHi'); w(3,'roundedLo');
            p('MCMP DR2, DR0'); jump('nonzeroResult','NE');
            p('MCMP DR3, DR0'); jump('zero','EQ');
            mark('nonzeroResult');
            r(4,'resultExponent'); p('ISUB DR0, DR4, #99'); jump('overflow','GT');
            p('IADD DR5, DR0, #-99','MCMP DR4, DR5'); jump('underflow','LT');
            p('IADD DR5, DR0, #0','MCMP DR4, DR0'); jump('positiveExponent','PL');
            p('IADD DR5, DR0, #1','ISUB DR4, DR0, DR4');
            mark('positiveExponent');
            w(5,'exponentSign');
            p('IADD DR6, DR0, #0'); mark('exponentDigits');
            p('ISUB DR0, DR4, #10'); jump('pack','LO');
            p('ISUB DR4, DR4, #10','IADD DR6, DR6, #1'); jump('exponentDigits');
            mark('pack'); r(2,'roundedHi'); r(3,'roundedLo');
            p('BFINS DR2, DR4, #8, #4','BFINS DR2, DR6, #12, #4');
            r(5,'exponentSign'); p('BFINS DR2, DR5, #16, #4');
            r(5,'resultSign'); p('BFINS DR2, DR5, #20, #4');
            jump('encode');
        }
        if (method !== 'Display') {
            mark('zero'); p('IADD DR2, DR0, #0','IADD DR3, DR0, #0');
            mark('encode');
            // Clear stale CRC, set type, then encode only a canonical candidate.
            p('BFINS DR2, DR0, #24, #5','IADD DR4, DR0, #1','BFINS DR2, DR4, #29, #3',
                Native.emitR1Encoding({expectedType:1,prefix:label('encodeResult')}).source);
            jump('success');
        }
        mark('overflow'); p('IADD DR1, DR0, #4'); jump('return');
        mark('underflow'); p('IADD DR1, DR0, #5'); jump('return');
        mark('divideZero'); p('IADD DR1, DR0, #3'); jump('return');
        mark('success'); p('IADD DR1, DR0, #0');
        mark('return'); w(0,'active'); p('RETURNAL #4095');
        mark('activeFault'); p('HARDFAULT POCKET_WORKSPACE_ACTIVE');
        if (helpers.has('digit')) {
            mark('digit');
            r(4,'digitPosition'); p('ISUB DR0, DR4, #9'); jump('digitZero','HI');
            r(5,'which'); p('MCMP DR5, DR0'); jump('digitB','NE');
            r(2,'a1'); r(3,'a0'); jump('digitSelect');
            mark('digitB'); r(2,'b1'); r(3,'b0');
            mark('digitSelect'); p('ISUB DR0, DR4, #8'); jump('digitShift','LO');
            p('ISUB DR4, DR4, #8','IADD DR2, DR3, #0');
            mark('digitShift'); p('MCMP DR4, DR0'); jump('digitMask','EQ');
            p('SHR DR2, DR2, #4','ISUB DR4, DR4, #1'); jump('digitShift');
            mark('digitMask'); p('BFEXT DR2, DR2, #0, #4'); jump('digitDone');
            mark('digitZero'); p('IADD DR2, DR0, #0');
            mark('digitDone'); ret('digit');
        }
        if (helpers.has('stream')) {
            mark('stream'); // digit in streamDigit, its decimal exponent in positionExponent.
            r(2,'rollingHi'); r(3,'rollingLo');
            p('BFEXT DR4, DR3, #0, #4','MCMP DR4, DR0'); jump('noSticky','EQ');
            set('sticky',1); r(2,'rollingHi');
            mark('noSticky'); r(3,'rollingLo');
            p('SHR DR3, DR3, #4','BFEXT DR4, DR2, #0, #4',
                'BFINS DR3, DR4, #28, #4','SHR DR2, DR2, #4');
            r(4,'streamDigit'); p('BFINS DR2, DR4, #8, #4');
            w(2,'rollingHi'); w(3,'rollingLo'); p('MCMP DR4, DR0'); jump('streamDone','EQ');
            w(2,'resultHi'); w(3,'resultLo'); copy('resultSticky','sticky');
            copy('resultExponent','positionExponent');
            mark('streamDone'); ret('stream');
        }
        if (helpers.has('appendRemainder')) {
            mark('appendRemainder');
            r(2,'remLo'); p('SHL DR3, DR2, #3','SHL DR2, DR2, #1','IADD DR2, DR2, DR3');
            c(4,100000000); p('IADD DR5, DR0, #0');
            mark('remainderCarry'); p('MCMP DR2, DR4'); jump('remainderHigh','LO');
            p('ISUB DR2, DR2, DR4','IADD DR5, DR5, #1'); jump('remainderCarry');
            mark('remainderHigh'); w(2,'remLo'); r(2,'remHi');
            p('SHL DR3, DR2, #3','SHL DR2, DR2, #1','IADD DR2, DR2, DR3','IADD DR2, DR2, DR5');
            w(2,'remHi'); ret('appendRemainder');
        }
        methods.push(`method ${method}() {\n${lines.join('\n')}\n}`);

        function addSubtract() {
            if (method === 'Subtract') {
                r(2,'bs'); p('IADD DR3, DR0, #1','ISUB DR2, DR3, DR2'); w(2,'bs');
            }
            // Select subtraction direction by exact magnitude, treating zero
            // separately (its canonical exponent is not a magnitude).
            set('reverse',0); r(2,'az'); p('MCMP DR2, DR0'); jump('bLarger','NE');
            r(2,'bz'); p('MCMP DR2, DR0'); jump('magnitudeDone','NE');
            r(2,'ae'); r(3,'be'); p('MCMP DR2, DR3'); jump('bLarger','LT'); jump('magnitudeDone','GT');
            r(2,'a0'); r(3,'b0'); p('BFEXT DR2, DR2, #0, #8','BFEXT DR3, DR3, #0, #8',
                'MCMP DR2, DR3'); jump('bLarger','LO'); jump('magnitudeDone','HI');
            r(2,'a1'); r(3,'b1'); p('MCMP DR2, DR3'); jump('magnitudeDone','HS');
            mark('bLarger'); set('reverse',1);
            mark('magnitudeDone'); r(2,'as'); w(2,'resultSign'); r(3,'bs');
            p('IADD DR4, DR0, #0','MCMP DR2, DR3','IADDNE DR4, DR0, #1'); w(4,'subtract');
            r(4,'reverse'); p('MCMP DR4, DR0'); jump('signDone','EQ');
            w(3,'resultSign'); mark('signDone');
            r(2,'ae'); r(3,'be'); p('MCMP DR2, DR3','IADDGT DR2, DR3, #0');
            p('IADD DR2, DR2, #-9'); w(2,'minimumQ');
            r(3,'ae'); p('IADD DR3, DR3, #-9','ISUB DR3, DR3, DR2'); w(3,'offsetA');
            r(3,'be'); p('IADD DR3, DR3, #-9','ISUB DR3, DR3, DR2'); w(3,'offsetB');
            set('index',0); set('carry',0);
            mark('addLoop');
            r(2,'index'); r(3,'offsetA'); p('ISUB DR2, DR2, DR3'); w(2,'positionA');
            digit('a','positionA'); w(2,'digitA');
            r(2,'index'); r(3,'offsetB'); p('ISUB DR2, DR2, DR3'); w(2,'positionB');
            digit('b','positionB'); w(2,'digitB');
            r(2,'digitA'); r(3,'digitB'); r(4,'subtract'); p('MCMP DR4, DR0'); jump('subtractDigit','NE');
            r(4,'carry'); p('IADD DR2, DR2, DR3','IADD DR2, DR2, DR4',
                'IADD DR4, DR0, #0','ISUB DR0, DR2, #10'); jump('digitComputed','LO');
            p('IADD DR4, DR0, #1','ISUB DR2, DR2, #10'); jump('digitComputed');
            mark('subtractDigit'); r(4,'reverse'); p('MCMP DR4, DR0');
            const reverseDone=fresh('reverse_done');
            p(`BRANCHEQ ${reverseDone}`,'IADD DR5, DR2, #0','IADD DR2, DR3, #0','IADD DR3, DR5, #0',`${reverseDone}:`);
            r(4,'carry'); p('ISUB DR2, DR2, DR3','ISUB DR2, DR2, DR4',
                'IADD DR4, DR0, #0','MCMP DR2, DR0'); jump('digitComputed','PL');
            p('IADD DR4, DR0, #1','IADD DR2, DR2, #10');
            mark('digitComputed'); w(4,'carry'); w(2,'streamDigit');
            r(2,'minimumQ'); r(3,'index'); p('IADD DR2, DR2, DR3'); w(2,'positionExponent');
            call('stream'); inc('index'); r(2,'index'); p('ISUB DR0, DR2, #209'); jump('addLoop','LO');
        }
        function multiply() {
            r(2,'as'); r(3,'bs'); p('IADD DR4, DR0, #0','MCMP DR2, DR3','IADDNE DR4, DR0, #1');
            w(4,'resultSign'); set('index',0); set('carry',0);
            mark('multiplyLoop'); copy('sum','carry'); set('inner',0);
            mark('convolution');
            digit('a','inner'); w(2,'digitA');
            r(2,'index'); r(3,'inner'); p('ISUB DR2, DR2, DR3'); w(2,'positionB');
            digit('b','positionB'); r(3,'digitA'); r(4,'sum');
            mark('smallProduct'); p('MCMP DR2, DR0'); jump('productDone','EQ');
            p('IADD DR4, DR4, DR3','ISUB DR2, DR2, #1'); jump('smallProduct');
            mark('productDone'); w(4,'sum'); inc('inner'); r(2,'inner'); p('ISUB DR0, DR2, #10'); jump('convolution','LO');
            r(2,'sum'); p('IADD DR3, DR0, #0');
            mark('productCarry'); p('ISUB DR0, DR2, #10'); jump('productDigit','LO');
            p('ISUB DR2, DR2, #10','IADD DR3, DR3, #1'); jump('productCarry');
            mark('productDigit'); w(2,'streamDigit'); w(3,'carry');
            r(2,'ae'); r(3,'be'); p('IADD DR2, DR2, DR3','IADD DR2, DR2, #-18');
            r(3,'index'); p('IADD DR2, DR2, DR3'); w(2,'positionExponent');
            call('stream'); inc('index'); r(2,'index'); p('ISUB DR0, DR2, #20'); jump('multiplyLoop','LO');
        }
        function divide() {
            r(2,'bz'); p('MCMP DR2, DR0'); jump('divideZero','NE');
            r(2,'az'); p('MCMP DR2, DR0'); jump('zero','NE');
            r(2,'as'); r(3,'bs'); p('IADD DR4, DR0, #0','MCMP DR2, DR3','IADDNE DR4, DR0, #1'); w(4,'resultSign');
            r(2,'ae'); r(3,'be'); p('ISUB DR2, DR2, DR3'); w(2,'resultExponent');
            for (const operand of ['a','b']) {
                set('numeric',0); set('convertIndex',7);
                mark(`convert${operand}`); digit(operand,'convertIndex');
                r(3,'numeric'); p('SHL DR4, DR3, #3','SHL DR3, DR3, #1',
                    'IADD DR3, DR3, DR4','IADD DR2, DR2, DR3'); w(2,'numeric');
                inc('convertIndex',-1); r(2,'convertIndex'); p('MCMP DR2, DR0'); jump(`convert${operand}`,'PL');
                copy(operand==='a'?'remLo':'denLo','numeric');
                r(2,`${operand}0`); p('BFEXT DR3, DR2, #4, #4','BFEXT DR2, DR2, #0, #4',
                    'SHL DR4, DR3, #3','SHL DR3, DR3, #1','IADD DR3, DR3, DR4','IADD DR2, DR2, DR3');
                w(2,operand==='a'?'remHi':'denHi');
            }
            r(2,'remHi'); r(3,'denHi'); p('MCMP DR2, DR3'); jump('divideReady','HI'); jump('scaleNumerator','LO');
            r(2,'remLo'); r(3,'denLo'); p('MCMP DR2, DR3'); jump('divideReady','HS');
            mark('scaleNumerator'); call('appendRemainder'); inc('resultExponent',-1);
            mark('divideReady'); set('resultHi',0); set('resultLo',0); set('quotientIndex',0);
            mark('quotientLoop'); set('quotientDigit',0);
            mark('trySubtract'); r(2,'remHi'); r(3,'denHi'); p('MCMP DR2, DR3'); jump('subtractRemainder','HI'); jump('quotientDigit','LO');
            r(2,'remLo'); r(3,'denLo'); p('MCMP DR2, DR3'); jump('quotientDigit','LO');
            mark('subtractRemainder'); r(2,'remLo'); r(3,'denLo');
            p('IADD DR4, DR0, #0','MCMP DR2, DR3','IADDLO DR4, DR0, #1');
            c(5,100000000); p('MCMP DR4, DR0','IADDNE DR2, DR2, DR5','ISUB DR2, DR2, DR3'); w(2,'remLo');
            r(2,'remHi'); r(3,'denHi'); p('ISUB DR2, DR2, DR3','ISUB DR2, DR2, DR4'); w(2,'remHi');
            inc('quotientDigit'); jump('trySubtract');
            mark('quotientDigit'); r(2,'resultHi'); r(3,'resultLo');
            p('BFEXT DR4, DR3, #28, #4','SHL DR2, DR2, #4','BFINS DR2, DR4, #0, #4','SHL DR3, DR3, #4');
            r(4,'quotientDigit'); p('BFINS DR3, DR4, #0, #4'); w(2,'resultHi'); w(3,'resultLo');
            call('appendRemainder'); inc('quotientIndex'); r(2,'quotientIndex'); p('ISUB DR0, DR2, #11'); jump('quotientLoop','LO');
            set('resultSticky',0); r(2,'remHi'); r(3,'remLo'); p('MCMP DR2, DR0'); jump('stickyDivide','NE');
            p('MCMP DR3, DR0'); jump('round','EQ');
            mark('stickyDivide'); set('resultSticky',1); jump('round');
        }
        function display() {
            // A bounded scalar character buffer: no pointer, registry or
            // device effect. All chunks are encoded before loading outputs.
            set('length',0);
            for (let i=0;i<16;i++) set(`char${i}`,0);
            r(2,'az'); p('MCMP DR2, DR0'); jump('displayNonzero','EQ');
            p('IADD DR2, DR0, #48'); call('character'); jump('formatChunks');
            mark('displayNonzero'); r(2,'as'); p('MCMP DR2, DR0'); jump('displaySignDone','EQ');
            p('IADD DR2, DR0, #45'); call('character');
            mark('displaySignDone');
            // Identify the last nonzero mantissa digit; retain integer zeros.
            set('last',0); mark('trimZero'); digit('a','last'); p('MCMP DR2, DR0'); jump('trimDone','NE');
            inc('last'); jump('trimZero'); mark('trimDone');
            r(2,'ae'); p('IADD DR3, DR0, #-4','MCMP DR2, DR3'); jump('scientific','LT');
            p('ISUB DR0, DR2, #9'); jump('scientific','GT');
            r(2,'ae'); p('MCMP DR2, DR0'); jump('fixedPositive','PL');
            p('IADD DR2, DR0, #48'); call('character'); p('IADD DR2, DR0, #46'); call('character');
            r(2,'ae'); p('ISUB DR2, DR0, DR2','ISUB DR2, DR2, #1'); w(2,'zeroCount');
            mark('leadingZero'); r(2,'zeroCount'); p('MCMP DR2, DR0'); jump('fixedDigits','EQ');
            p('IADD DR2, DR0, #48'); call('character'); inc('zeroCount',-1); jump('leadingZero');
            mark('fixedPositive');
            mark('fixedDigits'); set('formatIndex',9);
            mark('fixedLoop'); digit('a','formatIndex'); p('IADD DR2, DR2, #48'); call('character');
            r(2,'formatIndex'); r(3,'last'); p('MCMP DR2, DR3'); jump('fixedMaybeEnd','LS'); jump('fixedPoint');
            mark('fixedMaybeEnd'); r(3,'ae'); p('ISUB DR4, DR0, DR3','IADD DR4, DR4, #9',
                'MCMP DR2, DR4'); jump('formatChunks','LE');
            mark('fixedPoint'); r(2,'formatIndex'); r(3,'ae'); p('IADD DR3, DR3, #1',
                'ISUB DR4, DR0, DR3','IADD DR4, DR4, #10','MCMP DR2, DR4'); jump('fixedNext','NE');
            r(3,'last'); p('MCMP DR2, DR3'); jump('fixedNext','LS');
            p('IADD DR2, DR0, #46'); call('character');
            mark('fixedNext'); inc('formatIndex',-1); r(2,'formatIndex'); p('MCMP DR2, DR0'); jump('fixedLoop','PL');
            jump('formatChunks');
            mark('scientific'); digit('a',9); p('IADD DR2, DR2, #48'); call('character');
            r(2,'last'); p('ISUB DR0, DR2, #9'); jump('scientificExponent','EQ');
            p('IADD DR2, DR0, #46'); call('character'); set('formatIndex',8);
            mark('scientificLoop'); digit('a','formatIndex'); p('IADD DR2, DR2, #48'); call('character');
            r(2,'formatIndex'); r(3,'last'); p('MCMP DR2, DR3'); jump('scientificExponent','EQ');
            inc('formatIndex',-1); jump('scientificLoop');
            mark('scientificExponent'); p('IADD DR2, DR0, #69'); call('character');
            r(4,'ae'); p('IADD DR2, DR0, #43','MCMP DR4, DR0','IADDMI DR2, DR0, #45'); call('character');
            r(2,'a0'); p('BFEXT DR2, DR2, #12, #4','IADD DR2, DR2, #48'); call('character');
            r(2,'a0'); p('BFEXT DR2, DR2, #8, #4','IADD DR2, DR2, #48'); call('character');
            mark('formatChunks');
            for (let chunk=0;chunk<3;chunk++) {
                p('IADD DR2, DR0, #0','IADD DR3, DR0, #0');
                for (let k=0;k<7;k++) {
                    const index=chunk*7+k;
                    if (index<16) r(4,`char${index}`); else p('IADD DR4, DR0, #0');
                    p(`BFINS DR${k<3?2:3}, DR4, #${k<3?(2-k)*8:(6-k)*8}, #8`);
                }
                p('IADD DR4, DR0, #4','BFINS DR2, DR4, #29, #3',
                    Native.emitR1Encoding({expectedType:4,prefix:label(`string${chunk}`)}).source);
                w(2,`text${chunk*2}`); w(3,`text${chunk*2+1}`);
            }
            for (let i=0;i<6;i++) r(i+2,`text${i}`);
            r(8,'length'); jump('success');
            mark('character'); w(2,'characterValue'); r(3,'length');
            for (let i=0;i<16;i++) {
                p(`ISUB DR0, DR3, #${i}`); jump(`character${i}`,'EQ');
            }
            p('HARDFAULT POCKET_TEXT_CAPACITY');
            for (let i=0;i<16;i++) {
                mark(`character${i}`); r(2,'characterValue'); w(2,`char${i}`); jump('characterDone');
            }
            mark('characterDone'); inc('length'); ret('character');
        }
    }
    return `// Generated native CLOOMC, no host runtime arithmetic.\n` +
        `abstraction calculator.Pocket {\ncapabilities { SELF E }\ntuples {\n` +
        [...fields].reduce((groups,name,i) => {
            const group=Math.floor(i/64);
            (groups[group] ||= []).push(`${name}: U32 = 0;`);
            return groups;
        },[]).map((group,i)=>`native${i} { ${group.join('\n')} }`).join('\n') +
        `\n}\n${methods.join('\n')}\n}`;
}
module.exports = {buildSource};
