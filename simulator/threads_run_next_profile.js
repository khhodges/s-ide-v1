'use strict';
// Build-time tuple/name resolution only. No scheduler, runtime memory access,
// saved-artifact publication or implicit tuple allocation. Test-only variable
// worker counts; ordinary IDE source no longer needs this generator.
const fs = require('node:fs');
const template = fs.readFileSync(__dirname + '/cloomc/threads_run_next.cloomc', 'utf8');

function profile({threadNames, turnOffset = 0, turnName = 'Turn'}) {
    if (!/^[A-Za-z_]\w{0,31}$/.test(turnName))
        throw new Error('Turn tuple name must be a scalar tuple identifier');
    if (!Array.isArray(threadNames) || threadNames.length > 31)
        throw new Error('threads requires a build-fixed list of at most 31 Thread names (32 C-list rows including SELF)');
    if (threadNames.some(n => typeof n !== 'string' ||
        !/^[A-Za-z_]\w*(?:\.[A-Za-z_0-9]\w*)+$/.test(n) || n === 'SELF') ||
        new Set(threadNames).size !== threadNames.length)
        throw new Error('Thread tuple names must be distinct qualified capability names');
    // DREAD/DWRITE immediate offset geometry; never silently truncate a binding.
    if (!Number.isInteger(turnOffset) || turnOffset < 0 || turnOffset > 1023)
        throw new Error('Turn tuple offset must be an explicitly reserved integer in 0..1023');
    const count = threadNames.length;
    const selection = count ? `    DREAD DR3, thread.self.Turn
    MCMP DR3, #1
    BRANCHLO bad_turn
    MCMP DR3, #${count}
    BRANCHHI bad_turn
    LOAD CR1, CR6, DR3
    IADD DR4, DR3, #1
    MCMP DR4, #${count}
    BRANCHLS publish_turn
    IADD DR4, DR0, #1
publish_turn:
    DWRITE DR4, thread.self.Turn
    CHANGE CR1
` : '    ; No workers: no tuple access and no CHANGE.\n';
    const source = template
        .replace(/capabilities \{\s*[^}]*\}/,
            `capabilities {\n    ${['SELF E', ...threadNames].join(', ')}\n}`)
        .replace(/    ; @turn-selection:[\s\S]*?(?=completed:)/, selection)
        .replace(/Turn: U32 = 1;/, `Turn: U32 = ${count ? 1 : 0};`)
        .replace('Turn: U32', `${turnName}: U32`)
        .replace(/thread\.self\.Turn\b/g, `thread.self.${turnName}`);
    return Object.freeze({
        source,
        // Disposable fixture layout only; the IDE must explicitly prepare its
        // own selected destination. The portable source carries no offset.
        tupleLayout: Object.freeze({thread:'fixture.controller', instance:'thread.self',
            heapWords:1024, reservations:Object.freeze([
                Object.freeze({name:turnName, type:'U32', offset:turnOffset, words:1, initial:count ? 1 : 0})
            ])}),
        tuples: Object.freeze({Turn:Object.freeze({offset:turnOffset, words:1, initial:count ? 1 : 0})}),
        workerRows: Object.freeze(threadNames.map((name, i) => Object.freeze({name, row:i+1}))),
    });
}

module.exports = {profile};
