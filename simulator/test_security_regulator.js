'use strict';
// Offline native instruction tests. No server, saved artifacts or live bindings.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const Compiler = require('./cloomc_compiler');
const builder = require('./lump_builder');
const Simulator = require('./simulator');
const Thread = require('./thread_design');
const source = fs.readFileSync(__dirname + '/cloomc/security_regulator.cloomc', 'utf8');
function compile(text) {
    const compiled = new Compiler().compile(text, []);
    assert.deepEqual(compiled.errors, []);
    const lump = builder.buildLump(compiled);
    return {compiled, lump, api: builder.buildApiDefinition(compiled, lump.words)};
}
const sr = compile(source);
const productionSR = sr;
const publicationSR = compile(source.replace(/}\s*$/, `
method PublicationFixture() {
    LOAD CR11, CR6, #2
    _PublishBinding()
}
}`));
for (const [i, method] of sr.compiled.methods.entries()) {
    if (method.visibility === 'private') assert.equal(sr.lump.words[i + 1], 0);
}
assert.deepEqual(sr.compiled.methods.filter(m => m.visibility !== 'private').map(m => m.name),
    ['LOADM', 'SAVEM', 'SWITCHM', 'MintM', 'SetB', 'IncrementVersion', 'SetNear', 'SetFar',
        'MakeInformM', 'MakeOutformM']);
