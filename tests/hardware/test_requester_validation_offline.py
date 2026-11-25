"""Disposable requester checks, not a relay or production admission gate.

Full-core cases boot, CHANGE to a real Thread, LOAD configured references,
and execute EXACT against protected CR12. No architectural register injection,
saved artifacts, generated candidate files, transport, or board operations.

The separate closed-fixture predicate assumes already verified Thread bindings.
It illustrates the approved configuration condition, not image parsing or
general Namespace authentication.
"""

import hashlib
import struct

import pytest
from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing
from hardware.core import ChurchCore
from hardware.fault_entry import FaultBootBinding
from hardware.hw_types import (
    ChurchOpcode, CondCode, FaultType, GT_TYPE_INFORM, PERM_MASK_S,
    PERM_MASK_W, TuringOpcode, make_gt,
)
from hardware.integrity32 import integrity32
from hardware.test_phase2_guarded_llr import GUARD, SYSTEM_EGT, guarded_fixture


CODE = 0x4000
MAILBOX = 0x1800
UNWRITTEN = 0xBADCAFE
REQUESTERS = (make_gt(GT_TYPE_INFORM, 0, 4, 7),
              make_gt(GT_TYPE_INFORM, 0, 7, 11))
ENTRY = make_gt(GT_TYPE_INFORM, 0, 2, 419)
UNKNOWN = make_gt(GT_TYPE_INFORM, 0, 8, 13)
EXACT = encode_church(ChurchOpcode.TPERM, cr_dst=7, cr_src=12, imm=14)
INTENTIONAL_FAULT = 0xF7000000  # Existing assembler's HARDFAULT lowering.


def closed_fixture_routes(threads, requesters=REQUESTERS):
    """Test-only condition over already verified, frozen Thread identities."""
    if set(threads) != {"application", "boot"}:
        raise ValueError("Expected exactly the two frozen Namespace fixtures")
    if len(requesters) != 2 or len(set(requesters)) != 2:
        raise ValueError("Expected two distinct requester identities")
    for token in requesters:
        if token not in threads["application"]:
            raise ValueError("Requester is not a valid Application Thread")
        if token in threads["boot"]:
            raise ValueError("Requester identity collides across Namespaces")
    return {token: selector for selector, token in enumerate(requesters)}


def closed_threads():
    # Equal entry-Thread identities are legal: neither is a requester.
    return {"application": frozenset((ENTRY, *REQUESTERS)),
            "boot": frozenset((ENTRY, make_gt(GT_TYPE_INFORM, 0, 13, 0)))}


def test_closed_fixture_allows_duplicate_nonrequester_entry_identity():
    assert closed_fixture_routes(closed_threads()) == {
        REQUESTERS[0]: 0, REQUESTERS[1]: 1,
    }


@pytest.mark.parametrize("requester", REQUESTERS)
def test_closed_fixture_rejects_cross_namespace_requester_collision(requester):
    threads = closed_threads()
    threads["boot"] |= {requester}
    with pytest.raises(ValueError, match="collides"):
        closed_fixture_routes(threads)


@pytest.mark.parametrize("requester", REQUESTERS)
def test_closed_fixture_requires_valid_application_thread(requester):
    threads = closed_threads()
    threads["application"] -= {requester}
    with pytest.raises(ValueError, match="valid Application"):
        closed_fixture_routes(threads)


@pytest.mark.parametrize("defect", ["extra_namespace", "missing_namespace",
                                   "duplicate_requester"])
def test_closed_fixture_rejects_configuration_outside_reviewed_scope(defect):
    threads = closed_threads()
    requesters = REQUESTERS
    if defect == "extra_namespace":
        threads["third"] = frozenset()
    elif defect == "missing_namespace":
        del threads["boot"]
    else:
        requesters = (REQUESTERS[0], REQUESTERS[0])
    with pytest.raises(ValueError):
        closed_fixture_routes(threads, requesters)


