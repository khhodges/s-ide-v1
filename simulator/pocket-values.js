'use strict';
// Source lowering only: no runtime arithmetic or name registry.
(function(root) {
    const mask = source => source.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*/g,
        s => s.replace(/[^\n]/g, ' '));
    const active = source => /\b[A-Za-z_]\w*\s*:\s*Decimal10\b/.test(mask(source));
    function literal(text) {
        const m = /^([+-]?)(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(text);
        if (!m) throw new Error('Use an exact decimal literal.');
        const all = m[2] + (m[3] || ''), first = all.search(/[1-9]/);
        let payload = 0n;
        if (first >= 0) {
            let exponent = m[2].length - first - 1 + Number(m[4] || 0);
            if (!Number.isSafeInteger(exponent)) throw new Error('Decimal10 literal exponent is out of range.');
            const digits = all.slice(first);
            let mantissa = BigInt(digits.slice(0, 10).padEnd(10, '0'));
            const rest = digits.slice(10);
            if (rest && (rest[0] > '5' || (rest[0] === '5' &&
                    (/[1-9]/.test(rest.slice(1)) || mantissa % 2n === 1n)))) mantissa++;
            if (mantissa === 10000000000n) { mantissa = 1000000000n; exponent++; }
            if (exponent < -99 || exponent > 99) throw new Error('Decimal10 literal overflows or underflows after rounding.');
            const bcd = digits => BigInt('0x' + digits);
            payload = (BigInt(m[1] === '-') << 52n) |
                (BigInt(exponent < 0) << 48n) |
                (bcd(String(Math.abs(exponent)).padStart(2, '0')) << 40n) |
                bcd(mantissa.toString());
        }
        let check = ((1n << 56n) | payload) << 5n;
        for (let bit = 63n; bit >= 5n; bit--)
            if (check & (1n << bit)) check ^= 0x25n << (bit - 5n);
        return [Number((1n << 29n) | (check << 24n) | (payload >> 32n)),
            Number(payload & 0xffffffffn)];
    }
    function parse(source) {
        const clean = mask(source), tokens = [];
        const re = /\s+|[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*|[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|->|[{}(),:;=]|\S/g;
        let match;
        while ((match = re.exec(clean))) if (!/^\s/.test(match[0]))
            tokens.push({text:match[0], line:clean.slice(0, match.index).split('\n').length});
        let at = 0;
        const peek = () => tokens[at]?.text;
        const fail = message => { const e = new Error(message); e.line = tokens[at]?.line || tokens.at(-1)?.line || 1; throw e; };
        const take = expected => {
            if (expected && peek() !== expected) fail(`Expected ${expected}, found ${peek() || 'end of source'}.`);
            if (!tokens[at]) fail('Unexpected end of Pocket source.');
            return tokens[at++].text;
        };
        const name = () => {
            if (!/^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*$/.test(peek() || '')) fail('Expected a declared pet name.');
            return take();
        };
        take('abstraction'); const owner = name(); take('{');
        take('capabilities'); take('{');
        const caps = [];
        while (peek() !== '}') {
            caps.push([name(), take()]);
            if (peek() !== '}') take(',');
        }
        take('}');
        const service = caps.find(c => c[1] === 'E' &&
            (c[0] === 'Pocket' || /^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\.Pocket$/.test(c[0])));
        if (caps.length !== 2 || !caps.some(c => c[0] === 'SELF' && c[1] === 'E') || !service)
            fail('Pocket values require SELF E and one explicit Pocket E dependency with its canonical dot-name.');
        take('tuples'); take('{');
        const fields = [];
        while (peek() !== '}') {
            const field = name();
            if (fields.some(f => f.name === field)) fail(`Duplicate name ${field}.`);
            take(':'); take('Decimal10'); take('=');
            const value = take();
            if (!/^[+-]?0+(?:\.0+)?$/.test(value)) fail('Fresh-context Decimal10 declarations must initialize to typed zero.');
            take(';'); fields.push({name:field, symbol:`pv${fields.length}`});
        }
        take('}');
        if (!fields.length || fields.length > 32) fail('Declare 1..32 Decimal10 values.');
        const lookup = value => {
            const field = fields.find(f => f.name === value);
            if (!field) fail(`Unknown declared Decimal10 name ${value}.`);
            return field;
        };
        const arities = {Add:2, Subtract:2, Multiply:2, Divide:2, Negate:1};
        function expression(depth = 0) {
            if (depth > 16) fail('Pocket expression nesting exceeds 16.');
            if (/^[+-]?\d/.test(peek() || '')) {
                const text = take();
                try { return {kind:'literal', words:literal(text)}; }
                catch (e) { fail(e.message); }
            }
            const id = name();
            if (peek() !== '(') return {kind:'read', field:lookup(id)};
            take('(');
            if (id === 'Get' || id === 'Display') {
                const field = lookup(name()); take(')');
                return {kind:id === 'Get' ? 'read' : 'display', field};
            }
            if (!Object.hasOwn(arities, id)) fail(`Unsupported Pocket value function ${id}.`);
            const args = [expression(depth + 1)];
            if (arities[id] === 2) { take(','); args.push(expression(depth + 1)); }
            take(')');
            if (args.some(a => a.kind === 'display')) fail('Display returns Text, not a Decimal10 operand.');
            return {kind:'call', name:id, args};
        }
        const methods = [];
        while (peek() !== '}') {
            take('method'); const method = name();
            if (methods.some(m => m.name === method)) fail(`Duplicate method ${method}.`);
            take('('); take(')'); take('->'); const result = take();
            if (!['Text','Decimal10'].includes(result)) fail('Return Decimal10 or Text explicitly.');
            take('{'); const statements = [];
            while (peek() !== '}' && peek() !== 'return') {
                const line = tokens[at]?.line;
                take('Set'); take('(');
                const entries = [];
                if (peek() === '{') {
                    take('{');
                    do {
                        const field = lookup(name()); take(':');
                        entries.push({field, value:expression()});
                        if (peek() !== ',') break;
                        take(',');
                    } while (peek() !== '}');
                    take('}');
                } else {
                    const field = lookup(name()); take(',');
                    entries.push({field, value:expression()});
                }
                if (new Set(entries.map(e => e.field.name)).size !== entries.length) fail('Duplicate Set destination.');
                if (entries.some(e => e.value.kind === 'display')) fail('Set requires Decimal10, not Text.');
                take(')'); if (peek() === ';') take(';');
                statements.push({entries, line});
            }
            take('return'); const value = expression();
            if ((value.kind === 'display') !== (result === 'Text')) fail(`Return expression must produce ${result}.`);
            if (peek() === ';') take(';');
            take('}'); methods.push({name:method, result, statements, value});
        }
        take('}');
        if (at !== tokens.length || !methods.length) fail('Unexpected source outside Pocket methods.');
        return {owner, fields, methods, service:service[0]};
    }
    function lower(source, native) {
        const tree = parse(source);
        if (!native) throw new Error('Native R1 compiler component unavailable; reload the IDE.');
        const declarations = tree.fields.map(f => `${f.symbol} { hi: U32 = 838860800; lo: U32 = 0; }`);
        // A Thread-local misuse check, not a lock or an isolation boundary.
        // Leave it set on Hard Fault: recovery must not reuse a live workspace.
        declarations.push('pvstate { active: U32 = 0; }');
        const body = [], contracts = [];
        for (const [mi, method] of tree.methods.entries()) {
            const lines = [], guards = new Map(), continuations = new Map();
            let serial = 0, live = 1, peak = 1, maxStage = 0;
            const prefix = `pv_m${mi}`;
            const put = (...s) => lines.push(...s);
            const word = n => `pvwork.w${n}`;
            const alloc = n => {
                const start = live; live += n; peak = Math.max(peak, live);
                if (peak > 33) throw new Error('Pocket caller temporaries exceed the approved 32 words plus continuation slot.');
                return start;
            };
            const load = (reg, symbol) => put(`DREAD DR${reg}, ${symbol}`);
            const store = (reg, symbol) => put(`DWRITE DR${reg}, ${symbol}`);
            load(10, 'pvstate.active');
            put('MCMP DR10, DR0', `BRANCHNE ${prefix}_activefault`,
                'IADD DR10, DR0, #1');
            store(10, 'pvstate.active');
            function constant(reg, value) {
                // Ten high bits plus two eleven-bit chunks: every immediate
                // is positive/in range, with no DR15 or inline executable data.
                if (value <= 16383) put(`IADD DR${reg}, DR0, #${value}`);
                else {
                    put(`IADD DR${reg}, DR0, #${value >>> 22}`);
                    for (const shift of [11, 0]) {
                        put(`SHL DR${reg}, DR${reg}, #11`);
                        const chunk = (value >>> shift) & 2047;
                        if (chunk) put(`IADD DR${reg}, DR${reg}, #${chunk}`);
                    }
                }
            }
            function validate(type) {
                const id = ++serial, continuation = `${prefix}_continue${id}`;
                const fragment = native.emitR1Validation({expectedType:type, prefix:`${prefix}_r1_${type}`});
                // Decimal results need no extra staging only because this
                // exact validator preserves BOTH input registers.
                if (fragment.clobbers.some(reg => reg === 2 || reg === 3))
                    throw new Error('Pocket R1 validator overlaps Decimal10 result registers; review result staging before compiling.');
                guards.set(type, true);
                if (!continuations.has(type)) continuations.set(type, []);
                continuations.get(type).push({id, continuation});
                put(`IADD DR10, DR0, #${id}`);
                store(10, word(0)); put(`BRANCH ${prefix}_check${type}`, `${continuation}:`);
            }
            function read(field) {
                load(2, `${field.symbol}.hi`); load(3, `${field.symbol}.lo`); validate(1);
            }
            function value(node) {
                if (node.kind === 'literal') {
                    constant(2, node.words[0]); constant(3, node.words[1]);
                } else if (node.kind === 'read') read(node.field);
                else if (node.kind === 'call') {
                    value(node.args[0]);
                    if (node.args.length === 2) {
                        const saved = alloc(2);
                        store(2, word(saved)); store(3, word(saved + 1));
                        value(node.args[1]);
                        put('IADD DR4, DR2, #0', 'IADD DR5, DR3, #0');
                        load(2, word(saved)); load(3, word(saved + 1)); live = saved;
                    }
                    put(`CALL ${tree.service}.${node.name}`, 'MCMP DR1, DR0', `BRANCHNE ${prefix}_error`);
                    validate(1);
                } else throw new Error('Text is allowed only as the method return.');
            }
            for (const statement of method.statements) {
                const baseline = live;
                maxStage = Math.max(maxStage, statement.entries.length * 2);
                // Reserve the whole staging block before recursive expression scratch.
                const staged = alloc(statement.entries.length * 2);
                for (const [index, entry] of statement.entries.entries()) {
                    value(entry.value);
                    store(2, word(staged + index * 2)); store(3, word(staged + index * 2 + 1));
                }
                for (const [index, entry] of statement.entries.entries()) {
                    load(2, word(staged + index * 2)); load(3, word(staged + index * 2 + 1));
                    store(2, `${entry.field.symbol}.hi`); store(3, `${entry.field.symbol}.lo`);
                }
                live = baseline;
            }
            if (method.value.kind === 'display') {
                read(method.value.field);
                put(`CALL ${tree.service}.Display`, 'MCMP DR1, DR0', `BRANCHNE ${prefix}_error`);
                // Preserve all overlapping Text output before any validation.
                for (let reg = 2; reg <= 8; reg++) store(reg, word(reg));
                put('ISUB DR0, DR8, #1', `BRANCHLO ${prefix}_textfault`,
                    'ISUB DR0, DR8, #16', `BRANCHHI ${prefix}_textfault`);
                for (let chunk = 0; chunk < 3; chunk++) {
                    load(2, word(2 + chunk * 2)); load(3, word(3 + chunk * 2)); validate(4);
                    // The native String check reports its canonical printable
                    // length in DR6. Match it to clamp(total - chunk*7, 0, 7).
                    // This checks all padding without repeating 21 byte checks.
                    load(8, word(8));
                    if (chunk) put(`ISUB DR8, DR8, #${chunk * 7}`, 'IADDLO DR8, DR0, #0');
                    put('ISUB DR0, DR8, #7', 'IADDHI DR8, DR0, #7',
                        'MCMP DR6, DR8', `BRANCHNE ${prefix}_textfault`);
                }
                for (let reg = 2; reg <= 8; reg++) load(reg, word(reg));
                peak = Math.max(peak, 9);
            } else value(method.value);
            // Release on success OR ordinary error without overwriting DR1 or
            // any result. The capability keep mask is not a DR restore rule.
            put('IADD DR1, DR0, #0', `BRANCH ${prefix}_return`,
                `${prefix}_error:`, `${prefix}_return:`);
            store(0, 'pvstate.active');
            put('RETURNAL #4094',
                `${prefix}_activefault:`, 'HARDFAULT R1_WORKSPACE_ACTIVE',
                `${prefix}_textfault:`, 'HARDFAULT R1_TEXT');
            for (const type of guards.keys()) {
                put(`${prefix}_check${type}:`,
                    native.emitR1Validation({expectedType:type, prefix:`${prefix}_r1_${type}`}).source);
                load(10, word(0));
                for (const {id, continuation} of continuations.get(type))
                    put(`ISUB DR0, DR10, #${id}`, `BRANCHEQ ${continuation}`);
                put('HARDFAULT R1_CONTINUATION');
            }
            body.push(`method ${method.name}() {\n${lines.join('\n')}\n}`);
            contracts.push({name:method.name, result:method.result, temporaryWords:peak,
                stageWords:maxStage, clobbers:'DR1–DR10 and NZCV', arithmeticImplemented:false});
        }
        const workspace = Math.max(...contracts.map(c => c.temporaryWords));
        declarations.push(`pvwork { ${Array.from({length:workspace}, (_,i) => `w${i}: U32 = 0;`).join(' ')} }`);
        return {source:`abstraction ${tree.owner} {\ncapabilities { SELF E, ${tree.service} E }\ntuples {\n${declarations.join('\n')}\n}\n${body.join('\n')}\n}`,
            contract:{version:1, fields:tree.fields, methods:contracts, workspaceWords:workspace,
                service:tree.service,
                preservation:'caller-owned CR5 logical values; no diagnostic register snapshots',
                workspaceStateWords:1, reentrancy:'non-reentrant per localized workspace; native active-use fault',
                textTransport:'caller-staged three-chunk R1 String plus raw DR8 length',
                initialization:'fresh-context-only', localization:'symbolic named-tuples; no destination offsets',
                methodIndices:{Add:0, Subtract:1, Multiply:2, Divide:3, Negate:4, Display:5}}};
    }
    function crc5(tag, payload) {
        let check = ((BigInt(tag) << 56n) | payload) << 5n;
        for (let bit = 63n; bit >= 5n; bit--)
            if (check & (1n << bit)) check ^= 0x25n << (bit - 5n);
        return Number(check);
    }
    function formatDecimal10(negative, digits, exponent) {
        if (digits === '0000000000') return '0';
        const sign = negative ? '-' : '';
        const trimmed = digits.replace(/0+$/, '');
        if (exponent >= -4 && exponent <= 9) {
            if (exponent < 0) return `${sign}0.${'0'.repeat(-exponent - 1)}${trimmed}`;
            const intLen = exponent + 1;
            if (trimmed.length <= intLen) return `${sign}${trimmed}${'0'.repeat(intLen - trimmed.length)}`;
            return `${sign}${trimmed.slice(0, intLen)}.${trimmed.slice(intLen)}`;
        }
        const frac = trimmed.length > 1 ? `.${trimmed.slice(1)}` : '';
        const expSign = exponent < 0 ? '-' : '+';
        const expDigits = String(Math.abs(exponent)).padStart(2, '0');
        return `${sign}${trimmed[0]}${frac}E${expSign}${expDigits}`;
    }
    function decodeDecimal10(word0, word1) {
        const w0 = word0 >>> 0, w1 = word1 >>> 0;
        const tag = (w0 >>> 29) & 7, check = (w0 >>> 24) & 31;
        const payload = (BigInt(w0 & 0xffffff) << 32n) | BigInt(w1);
        if (crc5(tag, payload) !== check) return {ok:false, reason:'CRC-5 check failed'};
        if (tag !== 1) return {ok:false, reason:`Expected Decimal10 (tag 1), found tag ${tag}`};
        if (((payload >> 53n) & 7n) !== 0n || ((payload >> 49n) & 7n) !== 0n)
            return {ok:false, reason:'Nonzero reserved Decimal10 bits'};
        const negative = Boolean((payload >> 52n) & 1n);
        const expNegative = Boolean((payload >> 48n) & 1n);
        const expTens = Number((payload >> 44n) & 15n);
        const expOnes = Number((payload >> 40n) & 15n);
        if (expTens > 9 || expOnes > 9) return {ok:false, reason:'Non-BCD exponent digit'};
        let digits = '';
        for (let shift = 36n; shift >= 0n; shift -= 4n) {
            const d = Number((payload >> shift) & 15n);
            if (d > 9) return {ok:false, reason:'Non-BCD mantissa digit'};
            digits += String(d);
        }
        if (digits === '0000000000') {
            if (negative || expNegative || expTens || expOnes)
                return {ok:false, reason:'Noncanonical zero Decimal10'};
            return {ok:true, text:'0', negative:false, mantissa:0n, exponent:0};
        }
        if (digits[0] === '0') return {ok:false, reason:'Unnormalized nonzero Decimal10 mantissa'};
        const expMag = expTens * 10 + expOnes;
        if (expMag === 0 && expNegative) return {ok:false, reason:'Noncanonical negative zero exponent'};
        const exponent = expNegative ? -expMag : expMag;
        return {ok:true, text:formatDecimal10(negative, digits, exponent),
            negative, mantissa:BigInt(digits), exponent};
    }
    function decodeText(words6, length, options = {}) {
        const maxLength = options.maxLength ?? 16;
        const allowEmpty = Boolean(options.allowEmpty);
        const len = length >>> 0;
        if (!Array.isArray(words6) || words6.length !== 6)
            return {ok:false, reason:'Expected 6 words (3 R1 String chunks)'};
        if (len < (allowEmpty ? 0 : 1) || len > maxLength)
            return {ok:false, reason:`Text length ${len} outside ${allowEmpty ? 0 : 1}..${maxLength}`};
        const chunks = [];
        let text = '';
        for (let c = 0; c < 3; c++) {
            const w0 = words6[c * 2] >>> 0, w1 = words6[c * 2 + 1] >>> 0;
            const tag = (w0 >>> 29) & 7, check = (w0 >>> 24) & 31;
            const payload = (BigInt(w0 & 0xffffff) << 32n) | BigInt(w1);
            if (crc5(tag, payload) !== check) return {ok:false, reason:`Chunk ${c} CRC-5 check failed`};
            if (tag !== 4) return {ok:false, reason:`Chunk ${c} expected String (tag 4), found tag ${tag}`};
            const bytes = [
                (w0 >>> 16) & 255, (w0 >>> 8) & 255, w0 & 255,
                (w1 >>> 24) & 255, (w1 >>> 16) & 255, (w1 >>> 8) & 255, w1 & 255,
            ];
            let seenZero = false, chunkText = '';
            for (const b of bytes) {
                if (b === 0) { seenZero = true; continue; }
                if (seenZero) return {ok:false, reason:`Chunk ${c} has nonzero byte after padding`};
                if (b < 0x20 || b > 0x7e) return {ok:false, reason:`Chunk ${c} has non-printable ASCII byte 0x${b.toString(16)}`};
                chunkText += String.fromCharCode(b);
            }
            const expectedLen = Math.max(0, Math.min(7, len - c * 7));
            if (chunkText.length !== expectedLen)
                return {ok:false, reason:`Chunk ${c} length ${chunkText.length} does not match expected ${expectedLen}`};
            chunks.push(chunkText);
            text += chunkText;
        }
        return {ok:true, text, length:len, chunks};
    }
    function describeStatus(code) {
        const value = code >>> 0;
        if (value === 0) return 'Success';
        if (value === 3) return 'Division by zero';
        if (value === 4) return 'Numeric overflow';
        if (value === 5) return 'Numeric underflow';
        return `Unexpected status ${value} (contract violation)`;
    }
    function summarizeRun(fields, heapWords, dr, options = {}) {
        const statusCode = (dr && dr[1] !== undefined) ? (dr[1] >>> 0) : 0;
        const ok = statusCode === 0;
        const statusLabel = describeStatus(statusCode);
        const namedValues = (fields || []).map((field, i) => {
            const w0 = heapWords[i * 2] >>> 0;
            const w1 = heapWords[i * 2 + 1] >>> 0;
            const decoded = decodeDecimal10(w0, w1);
            return {
                name: typeof field === 'string' ? field : field.name,
                symbol: typeof field === 'string' ? `pv${i}` : (field.symbol || `pv${i}`),
                ok: decoded.ok,
                text: decoded.ok ? decoded.text : `Invalid (${decoded.reason})`,
                word0: w0, word1: w1,
            };
        });
        const resultType = options.resultType || 'Text';
        let returnedText = null, returnedDecimal10 = null;
        if (ok && dr) {
            if (resultType === 'Text') {
                returnedText = decodeText(Array.from(dr.slice(2, 8)), dr[8] >>> 0, options);
            } else if (resultType === 'Decimal10') {
                returnedDecimal10 = decodeDecimal10(dr[2], dr[3]);
            }
        }
        return {ok, statusCode, statusLabel, namedValues, returnedText, returnedDecimal10};
    }
    const api = Object.freeze({active, literal, parse, lower,
        decodeDecimal10, decodeText, describeStatus, summarizeRun});
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    else root.PocketValues = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
