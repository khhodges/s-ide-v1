"""Offline reset -> real LOAD -> M-control access, with no CR/debug injection.

These disposable, in-memory guarded-core fixtures are not saved designs or
candidate images. They exercise checked descriptor admission and exact
execution-recipient matching, not Genesis transport or physical hardware.
"""

from dataclasses import replace

import pytest
from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing
from hardware.configured_m_control import MControlRecipient
from hardware.core import ChurchCore
from hardware.fault_entry import FaultBootBinding
from hardware.hw_types import (
    ChurchOpcode, FaultType, GT_TYPE_INFORM, M_BIT_PORT, PERM_MASK_R,
    PERM_MASK_W, TuringOpcode, make_gt,
)
from hardware.integrity32 import integrity32
from hardware.test_phase2_guarded_llr import GUARD, SYSTEM_EGT, guarded_fixture


CODE = 0x2000
DATA = 0x1800
PAYLOAD = 0x15A5
SENTINEL = 0x3F5
OTHER_VALUE = 0xDEC0


def run_identity_case(kind, slot, case):
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    mem[DATA] = OTHER_VALUE
    sequence = 5

    def descriptor(index, address, limit, version):
        authority = limit | version << 21
        mem.update({
            index * 16: address, index * 16 + 4: authority,
            index * 16 + 8: integrity32(address, authority),
            index * 16 + 12: 0,
        })

    descriptor(slot, M_BIT_PORT, 0, sequence)
    selected_slot = slot
    rights = PERM_MASK_R | PERM_MASK_W
    if case == "stale":
        token_sequence = sequence - 1
    else:
        token_sequence = sequence
    if case == "bad_seal":
        mem[slot * 16 + 8] ^= 1
    elif case == "wrong_mapping":
        # Correct seal, but a non-device high address. LOAD must reject it.
        descriptor(slot, M_BIT_PORT + 4, 0, sequence)
    elif case == "wrong_rights":
        rights = PERM_MASK_W if kind == "read" else PERM_MASK_R
    elif case == "other_object":
        # Another valid identity resolves to ordinary RAM, not M-control.
        selected_slot = slot + 1
        descriptor(selected_slot, DATA // 4, 0, sequence)

    token = make_gt(GT_TYPE_INFORM, rights, selected_slot, token_sequence)
    load = encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4)
    operation = encode_turing(
        TuringOpcode.DREAD if kind == "read" else TuringOpcode.DWRITE,
        dr_dst=7 if kind == "read" else 2, dr_src=3)
    body = [
        2,  # Method-zero dispatch to the first native instruction.
        encode_turing(TuringOpcode.IADD, dr_dst=7, imm=SENTINEL),
        encode_turing(TuringOpcode.IADD, dr_dst=2, imm=PAYLOAD),
        load, operation,
        encode_turing(TuringOpcode.IADD, dr_dst=15, imm=99),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    for index in range(64):
        mem[CODE + index * 4] = 0
    mem[CODE] = 31 << 27 | len(body) << 10 | 2
    for index, word in enumerate(body, 1):
        mem[CODE + index * 4] = word
    mem[CODE + 62 * 4] = SYSTEM_EGT
    mem[CODE + 63 * 4] = token

    # Immutable synthetic fixture evidence, never written or installed.
    fixture_words = [mem.get(index * 4, 0) for index in range(32768)]
    recipient = MControlRecipient.from_image(
        fixture_words, namespace_base=0, slot=3)
    # Configure the exact executable view, not a slot-only match or a wildcard
    # over X/RX rights. Real LOAD/CALL dispatch establishes the working view.
    if case == "unadmitted_executable":
        recipient = replace(recipient, execution_gt=recipient.execution_gt ^ 1)
    elif case == "wrong_exec_extent":
        recipient = replace(recipient, execution_limit=recipient.execution_limit + 1)
    elif case == "wrong_namespace":
        recipient = replace(recipient, namespace_sequence=recipient.namespace_sequence + 1)
    binding = FaultBootBinding.from_image(
        fixture_words,
        namespace=0x022E0001 | ((255 | 46 << 21) << 64),
        thread_gt=0x03A30002, image_sha256=recipient.image_sha256,
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(
        expected_boot_guard=GUARD, fault_boot_binding=binding,
        m_control_recipients=[recipient], checked_memory=True,
        memory_bytes=131072)
    expected_fault = {
        "stale": FaultType.VERSION, "bad_seal": FaultType.SEAL,
        "wrong_mapping": FaultType.BOUNDS, "wrong_rights": FaultType.PERM_S,
        "unadmitted_executable": FaultType.PERM_S,
        "wrong_exec_extent": FaultType.PERM_S,
        "wrong_namespace": FaultType.PERM_S,
    }.get(case)
    load_pc = CODE + 4 * 4

    async def bench(ctx):
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        testing = False
        m_before = None
        reads = set()
        loaded = False
        target_before = tuple(mem[selected_slot * 16 + i * 4] for i in range(4))

        for cycle in range(5000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {
                4: 0x27000001, 8: 0x17000001,
            }.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            if pc == load_pc and not testing:
                testing = True
                m_before = ctx.get(core.dbg_m_bit_state)
                assert ctx.get(core.debug_dr_words[7]) == SENTINEL
            if testing and ctx.get(core.debug_cr_words[3][0]) == token:
                loaded = True
                assert ctx.get(core.debug_cr_words[3][1]) == (
                    DATA if case == "other_object" else M_BIT_PORT)

            fault = ctx.get(core.fault_valid)
            complete = ctx.get(core.debug_dr_words[15]) == 99
            if fault or complete:
                assert testing, ("fault before tested LOAD", cycle, pc,
                                 ctx.get(core.fault))
                # Evidence that the actual load unit read this GT's descriptor,
                # including its seal, rather than accepting an injected view.
                assert {selected_slot * 16 + i * 4 for i in range(3)} <= reads
                if expected_fault is not None:
                    assert fault and ctx.get(core.fault) == int(expected_fault)
                    assert not complete
                    assert ctx.get(core.dbg_m_bit_state) == m_before
                    assert ctx.get(core.debug_dr_words[7]) == SENTINEL
                    if case in ("stale", "bad_seal", "wrong_mapping"):
                        assert not loaded
                    else:
                        assert loaded
                else:
                    assert not fault and complete and loaded, (
                        cycle, hex(pc), ctx.get(core.fault), loaded,
                        [hex(ctx.get(w)) for w in core.debug_cr_words[14]],
                        recipient,
                    )
                    if case == "other_object":
                        assert ctx.get(core.dbg_m_bit_state) == m_before
                        if kind == "read":
                            assert ctx.get(core.debug_dr_words[7]) == OTHER_VALUE
                        else:
                            assert mem[DATA] == PAYLOAD
                    elif kind == "write":
                        assert ctx.get(core.dbg_m_bit_state) == PAYLOAD
                    else:
                        assert ctx.get(core.debug_dr_words[7]) == ctx.get(core.dbg_m_bit_state)
                assert tuple(mem[selected_slot * 16 + i * 4] for i in range(4)) == target_before
                return

            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            if testing and address is not None:
                reads.add(address)
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                mem[ctx.get(core.dmem_addr)] = ctx.get(core.dmem_wr_data)
            # No test drives any architectural/debug CR, DR, M-bit or PC input.
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(core.dmem_rd_valid, address is not None)
            ctx.set(core.dmem_rd_data, data)
        pytest.fail(f"{kind}/{slot}/{case}: full-core identity test timed out")

    sim = Simulator(core)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("slot", [14, 31])
@pytest.mark.parametrize("kind", ["read", "write"])
@pytest.mark.parametrize("case", [
    "valid", "stale", "bad_seal", "wrong_mapping", "wrong_rights", "other_object",
])
def test_checked_load_to_m_control(kind, slot, case):
    run_identity_case(kind, slot, case)


@pytest.mark.parametrize("case", [
    "unadmitted_executable", "wrong_exec_extent", "wrong_namespace",
])
def test_read_requires_exact_admitted_execution_context(case):
    run_identity_case("read", 14, case)
