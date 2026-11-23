"""Disposable-image counterexample, not a safe-reuse acceptance test.

This deliberately demonstrates the missing pre-clear reference proof. The
fixture never delivers bytes, publishes a replacement or frees an allocation.
"""
import struct

from amaranth.sim import Simulator

from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative, prepare
from hardware.hw_types import GT_TYPE_INFORM, PERM_MASK_R, make_gt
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
