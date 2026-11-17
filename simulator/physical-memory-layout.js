'use strict';

// Pure build-time preparation. Never reads a live Namespace or writes an image.
function preparePhysicalMemory({commonStart, commonEnd, allocations, recordCapacity}) {
    const address = n => Number.isSafeInteger(n) && n >= 0 && n <= 0xffffffff && n % 4 === 0;
    if (!address(commonStart) || !address(commonEnd) || commonStart >= commonEnd ||
        !Number.isInteger(recordCapacity) || recordCapacity < 1 || recordCapacity > 65535 ||
        !Array.isArray(allocations)) throw new Error('Invalid resolved memory layout');
    const ranges = allocations.map(a => {
        if (!a || typeof a.name !== 'string' || !address(a.start) || !address(a.end) ||
            a.start >= a.end) throw new Error('Every allocation needs a resolved full byte extent');
        return {...a};
    }).sort((a,b) => a.start - b.start);
    for (let i = 1; i < ranges.length; i++)
        if (ranges[i].start < ranges[i-1].end) throw new Error('Overlapping allocations');
    const common = ranges.filter(a => a.start < commonEnd && a.end > commonStart);
    if (common.some(a => a.start < commonStart || a.end > commonEnd))
        throw new Error('Allocation crosses common-zone boundary');
    if (!common.length || common[0].name !== 'ide.PhysicalMemoryManager' ||
        common[0].start !== commonStart)
        throw new Error('PhysicalMemoryManager must be first in the common zone');
    const stateWords = 6 + 4 * recordCapacity;
    const metadata = common.filter(a => a.name === 'ide.PhysicalMemoryState');
    if (metadata.length !== 1 || metadata[0].end - metadata[0].start < stateWords * 4)
        throw new Error('Reserve sufficient allocator metadata outside free space');
    // KISS: expose one suffix range. Alignment gaps before it stay reserved.
    const freeStart = common.at(-1).end;
    if (freeStart >= commonEnd) throw new Error('No common free space');
    const words = (commonEnd - freeStart) / 4;
    const state = new Uint32Array(stateWords);
    state.set([0, 0, words, freeStart, recordCapacity, 1]);
    return {freeStart, freeEnd:commonEnd, freeWords:words,
        stateAddress:metadata[0].start, state};
}
module.exports = {preparePhysicalMemory};
