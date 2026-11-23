"""Disposable native replacement software; no runtime host installation oracle."""
import hashlib
import struct

from hardware.fixed_install_trial import constant, name_words, poll
from hardware.genesis_lazy_testbench import receiver_operations
from hardware.integrity32 import integrity32
from hardware.hw_types import GT_TYPE_INFORM, GT_TYPE_OUTFORM, PERM_MASK_E, make_gt


def sources(payload_words, namespace, *, base, capacity, ticket, slot=26,
            name="test.Installed", interruption=None):
    """Compile assignment constants into software, never the hardware."""
    count = len(payload_words)
    payload = struct.pack(f"<{count}I", *payload_words)
    digest = hashlib.sha256(payload).digest()
    hashes = [int.from_bytes(digest[i:i + 4], "big") for i in range(0, 32, 4)]
    own = make_gt(GT_TYPE_INFORM, PERM_MASK_E, slot, 7)
    lazy = make_gt(GT_TYPE_OUTFORM, PERM_MASK_E, 6, 0)

    def check(register, value, label="delivery_bad"):
        return constant("DR14", value) + f"MCMP {register}, DR14\n BRANCHNE {label}\n"

    def args():
        return "".join(constant("DR2", value) + f"DWRITE DR2, CR2, #{i}\n"
                       for i, value in enumerate((9, 0, 4, ticket, 0), 1))

    def command(op, label):
        return (constant("DR2", op) + "DWRITE DR2, CR2, #0\n" +
                poll("CR2", label) + "MCMP DR1, #0\n BRANCHNE delivery_bad\n")

    # Inspect immutable receiver evidence, including measured/expected digest,
    # exact newly reserved ticket, whole capacity and payload count.
    install = """method InstallReplacement() {
 LOAD CR3, CR6, #16
 LOAD CR2, CR6, #16
 LOAD CR11, CR6, #1
 DREAD DR2, CR3, #0
 BFEXT DR2, DR2, #3, #1
 MCMP DR2, #1
 BRANCHNE delivery_bad
"""
    checks = {**{i + 1: (namespace >> (32 * i)) & 0xFFFFFFFF for i in range(4)},
              5: slot, 7: base, 8: capacity, 9: count, 10: count,
              11: 9, 12: 0, 13: 4, 14: ticket, 15: 0,
              **{16 + i: value for i, value in enumerate(hashes)},
              **{24 + i: value for i, value in enumerate(hashes)}}
    for index, value in checks.items():
        install += f"DREAD DR2, CR3, #{index}\n" + check("DR2", value)
    table_offset = 16384 - (slot + 1) * 4
    for index, value in enumerate(name_words(name)):
        install += constant("DR4", table_offset + index)
        install += "DREAD DR2, CR11, #0, DR4\n" + check("DR2", value)
    install += args() + command(1, "replacement_begin")
    for row, value in enumerate((own, lazy)):
        install += args() + constant("DR2", count - 2 + row)
        install += "DWRITE DR2, CR2, #7\n" + constant("DR2", value)
        install += "DWRITE DR2, CR2, #8\n" + command(3, f"replacement_localize_{row}")
        if interruption == "inspection" and row == 0:
            install += 'HARDFAULT "disposable lifecycle interruption"\n'
    authority = (count - 1) | (7 << 21)
    install += constant("DR9", table_offset)
    install += "DWRITE DR0, CR11, #2, DR9\n"
    install += constant("DR2", base // 4) + "DWRITE DR2, CR11, #0, DR9\n"
    if interruption == "publication":
        install += 'HARDFAULT "disposable lifecycle interruption"\n'
    install += constant("DR2", authority) + "DWRITE DR2, CR11, #1, DR9\n"
    install += "DWRITE DR0, CR11, #3, DR9\n"
    install += constant("DR2", integrity32(base // 4, authority))
    install += "DWRITE DR2, CR11, #2, DR9\n"
    if interruption == "published":
        install += 'HARDFAULT "disposable lifecycle interruption"\n'
    install += args() + command(2, "replacement_end")
    install += """ IADD DR1, DR0, #0
 RETURNAL #0
delivery_bad:
 HARDFAULT "replacement verification, localization or publication failed"
}
"""
    install = receiver_operations(install, {"CR2": 1, "CR3": 0})

    system = """abstraction test.System {
capabilities { SELF E, test.RangeRetirement E, test.Work RW, test.MControl W, test.Artix7 RW }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 MCMP DR1, #0
 BRANCHNE retirement_retained
"""
    system += check("DR2", base, "system_bad") + check("DR3", ticket, "system_bad")
    system += """ IADD DR12, DR2, #0
 IADD DR13, DR3, #0
 LOAD CR3, CR6, #4
"""
    fields = [slot, 9, 0, 4, ticket, 0, base, capacity, count] + hashes
    for index, value in enumerate(fields, 1):
        if index in (5, 7):
            system += f"DWRITE DR{13 if index == 5 else 12}, CR3, #{index}\n"
        else:
            system += constant("DR2", value) + f"DWRITE DR2, CR3, #{index}\n"
    system += "IADD DR2, DR0, #1\n DWRITE DR2, CR3, #0\n"
    system += poll("CR3", "replacement_arm")
    system += """ MCMP DR1, #0
 BRANCHNE system_bad
 LOAD CR2, CR6, #4
replacement_wait:
 DREAD DR2, CR2, #0
 BFEXT DR3, DR2, #4, #1
 MCMP DR3, #0
 BRANCHNE system_bad
 BFEXT DR3, DR2, #3, #1
 MCMP DR3, #1
 BRANCHNE replacement_wait
 LOAD CR11, CR6, #1
 CALL CR11, #1
 MCMP DR1, #0
 BRANCHNE system_bad
 LOAD CR3, CR6, #4
 IADD DR2, DR0, #2
 DWRITE DR2, CR3, #0
"""
    system += poll("CR3", "replacement_release")
    system += """ MCMP DR1, #0
 BRANCHNE system_bad
 // Only after publication and release: create the one exact new-slot GT.
 // Scratch is never capability-bearing while retirement inspects roots.
 LOAD CR5, CR6, #2
 LOAD CR11, CR6, #3
 IADD DR6, DR0, #96
 DWRITE DR6, CR11, #0
"""
    system += constant("DR2", own)
    system += """ DWRITE DR2, CR5, #0
 LOAD CR1, CR5, #0
 DWRITE DR0, CR5, #0
 CALL CR1, #0
 MCMP DR1, #0
 BRANCHNE system_bad
 IADD DR15, DR2, #100
 BRANCH replacement_done
retirement_retained:
 IADD DR15, DR1, #90
replacement_done:
 BRANCH replacement_done
system_bad:
 HARDFAULT "retirement or replacement delivery failed"
}
}"""
    system = receiver_operations(system, {"CR2": 0, "CR3": 2})
    return system, install, dict(payload=payload, digest=digest, slot=slot,
                                  own=own, lazy=lazy, ticket=ticket)
