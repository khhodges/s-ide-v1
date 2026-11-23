"""Production profile proof, using decoded UART bytes rather than bit timing."""
import hashlib
import struct

from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing, make_gt
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_runtime import runtime_module
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.hw_types import (
    ChurchOpcode, GT_TYPE_INFORM, M_BIT_PORT, PERM_MASK_R, TuringOpcode,
)
from hardware.integrity32 import integrity32
from hardware.wukong_top import ChurchWukongXC7A100T
from shared.genesis_image import frame, image_metadata
from shared.genesis_framing import Frame, encode
from shared.namespace_header import encode_namespace_header


def image(value=37, version=7, thread_words=256, *,
          namespace_base=0, namespace_words=32768, m_control_probe=False):
    words = [0] * 32768
    base = namespace_base // 4
    slots, thread_at, entry_at = 256, base + 16, base + 4096
    words[base:base + 16] = encode_namespace_header(
        namespace_base, namespace_words, slots, entry_at * 4)
    root_auth = version << 21 | (slots * 4 - 1)
    thread_auth = (version + 4) << 21 | (thread_words - 1)
    egt = 0x4a000006 | (version + 16) << 16
    for slot, location, authority in (
            (0, base, root_auth), (1, thread_at, thread_auth),
            (6, entry_at, (version + 16) << 21 | 255),
            (9, entry_at + 512, (version + 17) << 21 | 63)):
        at = base + namespace_words - (slot + 1) * 4
        words[at:at + 4] = [
            location, authority, integrity32(location, authority), 0]
    caps = thread_words - 12
    words[thread_at] = (
        31 << 27 | (thread_words.bit_length() - 7) << 23 |
        32 << 10 | 0x20c)
    words[thread_at + 17] = 0xa << 28 | 0x1000 | (caps - 3)
    words[thread_at + caps - 2:thread_at + caps + 2] = [
        egt, 0x1000 | 0x7fff << 13 | (caps - 1),
        egt, 0x02000001 | (version + 4) << 16]
    words[entry_at:entry_at + 4] = [
        31 << 27 | 2 << 23 | 3 << 10 | 1, 2,
        encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=value),
        encode_turing(TuringOpcode.BRANCH, imm=-1)]
    words[entry_at + 255] = egt
    words[entry_at + 512:entry_at + 514] = [
        31 << 27 | 1 << 23 | 1 << 10, encode_turing(TuringOpcode.BRANCH, imm=-1)]
    if m_control_probe:
        # A normal capability LOAD and native DREAD must exercise the core's
        # M-object gate, not merely observe the origin matcher's output.
        authority = 5 << 21
        descriptor = base + namespace_words - 14 * 4
        words[descriptor:descriptor + 4] = [
            M_BIT_PORT, authority, integrity32(M_BIT_PORT, authority), 0]
        body = [
            2,
            encode_turing(TuringOpcode.IADD, dr_dst=4, dr_src=0, imm=83),
            encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4),
            encode_turing(TuringOpcode.DREAD, dr_dst=4, dr_src=3),
            encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=value),
            encode_turing(TuringOpcode.BRANCH, imm=-1),
        ]
        words[entry_at] = 31 << 27 | 2 << 23 | len(body) << 10 | 2
        words[entry_at + 1:entry_at + 1 + len(body)] = body
        words[entry_at + 254:entry_at + 256] = [
            egt, make_gt(GT_TYPE_INFORM, PERM_MASK_R, 13, 5)]
    return struct.pack("<32768I", *words)


