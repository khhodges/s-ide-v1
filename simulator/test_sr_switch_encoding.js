'use strict';
// Public indexed handoff encoding; no instruction-word rewriting in fixtures.
const assert = require('node:assert/strict');
const Compiler = require('./cloomc_compiler');
const builder = require('./lump_builder');
function compile(instruction) {
    const result = new Compiler().compile(`abstraction test.SwitchEncoding {
        capabilities { SELF E }
        method Run() { ${instruction}
        RETURN }
    }`, []);
    return result;
}
for (const [instruction, expected] of [
    ['SWITCH CR1, DR1', 0x2f008001],
    ['SWITCH CR11, DR15', 0x2f05800f],
    ['SWITCH CR1, DR1+3', 0x2f008031],
    ['SWITCH CR1, DR1-3', 0x2f00c031],
    ['SWITCH CR15, CR1, DR1', 0x2f008001],
    ['SWITCH CR15, CR6, #1', 0x2f030010],
    ['SWITCH CR6, #1', 0x2f030010],
    ['SWITCH CR15, CR6[1]', 0x2f030010],
    ['SWITCH CR15, Annotation, CR6, #1', 0x2f030010],
    ['SWITCH CR15, CR6, #1023', 0x2f033ff0],
    ['SWITCH CR15, CR6, DR15-1023', 0x2f037fff],
]) {
    const result = compile(instruction);
    assert.deepEqual(result.errors, [], instruction);
    const words = builder.buildLump(result).words;
    assert.equal(words[words[1]] >>> 0, expected, instruction);
}
for (const instruction of [
    'SWITCH CR12, DR1', 'SWITCH CR15, DR1',
    'SWITCH CR1, DR16', 'SWITCH CR1, DR1+1024',
    'SWITCH CR12, CR6, #1', 'SWITCH CR15, CR15',
    'SWITCH CR15, CR6, #1024', 'SWITCH CR15, CR6, #-1',
    'SWITCH CR6, #1024', 'SWITCH CR15, CR12, #1',
]) {
    assert(compile(instruction).errors.length, instruction);
}
console.log('PASS maintained SWITCH encoding and rejected retired forms');

const Assembler = require('./assembler');
for (const value of ['65536', '65537', '-65536', '0x10001', '1garbage']) {
    for (const instruction of [
        `SWITCH CR6, #${value}`,
        `SWITCH CR15, CR6, #${value}`,
        `SWITCH CR15, Annotation, CR6, #${value}`,
        `SWITCH CR15, CR6[${value}]`,
    ]) {
        const source = `abstraction test.SwitchEncoding {
            capabilities { SELF E }
            method Run() { ${instruction}
            RETURN }
        }`;
        assert(compile(instruction).errors.length, instruction);
        assert(new Compiler().compile('; Language: Assembly\n' + source, []).errors.length,
            instruction);
        assert(new Assembler().assemble(instruction).errors.length, instruction);
        assert(new Assembler().assemble(instruction, {profile: 'IDX1', layout: {
            extents: [{startWord: 1, endWord: 2, kind: 'code'}],
            dispatch: [], fastEntry: 1,
        }}).errors.length, instruction);
    }
}
console.log('PASS SWITCH literals reject overflow before encoding in every frontend');