function run({method = 'LOADM', index = 1, nullValue = false,
    controlRights = 'W', sourceNull = false, direct = false, version = 7,
    ctype = 1, permissions = 2, mintSlot = 22,
    outform = false, binding = 'complete', inputVersion = version,
    publication = false, newLocation = 7000, newAuthority = 63,
    inputRights = 'R', namespaceViewSlot = 1, inputSlot = 22,
    descriptorWords = null} = {}) {
    const sr = publication ? publicationSR : productionSR;
    const s = new Simulator();
    // Offline target-layout adapter only; production simulator stays legacy.
    // This changes address geometry, never token identity or binding lookup.
    s.NS_TABLE_RESERVE = 128;
    s.NS_TABLE_BASE = s.memory.length - 128;
    s.MAX_NS_ENTRIES = 32;
    s._nsSlotBase = n => s.NS_TABLE_BASE + n * 4;
    // Target slot 2 is Thread, not the legacy simulator's UART alias.
    s._mmioDeviceSlot = n => n === 2 ? -1 : n;
    s.memory.fill(0, s.NS_TABLE_BASE);
    const gt = (slot, rights = '', seq = 0, b = 0) => s.createGT(seq, slot,
        {...Object.fromEntries([...rights].map(p => [p, 1])), B: b}, 1) >>> 0;
    const target = compile(`abstraction test.Homes {
capabilities { SELF E, test.Value R, test.Other R }
method Idle() { HALT }
}`);
    const methodIndex = sr.compiled.methods.findIndex(m => m.name === method);
    const indexed = ['SetB', 'IncrementVersion', 'SetNear', 'SetFar',
        'MakeInformM', 'MakeOutformM'].includes(method);
    const targets = [0, 1, 2, 3, 4, 7, 8, 9, 10];
    const setup = indexed
        ? targets.map(n => nullValue ? `LOAD CR${n}, NULL` : `LOAD CR${n}, CR6, #3`).join('\n')
        : `${sourceNull ? 'LOAD CR1, NULL' : 'LOAD CR1, CR6, #2'}
           ${nullValue ? 'LOAD CR2, NULL' : 'LOAD CR2, CR6, #3'}`;
    const caller = compile(`abstraction test.Caller {
capabilities { SELF E, ide.SecurityRegulator E, test.Homes, test.Value R }
method Run() {
 ${setup}
 LOAD CR11, CR6, #1
 CALL CR11, #${methodIndex}
 HALT
}
}`);
    const CODE = 2048, HOMES = 4096, VALUE = 6144, CALLER = 8192;
    s.withNamespaceWrite('isolated SR test', () => {
        s.writeNSEntry(1, s.NS_TABLE_BASE, 127, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(2, 0, 255, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(20, CODE, sr.lump.words.length - 1, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(21, HOMES, target.lump.words.length - 1, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(22, VALUE, 7, 0, 0, 1, version, 0, 0);
        s.writeNSEntry(23, 0xFFFFFF1C, 0, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(24, CALLER, caller.lump.words.length - 1, 0, 0, 1, 0, 0, 0);
        s.writeNSEntry(25, 10000, 63, 0, 0, 1, 0, 0, 0);
    });
    s.memory[0] = 0xF900820C;
    const layout = Thread.layout(256, 32);
    s.memory[17] = s._packProtectedIndicator(layout.stackEnd - 4, 1, {}, 0);
    const srGT = gt(20, 'E'), callerGT = gt(24, 'E');
    // Indexed methods start with the B=0 entry state specified by CALL's RTL.
    // LOADM's source row deliberately retains B=1 to test exact loaded results.
    const value = nullValue ? 0 : ((gt(inputSlot, inputRights, inputVersion, indexed ? 0 : 1)
        & ~(3 << 25)) | ((outform ? 2 : 1) << 25)) >>> 0;
    const rows = HOMES + target.lump.words.length - 3;
    s.memory.set(sr.lump.words, CODE);
    s.memory.set([srGT, gt(23, controlRights),
        gt(namespaceViewSlot, 'RW')], CODE + sr.lump.words.length - 3);
    assert.equal(target.lump.words.length, 64);
    s.memory[10000] = target.lump.words[0];
    s.memory[10061] = gt(25, 'E');
    s.memory.set(target.lump.words, HOMES);
    s.memory.set([gt(21, 'E'), value, value], rows);
    s.memory.set(caller.lump.words, CALLER);
    s.memory.set([callerGT, srGT, sourceNull ? 0 : gt(21), value],
        CALLER + caller.lump.words.length - 4);
    s.bootComplete = true;
    s.mElevation = false;
    s.petNameMemory.clear();
    s.programCapabilities = null;
    s.cr[12] = {word0: gt(2), word1: 0, word2: 255, word3: 0, m: 0};
    s.cr[5] = {word0: gt(2, 'RW'), word1: layout.heapStart,
        word2: layout.heapWords - 1, word3: 0, m: 0};
    const entry = direct ? sr : caller;
    const identity = direct ? srGT : callerGT;
    const slot = direct ? 20 : 24;
    s._installLumpHeaderContext(s.parseGT(identity), slot, s.readNSEntry(slot),
        s.parseLumpHeader(entry.lump.words[0]));
    if (direct) {
        s._writeCR(1, sourceNull ? 0 : gt(21), sourceNull ? null : s.readNSEntry(21));
        if (value) s._writeCR(2, value, s.readNSEntry(22));
        else s._clearCR(2);
        if (indexed) {
            for (const n of targets) {
                s.cr[n] = {word0: value, word1: 0, word2: 0, word3: 0, m: 0};
            }
        }
    }
    if (binding !== 'complete') {
        const address = s._nsSlotBase(22);
        if (binding === 'absent') s.memory.fill(0, address, address + 4);
        else s.memory[address + 2] ^= 1;
    }
    if (descriptorWords) s.memory.set(descriptorWords, s._nsSlotBase(22));
    s.dr[1] = index;
    if (publication) {
        s.dr[4] = newLocation;
        s.dr[8] = newAuthority;
        s.dr[9] = 22 * 4;
    }
    if (method === 'MintM') {
        s.dr[1] = ctype;
        s.dr[2] = permissions;
        s.dr[3] = mintSlot;
    }
    s.pc = entry.lump.words[1 + (direct ? methodIndex : 0)] - 1;
    const machineCreate = s.createGT.bind(s);
    s.createGT = (seq, slot, rights, type) => {
        assert(!direct && [20, 24].includes(slot) && seq === 0 && type === 1 &&
            rights.X === 1 && !rights.W && !rights.L && !rights.S && !rights.E,
        'Only architectural CALL/RETURN code views may use host GT construction');
        return machineCreate(seq, slot, rights, type);
    };
    const before = Array.from(s.memory.slice(rows, rows + 3));
    let fault, returned = false, sawM = false;
    const publicationWrites = [];
    s.on('fault', e => { fault = e; });
    for (let i = 0; i < 2000 && !fault; i++) {
        const fetch = s._fetchInstruction();
        assert(fetch.ok);
        if (direct && (s.memory[fetch.addr] >>> 27) === 3) {
            returned = true;
            break;
        }
        s.step();
        if (publication && (s.memory[fetch.addr] >>> 27) === 17) {
            const a = s._nsSlotBase(22);
            publicationWrites.push(Array.from(s.memory.slice(a, a + 4)));
        }
        sawM ||= s.cr[1].m === 1;
        if (s.halted && !fault) { returned = true; break; }
    }
    return {s, fault, returned, sawM, value, before, gt, publicationWrites,
        rows: Array.from(s.memory.slice(rows, rows + 3))};
}
for (const nullValue of [false, true]) {
    const f = run({nullValue});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 0);
    assert.equal(f.s.cr[1].word0 >>> 0, f.value);
    assert.equal(f.s.cr[1].m, 0);
    assert.equal(f.s.cr[11].word0, 0);
    assert.deepEqual(f.rows, f.before);
    assert.equal(f.s.callStack.length, 0);
    assert(f.sawM);
}
for (const direct of [false, true]) {
    const f = run({method: 'SAVEM', direct});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 0);
    assert.equal(f.rows[1], (f.value & 0x7fffffff) >>> 0);
    assert.equal(f.rows[0], f.before[0]);
    assert.equal(f.rows[2], f.before[2]);
    if (direct) assert.equal(f.s.cr[2].word0 >>> 0, f.value);
}
for (const method of ['LOADM', 'SAVEM', 'SWITCHM']) {
    for (const index of [1024, 0xffffffff]) {
        const f = run({method, index});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], 2);
        assert.deepEqual(f.rows, f.before);
        assert(!f.sawM);
    }
}
for (const options of [
    {controlRights: 'R'}, {index: 3}, {sourceNull: true},
    {method: 'SAVEM', index: 0}, {method: 'SAVEM', index: 3},
    {method: 'SWITCHM'}, // source has no explicit L
    {method: '_Select'}, // private dispatch entries cannot be called
    {method: 'SetB', controlRights: 'R'},
]) {
    const f = run(options);
    assert(f.fault, JSON.stringify(options));
    assert(!f.returned);
    assert.deepEqual(f.rows, f.before);
}
console.log('PASS SR: native LOADM/SAVEM, CALL/RETURN, NULL, B-copy, M custody, index rejection and fault boundaries');

for (const index of [0, 1, 2, 3, 4, 7, 8, 9, 10]) {
    const f = run({method: 'SetB', index});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 0);
    assert.equal(f.s.cr[index].word0 >>> 0, (f.value | 0x80000000) >>> 0);
    assert.equal(f.s.cr[11].word0, 0);
    assert.equal(f.s.memory[10062], 0);
    assert.equal(f.s.memory[10063], 0);
    for (const other of [0, 1, 2, 3, 4, 7, 8, 9, 10].filter(n => n !== index)) {
        assert.equal(f.s.cr[other].word0 >>> 0, (f.value & 0x7fffffff) >>> 0);
    }
}
for (const version of [0, 7, 510, 511]) {
    const f = run({method: 'IncrementVersion', index: 7, version});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], version === 511 ? 1 : 0);
    assert.equal(f.s.cr[7].word0, 0);
    const entry = f.s.readNSEntry(22);
    assert.equal(f.s.parseNSWord1(entry.word1_limit).gtSeq, Math.min(version + 1, 511));
    assert(f.s.validateMAC(entry), 'version update also updates integrity32');
    assert.equal(entry.word0_location, 6144);
    assert.equal(f.s.parseNSWord1(entry.word1_limit).limit, 7);
    if (version < 511) assert.equal(f.s.mLoad(f.value, null).fault, 'VERSION');
}
for (const method of ['SetB', 'IncrementVersion', 'SetNear', 'SetFar']) {
    for (const index of [5, 6, 11, 12, 15, 16, 0xffffffff]) {
        const f = run({method, index});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], 2);
        assert.equal(f.s.parseNSWord1(f.s.readNSEntry(22).word1_limit).gtSeq, 7);
    }
    const f = run({method, index: 3, nullValue: true});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 3);
    assert.equal(f.s.cr[3].word0, 0);
}
for (const version of [0, 7, 511]) {
    for (const permissions of [0, 2, 6, 14, 3, 5, 7, 9]) {
        const f = run({method: 'MintM', version, permissions});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], 0);
        assert.equal(f.s.cr[1].word0 >>> 0,
            ((permissions << 27) | (1 << 25) | (version << 16) | 22) >>> 0);
        assert.equal(f.s.parseNSWord1(f.s.readNSEntry(22).word1_limit).gtSeq, version);
        assert.equal(f.s.memory[10062], 0);
        assert.equal(f.s.memory[10063], 0);
        assert.equal(f.s.memory[18], 0, 'SR.GTWork cleared before normal return');
    }
}
for (const [options, status] of [
    [{ctype: 0}, 4], [{ctype: 2}, 4], [{ctype: 3}, 4],
    [{permissions: 11}, 5], [{permissions: 16}, 5],
    [{mintSlot: 65536}, 6], [{mintSlot: 256}, 6], [{mintSlot: 28}, 6],
]) {
    const f = run({method: 'MintM', ...options});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], status);
}
console.log('PASS SR: native SetB for every allowed CR, Inform MintM, authoritative IncrementVersion and exhaustion');

