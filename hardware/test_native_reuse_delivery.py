"""Native retirement -> recycled independent pool -> received replacement -> CALL."""
import hashlib

import pytest
from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame as drx_frame
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.hw_types import FaultType, PERM_MASK_R, PERM_MASK_X
from hardware.integrity32 import integrity32
from hardware.native_reuse_image import (
    BASE, CAPACITY, NS_WORDS, STATE, SYSTEM_BASE, build, gt,
)
from hardware.wukong_top import ChurchWukongXC7A100T
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame


@pytest.mark.parametrize("case", ["preloaded", "wire", "retained", "corrupt", "wrong_ticket"])
def test_native_recycled_independent_pool_receives_publishes_and_executes(case):
    raw, metadata, profile, _ = build(
        replacement=True, peer_home=case == "retained",
        peer_data_base=BASE if case == "retained" else 0x12000)
    spec = profile["delivery"]
    if case == "wire":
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
    admission, bridge, core = rt.admission, rt.bridge, rt.core
    md, mem = admission.metadata, admission.memory
    receiver = rt.direct.ingress.receiver
    window = receiver.window
    old_at = (NS_WORDS[0] - 6 * 4) * 4
    new_at = (NS_WORDS[0] - (spec["slot"] + 1) * 4) * 4
    payload = spec["payload"]
    negative = case in ("corrupt", "wrong_ticket")

    async def bench(ctx):
        cycle = 0
        commits, zeros, localized, publications, target = [], [], [], [], []
        armed = released = verified = None
        previous_owned = False

        class ExpectedFault(Exception):
            pass

        def observe():
            nonlocal cycle, armed, released, verified, previous_owned
            owned = bool(ctx.get(window.owned))
            if owned and not previous_owned:
                assert len({a for _, a in zeros}) == CAPACITY
                assert ctx.get(window.frozen_base) == BASE
                assert ctx.get(window.frozen_allocation) == CAPACITY
                assert ctx.get(window.frozen_words) == len(payload) // 4
                assert ctx.get(window.frozen_ticket) == spec["ticket"] == 43
                assert ctx.get(window.frozen_namespace) == int(metadata["boot_namespace"], 16)
                assert ctx.get(window.frozen_slot) == spec["slot"]
                armed = cycle
                print(f"{case}: native allocator cleared whole block; SYSTEM armed independent pool", flush=True)
            if previous_owned and not owned:
                assert len(publications) == 1
                released = cycle
            previous_owned = owned
            if ctx.get(receiver.verified) and verified is None:
                verified = cycle
                assert ctx.get(receiver.measured_digest) == int.from_bytes(spec["digest"], "big")
            if ctx.get(core.fault_valid):
                detail = (case, cycle, ctx.get(core.fault), hex(ctx.get(core.imem_addr)),
                          [ctx.get(v) for v in core.debug_dr_words])
                assert negative and armed is not None, detail
                assert ctx.get(core.fault) == FaultType.INVALID_OP, detail
                assert SYSTEM_BASE <= ctx.get(core.imem_addr) < SYSTEM_BASE + 8192, detail
                assert ctx.get(window.owned) and not publications and not target
                if case == "corrupt":
                    assert ctx.get(receiver.digest_error)
                    assert ctx.get(window.state) == window.SEALED
                else:
                    assert ctx.get(window.state) == window.FAILED
                raise ExpectedFault()
            if ctx.get(mem.commit):
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                commits.append((cycle, address, value))
                if BASE <= address < BASE + CAPACITY * 4:
                    if armed is None:
                        assert value == 0
                        if not zeros:
                            assert ctx.get(core.debug_cr_words[14][0]) == gt(11, PERM_MASK_X)
                            assert ctx.get(core.debug_cr_words[6][0]) == gt(11)
                            for index, fields in enumerate(core.debug_cr_words):
                                token, base, auth = [ctx.get(v) for v in fields]
                                end = base + ((auth & 0x1FFFFF) + 1) * 4
                                if token and base < BASE + CAPACITY * 4 and BASE < end:
                                    assert index == 8 and token == gt(17, 3)
                        zeros.append((cycle, address))
                    else:
                        assert owned
                        if ctx.get(receiver.inspection_held):
                            assert ctx.get(rt.receiver_origin.is_sr)
                            localized.append((address, value))
                if new_at <= address < new_at + 16:
                    if publications and not owned:
                        # Checked memory merges CPU writers into commit lane 2.
                        # cLoad's G-bit clear rewrites the identical authority
                        # through that lane; it is not a second publication.
                        assert released is not None
                        assert ctx.get(rt.receiver_origin.is_system)
                        assert ctx.get(mem.commit_source) == 2
                        assert address == new_at + 12 or (
                            address == new_at + 4 and value == (len(payload) // 4 - 1) | 7 << 21)
                        if address == new_at + 12:
                            assert ctx.get(mem.ns.write) and ctx.get(mem.ns.ready)
                    else:
                        assert ctx.get(rt.receiver_origin.is_sr)
                        assert ctx.get(receiver.inspection_held) and ctx.get(window.drained)
                        if address == new_at + 8 and value:
                            assert len(localized) == 2
                            assert value == integrity32(BASE // 4, (len(payload) // 4 - 1) | 7 << 21)
                            publications.append(cycle)
                            print(f"{case}: SR verified, localized and published replacement", flush=True)
            if ctx.get(core.retire_valid) and BASE <= ctx.get(core.retire_nia) < BASE + len(payload):
                assert not owned and released is not None and len(publications) == 1
                target.append(cycle)
            cycle += 1

        async def tick(count=1):
            for _ in range(count):
                observe()
                await ctx.tick()

        async def send(data, *, observed=True, gap=0):
            for byte in data:
                ctx.set(top.sim_genesis_rx.data, byte)
                ctx.set(top.sim_genesis_rx.valid, 1)
                await (tick() if observed else ctx.tick())
                if gap:
                    ctx.set(top.sim_genesis_rx.valid, 0)
                    await (tick(gap) if observed else ctx.tick().repeat(gap))
            ctx.set(top.sim_genesis_rx.valid, 0)
            await (tick() if observed else ctx.tick())

        if case == "wire":
            ctl = admission.control
            packet = encode(Frame.command(
                1, frame(1, 0, len(raw)) + metadata["metadata_bytes"] +
                hashlib.sha256(raw).digest() + raw))
            await send(packet[:23], observed=False)
            await ctx.tick().repeat(20)
            assert ctx.get(bridge.held) and ctx.get(ctl.state) == ctl.LOADING
            ctx.set(bridge.execution_clock_enabled, 0)
            await send(packet[23:], observed=False)
            await ctx.tick().repeat(100)
            assert ctx.get(ctl.words_received) == 32768
            await send(encode(Frame.command(2, frame(2, 1))), observed=False)
            await ctx.tick().repeat(100)
            for _ in range(220000):
                assert ctx.get(bridge.held)
                if ctx.get(ctl.state) != ctl.VERIFYING:
                    break
                await ctx.tick()
            assert ctx.get(ctl.state) == ctl.READY
            assert ctx.get(admission.admitted_digest) == int.from_bytes(hashlib.sha256(raw).digest(), "big")
            assert ctx.get(md.bound_system) == metadata["runtime_system_view"]
            assert ctx.get(md.bound_sr) == metadata["runtime_sr_view"]
            print("wire: received image RAM digest and roles admitted", flush=True)
            await ctx.tick().repeat(100)
            ctx.set(bridge.execution_clock_enabled, 1)
            await send(encode(Frame.command(3, frame(3, 1))))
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
            assert ctx.get(md.valid) and not ctx.get(md.fault)
            await ctx.tick().repeat(3)
            ctx.set(md.held, 0)
            ctx.set(bridge.held, 0)
            ctx.set(bridge.start, 1)
            await ctx.tick()
            ctx.set(bridge.start, 0)
        try:
            for _ in range(160000):
                if ctx.get(window.owned):
                    break
                if (case == "retained" and ctx.get(core.retire_valid) and
                        ctx.get(core.debug_cr_words[14][0]) == gt(7, PERM_MASK_R | PERM_MASK_X) and
                        ctx.get(core.debug_dr_words[15]) == 91):
                    assert not zeros and not publications
                    assert not any(STATE <= a < STATE + 256 or old_at <= a < old_at + 16
                                   for _, a, _ in commits)
                    return
                await tick()
            else:
                raise AssertionError((case, "did not arm", hex(ctx.get(core.imem_addr)),
                                      [ctx.get(v) for v in core.debug_dr_words]))
            await tick()
            assert case != "retained"
            data = payload if case != "corrupt" else payload[:-1] + bytes([payload[-1] ^ 1])
            packet = drx_frame(
                namespace=int(metadata["boot_namespace"], 16), slot=spec["slot"],
                session=9, request=4, ticket=42 if case == "wrong_ticket" else spec["ticket"],
                payload=data)
            encoded = encode(Frame.lazy(4, 1, packet))
            if not negative:
                await send(encoded[:-1], gap=16)
                await tick(800)
                assert not ctx.get(receiver.verified) and not ctx.get(receiver.hasher.busy)
                assert not publications and not target
                await send(encoded[-1:], gap=16)
            else:
                await send(encoded, gap=16)
            for _ in range(60000):
                if (ctx.get(core.retire_valid) and
                        ctx.get(core.debug_cr_words[14][0]) == gt(7, PERM_MASK_R | PERM_MASK_X) and
                        ctx.get(core.debug_dr_words[15]) == 188):
                    assert not negative
                    assert ctx.get(core.debug_dr_words[2]) == 88
                    break
                await tick()
            else:
                raise AssertionError((case, "did not complete", hex(ctx.get(core.imem_addr)),
                                      [ctx.get(v) for v in core.debug_dr_words]))
        except ExpectedFault:
            assert negative

        assert len(zeros) == CAPACITY
        retirement = [(c, a, v) for c, a, v in commits if old_at <= a < old_at + 16]
        assert retirement and retirement[0][1:] == (old_at + 8, 0)
        assert not any(a in (old_at + 4, old_at + 12) for _, a, _ in retirement)
        assert retirement[-1][0] < zeros[0][0] < armed
        release = [c for c, a, v in commits if a == STATE + 36 and v == 2]
        allocation = [c for c, a, v in commits if a == STATE + 36 and v == 1]
        assert release and allocation and release[0] < allocation[0] < zeros[0][0]
        assert any(a == STATE + 32 and v == 43 for _, a, v in commits)
        if not negative:
            assert verified < publications[0] < released < target[0]
            assert localized == [
                (BASE + len(payload) - 8, spec["own"]),
                (BASE + len(payload) - 4, spec["lazy"]),
            ]
            assert not ctx.get(window.owned) and not ctx.get(receiver.inspection_held)
            assert not ctx.get(bridge.protocol_error)
            print(f"{case}: replacement returned DR2=88 after explicit custody release", flush=True)
        else:
            assert verified is None and not publications and not target
            if case == "wrong_ticket":
                assert not any(c >= armed and BASE <= a < BASE + CAPACITY * 4
                               for c, a, _ in commits)

    sim.add_testbench(bench)
    sim.run()
