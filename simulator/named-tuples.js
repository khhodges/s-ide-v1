'use strict';
// Compile-time scalar data symbols, never capability operands or runtime names.
(function(root) {
    const clone = x => JSON.parse(JSON.stringify(x));
    const identifier = /^[A-Za-z_][A-Za-z0-9_]{0,31}$/;
    const fault = 0xf7000000;
    function check(requirements) {
        if (!Array.isArray(requirements) || !requirements.length || requirements.length > 64)
            throw new Error('Declare 1..64 tuples.');
        const names = new Set(), symbols = new Map();
        let words = 0;
        for (const t of requirements) {
            if (!t || !identifier.test(t.name) || names.has(t.name.toLowerCase()) ||
                    typeof t.scalar !== 'boolean' || !Array.isArray(t.fields) ||
                    !t.fields.length || t.fields.length > 64)
                throw new Error('Tuple names must be unique identifiers; each tuple needs 1..64 scalar fields.');
            names.add(t.name.toLowerCase());
            if (t.scalar && (t.fields.length !== 1 || t.fields[0].name !== 'value'))
                throw new Error('A scalar tuple has exactly one value field.');
            const fields = new Set();
            t.fields.forEach((f, index) => {
                const lo = f.type === 'int32' ? -2147483648 : 0;
                const hi = f.type === 'int32' ? 2147483647 : 4294967295;
                if (!identifier.test(f.name) || fields.has(f.name.toLowerCase()) ||
                        !['uint32','int32'].includes(f.type) || f.size !== 1 ||
                        !Number.isInteger(f.initial) || f.initial < lo || f.initial > hi)
                    throw new Error(`Tuple ${t.name}: fields need unique names, U32/I32 types and in-range integer initial values.`);
                fields.add(f.name.toLowerCase());
                symbols.set(t.scalar ? t.name : t.name + '.' + f.name, {tuple:t, field:f, index});
                words++;
            });
        }
        if (words > 1024) throw new Error('Tuple schema exceeds the 1024-word native immediate range.');
        return symbols;
    }
    function parse(source) {
        // Mask comments without moving source positions. Semicolons terminate
        // declarations inside tuples, but are native comments outside them.
        const masked = source.replace(/\/\*[\s\S]*?\*\/|\/\/[^\n]*|^\s*;[^\n]*/gm,
            s => s.replace(/[^\n]/g, ' '));
        const start = /\btuples\s*\{/g.exec(masked);
        let text = source, requirements = [], end = -1;
        if (start) {
            const prefix = masked.slice(0, start.index);
            if ((prefix.match(/\{/g) || []).length - (prefix.match(/\}/g) || []).length !== 1)
                throw new Error('Place the tuples block directly inside the abstraction, outside methods.');
            let depth = 1; end = start.index + start[0].length;
            const begin = end;
            while (end < masked.length && depth) {
                if (masked[end] === '{') depth++;
                if (masked[end] === '}') depth--;
                end++;
            }
            if (depth) throw new Error('Close the tuples declaration block.');
            const body = masked.slice(begin, end - 1);
            const tokens = body.match(/[A-Za-z_]\w*|-?(?:0x[0-9a-f]+|\d+)|[{}:;=]|\S/gi) || [];
            let at = 0;
            const take = expected => {
                const value = tokens[at++];
                if (expected && value !== expected) throw new Error(`Tuple declaration expected "${expected}", found "${value || 'end'}".`);
                return value;
            };
            const field = name => {
                take(':'); const type = take(); take('='); const literal = take(); take(';');
                if (!['U32','I32'].includes(type) || !/^-?(?:0x[0-9a-f]+|\d+)$/i.test(literal))
                    throw new Error(`Tuple ${name}: use U32 or I32 and a literal initial value; GTs, arrays and text are not scalar access types.`);
                return {name, type:type === 'U32' ? 'uint32' : 'int32', size:1,
                    initial:literal.startsWith('-') ? -Number(literal.slice(1)) : Number(literal)};
            };
            while (at < tokens.length) {
                const name = take();
                if (tokens[at] === '{') {
                    take('{'); const fields = [];
                    while (at < tokens.length && tokens[at] !== '}') fields.push(field(take()));
                    take('}'); if (tokens[at] === ';') take(';');
                    requirements.push({name, scalar:false, fields});
                } else {
                    requirements.push({name, scalar:true, fields:[{...field(name), name:'value'}]});
                }
            }
            check(requirements);
            if (/\btuples\s*\{/.test(masked.slice(end)))
                throw new Error('Use one tuples block per abstraction.');
            text = source.slice(0, start.index) + source.slice(start.index, end).replace(/[^\n]/g, ' ') + source.slice(end);
        }
        const symbols = requirements.length ? check(requirements) : new Map();
        const accesses = [];
        text = text.split('\n').map((line, i) => {
            const native = line.replace(/(?:;|\/\/).*$/, '').trim();
            const m = /^(DREAD|DWRITE)([A-Z]{2})?\s+DR(\d+)\s*,\s*([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*$/i.exec(native);
            if (!m || /^CR\d+$/i.test(m[4])) return line;
            if (!symbols.has(m[4])) throw new Error(`Line ${i + 1}: unknown tuple "${m[4]}". Declare it in tuples; no heap offset was inferred.`);
            const conditions = {EQ:0,NE:1,CS:2,CC:3,MI:4,PL:5,VS:6,VC:7,HI:8,LS:9,GE:10,LT:11,GT:12,LE:13,AL:14,NV:15,HS:2,LO:3};
            const condition = conditions[(m[2] || 'AL').toUpperCase()];
            if (condition === undefined || Number(m[3]) > 15)
                throw new Error(`Line ${i + 1}: invalid native condition or data register.`);
            accesses.push({name:m[4], operation:m[1].toUpperCase(), register:Number(m[3]), condition, source_line:i+1});
            // Unconditional fault, including for a conditional named access:
            // an unresolved tuple is never a guessed CR5[0] operation.
            return 'WORD #0xF7000000';
        }).join('\n');
        return {source:text, requirements, accesses};
    }
    function attach(result, parsed) {
        if (!parsed.requirements.length || result.errors.length) return result;
        result.tupleRequirements = clone(parsed.requirements);
        for (const site of parsed.accesses) {
            const matches = [];
            for (const m of result.methods) {
                const map = result.manifest.find(x => x.name === m.name);
                for (const entry of map && map.mapping || []) {
                    if (entry.src === site.source_line && m.code[entry.addr] === fault)
                        matches.push({m, addr:entry.addr});
                }
            }
            if (matches.length !== 1) {
                result.errors.push({line:site.source_line, message:'Named tuple access must be a standalone native statement.'});
                continue;
            }
            const {m, addr} = matches[0];
            (m.tupleAccesses ||= []).push({...site, addr});
        }
        return result;
    }
    function validate(metadata, cw, words, occupied = new Set()) {
        if (!metadata || metadata.version !== 1 || !Array.isArray(metadata.accesses))
            throw new Error('Invalid named tuple metadata.');
        const symbols = check(metadata.requirements);
        for (const s of metadata.accesses) {
            if (!symbols.has(s.name) || !['DREAD','DWRITE'].includes(s.operation) ||
                    !Number.isInteger(s.register) || s.register < 0 || s.register > 15 ||
                    !Number.isInteger(s.condition) || s.condition < 0 || s.condition > 15 ||
                    !Number.isInteger(s.source_line) || s.source_line < 1 ||
                    !Number.isInteger(s.word_offset) || s.word_offset < 1 ||
                    s.word_offset > cw || occupied.has(s.word_offset) ||
                    (words && words[s.word_offset] !== fault))
                throw new Error('Named tuple access is invalid, duplicated, or not an unresolved fault word.');
            occupied.add(s.word_offset);
        }
        return symbols;
    }
    function contract(result) {
        if (!result.tupleRequirements) return null;
        const accesses = [], calls = [];
        let offset = (result.methods || []).length + 1;
        for (const m of result.methods || []) {
            if (m.aliasOf) continue;
            for (const {addr,...site} of m.tupleAccesses || []) accesses.push({...site,word_offset:offset+addr});
            for (const {addr,...site} of m.symbolicCalls || []) {
                const cap = result.capabilities[site.row];
                const full_name = (cap.canonical_leaf || cap.name) + site.full_name.slice(cap.name.length);
                calls.push({...site,full_name,word_offset:offset+addr});
            }
            offset += m.code.length;
        }
        return {schema:'church.symbolic-lump-binding/v1',owner:result.abstractionName,
            dependencies:(result.capabilities || []).map((c,row)=>({
                name:row===0?'SELF':c.canonical_leaf || c.name,rights:row===0?['E']:c.rights || [],
                relocation_row:row,symbolic_self:row===0})),calls,
            tuples:{version:1,requirements:clone(result.tupleRequirements),accesses}};
    }
    const api = {parse, attach, check, validate, contract, fault};
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    else root.NamedTuples = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