for (const method of ['SetNear', 'SetFar']) {
    for (const index of [0, 1, 2, 3, 4, 7, 8, 9, 10]) {
        const f = run({method, index});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], 0);
        const entry = f.s.readNSEntry(22);
        const far = method === 'SetFar' ? 1 : 0;
        assert.equal(entry.word1_limit >>> 31, far);
        assert.equal(f.s.cr[index].word2 >>> 31, far);
        assert.equal(f.s.cr[index].word0 >>> 0, f.value);
        assert(f.s.validateMAC(entry));
        assert.equal(f.s.parseNSWord1(entry.word1_limit).gtSeq, 7);
    }
}
console.log('PASS SR: SetNear/SetFar update authoritative F and selected descriptor without changing GT identity');

for (const index of [0, 1, 2, 3, 4, 7, 8, 9, 10]) {
    for (const binding of ['complete', 'absent', 'unfinished']) {
        const f = run({method: 'MakeInformM', direct: true, outform: true, index, binding});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], binding === 'complete' ? 0 : 8);
        assert.equal(f.s.cr[index].word0 >>> 0, binding === 'complete'
            ? ((f.value & ~(3 << 25)) | (1 << 25)) >>> 0 : f.value);
        assert.equal(f.s.memory[10062], 0);
        assert.equal(f.s.memory[10063], 0);
    }
    for (const method of ['MakeInformM', 'MakeOutformM']) {
        const f = run({method, direct: true, index, outform: method === 'MakeOutformM'});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], 0);
        assert.equal(f.s.cr[index].word0 >>> 0, f.value);
        const nil = run({method, direct: true, index, nullValue: true});
        assert(nil.returned, JSON.stringify(nil.fault));
        assert.equal(nil.s.dr[1], 3);
        assert.equal(nil.s.cr[index].word0, 0);
    }
    const stale = run({method: 'MakeInformM', direct: true, index,
        outform: true, inputVersion: 6});
    assert(stale.returned, JSON.stringify(stale.fault));
    assert.equal(stale.s.dr[1], 7);
    assert.equal(stale.s.cr[index].word0 >>> 0, stale.value);
}
console.log('PASS SR conversion candidate: complete binding, absent/unfinished, stale, NULL and unchanged forms');

