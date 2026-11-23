"""Native retention probe for a disposable image, never a CLEAR authority.

The private Thread view is bound by genesis_lazy_testbench, not selected by a
request. This first slice covers saved homes in one exact 1024-word Thread.
Missing peer/continuation/cache/storage coverage always returns UNPROVEN.
"""
from hardware.fixed_install_trial import constant


def inspection_sources(sr, system, capacity_words):
    if not 0 < capacity_words <= 4096:
        raise ValueError("unsupported disposable allocation capacity")
    old = "test.Evidence R, test.Inspection RW"
    assert sr.count(old) == 1
    sr = sr.replace(old, old + ", test.RootThread R")
    # Only this disposable SR gains an ordinal. No production API is changed.
    anchor = "private method _Select()"
    assert sr.count(anchor) == 1
    method = """
method ProbeSavedHomes() {
 LOAD CR7, CR6, #5
 LOAD CR8, CR6, #2
 ; The admitted object-bounded R view is exactly Thread[16:1040].
 ; Only its header and twelve tail homes may be read by this probe.
 DREAD DR2, CR7, #0
""" + constant("DR3", 31 << 27 | 4 << 23 | 32 << 10 | 0x20c) + """
 MCMP DR2, DR3
 BRANCHNE reuse_unproven
 IADD DR4, DR0, #1012
reuse_home:
 DREAD DR5, CR7, #0, DR4
 MCMP DR5, #0
 BRANCHEQ reuse_next
 BFEXT DR6, DR5, #25, #2
 MCMP DR6, #1
 BRANCHNE reuse_unproven
 BFEXT DR6, DR5, #0, #16
 MCMP DR6, #256
 BRANCHHS reuse_unproven
 ; Exact admitted V2 profile: 32768 words, tail-first table.
 SHL DR6, DR6, #2
""" + constant("DR7", 32764) + """
 ISUB DR6, DR7, DR6
 DREAD DR8, CR8, #0, DR6
 DREAD DR9, CR8, #1, DR6
 DREAD DR10, CR8, #2, DR6
 ; Verify integrity32 natively; do not LOAD the inspected reference.
 BFEXT DR11, DR8, #25, #7
 SHL DR12, DR8, #7
 BFINS DR12, DR11, #0, #7
 BFEXT DR13, DR9, #0, #30
 BFEXT DR11, DR13, #19, #13
 SHL DR13, DR13, #13
 BFINS DR13, DR11, #0, #13
""" + constant("DR14", 0xDEADBEEF) + """
 IADD DR15, DR0, #32
 IADD DR7, DR0, #0
reuse_integrity:
 BFEXT DR1, DR12, #0, #1
 BFEXT DR2, DR13, #0, #1
 BFEXT DR3, DR14, #0, #1
 IADD DR1, DR1, DR2
 IADD DR1, DR1, DR3
 SHR DR7, DR7, #1
 BFINS DR7, DR1, #31, #1
 SHR DR12, DR12, #1
 SHR DR13, DR13, #1
 SHR DR14, DR14, #1
 ISUB DR15, DR15, #1
 MCMP DR15, #0
 BRANCHNE reuse_integrity
 MCMP DR7, DR10
 BRANCHNE reuse_unproven
 ; Validate in-RAM word geometry before converting to physical bytes.
 ; MMIO and unknown geometry are UNPROVEN, never ignored.
""" + constant("DR7", 32768) + """
 MCMP DR8, DR7
 BRANCHHS reuse_unproven
 BFEXT DR9, DR9, #0, #21
 IADD DR9, DR9, #1
 ISUB DR7, DR7, DR8
 MCMP DR9, DR7
 BRANCHHI reuse_unproven
 IADD DR9, DR8, DR9
 SHL DR8, DR8, #2
 SHL DR9, DR9, #2
 ; Whole proposed allocation, including slack; adjacency is not overlap.
""" + constant("DR7", 0x8000 + capacity_words * 4) + """
 MCMP DR8, DR7
 BRANCHHS reuse_next
""" + constant("DR7", 0x8000) + """
 MCMP DR7, DR9
 BRANCHLO reuse_retained
reuse_next:
 IADD DR4, DR4, #1
 MCMP DR4, #1024
 BRANCHLO reuse_home
reuse_unproven:
 ; Remaining root classes are not proved empty. There is NO clear result.
 IADD DR1, DR0, #2
 BRANCH reuse_exit
reuse_retained:
 ; Conservatively retain even stale-generation references.
 IADD DR1, DR0, #1
reuse_exit:
 LOAD CR7, NULL
 LOAD CR8, NULL
 RETURNAL #0
}

"""
    sr = sr.replace(anchor, method + anchor)
    start = "method Run() {\n"
    assert system.count(start) == 1
    # No path reaches setup, allocation, release, or payload writes. The marker
    # is diagnostic register evidence, not a transferable clearance token.
    gate = """ LOAD CR11, CR6, #1
 CALL CR11, #11
 IADD DR15, DR1, #80
 HARDFAULT "disposable reuse probe: retained or coverage unproven"
"""
    return sr, system.replace(start, start + gate, 1)
