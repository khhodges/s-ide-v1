"""Closed-image native retirement program; no host reachability decisions.

The image builder supplies layout constants, never a runtime 'safe' flag.
Every branch below becomes ordinary Church/Turing instructions.
"""
from hardware.fixed_install_trial import constant, name_words
from hardware.integrity32 import integrity32


def program(profile):
    """Emit the private SR service for the exact disposable inventory."""
    parts, continuations = [], []
    following = profile.get("following")
    choices = 0

    def emit(text):
        parts.append(text + "\n")

    def const(reg, value):
        emit(constant(reg, value))

    def select(reg, value, later):
        nonlocal choices
        if not following or value == later:
            const(reg, value)
            return
        choices += 1
        emit(f"DREAD DR14, CR10, #63\n MCMP DR14, #0\n BRANCHNE choice_{choices}")
        const(reg, value)
        emit(f"BRANCH choice_{choices}_done\nchoice_{choices}:")
        const(reg, later)
        emit(f"choice_{choices}_done:")

    def expect(reg, value, later=None):
        select("DR15", value, value if later is None else later)
        emit(f"MCMP {reg}, DR15\n BRANCHNE unproven")

    def interrupt(phase):
        if profile.get("interruption") == phase:
            emit('HARDFAULT "disposable lifecycle interruption"')

    def reference(resume):
        continuations.append(resume)
        emit(f"IADD DR2, DR0, #{len(continuations)}\n DWRITE DR2, CR10, #1\n BRANCH reference\n{resume}:")

    emit("""abstraction test.RangeRetirement {
capabilities {
 SELF E, test.LocalTable RW, test.PeerTable R,
 test.LocalThread R, test.LocalSuspended R, test.PeerThread R,
 test.Work RW, test.AllocatorState R, test.Pool R, test.Original R,
 test.Allocator E, test.Boot R, test.System R, test.SelfCode R,
 test.AllocatorCode R, test.PeerCode R
}
method RetireAndReuse() {
 LOAD CR10, CR6, #6
 LOAD CR9, CR6, #7
""".replace("test.PeerCode R", "test.PeerCode R, test.Artix7 RW"
            if profile.get("delivery") else "test.PeerCode R").replace(
                "test.Artix7 RW", "test.Artix7 RW, test.OriginalSecond R"
                if following else "test.Artix7 RW"))
    # Protected, single-record ownership state, not caller arguments.
    if following:
        emit("DREAD DR2, CR10, #63\n MCMP DR2, #1\n BRANCHHI unproven")
    for index, value in enumerate(profile["state"][:10]):
        emit(f"DREAD DR2, CR9, #{index}")
        expect("DR2", value, following["state"][index] if following else value)
    emit("DREAD DR2, CR9, #3\n DWRITE DR2, CR10, #5")
    emit("DREAD DR3, CR9, #7\n SHL DR3, DR3, #2\n IADD DR3, DR2, DR3\n MCMP DR3, DR2\n BRANCHLO unproven\n DWRITE DR3, CR10, #6")

    # Validate all known view/code bindings before using the derived read sets.
    # Unknown rows are classified separately after root inspection.
    for context, table_row in enumerate((1, 2)):
        emit(f"LOAD CR8, CR6, #{table_row}")
        for index, value in enumerate(profile["headers"][context][:6]):
            emit(f"DREAD DR2, CR8, #{index}")
            expect("DR2", value)
        for slot, values in profile["known"][context].items():
            offset = profile["ns_words"][context] - (slot + 1) * 4
            for i, value in enumerate(values[:3]):
                const("DR4", offset + i)
                emit("DREAD DR2, CR8, #0, DR4")
                later = following["known"][context][slot][i] if following else value
                expect("DR2", value, later)

    # Three real contexts: currently executing local Thread, a suspended local
    # Thread, and the peer Thread. No context SWITCH is used for inspection.
    for number, (view_row, context, size) in enumerate(((3, 0, 1024), (4, 0, 256), (5, 1, 256))):
        cap_start, stack_start = size - 12, size - 12 - 32
        emit(f"LOAD CR7, CR6, #{view_row}\n LOAD CR8, CR6, #{1 + context}\n DREAD DR2, CR7, #0")
        expect("DR2", profile["thread_headers"][number])
        const("DR2", profile["ns_words"][context] - 4)
        emit("DWRITE DR2, CR10, #2")
        emit(f"""DREAD DR2, CR7, #17
 BFEXT DR3, DR2, #12, #1
 MCMP DR3, #1
 BRANCHNE unproven
 BFEXT DR3, DR2, #13, #15
 MCMP DR3, #0
 BRANCHNE unproven
 BFEXT DR4, DR2, #0, #12
 IADD DR4, DR4, #1
 MCMP DR4, #{stack_start}
 BRANCHLO unproven
 MCMP DR4, #{cap_start}
 BRANCHHS unproven
thread_{number}_frame:
 DWRITE DR4, CR10, #0
 DREAD DR5, CR7, #0, DR4
 BFEXT DR2, DR5, #27, #1
 MCMP DR2, #1
 BRANCHNE unproven
 BFEXT DR2, DR5, #30, #1
 MCMP DR2, #1
 BRANCHNE unproven
 IADD DR3, DR4, #1
 MCMP DR3, #{cap_start}
 BRANCHHS unproven
 DREAD DR2, CR7, #0, DR3
 BFEXT DR6, DR2, #12, #1
 MCMP DR6, #1
 BRANCHNE unproven
 BFEXT DR6, DR2, #0, #12
 MCMP DR6, DR3
 BRANCHNE unproven
 BFEXT DR6, DR2, #13, #15
 {constant("DR14", 32767)}
 MCMP DR3, #{cap_start - 1}
 BRANCHNE thread_{number}_not_sentinel
 MCMP DR6, DR14
 BRANCHNE unproven
 BRANCH thread_{number}_frame_valid
thread_{number}_not_sentinel:
 MCMP DR6, DR14
 BRANCHEQ unproven
thread_{number}_frame_valid:
""")
        reference(f"thread_{number}_frame_next")
        emit(f"""DREAD DR4, CR10, #0
 IADD DR4, DR4, #2
 MCMP DR4, #{cap_start}
 BRANCHLO thread_{number}_frame
 BRANCHNE unproven
thread_{number}_home:
 DWRITE DR4, CR10, #0
 DREAD DR5, CR7, #0, DR4
""")
        reference(f"thread_{number}_home_next")
        emit(f"""DREAD DR4, CR10, #0
 IADD DR4, DR4, #1
 MCMP DR4, #{size}
 BRANCHLO thread_{number}_home""")

    # All code objects outside the retiring body have bounded canonical C-lists.
    # Maintenance exceptions are exact holder+row+GT matches, not slot classes.
    for number, (row, context, code_size, cc, exemptions) in enumerate(profile["code_views"]):
        emit(f"LOAD CR7, CR6, #{row}\n LOAD CR8, CR6, #{1 + context}\n DREAD DR2, CR7, #0")
        expect("DR2", profile["code_headers"][number])
        const("DR2", profile["ns_words"][context] - 4)
        emit("DWRITE DR2, CR10, #2")
        const("DR4", code_size - cc)
        emit(f"code_{number}_row:\n DWRITE DR4, CR10, #0\n DREAD DR5, CR7, #0, DR4")
        for offset, token in exemptions.items():
            emit(f"MCMP DR4, #{code_size - cc + offset}\n BRANCHNE code_{number}_not_{offset}")
            expect("DR5", token)
            emit(f"BRANCH code_{number}_next\ncode_{number}_not_{offset}:")
        reference(f"code_{number}_next")
        emit(f"""DREAD DR4, CR10, #0
 IADD DR4, DR4, #1
 MCMP DR4, #{code_size}
 BRANCHLO code_{number}_row""")

    # Every otherwise undeclared table row must be empty (or the one exact
    # unresolved name). Any other row is UNPROVEN, including unlisted Threads.
    # Known bindings above include all resolved descriptors, so there is no
    # silently ignored physical alias, capability store, or maintenance view.
    for context in range(2):
        emit(f"LOAD CR8, CR6, #{1 + context}")
        for slot in range(32):
            if slot in profile["known"][context]:
                continue
            expected = profile.get("unresolved", {}).get(
                (context, slot),
                name_words("test.LazyPeer") if context == 0 and slot == 6 else [0] * 4)
            offset = profile["ns_words"][context] - (slot + 1) * 4
            for i, value in enumerate(expected):
                const("DR4", offset + i)
                emit("DREAD DR2, CR8, #0, DR4")
                expect("DR2", value)

    # Unmodified read-only body and complete slack. Pool R is a private
    # maintenance grant, never an ordinary root or an exported result.
    if following:
        emit("""LOAD CR7, CR6, #8
 DREAD DR2, CR10, #63
 MCMP DR2, #0
 BRANCHNE second_original
 LOAD CR8, CR6, #9
 BRANCH original_selected
second_original:
 LOAD CR8, CR6, #17
original_selected:""")
    else:
        emit("LOAD CR7, CR6, #8\n LOAD CR8, CR6, #9")
    emit(""" IADD DR4, DR0, #0
compare_body:
 DREAD DR2, CR7, #0, DR4
 DREAD DR3, CR8, #0, DR4
 MCMP DR2, DR3
 BRANCHNE modified
 IADD DR4, DR4, #1
""")
    emit(f"MCMP DR4, #{profile['capacity']}\n BRANCHLO compare_body")
    # Drop every pool read cache before retirement and allocator clearing.
    emit("LOAD CR7, NULL\n LOAD CR8, NULL\n LOAD CR9, NULL")
    emit("LOAD CR8, CR6, #1")
    target = profile["ns_words"][0] - 6 * 4
    select("DR4", target, profile["ns_words"][0] - 27 * 4)
    emit("DWRITE DR0, CR8, #2, DR4")  # Invalidate seal first.
    interrupt("retirement")
    # Detach location only. Slot, capacity/limit, sequence and W3 identity are
    # preserved; never replace the descriptor with an unrelated name/version.
    emit("DWRITE DR0, CR8, #0, DR4")
    select("DR2", integrity32(0, profile["known"][0][5][1]),
           integrity32(0, following["known"][0][26][1]) if following else 0)
    emit("DWRITE DR2, CR8, #2, DR4")
    emit("LOAD CR8, NULL\n LOAD CR10, NULL")
    # No scalar CLEAR is returned. SR owns the direct Release -> Allocate
    # sequence; no USER, callbacks or receiver can run between these steps.
    emit("LOAD CR9, CR6, #7\n DREAD DR2, CR9, #3\n DREAD DR3, CR9, #8\n LOAD CR9, NULL\n LOAD CR11, CR6, #10\n CALL CR11, #1\n MCMP DR1, #0\n BRANCHNE unproven")
    interrupt("released")
    emit(f"IADD DR2, DR0, #{profile['request']}\n LOAD CR11, CR6, #10\n CALL CR11, #0\n MCMP DR1, #0\n BRANCHNE unproven")
    if following:
        emit("LOAD CR10, CR6, #6")
    expect("DR2", profile["base"])
    expect("DR3", profile["state"][5], following["state"][5] if following else None)
    emit("IADD DR1, DR0, #0\n BRANCH finish")

    # Common native resolver. CR8 is the actual owning Namespace view selected
    # by the inspected object; source-C-list location never changes context.
    emit("""reference:
 MCMP DR5, #0
 BRANCHEQ reference_done
 BFEXT DR2, DR5, #25, #2
 MCMP DR2, #1
 BRANCHNE unproven
 BFEXT DR6, DR5, #0, #16
 MCMP DR6, #32
 BRANCHHS unproven
 SHL DR6, DR6, #2
""")
    emit("""DREAD DR2, CR10, #2
 ISUB DR6, DR2, DR6
 DREAD DR8, CR8, #0, DR6
 DREAD DR9, CR8, #1, DR6
 DREAD DR10, CR8, #2, DR6
 BFEXT DR11, DR8, #25, #7
 SHL DR12, DR8, #7
 BFINS DR12, DR11, #0, #7
 BFEXT DR13, DR9, #0, #30
 BFEXT DR11, DR13, #19, #13
 SHL DR13, DR13, #13
 BFINS DR13, DR11, #0, #13
""")
    const("DR14", 0xDEADBEEF)
    emit("""IADD DR15, DR0, #32
 IADD DR7, DR0, #0
reference_integrity:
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
 BRANCHNE reference_integrity
 MCMP DR7, DR10
 BRANCHNE unproven
""")
    # Exact, prevalidated device descriptors cannot overlap physical RAM.
    # Never exempt arbitrary non-RAM addresses or a slot class.
    for number, (location, authority, *_rest) in enumerate(profile.get("devices", ())):
        const("DR2", location)
        emit(f"MCMP DR8, DR2\n BRANCHNE reference_not_device_{number}")
        expect("DR9", authority)
        emit(f"BRANCH reference_done\nreference_not_device_{number}:")
    const("DR2", 32768)
    emit("""MCMP DR8, DR2
 BRANCHHS unproven
 BFEXT DR9, DR9, #0, #21
 IADD DR9, DR9, #1
 ISUB DR2, DR2, DR8
 MCMP DR9, DR2
 BRANCHHI unproven
 IADD DR9, DR8, DR9
 SHL DR8, DR8, #2
 SHL DR9, DR9, #2
 DREAD DR2, CR10, #6
 MCMP DR8, DR2
 BRANCHHS reference_done
 DREAD DR2, CR10, #5
 MCMP DR2, DR9
 BRANCHLO retained
reference_done:
 DREAD DR2, CR10, #1""")
    for number, continuation in enumerate(continuations, 1):
        emit(f"MCMP DR2, #{number}\n BRANCHEQ {continuation}")
    emit("""BRANCH unproven
retained:
 IADD DR1, DR0, #1
 BRANCH finish
unproven:
 HARDFAULT "native retirement: inventory, binding or root proof incomplete"
modified:
 IADD DR1, DR0, #3
finish:
 LOAD CR7, NULL
 LOAD CR8, NULL
 LOAD CR9, NULL
 LOAD CR10, NULL
 LOAD CR11, NULL
 RETURNAL #0
}
}""")
    return "".join(parts)
