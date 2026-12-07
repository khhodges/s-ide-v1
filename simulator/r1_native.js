'use strict';

// Native instruction emitter, not a runtime value decoder or host arithmetic
// implementation. The generated fragment executes through ordinary CM fetch.
// Shared with the source compiler; arithmetic implementation remains separate.
const R1_TYPES = Object.freeze({Decimal10: 1, Binary56: 2, Key: 3, String: 4, Escape: 5});

function emit({expectedType, prefix = 'r1', encode = false} = {}) {
    if (!Number.isInteger(expectedType) || expectedType < 1 || expectedType > 5)
        throw new RangeError('Native R1 boundary requires an explicit supported expected type (1..5)');
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(prefix))
        throw new TypeError('Native R1 label prefix must be an assembler identifier');
    const lines = [];
    const put = (...text) => lines.push(...text);
    const label = name => `${prefix}_${name}`;
    // MCMP-immediate currently assembles via DR15. Use register MCMP or
    // flag-setting ISUB into architectural zero instead: no DR11..15 scratch.

    // DR2/3 are original input words. Validation never overwrites either.
    // The encoder accepts an explicitly typed canonical candidate with its
    // check field ZERO, not an arbitrary corrupted value needing "repair".
    if (encode) {
        put('BFEXT DR4, DR2, #24, #5', 'MCMP DR4, DR0',
            `BRANCHNE ${label('ENCODING')}`);
    } else {
        crc();
        put('BFEXT DR4, DR2, #24, #5', 'MCMP DR9, DR4',
            `BRANCHNE ${label('CHECK')}`);
    }
    put('BFEXT DR4, DR2, #29, #3', `ISUB DR0, DR4, #${expectedType}`,
        `BRANCHNE ${label('TYPE')}`);

    if (expectedType === R1_TYPES.Decimal10) {
        // Sign nibbles: only 0 and 1. Every BCD digit must be <= 9.
        for (const pos of [20, 16])
            put(`BFEXT DR4, DR2, #${pos}, #4`, 'ISUB DR0, DR4, #1',
                `BRANCHHI ${label('ENCODING')}`);
        for (const [reg, positions] of [[2, [12, 8, 4, 0]], [3, [28, 24, 20, 16, 12, 8, 4, 0]]])
            for (const pos of positions)
                put(`BFEXT DR4, DR${reg}, #${pos}, #4`, 'ISUB DR0, DR4, #9',
                    `BRANCHHI ${label('ENCODING')}`);
        // Exponent zero must not have a negative sign, even for nonzero M.
        put('BFEXT DR4, DR2, #8, #8', 'MCMP DR4, DR0',
            `BRANCHNE ${label('exponent_ok')}`, 'BFEXT DR4, DR2, #16, #4',
            'MCMP DR4, DR0', `BRANCHNE ${label('ENCODING')}`,
            `${label('exponent_ok')}:`);
        // Nonzero M must have a nonzero leading digit. If it is zero, the
        // entire payload must be zero (canonical positive zero).
        put('BFEXT DR4, DR2, #4, #4', 'MCMP DR4, DR0',
            `BRANCHNE ${label('payload_ok')}`, 'BFEXT DR4, DR2, #0, #24',
            'MCMP DR4, DR0', `BRANCHNE ${label('ENCODING')}`,
            'MCMP DR3, DR0', `BRANCHNE ${label('ENCODING')}`);
    } else if (expectedType === R1_TYPES.Key) {
        put('BFEXT DR4, DR2, #0, #24', 'MCMP DR4, DR0',
            `BRANCHNE ${label('ENCODING')}`, 'BFEXT DR4, DR3, #8, #24',
            'MCMP DR4, DR0', `BRANCHNE ${label('ENCODING')}`,
            'ISUB DR0, DR3, #65', `BRANCHLO ${label('ENCODING')}`,
            'ISUB DR0, DR3, #90', `BRANCHHI ${label('ENCODING')}`);
    } else if (expectedType === R1_TYPES.String) {
        // One bounded byte loop for the high three and low four bytes.
        // DR6 reports the checked non-padding length; original DR2/3 survive.
        put('IADD DR5, DR0, #0', 'IADD DR6, DR0, #0', 'IADD DR8, DR0, #0',
            'BFEXT DR7, DR2, #0, #24', 'SHL DR7, DR7, #8',
            'IADD DR10, DR0, #3', `${label('char_loop')}:`,
            'BFEXT DR4, DR7, #24, #8', 'SHL DR7, DR7, #8', 'MCMP DR4, DR0',
            `BRANCHNE ${label('char_nonzero')}`, 'IADD DR5, DR0, #1',
            `BRANCH ${label('char_next')}`, `${label('char_nonzero')}:`,
            'MCMP DR5, DR0', `BRANCHNE ${label('ENCODING')}`,
            'ISUB DR0, DR4, #32', `BRANCHLO ${label('ENCODING')}`,
            'ISUB DR0, DR4, #126', `BRANCHHI ${label('ENCODING')}`,
            'IADD DR6, DR6, #1', `${label('char_next')}:`,
            'ISUB DR10, DR10, #1', `BRANCHNE ${label('char_loop')}`,
            'MCMP DR8, DR0', `BRANCHNE ${label('payload_ok')}`,
            'IADD DR8, DR0, #1', 'IADD DR7, DR3, #0',
            'IADD DR10, DR0, #4', `BRANCH ${label('char_loop')}`);
    }
    // Binary56 and Escape accept any checked payload. Escape is opaque;
    // this does not interpret it, grant authority or assign an extension ID.
    put(`${label('payload_ok')}:`);
    if (encode) {
        crc();
        put('BFINS DR2, DR9, #24, #5');
    }
    put(`BRANCH ${label('done')}`,
        `${label('CHECK')}:`, 'HARDFAULT R1_CHECK',
        `${label('TYPE')}:`, 'HARDFAULT R1_TYPE',
        `${label('ENCODING')}:`, 'HARDFAULT R1_ENCODING',
        `${label('done')}:`);

    return Object.freeze({
        source: lines.join('\n'),
        expectedType,
        operation: encode ? 'encode-canonical-candidate' : 'validate-original',
        inputs: Object.freeze([2, 3]),
        outputs: Object.freeze([2, 3]),
        clobbers: Object.freeze(encode ? [2, 4, 5, 6, 7, 8, 9, 10] : [4, 5, 6, 7, 8, 9, 10]),
        heapWords: 0,
        stringLengthRegister: expectedType === R1_TYPES.String ? 6 : null,
        maxInstructions: 4096, // Conservative per-fragment execution watchdog.
        traps: Object.freeze(['CHECK', 'TYPE', 'ENCODING'].map(reason =>
            Object.freeze({reason, label: label(reason)}))),
    });

    function crc() {
        // Polynomial x^5+x^2+1. Feed type(3), payload(24+32), five zeros,
        // MSB first. Check-field bits never enter the CRC. Remainder DR9.
        // The initial three type bits cannot reach feedback bit five.
        // Reuse one loop for 24 high bits, 32 low bits and five zero bits.
        put('BFEXT DR9, DR2, #29, #3', 'BFEXT DR4, DR2, #0, #24',
            'SHL DR4, DR4, #8', 'IADD DR10, DR0, #24', 'IADD DR5, DR0, #0',
            `${label('crc_loop')}:`, 'BFEXT DR7, DR4, #31, #1',
            'SHL DR4, DR4, #1', 'SHL DR9, DR9, #1', 'IADD DR9, DR9, DR7',
            'BFEXT DR8, DR9, #5, #1', 'MCMP DR8, DR0',
            `BRANCHEQ ${label('crc_advance')}`, 'ISUB DR9, DR9, #32');
        // Toggle each feedback bit as 1-bit, using existing integer/bitfield
        // instructions rather than branches, lookup data or a new XOR opcode.
        for (const bit of [2, 0])
            put(`BFEXT DR8, DR9, #${bit}, #1`, 'ISUB DR8, DR0, DR8',
                'IADD DR8, DR8, #1', `BFINS DR9, DR8, #${bit}, #1`);
        put(`${label('crc_advance')}:`, 'ISUB DR10, DR10, #1',
            `BRANCHNE ${label('crc_loop')}`, 'IADD DR5, DR5, #1',
            'ISUB DR0, DR5, #1', `BRANCHNE ${label('crc_zeros')}`,
            'IADD DR4, DR3, #0', 'IADD DR10, DR0, #32', `BRANCH ${label('crc_loop')}`,
            `${label('crc_zeros')}:`, 'ISUB DR0, DR5, #2',
            `BRANCHNE ${label('crc_done')}`, 'IADD DR4, DR0, #0',
            'IADD DR10, DR0, #5', `BRANCH ${label('crc_loop')}`,
            `${label('crc_done')}:`);
    }
}

const R1Native = Object.freeze({
    R1_TYPES,
    emitR1Validation: options => emit({...options, encode: false}),
    emitR1Encoding: options => emit({...options, encode: true}),
});
if (typeof module !== 'undefined' && module.exports) module.exports = R1Native;
else globalThis.R1Native = R1Native;
