"""Production-top CSI3 admission -> native direct reception -> SR -> execution."""
import hashlib
import pytest

from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame as drx_frame
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative, prepare
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.integrity32 import integrity32
from hardware.wukong_top import ChurchWukongXC7A100T
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame


@pytest.mark.parametrize("admission", ["preloaded", "wire"])
def test_production_admitted_system_receives_publishes_releases_and_executes(admission):
    raw, payload, metadata = prepare()
    kwargs, _ = build_inputs(GENESIS_NAME)
    kwargs.update(sim_mode=True, sim_genesis_bytes=True, clk_freq=1000, baud=1,
                  clock_mode="direct")
    top = PreloadedNative(raw) if admission == "preloaded" else ChurchWukongXC7A100T(**kwargs)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime, rx = top.model_runtime, top.sim_genesis_rx
    a, bridge, core = runtime.admission, runtime.bridge, runtime.core
    ctl, r = a.control, runtime.direct.ingress.receiver
    w, mem = r.window, a.memory

    async def bench(ctx):
        publications, localized, target = [], [], []
        descriptor_at = 131072 - 24 * 4

        def observe():
            if ctx.get(core.fault_valid):
                raise AssertionError(
                    f"native fault={ctx.get(core.fault)} "
                    f"pc={ctx.get(core.imem_addr):#x}, "
                    f"role={ctx.get(runtime.receiver_origin.service):#x}, "
                    f"DR1={ctx.get(core.debug_dr_words[1])}, "
                    f"DR2={ctx.get(core.debug_dr_words[2])}, "
                    f"DR3={ctx.get(core.debug_dr_words[3])}")
            if ctx.get(mem.commit):
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                if ctx.get(r.inspection_held) and 0x8000 <= address < 0x8000 + len(payload):
                    localized.append((address, value))
                if (ctx.get(ctl.state) == ctl.RUNNING and
                        descriptor_at <= address < descriptor_at + 16):
                    # A later capability LOAD may update the descriptor's
                    # non-authoritative Word-3 cache through the NS lane.
                    # That is not SR's data-lane seal-last publication.
                    if ctx.get(mem.commit_source) == 0 and address == descriptor_at + 12:
                        assert len(publications) == 1
                        return
                    # The existing Inform LOAD path may rewrite the same
                    # authority word after publication. This must be an
                    # identical value, never a new authority/publication.
                    if len(publications) == 1 and address == descriptor_at + 4:
                        assert value == (len(payload)//4 - 1) | 7 << 21
                        return
                    assert ctx.get(runtime.receiver_origin.is_sr), (
                        f"descriptor write address={address:#x} value={value:#x} "
                        f"lane={ctx.get(mem.commit_source)} pubs={len(publications)} "
                        f"pc={ctx.get(core.imem_addr):#x} "
                        f"code_view={ctx.get(core.receiver_code_view):#x} "
                        f"ns_view={ctx.get(core.receiver_namespace_view):#x} "
                        f"system={ctx.get(runtime.receiver_origin.is_system)} "
                        f"origin_valid={ctx.get(runtime.receiver_origin.valid)}")
                    if address == descriptor_at + 8 and value:
                        assert ctx.get(r.inspection_held) and ctx.get(w.drained)
                        assert len(localized) == 2
                        assert value == integrity32(
                            0x8000 // 4, (len(payload)//4 - 1) | 7 << 21)
                        publications.append(value)
            if ctx.get(core.retire_valid) and 0x8000 <= ctx.get(core.retire_nia) < 0x8000 + len(payload):
                assert not ctx.get(w.owned), "Target ran before explicit custody release"
                assert len(publications) == 1, "Target ran before checked SR publication"
                target.append(ctx.get(core.retire_nia))

        async def tick(count=1):
            for _ in range(count):
                observe()
                await ctx.tick()

        async def send(data, gap=0):
            for byte in data:
                ctx.set(rx.data, byte)
                ctx.set(rx.valid, 1)
                await tick()
                if gap:
                    ctx.set(rx.valid, 0)
                    await tick(gap)
            ctx.set(rx.valid, 0)
            await tick()

        if admission == "preloaded":
            md = a.metadata
            ctx.set(md.held, 1)
            ctx.set(md.image_verified, 1)  # Explicit private preloaded-image precondition.
            ctx.set(md.image_epoch, 1)
            ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
            ctx.set(md.thread_gt, metadata["boot_thread_gt"])
            ctx.set(md.system_slot, 7)
            ctx.set(md.sr_slot, 4)
            ctx.set(md.start, 1)
            await tick()
            ctx.set(md.start, 0)
            for _ in range(500):
                if ctx.get(md.valid):
                    break
                await tick()
            assert ctx.get(md.valid) and not ctx.get(md.fault)
            await tick(3)
            ctx.set(md.held, 0)
            ctx.set(bridge.held, 0)
            ctx.set(bridge.start, 1)
            await tick()
            ctx.set(bridge.start, 0)
        else:
            begin = encode(Frame.command(
                1, frame(1, 0, len(raw)) + metadata["metadata_bytes"] +
                hashlib.sha256(raw).digest() + raw))
            await send(begin[:23])
            await tick(20)
            assert ctx.get(bridge.held) and ctx.get(ctl.state) == ctl.LOADING
            ctx.set(bridge.execution_clock_enabled, 0)
            await send(begin[23:])
            await tick(100)
            assert ctx.get(ctl.words_received) == 32768
            await send(encode(Frame.command(2, frame(2, 1))))
            await tick(100)
            for _ in range(220000):
                if ctx.get(ctl.state) != ctl.VERIFYING:
                    break
                await tick()
            assert ctx.get(ctl.state) == ctl.READY
            assert ctx.get(a.metadata.bound_system) == metadata["runtime_system_view"]
            assert ctx.get(a.metadata.bound_sr) == metadata["runtime_sr_view"]
            print("Genesis Lazy Load: received image and native roles admitted", flush=True)
            await tick(100)
            ctx.set(bridge.execution_clock_enabled, 1)
            await send(encode(Frame.command(3, frame(3, 1))))
            await tick(100)
        assert ctx.get(ctl.state) == ctl.RUNNING
        for _ in range(30000):
            if ctx.get(w.owned):
                break
            await tick()
        else:
            raise AssertionError(f"SYSTEM did not arm receiver; pc={ctx.get(core.imem_addr):#x}")
        assert ctx.get(w.frozen_base) == 0x8000
        assert ctx.get(w.frozen_expected_digest) == int.from_bytes(hashlib.sha256(payload).digest(), "big")
        print("Genesis Lazy Load: native SYSTEM armed private direct allocation", flush=True)

        packet = drx_frame(
            namespace=int(metadata["boot_namespace"], 16),
            slot=5, session=9, request=4, ticket=1, payload=payload)
        wire = encode(Frame.lazy(4, 1, packet))
        await send(wire[:-1], gap=16)
        await tick(800)
        assert not ctx.get(r.verified) and not ctx.get(r.hasher.busy)
        assert not publications and not target
        await send(wire[-1:])
        for _ in range(100000):
            if ctx.get(core.debug_dr_words[15]) == 99:
                assert ctx.get(core.debug_dr_words[1]) == 0
                assert len(publications) == 1 and target
                assert len(localized) == 2
                assert not ctx.get(w.owned) and not ctx.get(r.inspection_held)
                assert ctx.get(r.measured_digest) == int.from_bytes(hashlib.sha256(payload).digest(), "big")
                assert not ctx.get(runtime.direct.memory_error)
                assert not ctx.get(bridge.protocol_error)
                print("Genesis Lazy Load: native SR published; SYSTEM released; target executed", flush=True)
                return
            await tick()
        raise AssertionError(
            f"No native completion: pc={ctx.get(core.imem_addr):#x}, "
            f"verified={ctx.get(r.verified)}, owned={ctx.get(w.owned)}, "
            f"inspection={ctx.get(r.inspection_held)}, pubs={len(publications)}, "
            f"DR1={ctx.get(core.debug_dr_words[1])}, DR15={ctx.get(core.debug_dr_words[15])}")

    sim.add_testbench(bench)
    sim.run()
