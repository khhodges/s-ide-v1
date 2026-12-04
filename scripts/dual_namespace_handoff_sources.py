"""Native sources for one explicitly bounded, offline loader handoff."""
import hashlib
import struct

from hardware.fixed_install_trial import constant, name_words
from scripts.prepare_dual_namespace_preflight import ROOT, compile_sr
from scripts.prepare_minimal_lazy_image import (
    NS_WORDS, TARGET_BASE, compile_words, descriptor, gt, replace_exact, trial_sources,
)

MAILBOX_BASE = 0xD000
MAILBOX_SLOT, BUFFER_SLOT = 19, 18
MAGIC = 0x484F4631
CASES = ("valid", "corrupt_payload", "stale_receipt", "peer_mailbox_write")


def native_sources(case="valid", *, run_tag=None):
    if case not in CASES:
        raise ValueError("Unknown bounded handoff case")
    root = descriptor(0, 256, 7)
    namespace = (0x02070000 | root[1] << 64)
    sources, payload, caps = trial_sources(namespace, payload_revision="changed")
    payload_words = list(struct.unpack(f"<{len(payload)//4}I", payload))
    count = len(payload_words)
    localized = payload_words[:-2] + caps
    digest = hashlib.sha256(payload).digest()
    record = [
        MAGIC, 65536, 5, TARGET_BASE, count, 7, 9, 4, 1, caps[0],
        *[int.from_bytes(digest[i:i+4], "big") for i in range(0, 32, 4)],
        1, 0x20261204,
    ]
    # Primary SR ends inspection without publishing any primary target entry.
    # The exact qualified checks/localizations remain the existing fixed profile.
    primary_sr = replace_exact(
        sources["sr"], " _PublishBinding()\ntrial_bad:",
        " _EndFixedInspection()\ntrial_bad:")
    primary_sr = replace_exact(primary_sr, "ide.Namespace RW", "ide.Namespace R")
    primary_sr_words, primary_methods = compile_sr(primary_sr)

    primary = sources["system"].replace(
        "test.Installed E", "test.UnusedTarget, test.Handoff W, "
        "test.SwitchTargets L, test.Progress RW")
    old = """ LOAD CR1, CR6, #5
 CALL CR1, #0
 MCMP DR1, #0
 BRANCHNE system_bad
 MCMP DR2, #78
 BRANCHNE system_bad
 IADD DR15, DR0, #99
minimal_done:
 BRANCH minimal_done
"""
    handoff = " LOAD CR2, CR6, #6\n"
    values = list(record)
    if case == "stale_receipt":
        values[6] += 1
    # Commit last. Only this primary SYSTEM holds the mailbox W capability.
    for index in list(range(1, len(values))) + [0]:
        handoff += constant("DR3", values[index])
        handoff += f" DWRITE DR3, CR2, #{index}\n"
    handoff += """ LOAD CR2, CR6, #8
 IADD DR3, DR0, #31
 DWRITE DR3, CR2, #0
 LOAD CR1, CR6, #7
 IADD DR1, DR0, #0
 LOAD CR11, CR6, #1
 CALL CR11, #2
 MCMP DR1, #0
 BRANCHNE system_bad
 LOAD CR2, CR6, #8
 IADD DR3, DR0, #32
 DWRITE DR3, CR2, #0
handoff_done:
 BRANCH handoff_done
"""
    primary = replace_exact(primary, old, handoff)
    uart_records = []
    if run_tag is not None:
        import re
        from scripts.prepare_minimal_lazy_uart import uart_source
        if not isinstance(run_tag, str) or not re.fullmatch("[0-9a-f]{16}", run_tag):
            raise ValueError("Run tag must be 16 lowercase hexadecimal characters")
        stages = ("ARMED", "RELEASED", "PEER78_RETURNED")
        uart_records = [f"DN1|{run_tag}|{stage}\n" for stage in stages]
        logs = dict(zip(stages, (
            uart_source(text, stage) for text, stage in zip(uart_records, stages))))
        primary = replace_exact(
            primary, " LOAD CR2, CR6, #3\nwait_receipt:\n",
            logs["ARMED"] + " LOAD CR2, CR6, #3\nwait_receipt:\n")
        primary = replace_exact(
            primary, " LOAD CR2, CR6, #6\n",
            logs["RELEASED"] + " LOAD CR2, CR6, #6\n")
        primary = replace_exact(
            primary, "handoff_done:\n BRANCH handoff_done",
            logs["PEER78_RETURNED"] + "handoff_done:\n BRANCH handoff_done")
    if primary_methods["InstallFixedProfile"] != 10:
        raise ValueError("Existing fixed installer selector changed")

    peer_sr = (ROOT / "simulator/cloomc/security_regulator.cloomc").read_text()
    peer_sr = replace_exact(
        peer_sr, "SELF E, ide.MControl W, ide.Namespace RW",
        "SELF E, ide.MControl W, ide.Namespace RW, test.Handoff R, test.Buffer R")
    accept = " LOAD CR3, CR6, #3\n"
    if case == "peer_mailbox_write":
        accept += " DWRITE DR0, CR3, #0\n"
    for index, value in enumerate(record):
        accept += f" DREAD DR2, CR3, #{index}\n" + constant("DR3", value)
        accept += " MCMP DR2, DR3\n BRANCHNE handoff_bad\n"
    # Independently compare every localized word through a read-only alias.
    # No peer receiver privilege, host memory reads or host patch callbacks.
    accept += " LOAD CR2, CR6, #4\n"
    for index, value in enumerate(localized):
        accept += f" DREAD DR2, CR2, #{index}\n" + constant("DR3", value)
        accept += " MCMP DR2, DR3\n BRANCHNE handoff_bad\n"
    accept += " LOAD CR11, CR6, #2\n"
    for slot, name in ((5, "test.Installed"), (6, "test.LazyPeer")):
        for index, value in enumerate(name_words(name)):
            accept += constant("DR15", NS_WORDS - (slot + 1) * 4 + index)
            accept += " DREAD DR2, CR11, #0, DR15\n" + constant("DR3", value)
            accept += " MCMP DR2, DR3\n BRANCHNE handoff_bad\n"
    accept += constant("DR4", TARGET_BASE // 4)
    accept += constant("DR8", (count - 1) | 7 << 21)
    accept += constant("DR9", NS_WORDS - 24)
    accept += """ _PublishBinding()
handoff_bad:
 HARDFAULT "peer handoff validation failed"
"""
    peer_sr = peer_sr.rstrip()[:-1] + "\nmethod AcceptHandoff() {\n" + accept + "\n}\n}"
    peer_sr_words, peer_methods = compile_sr(peer_sr)
    peer = f"""abstraction ide.Amoeba {{
capabilities {{
 SELF E, ide.SecurityRegulator E, test.SwitchTargets L, test.Progress RW, test.Installed E
}}
main method Start() {{
 LOAD CR11, CR6, #1
 CALL CR11, #{peer_methods["AcceptHandoff"]}
 MCMP DR1, #0
 BRANCHNE peer_bad
 LOAD CR1, CR6, #4
 CALL CR1, #0
 MCMP DR1, #0
 BRANCHNE peer_bad
 MCMP DR2, #78
 BRANCHNE peer_bad
 LOAD CR2, CR6, #3
 IADD DR3, DR0, #41
 DWRITE DR3, CR2, #0
 LOAD CR1, CR6, #2
 IADD DR1, DR0, #0
 LOAD CR11, CR6, #1
 CALL CR11, #2
 HARDFAULT "unexpected peer resume after one-shot handoff"
peer_bad:
 HARDFAULT "peer target result failed"
}}
}}"""
    return dict(
        source=dict(primary=primary, peer=peer, primary_sr=primary_sr, peer_sr=peer_sr),
        code=dict(primary=compile_words(primary), peer=compile_words(peer),
                  primary_sr=primary_sr_words, peer_sr=peer_sr_words),
        payload=payload, localized=localized, record=record, namespace=namespace,
        methods=dict(primary=primary_methods, peer=peer_methods),
        uart_records=uart_records,
    )
