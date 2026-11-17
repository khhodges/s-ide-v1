'use strict';
const fs = require('node:fs'), path = require('node:path'), assert = require('node:assert/strict');
global.ChurchAssembler = require('../../simulator/assembler');
const Compiler = require('../../simulator/cloomc_compiler');
const {buildLump} = require('../../simulator/lump_builder');
const compile = source => {
    const r = new Compiler().compile(source, []);
    assert.deepEqual(r.errors, []);
    const image = buildLump(r);
    return image.words.slice(0, image.cw + 1);
};
const file = name => compile(fs.readFileSync(path.join(__dirname,'../../simulator/cloomc',name), 'utf8'));
const create = `LOAD CR1, CR6, #1
IADD DR2, DR0, #12
IADD DR3, DR0, #3
CALL CR1, #0`;
const capture = `LOAD CR9, CR6, #2
DREAD DR4, CR9, #159, DR0
LOAD CR9, CR6, #3
DWRITE DR4, CR9, #0, DR0`;
const destroy = `LOAD CR9, CR6, #4
LOAD CR2, CR9, #0
LOAD CR1, CR6, #1
IADD DR2, DR0, #999
CALL CR1, #1`;
const touch = `IADD DR4, DR0, #123
DWRITE DR4, CR1, #0, DR0
DREAD DR6, CR1, #0, DR0`;
const callers = {};
for (const [name,body] of Object.entries({
    create: create + '\n' + touch,
    release: create + '\n' + capture + '\n' + destroy,
    reuse: create + '\n' + capture + '\n' + touch + '\n' + destroy + '\n' + create + '\n' + touch,
    stale: create + '\n' + capture + '\n' + destroy + '\n' + create + '\n' + destroy,
    null: 'LOAD CR2, NULL\nLOAD CR1, CR6, #1\nCALL CR1, #1',
    conversion: 'LOAD CR1, CR6, #1\nCALL CR1, #2',
    preflight: 'LOAD CR1, CR6, #5\nIADD DR2, DR0, #8\nCALL CR1, #3',
    preflight_full: 'LOAD CR1, CR6, #5\nIADD DR2, DR0, #257\nCALL CR1, #3',
})) callers[name] = compile(`abstraction test.Caller {
capabilities { SELF E }
method Run { ${body}
HALT
}
}`);
console.log(JSON.stringify({mint:file('ide.consolidatedMint.cloomc'),
    manager:file('physical_memory_manager.cloomc'), callers}));