for (const inputSlot of [0, 32, 65535]) {
    const f = run({method: 'MakeInformM', direct: true, outform: true, inputSlot});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 6);
    assert.equal(f.s.cr[1].word0 >>> 0, f.value);
}
{
    const f = run({method: 'MakeInformM', direct: true, outform: true, namespaceViewSlot: 2});
    assert(f.fault, 'non-self Namespace view must hard fault');
    assert.equal(f.s.memory[18], 0);
}
assert(!source.includes('ide.SRConfig'));
assert(!source.includes('ide.SRWork'));

for (const rights of ['', 'R', 'RW', 'X', 'L', 'S', 'E']) {
    const f = run({method: 'MakeInformM', direct: true, outform: true, index: 1,
        inputRights: rights});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 0);
    assert.equal(f.s.cr[1].word0 >>> 0, ((f.value & ~(3 << 25)) | (1 << 25)) >>> 0);
}
const zeroSealLocation = ((0xDEADBEEF >>> 7) | (0xDEADBEEF << 25)) >>> 0;
// Large synthetic location exercises checksum collision selection only;
// the private primitive is not the receiver/geometry admission operation.
for (const [newLocation, newAuthority] of [
    [7000, 63], [0, 0], [6144, 7 | (7 << 21)], [zeroSealLocation, 0],
]) {
    const f = run({publication: true, method: 'PublicationFixture', direct: true,
        newLocation, newAuthority});
    assert(f.returned, JSON.stringify(f.fault));
    assert.equal(f.s.dr[1], 0);
    assert.equal(f.publicationWrites.length, 5);
    for (const [i, words] of f.publicationWrites.entries()) {
        const entry = {word0_location: words[0], word1_limit: words[1],
            word2_seals: words[2]};
        assert.equal(f.s.validateMAC(entry), i === 4, `publication step ${i}`);
    }
    assert.deepEqual(f.publicationWrites[4].slice(0, 2), [newLocation, newAuthority]);
}
console.log('PASS SR private seal-last publication: every intermediate descriptor remains invalid');

{
    const published = run({publication: true, method: 'PublicationFixture', direct: true,
        newLocation: 7000, newAuthority: 31 | (7 << 21)});
    assert(published.returned, JSON.stringify(published.fault));
    for (const [i, descriptorWords] of published.publicationWrites.entries()) {
        // Replay each observable native store boundary into an independent
        // conversion invocation; do not replace conversion with a host check.
        const f = run({method: 'MakeInformM', direct: true, outform: true,
            descriptorWords});
        assert(f.returned, JSON.stringify(f.fault));
        assert.equal(f.s.dr[1], i === 4 ? 0 : 8);
        assert.equal(f.s.cr[1].word0 >>> 0, i === 4
            ? ((f.value & ~(3 << 25)) | (1 << 25)) >>> 0 : f.value);
        if (i === 4) {
            assert.equal(f.s.cr[1].word1, 7000);
            assert.equal(f.s.parseNSWord1(f.s.cr[1].word2).limit, 31);
        }
    }
}
console.log('PASS actual MakeInformM replay at every publication store boundary');
