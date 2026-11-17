'use strict';
// Reuse the reviewed native descriptor/issuance bodies, not runtime helpers.
// Output is one standalone editable CLOOMC file with no preprocessing required.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
function build() {
    let s = fs.readFileSync(path.join(root, 'simulator/cloomc/mint.cloomc'), 'utf8');
    s = s.slice(s.indexOf('abstraction ide.Mint'));
    function replace(old, next) {
        if (!s.includes(old)) throw new Error('Consolidation source contract changed: ' + old.slice(0, 80));
        s = s.replace(old, next);
    }
    replace('abstraction ide.Mint {', 'abstraction ide.consolidatedMint {');
    replace('capabilities { SELF E, ide.MintState RW, ide.MintScratch L, ide.MintPool RW, ide.MintNamespace RW, ide.MintCleaner E }',
        'capabilities { SELF E, ide.MintBookkeeping RW, ide.MintResult L, ide.Namespace RW, ide.PhysicalMemoryManager E }');
    // Remove the unused historical second allocator and all its zeroing paths.
    s = s.slice(0, s.indexOf('create_data_allocate:')) +
        s.slice(s.indexOf('create_data_descriptor_ready:'));
    replace(`    ; Legacy allocator component fixtures have not reserved history yet.
    ; V1 public CREATE reserves it before calling Cleaner.
    DREAD DR13, CR7, #6, DR0
    IADD DR13, DR13, DR7
    DREAD DR2, CR7, #0, DR13
    BFEXT DR3, DR2, #10, #1
    MCMP DR3, #0
    BRANCHEQ create_data_zero_begin
    ; Cleaner has already cleared the entire allocation.`,
        '    ; PhysicalMemoryManager reserved and cleared this allocation.');
    // Renumber only the executable imports; the materialization view stays row 2.
    s = s.replaceAll('CR6, #4', 'CR6, #3').replaceAll('CR6, #5', 'CR6, #4');
    replace(`    LOAD CR1, CR6, #4
    CALL CR1, #0
    MCMP DR1, #1
    BRANCHNE TODO_CREATE_RESULT_COMPLETION
    IADD DR8, DR2, #0
    LOAD CR7, CR6, #1`, `    IADD DR2, DR6, #0
    LOAD CR1, CR6, #4
    CALL CR1, #0
    MCMP DR1, #0
    BRANCHNE TODO_CREATE_RESULT_COMPLETION
    IADD DR8, DR2, #0
    LOAD CR7, CR6, #1
    DREAD DR10, CR7, #1, DR0
    IADD DR10, DR10, DR7
    DWRITE DR3, CR7, #0, DR10`);
    // Internal completion flags remain private; all public successful returns use 0.
    replace('create_return:\n', 'create_return:\n    IADD DR1, DR0, #0\n');
    replace('destroy_return:\n', 'destroy_return:\n    IADD DR1, DR0, #0\n');

    const start = s.indexOf('    TPERM CR7, NULL', s.indexOf('method DESTROY'));
    const end = s.indexOf('    SHL DR13, DR7, #2', start);
    if (start < 0 || end < start) throw new Error('Missing DESTROY input section');
    // Find the exact GT amongst owned local records. No caller-supplied slot.
    s = s.slice(0, start) + `    TPERM CR2, NULL
    BRANCHEQ TODO_DESTROY_INPUT_TARGET_NULL
    LOAD CR8, CR6, #1
    LOAD CR10, CR6, #3
    DREAD DR14, CR8, #2, DR0
    IADD DR7, DR0, #3
destroy_find_owned:
    MCMP DR7, DR14
    BRANCHHS destroy_v1_bad
    DREAD DR12, CR8, #6, DR0
    IADD DR12, DR12, DR7
    DREAD DR4, CR8, #0, DR12
    BFEXT DR4, DR4, #10, #22
    MCMP DR4, #1
    BRANCHNE destroy_find_next
    SHL DR13, DR7, #2
    DREAD DR11, CR10, #3, DR13
    BFEXT DR4, DR11, #25, #7
    MCMP DR4, #89
    BRANCHNE destroy_find_next
    ; Reuse the one protected materialization word, never the caller heap.
    DREAD DR3, CR8, #0, DR0
    BFEXT DR3, DR3, #23, #4
    IADD DR4, DR0, #64
destroy_find_size:
    MCMP DR3, #0
    BRANCHEQ destroy_find_compare
    SHL DR4, DR4, #1
    ISUB DR3, DR3, #1
    BRANCH destroy_find_size
destroy_find_compare:
    ISUB DR4, DR4, #1
    IADD DR3, DR11, #0
    BFINS DR3, DR0, #31, #1
    DWRITE DR3, CR8, #0, DR4
    LOAD CR9, CR6, #2
    LOAD CR11, CR9, #0
    DWRITE DR0, CR8, #0, DR4
    TPERM CR2, EXACT, CR11
    BRANCHEQ destroy_found_owned
destroy_find_next:
    IADD DR7, DR7, #1
    BRANCH destroy_find_owned
destroy_found_owned:
` + s.slice(end);
    s = s.replaceAll('TPERM CR7, EXACT, CR11', 'TPERM CR2, EXACT, CR11');
    replace(`destroy_authorize:
    LOAD CR1, CR6, #4
    CALL CR1, #2
    MCMP DR1, #1
    BRANCHNE destroy_v1_bad`, `destroy_authorize:
    ; No external verifier or Cleaner. A nonzero allocator ticket belongs to
    ; the exact local object just checked; Release validates it after invalidation.
    DREAD DR12, CR8, #1, DR0
    IADD DR12, DR12, DR7
    DREAD DR3, CR8, #0, DR12
    MCMP DR3, #0
    BRANCHEQ destroy_v1_bad`);
    replace(`    LOAD CR1, CR6, #4
    CALL CR1, #1
    MCMP DR1, #1
    BRANCHNE destroy_v1_bad`, `    LOAD CR7, CR6, #1
    DREAD DR12, CR7, #1, DR0
    IADD DR12, DR12, DR7
    DREAD DR3, CR7, #0, DR12
    IADD DR2, DR8, #0
    LOAD CR1, CR6, #4
    CALL CR1, #1
    MCMP DR1, #0
    BRANCHNE destroy_v1_bad
    LOAD CR7, CR6, #1
    DREAD DR12, CR7, #1, DR0
    IADD DR12, DR12, DR7
    DWRITE DR0, CR7, #0, DR12
    IADD DR1, DR0, #1`);
    // RTL CALL does not save these scalar locals for us. Spill only size,
    // local slot and physical base, never a raw GT or privileged capability.
    const spill = `    ISUB DR4, DR5, #3
    DWRITE DR6, CR5, #0, DR4
    DWRITE DR7, CR5, #1, DR4
    DWRITE DR8, CR5, #2, DR4
`;
    const restore = `    ISUB DR4, DR5, #3
    DREAD DR6, CR5, #0, DR4
    DREAD DR7, CR5, #1, DR4
    DREAD DR8, CR5, #2, DR4
`;
    s = s.replaceAll('    CALL CR1, #0\n', spill + '    CALL CR1, #0\n' + restore)
        .replaceAll('    CALL CR1, #1\n', spill + '    CALL CR1, #1\n' + restore);
    // Three programmer-reserved CR5 words, checked before persistent mutation.
    const validate = `    LOAD CR7, CR6, #1
    LOAD CR10, CR6, #3
    DREAD DR6, CR7, #2, DR0
    DREAD DR4, CR10, #0, DR0
    BFEXT DR4, DR4, #10, #13
    MCMP DR6, DR4
    BRANCHNE consolidated_bad_layout
    MCMP DR6, #3
    BRANCHLO consolidated_bad_layout
    DREAD DR7, CR7, #3, DR0
    MCMP DR7, #7
    BRANCHLO consolidated_bad_layout
    DREAD DR8, CR7, #4, DR0
    MCMP DR7, DR8
    BRANCHHI consolidated_bad_layout
    DREAD DR9, CR7, #6, DR0
    BFEXT DR4, DR9, #21, #11
    MCMP DR4, #0
    BRANCHNE consolidated_bad_layout
    MCMP DR8, DR9
    BRANCHHI consolidated_bad_layout
    IADD DR9, DR9, DR6
    DREAD DR10, CR7, #1, DR0
    BFEXT DR4, DR10, #21, #11
    MCMP DR4, #0
    BRANCHNE consolidated_bad_layout
    MCMP DR10, DR9
    BRANCHLO consolidated_bad_layout
    IADD DR10, DR10, DR6
    DREAD DR4, CR7, #0, DR0
    BFEXT DR4, DR4, #23, #4
    IADD DR11, DR0, #64
consolidated_size:
    MCMP DR4, #0
    BRANCHEQ consolidated_size_ready
    SHL DR11, DR11, #1
    ISUB DR4, DR4, #1
    BRANCH consolidated_size
consolidated_size_ready:
    ISUB DR11, DR11, #1
    MCMP DR10, DR11
    BRANCHHI consolidated_bad_layout
    BRANCH consolidated_layout_ok
consolidated_bad_layout:
    HARDFAULT "consolidatedMint: invalid or overlapping bookkeeping layout"
consolidated_layout_ok:
`;
    for (const method of ['CREATE', 'DESTROY']) {
        replace(`${method}_inputs:\n`, `${method}_inputs:
    DREAD DR4, CR5, #2, DR5
${validate.replaceAll('consolidated_', method.toLowerCase() + '_layout_')}
    IADD DR5, DR5, #3
`);
        const label = method === 'CREATE' ? 'create_return:' : 'destroy_return:';
        replace(label + '\n', `${label}
    ISUB DR5, DR5, #3
    DWRITE DR0, CR5, #0, DR5
    DWRITE DR0, CR5, #1, DR5
    DWRITE DR0, CR5, #2, DR5
`);
    }
    // Fixed slots 1 and 2 can never be allocation candidates.
    s = s.replaceAll('MCMP DR7, #2', 'MCMP DR7, #3');
    replace('    DREAD DR7, CR7, #0, DR9\n', `    DREAD DR7, CR7, #0, DR9
    DREAD DR4, CR7, #2, DR0
    MCMP DR7, DR4
    BRANCHHS TODO_CREATE_ALLOCATOR_STATE
`);
    s = s.replaceAll('MintCleaner', 'PhysicalMemoryManager')
        .replaceAll('MintState', 'reserved bookkeeping')
        .replaceAll('MintScratch', 'private result view')
        .replaceAll('Cleaner', 'PhysicalMemoryManager');
    s = s.replace('Existing words 1/2/5 in reserved bookkeeping are legacy, not allocator authority.',
        'Words 1/2 select tickets and local slot count; word 5 is reserved.')
        .replaceAll('"Mint.', '"consolidatedMint.');
    s = s.replace('    ; DR2 identifies the target slot; CR7 must match its exact current GT.',
        '    ; CR2 alone identifies the target. Scalar DR2 is not a slot argument.');
    return `; Standalone consolidated Mint candidate. No PassKeys or MintCleaner.
; CREATE: DR2=power-of-two words | 4, DR3=3 (DATA RW); CR1=result.
; DESTROY: CR2=target GT; CR1=NULL result. DR1=0 on successful RETURN.
; Three caller-owned CR5 workspace words at entry DR5; cleared on normal return.
; Bookkeeping and the one-word L result view are two grants into the SAME
; reserved common-pool metadata allocation, not two standalone storage LUMPs.
; Bookkeeping: W0 header; W1 ticket-table offset; W2 local slot count;
; W3 free-queue cursor; W4 queue end; W5 reserved; W6 history offset.
; Queue begins at 7. History and tickets each have W2 words; final word is result.
; Trusted build supplies disjoint regions, matching local Namespace authority
; and authoritative slot history. Fixed/non-owned slots are never queued.
; No live bindings, physical allocator initialization, or hardware activation.
; Native byte-addressed ascending Namespace. Conversions explicitly fault.
` + s;
}
if (require.main === module) {
    const target = path.join(root, 'simulator/cloomc/ide.consolidatedMint.cloomc');
    if (process.argv.includes('--check')) {
        if (fs.readFileSync(target, 'utf8') !== build()) throw new Error('Consolidated source differs from generator');
    } else fs.writeFileSync(target, build());
}
module.exports = {build};
