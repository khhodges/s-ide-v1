"""Real core + RAM retirement and reuse, scoped to a closed disposable image."""
import hashlib
import struct

import pytest
from amaranth.sim import Simulator

from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.hw_types import FaultType, TuringOpcode, PERM_MASK_R, PERM_MASK_X
from hardware.wukong_top import ChurchWukongXC7A100T
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame
from hardware.native_reuse_image import (
    BASE, CAPACITY, LOCAL_THREAD, LOCAL_SUSPENDED, PEER_THREAD, NS_WORDS,
    STATE, WORK, ORIGINAL, PEER_BASE, SR_BASE, SYSTEM_BASE, PMM_BASE, build, gt,
)


@pytest.mark.parametrize("case,expected", [
    ("clear", 0),
    ("local_home", 1),
    ("local_return", 1),
    ("peer_home", 1),
    ("peer_return", 1),
    ("peer_clist", 1),
    ("escaped_maintenance", 1),
    ("same_slot_disjoint", 0),
    ("bad_peer_frame", None),
    ("bad_peer_header", None),
    ("bad_peer_companion", None),
    ("bad_peer_seal", None),
    ("unlisted_thread", None),
    ("modified", 3),
    ("peer_slack", 1),
    ("peer_adjacent", 0),
    ("peer_partial", 1),
    ("different_slot", 1),
    ("wire_clear", 0),
])
def test_closed_native_retirement_reuses_only_after_complete_inspection(case, expected):
    kwargs = {}
    if case in ("peer_home", "peer_return", "peer_clist"):
        kwargs["peer_data_base"] = BASE
    if case in ("peer_home", "same_slot_disjoint"):
        kwargs["peer_home"] = True
    if case == "local_home":
        kwargs["local_home"] = True
    if case == "local_return":
        kwargs["local_frame"] = True
    if case == "peer_return":
        kwargs["peer_frame"] = True
    if case == "peer_clist":
        kwargs["clist_root"] = True
    if case == "escaped_maintenance":
        kwargs["escaped_pool"] = True
    if case == "peer_slack":
        kwargs.update(peer_data_base=BASE + CAPACITY * 4 - 4, peer_home=True)
    if case == "peer_adjacent":
        kwargs.update(peer_data_base=BASE + CAPACITY * 4, peer_home=True)
    if case == "peer_partial":
        kwargs.update(peer_data_base=BASE - 4, peer_home=True)
    if case == "different_slot":
        kwargs["local_alias"] = True
    raw, metadata, profile, source = build(**kwargs)
    words = list(struct.unpack("<32768I", raw))
    if case == "bad_peer_frame":
        words[PEER_THREAD // 4 + 17] = 0x1000 | 100  # Heap, not stack.
    elif case == "bad_peer_header":
        words[PEER_THREAD // 4] ^= 1 << 23
    elif case == "bad_peer_companion":
        words[PEER_THREAD // 4 + 243] ^= 1
    elif case == "bad_peer_seal":
        at = 0x18000 // 4 + NS_WORDS[1] - 6 * 4
        words[at + 2] ^= 1
    elif case == "unlisted_thread":
        # A real extra view cannot be silently omitted from the inventory.
        at = NS_WORDS[0] - 26 * 4
        words[at:at + 4] = profile["known"][0][21]
    elif case == "modified":
        words[BASE // 4 + 10] ^= 1
    raw = struct.pack("<32768I", *words)
    wire = case == "wire_clear"
    if wire:
        kwargs, _ = build_inputs(GENESIS_NAME)
        kwargs.update(sim_mode=True, sim_genesis_bytes=True, clk_freq=1000,
                      baud=1, clock_mode="direct")
        top = ChurchWukongXC7A100T(**kwargs)
    else:
        top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    rt = top.model_runtime
    md, bridge, core, mem = rt.admission.metadata, rt.bridge, rt.core, rt.admission.memory
    window = rt.direct.ingress.receiver.window

    async def bench(ctx):
        writes, sr_reads, history = [], [], []
        if wire:
            rx, admission = top.sim_genesis_rx, rt.admission
            ctl = admission.control

            async def send(data):
                for byte in data:
                    ctx.set(rx.data, byte)
                    ctx.set(rx.valid, 1)
                    await ctx.tick()
                ctx.set(rx.valid, 0)
                await ctx.tick()

            digest = hashlib.sha256(raw).digest()
            packet = encode(Frame.command(
                1, frame(1, 0, len(raw)) + metadata["metadata_bytes"] + digest + raw))
            await send(packet[:23])
            await ctx.tick().repeat(20)
            assert ctx.get(bridge.held) and ctx.get(ctl.state) == ctl.LOADING
            ctx.set(bridge.execution_clock_enabled, 0)
            await send(packet[23:])
            await ctx.tick().repeat(100)
            assert ctx.get(ctl.words_received) == 32768
            await send(encode(Frame.command(2, frame(2, 1))))
            await ctx.tick().repeat(100)
            for _ in range(220000):
                assert ctx.get(bridge.held)
                if ctx.get(ctl.state) != ctl.VERIFYING:
                    break
                await ctx.tick()
            assert ctx.get(ctl.state) == ctl.READY
            assert ctx.get(admission.admitted_digest) == int.from_bytes(digest, "big")
            assert ctx.get(md.bound_system) == metadata["runtime_system_view"]
            assert ctx.get(md.bound_sr) == metadata["runtime_sr_view"]
            await ctx.tick().repeat(100)
            ctx.set(bridge.execution_clock_enabled, 1)
            await send(encode(Frame.command(3, frame(3, 1))))
            for _ in range(100):
                if ctx.get(ctl.state) == ctl.RUNNING:
                    break
                await ctx.tick()
            assert ctx.get(ctl.state) == ctl.RUNNING
        else:
            ctx.set(md.held, 1)
            ctx.set(md.image_verified, 1)  # Explicit preloaded fixture only.
            ctx.set(md.image_epoch, 1)
            ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
            ctx.set(md.thread_gt, metadata["boot_thread_gt"])
            ctx.set(md.system_slot, 7)
            ctx.set(md.sr_slot, 4)
            ctx.set(md.start, 1)
            await ctx.tick()
            ctx.set(md.start, 0)
            for _ in range(500):
                if ctx.get(md.valid) or ctx.get(md.fault):
                    break
                await ctx.tick()
            assert ctx.get(md.valid) and not ctx.get(md.fault), ctx.get(md.error)
            await ctx.tick().repeat(3)
            ctx.set(md.held, 0)
            ctx.set(bridge.held, 0)
            ctx.set(bridge.start, 1)
            await ctx.tick()
            ctx.set(bridge.start, 0)
        checked_caches = False
        for cycle in range(140000):
            assert not ctx.get(window.owned)
            if ctx.get(core.retire_valid):
                history.append((hex(ctx.get(core.imem_addr)), hex(ctx.get(core.imem_data)),
                                ctx.get(core.debug_dr_words[6]), ctx.get(core.debug_dr_words[15])))
                history = history[-24:]
            if ctx.get(mem.commit):
                address = ctx.get(mem.commit_address)
                writes.append((cycle, address, ctx.get(mem.commit_data)))
                if BASE <= address < BASE + CAPACITY * 4 and not checked_caches:
                    checked_caches = True
                    # Observation only: no cache values are fed to the native
                    # decision. Pool RW may remain solely in the active PMM's
                    # private register; all ordinary cached extents are disjoint.
                    # CR14 caches executable X authority; CR6 retains the
                    # canonical E identity. Do not equate the two encodings.
                    assert ctx.get(core.debug_cr_words[14][0]) == gt(11, PERM_MASK_X)
                    assert ctx.get(core.debug_cr_words[6][0]) == gt(11)
                    for index, fields in enumerate(core.debug_cr_words):
                        token, base, authority = [ctx.get(v) for v in fields]
                        if token == 0:
                            continue
                        end = base + ((authority & 0x1FFFFF) + 1) * 4
                        if base < BASE + CAPACITY * 4 and BASE < end:
                            assert index == 8 and token == gt(17, 3), (index, token, base, end)
                            assert base == BASE and end == BASE + CAPACITY * 4
            if (ctx.get(core.debug_cr_words[14][0]) == gt(4, PERM_MASK_X) and
                    ctx.get(core.debug_cr_words[14][1]) == SR_BASE + 4 and
                    ctx.get(core.imem_data) >> 27 == TuringOpcode.DREAD and
                    ctx.get(mem.data.read) and ctx.get(mem.data.ready) and
                    not ctx.get(mem.data.error)):
                sr_reads.append(ctx.get(mem.data.address))
            if ctx.get(core.fault_valid):
                assert expected is None, str((
                    case, cycle, ctx.get(core.fault), hex(ctx.get(core.imem_addr)),
                    [ctx.get(v) for v in core.debug_dr_words], history))
                assert ctx.get(core.fault) == FaultType.INVALID_OP
                break
            # The immutable SYSTEM loop is an execution endpoint, independent
            # of the receiver's optional role-observation adapter.
            if ctx.get(core.retire_valid) and ctx.get(core.retire_nia) == SYSTEM_BASE + 20:
                assert expected is not None
                assert ctx.get(core.debug_dr_words[15]) == 90 + expected, str((
                    case, [ctx.get(v) for v in core.debug_dr_words], history))
                # RETURN's shared cLoad reconstructs RX, whereas direct CALL
                # entered with X. CR6 must still carry the unchanged E token.
                assert ctx.get(core.debug_cr_words[14][0]) == gt(7, PERM_MASK_R | PERM_MASK_X)
                assert ctx.get(core.debug_cr_words[6][0]) == gt(7)
                break
            await ctx.tick()
        else:
            raise AssertionError((case, "did not finish", hex(ctx.get(core.imem_addr)),
                                  [ctx.get(v) for v in core.debug_dr_words], history))

        payload_writes = [(cycle, address, value) for cycle, address, value in writes
                          if BASE <= address < BASE + CAPACITY * 4]
        state_writes = [(cycle, address, value) for cycle, address, value in writes
                        if STATE <= address < STATE + 64 * 4]
        target = (NS_WORDS[0] - 24) * 4
        retirement = [(cycle, address, value) for cycle, address, value in writes
                      if target <= address < target + 16]
        if expected == 0:
            assert checked_caches
            # Whole-block capacity is cleared even though the request is
            # smaller. Real PMM Release and Allocate, no testbench RAM writes.
            assert {a for _, a, _ in payload_writes} == set(range(BASE, BASE + CAPACITY * 4, 4))
            assert all(value == 0 for _, _, value in payload_writes)
            assert retirement and retirement[0][1:] == (target + 8, 0)
            assert not any(a == target + 4 or a == target + 12 for _, a, _ in retirement)
            assert max(c for c, _, _ in retirement) < min(c for c, _, _ in payload_writes)
            released = [c for c, a, v in state_writes if a == STATE + 9 * 4 and v == 2]
            allocated = [c for c, a, v in state_writes if a == STATE + 9 * 4 and v == 1]
            assert released and allocated and released[0] < allocated[0] < payload_writes[0][0]
            assert any(a == STATE + 8 * 4 and v == 43 for _, a, v in state_writes)
        else:
            assert not payload_writes and not state_writes and not retirement
        # Malformed peer roots must reach *this* native inspector, not fail
        # while the local entry Thread is being admitted/restored.
        if case not in ("local_home", "local_return", "escaped_maintenance",
                        "different_slot", "bad_peer_seal"):
            assert PEER_THREAD in sr_reads
        if case == "bad_peer_frame":
            assert PEER_THREAD + 17 * 4 in sr_reads
            assert not any(PEER_THREAD + 18 * 4 <= a < PEER_THREAD + 212 * 4 for a in sr_reads)
        # Every SR DREAD belongs to a declared field or maintenance operation.
        allowed = set(range(STATE, STATE + 10 * 4, 4))
        allowed |= {WORK + i * 4 for i in (0, 1, 2, 5, 6)}
        allowed |= set(range(BASE, BASE + CAPACITY * 4, 4))
        allowed |= set(range(ORIGINAL, ORIGINAL + CAPACITY * 4, 4))
        for ns_base, size in zip((0, PEER_BASE), NS_WORDS):
            allowed |= set(range(ns_base, ns_base + 6 * 4, 4))
            allowed |= set(range(ns_base + (size - 128) * 4, ns_base + size * 4, 4))
        for address, size in ((LOCAL_THREAD, 1024), (LOCAL_SUSPENDED, 256), (PEER_THREAD, 256)):
            allowed |= {address, address + 17 * 4}
            allowed |= set(range(address + (size - 44) * 4, address + size * 4, 4))
        for address, (_, _, size, cc, _) in zip(
                (0x2000, SYSTEM_BASE, SR_BASE, PMM_BASE, 0x1A000), profile["code_views"]):
            allowed.add(address)
            allowed |= set(range(address + (size - cc) * 4, address + size * 4, 4))
        assert set(sr_reads) <= allowed, set(sr_reads) - allowed

    sim.add_testbench(bench)
    sim.run()
