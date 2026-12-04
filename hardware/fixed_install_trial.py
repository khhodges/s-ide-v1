"""Two explicit fixed software trial profiles, not a general linker or loader."""
import hashlib
from pathlib import Path
from hardware.hw_types import make_gt, GT_TYPE_INFORM, GT_TYPE_OUTFORM, PERM_MASK_E


PAYLOAD_SOURCE = """abstraction test.Installed {
capabilities { SELF E, test.LazyPeer E }
method Run() {
 IADD DR2, DR0, #77
 IADD DR1, DR0, #0
 RETURNAL #0
}
}"""

CHANGED_PAYLOAD_SOURCE = """abstraction test.Installed {
capabilities { SELF E, test.LazyPeer E }
method Run() {
 IADD DR2, DR0, #70
 IADD DR2, DR2, #8
 IADD DR1, DR0, #0
 RETURNAL #0
}
}"""


def payload_profile(revision):
    """Two explicit disposable profiles, never arbitrary caller-supplied code."""
    if revision == "original":
        return PAYLOAD_SOURCE, 77
    if revision == "changed":
        return CHANGED_PAYLOAD_SOURCE, 78
    raise ValueError("Unknown fixed payload revision")


def constant(register, value):
    assert 0 <= value < 2**32
    code = f"IADD {register}, DR0, #{value >> 24}\n"
    for shift in (16, 8, 0):
        code += f"SHL {register}, {register}, #8\n IADD {register}, {register}, #{(value >> shift) & 255}\n"
    return code


def name_words(name):
    data = name.encode("ascii")
    if len(data) > 16:
        raise ValueError("trial requires the approved inline-name representation")
    return [int.from_bytes(data.ljust(16, b"\0")[i:i+4], "little") for i in range(0, 16, 4)]


def arguments():
    return "\n".join(constant("DR2", value) + f"DWRITE DR2, CR2, #{i}"
                     for i, value in enumerate([9, 0, 4, 1, 0], 1))


def poll(register, label):
    return f"""IADD DR10, DR0, #1024
{label}:
 DREAD DR1, {register}, #0
 MCMP DR1, #2
 BRANCHNE {label}_done
 ISUB DR10, DR10, #1
 MCMP DR10, #0
 BRANCHNE {label}
 HARDFAULT "receiver acknowledgment timeout"
{label}_done:
"""


def command(opcode, label):
    return (constant("DR2", opcode) + "DWRITE DR2, CR2, #0\n" +
            poll("CR2", label) + "MCMP DR1, #0\n BRANCHNE trial_bad\n")