def test_actual_production_top_accepts_two_images_and_rejects_bad_replacement():
    kwargs, _ = build_inputs(GENESIS_NAME)
    kwargs.update(sim_mode=True, sim_genesis_bytes=True, clk_freq=100, baud=1,
                  clock_mode="direct")
    top = ChurchWukongXC7A100T(**kwargs)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime = top.model_runtime
    a, bridge, core = runtime.admission, runtime.bridge, runtime.core
    ctl, tr, rx = a.control, a.transport, top.sim_genesis_rx

    async def bench(ctx):
        request_id = 0

        async def send(data):
            for byte in data:
                ctx.set(rx.data, byte)
                ctx.set(rx.valid, 1)
                await ctx.tick()
            ctx.set(rx.valid, 0)
            await ctx.tick()

        async def command(op, epoch):
            nonlocal request_id
            request_id += 1
            await send(encode(Frame.command(request_id, frame(op, epoch))))
            # Bounded header replay, reply snapshot and byte-level serialization.
            await ctx.tick().repeat(100)

        async def installed(raw, epoch, corrupt=False, *, namespace_base=0,
                            system_slot=6, sr_slot=9):
            nonlocal request_id
            metadata = image_metadata(raw, namespace_base=namespace_base,
                                      system_slot=system_slot, sr_slot=sr_slot)
            # Let the running core observe replacement/reset first. Clock
            # pausing is a simulation speedup only once the core is held.
            request_id += 1
            digest = hashlib.sha256(raw).digest()
            encoded = encode(Frame.command(
                request_id, frame(1, epoch - 1, len(raw)) +
                metadata["metadata_bytes"] +
                (digest if not corrupt else bytes(32)) + raw))
            # This fixture's small request IDs/epochs and fixed size do not
            # escape the 22 content-prefix bytes. Only UART inter-byte timing
            # is accelerated; leave the prefix replay handoff its 16 clocks.
            assert len(encode(Frame.command(request_id, frame(0, 0)))) == 24
            await send(encoded[:23])
            await ctx.tick().repeat(20)
            assert ctx.get(bridge.held) and ctx.get(ctl.state) == ctl.LOADING
            ctx.set(bridge.execution_clock_enabled, 0)
            print(f"Genesis epoch {epoch}: replacement accepted; core held", flush=True)
            await send(encoded[23:])
            await ctx.tick().repeat(100)
            assert ctx.get(ctl.words_received) == 32768
            assert not ctx.get(a.metadata.valid)
            await command(2, epoch)
            for _ in range(220000):
                assert ctx.get(bridge.held) and not ctx.get(core.retire_valid)
                if ctx.get(ctl.state) != ctl.VERIFYING:
                    break
                await ctx.tick()
            else:
                raise AssertionError("Production RAM verification did not finish")
            if corrupt:
                assert ctx.get(ctl.state) == ctl.FAILED
                assert not ctx.get(a.metadata.valid)
                print(f"Genesis epoch {epoch}: bad digest rejected", flush=True)
                return
            assert ctx.get(ctl.state) == ctl.READY
            assert ctx.get(a.admitted_digest) == int.from_bytes(digest, "big")
            assert ctx.get(a.metadata.bound_namespace) == int(
                metadata["boot_namespace"], 16)
            assert ctx.get(a.metadata.bound_system) == metadata["runtime_system_view"]
            assert ctx.get(a.metadata.bound_sr) == metadata["runtime_sr_view"]
            print(f"Genesis epoch {epoch}: received RAM hash and V2 binding verified", flush=True)
            # A physical host waits for the matched FINISH reply before opening
            # another command. Let this accelerated fixture drain that reply.
            await ctx.tick().repeat(100)
            assert ctx.get(runtime.receiver_origin.configured)
            # STATUS must not abort a READY image and may use an unknown epoch.
            await command(0, 0)
            assert ctx.get(ctl.state) == ctl.READY
            ctx.set(bridge.execution_clock_enabled, 1)
            await ctx.tick().repeat(2)
            assert ctx.get(bridge.held)
            assert not ctx.get(core.retire_valid)
            # A stale START aborts READY under the existing fail-closed
            # protocol; it is not an ignorable probe before a valid START.
            await command(3, epoch)
            assert ctx.get(ctl.state) == ctl.RUNNING

        for epoch, value, version, size, base in (
                (1, 37, 7, 256, 0), (2, 81, 19, 512, 65536)):
            # Both independently sized Namespaces coexist in each image, with
            # a 32 KiB gap available for independent objects. Select each root
            # through controller metadata, not a fixed-half hardware profile.
            raw = image(value, version, size, namespace_base=base,
                        namespace_words=16384 if base else 8192, m_control_probe=True)
            words = list(struct.unpack("<32768I", raw))
            if base:
                other = list(struct.unpack("<32768I", image(namespace_words=8192)))
                words[:8192] = other[:8192]
            else:
                other = list(struct.unpack("<32768I", image(
                    80, 18, 512, namespace_base=65536, namespace_words=16384)))
                words[16384:] = other[16384:]
            words[8192:8196] = [0xabcdef12, 0x11223344, 0x55667788, epoch]
            # The same executed slot is assigned SYSTEM in image A and SR in
            # image B. Role meaning must come from the admitted configuration,
            # not a slot number or software constant in the exported hardware.
            await installed(struct.pack("<32768I", *words), epoch, namespace_base=base,
                            system_slot=6 if epoch == 1 else 9,
                            sr_slot=9 if epoch == 1 else 6)
            m_reads = 0
            m_read_values = []
            saw_sentinel = False
            for _ in range(1800):
                assert not ctx.get(core.fault_valid), (
                    ctx.get(core.imem_addr), ctx.get(core.fault))
                assert not ctx.get(core.fault_catastrophic)
                saw_sentinel |= ctx.get(core.debug_dr_words[4]) == 83
                if (ctx.get(core.retire_valid) and
                        ctx.get(core.retire_instr) == encode_turing(
                            TuringOpcode.DREAD, dr_dst=4, dr_src=3)):
                    assert not ctx.get(core.retire_fault_valid)
                    assert ctx.get(core.debug_cr_words[3][1]) == M_BIT_PORT
                    assert ctx.get(bridge.runtime_m_control_authorized)
                    assert bool(ctx.get(runtime.receiver_origin.is_system)) == (epoch == 1)
                    assert bool(ctx.get(runtime.receiver_origin.is_sr)) == (epoch == 2)
                    m_reads += 1
                    m_read_values.append(ctx.get(core.dbg_m_bit_state))
                if ctx.get(core.debug_dr_words[2]) == value:
                    break
                await ctx.tick()
            else:
                raise AssertionError("Production core did not execute the installed image")
            assert ctx.get(a.admitted_epoch) == epoch
            assert saw_sentinel and m_reads == 1
            # CALL legitimately sets CR6.M for c-list loading. Compare the
            # actual bank word rather than assuming an all-zero post-CALL bank.
            assert ctx.get(core.debug_dr_words[4]) == m_read_values[0]
            assert ctx.get(core.debug_dr_words[4]) != 83
            assert ctx.get(bridge.runtime_m_control_authorized)
            role = "SYSTEM" if epoch == 1 else "SR"
            print(f"Genesis epoch {epoch}: native {role} M read retired; DR2={value}", flush=True)
        await installed(image(12, 31), 3, corrupt=True)
        # Negative START probes run with the execution clock enabled: a
        # fixture-paused clock must not conceal accidental reset release.
        ctx.set(bridge.execution_clock_enabled, 1)
        await ctx.tick().repeat(2)
        await command(3, 3)
        assert ctx.get(bridge.held) and not ctx.get(a.metadata.valid)
        assert not ctx.get(core.retire_valid)
        # An interrupted subsequent replacement cannot restart prior bytes.
        request_id += 1
        interrupted = encode(Frame.command(
            request_id, frame(1, 3, 131072) + bytes(56 + 131072)))
        await send(interrupted[:23])
        await ctx.tick().repeat(20)
        ctx.set(rx.error, 1)
        await ctx.tick()
        ctx.set(rx.error, 0)
        await command(3, 4)
        assert ctx.get(ctl.state) == ctl.FAILED
        assert ctx.get(bridge.held) and not ctx.get(a.metadata.valid)
        await ctx.tick().repeat(16)
        assert not ctx.get(core.retire_valid)
        print("Genesis epoch 4: interrupted replacement stayed stopped", flush=True)

    sim.add_testbench(bench)
    sim.run()
