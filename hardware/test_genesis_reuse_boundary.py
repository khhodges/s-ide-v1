"""Disposable-image counterexample, not a safe-reuse acceptance test.

This deliberately demonstrates the missing pre-clear reference proof. The
fixture never delivers bytes, publishes a replacement or frees an allocation.
"""
import struct

import pytest
from amaranth.sim import Simulator

from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative, prepare
from hardware.hw_types import FaultType, GT_TYPE_INFORM, PERM_MASK_R, TuringOpcode, make_gt
from hardware.integrity32 import integrity32
from shared.genesis_image import image_metadata


def test_live_different_slot_alias_does_not_yet_block_receiver_setup():
    raw, payload, _ = prepare()
    words = list(struct.unpack("<32768I", raw))
    # Slot 6 is a real sealed R alias of the proposed slot-5 destination.
    # A saved Thread home retains its actual GT. Different slot numbers do
    # not make these physical ranges disjoint.
    alias_at = 32768 - (6 + 1) * 4
    base, authority = 0x8000 // 4, 7 << 21 | (len(payload) // 4 - 1)
    words[alias_at:alias_at + 4] = [
        base, authority, integrity32(base, authority), 0]
    saved_alias = make_gt(GT_TYPE_INFORM, PERM_MASK_R, 6, 7)
    home_at = 16 + 1024 - 12 + 2
    assert words[home_at] == 0
    words[home_at] = saved_alias
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)

    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime = top.model_runtime
    md, bridge, core = runtime.admission.metadata, runtime.bridge, runtime.core
    receiver = runtime.direct.ingress.receiver.window

    async def bench(ctx):
        writes_to_roots = []
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Explicit private preloaded-image precondition.
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
        ctx.set(md.thread_gt, metadata["boot_thread_gt"])
        ctx.set(md.system_slot, 7)
        ctx.set(md.sr_slot, 4)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(500):
            if ctx.get(md.valid):
                break
            await ctx.tick()
        assert ctx.get(md.valid) and not ctx.get(md.fault)
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        for _ in range(30000):
            assert not ctx.get(core.fault_valid)
            mem = runtime.admission.memory
            if ctx.get(mem.commit) and ctx.get(mem.commit_address) in (
                    alias_at * 4, (alias_at + 1) * 4, (alias_at + 2) * 4,
                    home_at * 4):
                writes_to_roots.append(ctx.get(mem.commit_address))
            if ctx.get(receiver.owned):
                break
            await ctx.tick()
        else:
            raise AssertionError("Native SYSTEM did not arm the receiver")
        assert ctx.get(receiver.frozen_base) == 0x8000
        # These exact words initialized real RAM; no writer changed them
        # before setup. This does not substitute for native SR inspection.
        assert not writes_to_roots
        assert words[alias_at:alias_at + 3] == [
            base, authority, integrity32(base, authority)]
        assert words[home_at] == saved_alias

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("case,expected", [
    ("different_slot", 1),
    ("partial", 1),
    ("slack_only", 1),
    ("adjacent_before", 2),
    ("adjacent_after", 2),
    ("absent", 2),
    ("bad_seal", 2),
    ("out_of_ram", 2),
    ("outform", 2),
    ("bad_thread_header", 2),
])
def test_native_saved_home_probe_blocks_before_setup_without_clear(case, expected):
    """Distinguish SR retention from earlier admission/restore rejections."""
    # Capacity exceeds payload deliberately: slack is part of the candidate.
    raw, payload, _ = prepare(retention_probe=True, capacity_words=512)
    assert len(payload) <= 512 * 4
    words = list(struct.unpack("<32768I", raw))
    alias_at, home_at = 32768 - 7 * 4, 16 + 1012 + 2
    base, length = 0x8000, 64
    if case == "partial":
        base = 0x8000 - 32
    elif case == "slack_only":
        base = 0x8000 + 512 * 4 - 4
        length = 4
    elif case == "adjacent_before":
        base = 0x8000 - length
    elif case == "adjacent_after":
        base = 0x8000 + 512 * 4
    elif case == "out_of_ram":
        base = 0x20000
    authority = 7 << 21 | (length // 4 - 1)
    words[alias_at:alias_at + 4] = [
        base // 4, authority, integrity32(base // 4, authority), 0]
    words[home_at] = make_gt(GT_TYPE_INFORM, PERM_MASK_R, 6, 7)
    if case == "absent":
        words[home_at] = 0
    elif case == "bad_seal":
        words[alias_at + 2] ^= 1
    elif case == "outform":
        words[home_at] = make_gt(2, PERM_MASK_R, 6, 7)
    elif case == "bad_thread_header":
        words[16] ^= 1 << 23
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime = top.model_runtime
    md, bridge, core = runtime.admission.metadata, runtime.bridge, runtime.core
    receiver, mem = runtime.direct.ingress.receiver.window, runtime.admission.memory

    async def bench(ctx):
        reads, writes = [], []
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Private preloaded-image precondition.
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
        ctx.set(md.thread_gt, metadata["boot_thread_gt"])
        ctx.set(md.system_slot, 7)
        ctx.set(md.sr_slot, 4)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(500):
            if ctx.get(md.valid):
                break
            await ctx.tick()
        if case == "bad_thread_header":
            # This input cannot reach SR: admission itself validates the
            # actual entry Thread's descriptor/header size agreement.
            assert ctx.get(md.fault) and ctx.get(md.error) == md.GEOMETRY
            assert not ctx.get(md.valid) and not ctx.get(receiver.owned)
            assert not ctx.get(mem.commit)
            return
        assert ctx.get(md.valid) and not ctx.get(md.fault)
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        for _ in range(60000):
            assert not ctx.get(receiver.owned)
            if ctx.get(mem.commit):
                writes.append(ctx.get(mem.commit_address))
            if (ctx.get(runtime.receiver_origin.is_sr) and
                    ctx.get(core.imem_data) >> 27 == TuringOpcode.DREAD and
                    ctx.get(mem.data.read) and ctx.get(mem.data.ready) and
                    not ctx.get(mem.data.error)):
                reads.append(ctx.get(mem.data.address))
            if ctx.get(core.fault_valid):
                break
            await ctx.tick()
        else:
            raise AssertionError("disposable preflight did not stop")
        restore_faults = {
            "bad_seal": FaultType.SEAL,
            "out_of_ram": FaultType.BOUNDS,
            "outform": FaultType.OUTFORM_UNAUTH,
        }
        if case in restore_faults:
            # CHANGE restores the actual entry Thread's homes before SYSTEM
            # can execute. Do not mislabel that earlier rejection as a probe.
            assert ctx.get(core.fault) == restore_faults[case]
            assert ctx.get(core.imem_addr) == 4
            assert not reads
        else:
            assert ctx.get(core.debug_dr_words[15]) == 80 + expected, (
                case, ctx.get(core.fault), ctx.get(core.imem_addr))
            assert ctx.get(core.fault) == FaultType.INVALID_OP
            # Observe *all SR DREADs*, not just expected addresses. Internal
            # CALL/RETURN reads use this port too, but are not DREAD.
            allowed = {16 * 4} | set(range((16 + 1012) * 4, (16 + 1024) * 4, 4))
            allowed |= {((32768 - (slot + 1) * 4) + i) * 4
                        for slot in range(256) for i in range(3)}
            assert reads and set(reads) <= allowed
            assert 16 * 4 in reads
            assert home_at * 4 in reads
            if expected == 1:
                assert {(alias_at + i) * 4 for i in range(3)} <= set(reads)
        # No payload/slack clearing, root replacement or descriptor publication.
        protected = (set(range(0x8000, 0x8800, 4)) |
                     set(range(alias_at * 4, (alias_at + 4) * 4, 4)) |
                     set(range((16 + 1012) * 4, (16 + 1024) * 4, 4)))
        assert not (set(writes) & protected)

    sim.add_testbench(bench)
    sim.run()
