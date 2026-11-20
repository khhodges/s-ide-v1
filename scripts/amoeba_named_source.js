'use strict';
const C = require('./amoeba_named_contract');

function select(bindings, prefix) {
    // Actual CR12 identity, not a caller-supplied Thread number. Every path is
    // forward and bounded. Names are local numeric bindings compiled below.
    let code = '';
    for (const [i, entry] of bindings.entries.entries()) {
        code += `
    LOAD CR7, CR6, #${entry.threadRow}
    TPERM CR7, EXACT, CR12
    BRANCHNE ${prefix}_next_${i}
    MCMP DR2, #${entry.selector}
    BRANCHNE ${prefix}_next_${i}
    LOAD CR8, CR6, #${entry.dataRow}
    LOAD CR9, CR6, #${entry.capRow}
    BRANCH ${prefix}_selected
${prefix}_next_${i}:`;
    }
    return code + `
    HARDFAULT "AMOEBA_101 unknown instance or Thread generation"
${prefix}_selected:
    DREAD DR10, CR8, #1
    MCMP DR10, #0
    BRANCHNE ${prefix}_dirty
    DREAD DR10, CR8, #3
    MCMP DR10, #${C.SCHEMA}
    BRANCHNE ${prefix}_schema
    DREAD DR10, CR8, #4
    MCMP DR10, #${C.CAPACITY}
    BRANCHNE ${prefix}_schema
`;
}
function faults(prefix) {
    return `
${prefix}_dirty:
    HARDFAULT "AMOEBA_102 incomplete publication"
${prefix}_schema:
    HARDFAULT "AMOEBA_103 incompatible instance schema"
${prefix}_index:
    HARDFAULT "AMOEBA_104 tuple index out of range"
`;
}
function amoebaSource(b) {
    const dispatch=b.roots.map((r,i)=>`
    LOAD CR7, CR6, #${r.threadRow}
    TPERM CR7, EXACT, CR12
    BRANCHNE start_next_${i}
    LOAD CR0, CR6, #${r.entryRow}
    BRANCH start_call
start_next_${i}:`).join('\n');
    return `; Generated compile-time local bindings. Never edit saved/live LUMPs.
; Store data: dirty[1], revision[2], schema[3], capacity[4],
; arbitrary meta0[5], meta1[6], U32 cells[7..10].
; C-list: SELF[0], GT cells[1..4]. No public store capabilities.
; Retrieve DR4=0 metadata only, 1 cell read; DR5=cell index.
; Save writes meta0/1 from CR5[2/3] and optionally one data/GT cell.
; DR4=0 metadata only, 1 cell write, 2 cell clear. CR5[1] expected revision.
abstraction ide.Amoeba {
capabilities { ${b.rows.map(r=>r.name+(r.rights?' '+r.rights:'')).join(', ')} }
method Retrieve() {
${select(b,'read')}
    MCMP DR4, #1
    BRANCHHI read_index
    MCMP DR5, #${C.CAPACITY}
    BRANCHHS read_index
    DREAD DR8, CR8, #2
    DWRITE DR8, CR5, #1
    DREAD DR10, CR8, #5
    DWRITE DR10, CR5, #2
    DREAD DR10, CR8, #6
    DWRITE DR10, CR5, #3
    MCMP DR4, #0
    BRANCHEQ read_ok
    DREAD DR3, CR8, #7, DR5
    IADD DR11, DR5, #1
    DREAD DR10, CR8, #${C.WORDS-C.CC}, DR11
    MCMP DR10, #0
    BRANCHEQ read_null
    ; Outform LOAD may suspend for external resolution. This local RTC
    ; service rejects that work before entering LOAD, without changing LOAD.
    BFEXT DR10, DR10, #25, #2
    MCMP DR10, #2
    BRANCHEQ read_resolution
    LOAD CR1, CR9, DR11
    BRANCH read_ok
read_null:
    LOAD CR1, NULL
read_ok:
    IADD DR1, DR0, #0
    RETURNAL #2
read_resolution:
    HARDFAULT "AMOEBA_107 payload resolution outside local RTC"
${faults('read')}
}
method Save() {
${select(b,'write')}
    MCMP DR4, #2
    BRANCHHI write_index
    MCMP DR5, #${C.CAPACITY}
    BRANCHHS write_index
    DREAD DR8, CR5, #1
    DREAD DR10, CR8, #2
    MCMP DR8, DR10
    BRANCHNE write_conflict
    IADD DR11, DR10, #1
    MCMP DR11, #0
    BRANCHEQ write_exhausted
    ; Snapshot reads precede the first committed mutation.
    DREAD DR6, CR5, #2
    DREAD DR7, CR5, #3
    IADD DR10, DR0, #1
    DWRITE DR10, CR8, #1
    MCMP DR4, #0
    BRANCHEQ write_metadata
    MCMP DR4, #2
    BRANCHEQ write_clear
    DWRITE DR3, CR8, #7, DR5
    IADD DR9, DR5, #1
    SAVE CR1, CR9, DR9
    BRANCH write_metadata
write_clear:
    DWRITE DR0, CR8, #7, DR5
    IADD DR9, DR5, #1
    LOAD CR10, NULL
    SAVE CR10, CR9, DR9
write_metadata:
    DWRITE DR6, CR8, #5
    DWRITE DR7, CR8, #6
    DWRITE DR11, CR8, #2
    DWRITE DR0, CR8, #1
    IADD DR1, DR0, #0
    RETURNAL #2
write_conflict:
    HARDFAULT "AMOEBA_105 stale working revision"
write_exhausted:
    HARDFAULT "AMOEBA_106 revision exhausted"
${faults('write')}
}
main method Start() {
start_dispatch:
${dispatch}
    HARDFAULT "AMOEBA_101 unknown instance or Thread generation"
start_call:
    LOAD CR7, NULL
    CALL CR0, #0
    LOAD CR2, CR6, #${b.supervisorRow}
    CHANGE CR2
    BRANCH start_dispatch
}
}`;
}
module.exports = {amoebaSource};