def run_requester_case(active, caller_selector, case="valid"):
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)  # 128 KiB aperture.
    mem[MAILBOX] = UNWRITTEN

    def descriptor(slot, base, limit, sequence):
        authority = limit | sequence << 21
        for index, word in enumerate((base, authority,
                                      integrity32(base, authority), 0)):
            mem[slot * 16 + index * 4] = word

    # Clone valid dormant contexts, not live register values. Normal CHANGE
    # must validate and restore them. Both execute the same requester program.
    original = [mem.get(0x3000 + i * 4, 0) for i in range(256)]
    for slot, base, sequence in ((7, 0x6000, 11), (8, 0x7000, 13)):
        for index, word in enumerate(original):
            mem[base + index * 4] = word
        descriptor(slot, base // 4, 255, sequence)
    mem[0x1000 + 245 * 4] = active  # Authored Boot CR1 home for real CHANGE.
    descriptor(14, MAILBOX // 4, 0, 0)
    references = list(REQUESTERS)
    if case == "stale":
        references[0] = make_gt(GT_TYPE_INFORM, 0, 4, 6)
    elif case == "bad_seal":
        # Active requester B remains valid; the subsequently loaded A
        # reference fails seal admission, not startup or CHANGE.
        mem[4 * 16 + 8] ^= 1
    elif case == "null":
        references[0] = 0
    elif case == "authority_not_identity":
        references[0] = make_gt(GT_TYPE_INFORM, PERM_MASK_S, 4, 7)

    body, labels, branches = [2], {}, []

    def emit(word):
        body.append(word)

    def branch(label, condition=CondCode.AL):
        branches.append((len(body), label, condition))
        emit(0)

    emit(encode_turing(TuringOpcode.IADD, dr_dst=3, imm=caller_selector))
    emit(encode_church(ChurchOpcode.LOAD, cr_dst=7, cr_src=6, imm=1 << 4))
    emit(EXACT)
    branch("a", CondCode.EQ)
    emit(encode_church(ChurchOpcode.LOAD, cr_dst=7, cr_src=6, imm=2 << 4))
    emit(EXACT)
    branch("b", CondCode.EQ)
    emit(INTENTIONAL_FAULT)
    labels["a"] = len(body)
    emit(encode_turing(TuringOpcode.IADD, dr_dst=3, imm=0))
    branch("write")
    labels["b"] = len(body)
    emit(encode_turing(TuringOpcode.IADD, dr_dst=3, imm=1))
    labels["write"] = len(body)
    emit(encode_church(ChurchOpcode.LOAD, cr_dst=9, cr_src=6, imm=3 << 4))
    emit(encode_turing(TuringOpcode.DWRITE, dr_dst=3, dr_src=9))
    emit(encode_turing(TuringOpcode.IADD, dr_dst=15, imm=99))
    emit(encode_turing(TuringOpcode.BRANCH, imm=-1))
    for index, label, condition in branches:
        body[index] = encode_turing(
            TuringOpcode.BRANCH, cond=condition, imm=labels[label] - index)

    code = 0x2000 if active == ENTRY else CODE
    self_gt = SYSTEM_EGT if active == ENTRY else 0x4A000005
    for index in range(64):
        mem[code + index * 4] = 0
    mem[code] = 31 << 27 | len(body) << 10 | 4
    for index, word in enumerate(body, 1):
        mem[code + index * 4] = word
    for index, token in enumerate((self_gt, *references,
                                   make_gt(GT_TYPE_INFORM, PERM_MASK_W, 14, 0))):
        mem[code + (60 + index) * 4] = token

    words = tuple(mem.get(i * 4, 0) for i in range(32768))
    binding = FaultBootBinding.from_image(
        words, namespace=0x022E0001 | ((255 | 46 << 21) << 64),
        thread_gt=ENTRY, image_sha256=hashlib.sha256(
            struct.pack("<32768I", *words)).hexdigest(),
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, fault_boot_binding=binding,
                      checked_memory=True, memory_bytes=131072)
    expected_fault = {
        "stale": FaultType.VERSION, "bad_seal": FaultType.SEAL,
        "null": FaultType.NULL_CAP, "authority_not_identity": FaultType.INVALID_OP,
    }.get(case)
    if active not in REQUESTERS:
        expected_fault = FaultType.INVALID_OP

    async def bench(ctx):
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        started = False
        reads, mailbox_writes, comparisons = set(), [], []
        exact_before = None
        pending_comparison = None
        for cycle in range(6000):
            # Retirement exposes the completing instruction before its
            # synchronous flags write. Observe those flags after that edge.
            if pending_comparison is not None:
                comparisons.append((pending_comparison, ctx.get(core.flags["Z"])))
                pending_comparison = None
            pc = ctx.get(core.imem_addr)
            instruction = {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0))
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, instruction)
            ctx.set(core.imem_valid, 1)
            if pc == code + 8 and not started:
                started = True
                assert ctx.get(core.debug_cr_words[12][0]) == active
            if started:
                assert ctx.get(core.debug_cr_words[12][0]) == active
                if instruction == EXACT and ctx.get(core.debug_cr_words[7][0]) in references:
                    exact_before = tuple(
                        tuple(ctx.get(w) for w in core.debug_cr_words[reg])
                        for reg in (7, 12))
                if ctx.get(core.retire_valid) and ctx.get(core.retire_instr) == EXACT:
                    assert exact_before is not None
                    after = tuple(tuple(ctx.get(w) for w in core.debug_cr_words[reg])
                                  for reg in (7, 12))
                    assert after == exact_before, "EXACT changed an operand"
                    if after[0][0] == 0:
                        # A NULL operand faults instead of producing a valid
                        # comparison result. The terminal fault is checked below.
                        assert case == "null"
                    else:
                        pending_comparison = after[0][0]
                        assert {((after[0][0] & 65535) * 16) + i * 4
                                for i in range(3)} <= reads
            fault = ctx.get(core.fault_valid)
            complete = ctx.get(core.debug_dr_words[15]) == 99
            if fault or (started and complete):
                assert started, ("failure before validation", cycle, hex(pc),
                                 ctx.get(core.fault))
                if expected_fault is not None:
                    assert fault and ctx.get(core.fault) == int(expected_fault), (
                        case, hex(pc), ctx.get(core.fault), expected_fault)
                    assert not complete and not mailbox_writes
                    assert mem[MAILBOX] == UNWRITTEN
                    if case in ("stale", "bad_seal"):
                        assert {4 * 16 + i * 4 for i in range(3)} <= reads
                    elif case != "null":
                        assert comparisons and not any(z for _, z in comparisons)
                else:
                    route = REQUESTERS.index(active)
                    assert not fault and complete
                    assert comparisons[-1] == (active, 1)
                    assert all((token == active) == bool(z) for token, z in comparisons)
                    assert mailbox_writes == [route]
                    assert ctx.get(core.debug_dr_words[3]) == route
                    assert mem[MAILBOX] == route
                return
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            if started and address is not None:
                reads.add(address)
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                destination = ctx.get(core.dmem_addr)
                value = ctx.get(core.dmem_wr_data)
                if destination == MAILBOX:
                    assert started
                    mailbox_writes.append(value)
                mem[destination] = value
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(core.dmem_rd_valid, address is not None)
            ctx.set(core.dmem_rd_data, data)
        pytest.fail(f"{active:08x}/{case}: validation did not terminate")

    sim = Simulator(core)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("active", REQUESTERS)
@pytest.mark.parametrize("caller_selector", [0, 1, 1023])
def test_real_load_and_exact_derive_requester_ignoring_caller_selector(active, caller_selector):
    run_requester_case(active, caller_selector)


@pytest.mark.parametrize("active", [UNKNOWN, ENTRY])
def test_unrecognized_thread_cannot_write_request_mailbox(active):
    run_requester_case(active, 0)


@pytest.mark.parametrize("case,active", [
    ("stale", REQUESTERS[1]), ("bad_seal", REQUESTERS[1]),
    ("null", REQUESTERS[0]), ("authority_not_identity", REQUESTERS[0]),
])
def test_invalid_reference_fails_before_mailbox_write(case, active):
    run_requester_case(active, 0, case)