def sources(payload_words, namespace, *, payload_revision="original"):
    """Only accepts the exact separately compiled selected fixed artifact.

    The profile is an offline choice; no packet selects a profile, destination,
    permissions or GT value. Constants are compiled into
    native SYSTEM/SR, not consulted by a runtime host callback.
    """
    from hardware.test_sr_make_inform_core import compile_words
    if type(namespace) is not int or not 0 < namespace < 2**128:
        raise ValueError("exact nonzero Namespace identity required")
    selected_source, _ = payload_profile(payload_revision)
    if payload_words != compile_words(selected_source):
        raise ValueError("fixed profile only admits the exact trial compilation")
    count = len(payload_words)
    if count < 64 or count > 4096 or count & (count-1):
        raise ValueError("unsupported trial allocation")
    payload = b"".join(word.to_bytes(4, "little") for word in payload_words)
    digest = hashlib.sha256(payload).digest()
    hashes = [int.from_bytes(digest[i:i+4], "big") for i in range(0, 32, 4)]
    own = make_gt(GT_TYPE_INFORM, PERM_MASK_E, 5, 7)
    lazy = make_gt(GT_TYPE_OUTFORM, PERM_MASK_E, 6, 0)
    held = make_gt(GT_TYPE_OUTFORM, PERM_MASK_E, 5, 7)
    checks = {**{i+1: (namespace >> (32*i)) & 0xffffffff for i in range(4)},
              5: 5, 7: 0x8000, 8: count, 9: count, 10: count,
              11: 9, 12: 0, 13: 4, 14: 1, 15: 0,
              **{16+i: word for i, word in enumerate(hashes)},
              **{24+i: word for i, word in enumerate(hashes)}}
    body = "LOAD CR3, CR6, #3\n LOAD CR2, CR6, #4\n LOAD CR11, CR6, #2\n"
    body += "DREAD DR2, CR3, #0\n BFEXT DR2, DR2, #3, #1\n MCMP DR2, #1\n BRANCHNE trial_bad\n"
    for index, value in checks.items():
        body += f"DREAD DR2, CR3, #{index}\n" + constant("DR3", value)
        body += "MCMP DR2, DR3\n BRANCHNE trial_bad\n"
    # Both assignments have identity-bearing slots before residency, not zero slots.
    for slot, name in [(5, "test.Installed"), (6, "test.LazyPeer")]:
        for i, value in enumerate(name_words(name)):
            body += f"DREAD DR2, CR11, #{slot*4+i}\n" + constant("DR3", value)
            body += "MCMP DR2, DR3\n BRANCHNE trial_bad\n"
    body += arguments() + "\n" + command(1, "begin_result")
    for row, value in enumerate([own, lazy]):
        body += arguments() + "\n" + constant("DR2", count-2+row)
        body += "DWRITE DR2, CR2, #7\n" + constant("DR2", value) + "DWRITE DR2, CR2, #8\n"
        body += command(3, f"write_result_{row}")
    body += constant("DR4", 0x8000//4) + constant("DR8", (count-1) | (7 << 21))
    body += "IADD DR9, DR0, #20\n _PublishBinding()\ntrial_bad:\n IADD DR1, DR0, #1\n RETURNAL #2\n"
    sr = Path("simulator/cloomc/security_regulator.cloomc").read_text()
    if sr.count("private method _Select()") != 1:
        raise ValueError("tracked SR helper layout changed; requalify the trial")
    sr = sr.replace("SELF E, ide.MControl W, ide.Namespace RW",
                    "SELF E, ide.MControl W, ide.Namespace RW, test.Evidence R, test.Inspection RW")
    sr = sr.replace("private method _Select()", f"method InstallFixedProfile() {{\n{body}}}\n\nprivate method _Select()", 1)
    old = "DWRITE DR6, CR11, #2, DR9\n    LOAD CR11, NULL\n    IADD DR1, DR0, #0\n    RETURNAL #1951"
    assert sr.count(old) == 1
    sr = sr.replace(old, "DWRITE DR6, CR11, #2, DR9\n    _EndFixedInspection()")
    end = arguments() + "\n" + constant("DR2", 2) + "DWRITE DR2, CR2, #0\n" + poll("CR2", "end_result")
    end += 'MCMP DR1, #0\n BRANCHEQ end_good\n HARDFAULT "published but inspection not ended"\nend_good:\n RETURNAL #2\n'
    sr = sr.rsplit("}", 1)[0] + f"\nprivate method _EndFixedInspection() {{\n{end}}}\n}}\n"

    setup_values = [5, 9, 0, 4, 1, 0, 0x8000, count, count] + hashes
    system = """abstraction test.System {
capabilities { SELF E, ide.SecurityRegulator E, ide.MControl W, test.Evidence R, test.Setup RW }
method Run() {
"""
    system += constant("DR2", held) + """DWRITE DR2, CR5, #0
 LOAD CR11, CR6, #2
 IADD DR6, DR0, #257
 SHL DR6, DR6, #6
 IADD DR6, DR6, #32
 DWRITE DR6, CR11, #0
 LOAD CR1, CR5, #0
 DWRITE DR0, CR5, #0
 LOAD CR3, CR6, #4
"""
    for i, value in enumerate(setup_values, 1):
        system += constant("DR2", value) + f"DWRITE DR2, CR3, #{i}\n"
    system += constant("DR2", 1) + "DWRITE DR2, CR3, #0\n" + poll("CR3", "setup_result")
    system += """MCMP DR1, #0
 BRANCHNE system_bad
 LOAD CR2, CR6, #3
wait_receipt:
 DREAD DR2, CR2, #0
 BFEXT DR3, DR2, #4, #1
 MCMP DR3, #0
 BRANCHNE system_bad
 BFEXT DR3, DR2, #3, #1
 MCMP DR3, #1
 BRANCHNE wait_receipt
 LOAD CR11, CR6, #1
 CALL CR11, #10
 MCMP DR1, #0
 BRANCHNE system_bad
 IADD DR1, DR0, #1
 LOAD CR11, CR6, #1
 CALL CR11, #8
 MCMP DR1, #0
 BRANCHNE system_bad
 // Custody must end before calling the published target.
 LOAD CR11, CR6, #0
 CALL CR11, #1
 MCMP DR1, #0
 BRANCHNE system_bad
 CALL CR1, #0
 RETURNAL #0
system_bad:
 IADD DR1, DR0, #1
 RETURNAL #0
}
method ReleaseFixedReceipt() {
 LOAD CR3, CR6, #4
 IADD DR2, DR0, #2
 DWRITE DR2, CR3, #0
""" + poll("CR3", "release_result") + """MCMP DR1, #0
 BRANCHNE release_bad
 // Return the caller's unchanged target capability across this self-call.
 RETURNAL #2
release_bad:
 IADD DR1, DR0, #1
 RETURNAL #0
}
}"""
    return sr, system, payload, [own, lazy]
