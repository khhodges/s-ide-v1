"""One received image through real RAM SHA, admitted START and native CALL.

No injected hash/metadata success, register writes, PCs or activation pulses.
The fixture supplies the existing maintenance precondition and controller
metadata. This is not sender authentication, Lazy Load or board qualification.
"""
import hashlib
import struct
from time import monotonic

import pytest
from amaranth.sim import Simulator

from hardware.boot_rom import encode_turing
from hardware.hw_types import BootState, TuringOpcode
from hardware.test_wukong_upload_fsm import _install_amaranth_elaboration_caches
from candidate_test_support import module
from test_candidate_admission import header, send
from test_candidate_runtime_core_boot import _runtime_core_image


def test_received_image_starts_native_core_then_replacement_stays_stopped():
    started_at = monotonic()

    def stage(message):
        print(f"[runtime-top {monotonic() - started_at:.2f}s] {message}", flush=True)

    (words, root, thread, ns_base, thread_base, thread_words,
     nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image("relocated_32k")
    body = encode_turing(TuringOpcode.IADD, dr_dst=2, dr_src=0, imm=37)
    words[entry_base // 4:entry_base // 4 + 4] = [
        (31 << 27) | (2 << 23) | (3 << 10) | 1,
        2, body, encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[entry_base // 4 + 255] = egt
    data = struct.pack("<32768I", *words)
    digest = hashlib.sha256(data).digest()
    stage("Constructing runtime top")
    d = module("candidate_core").CandidateRuntimeCoreTop(clock_hz=100)
    a, bridge, core = d.admission, d.bridge, d.core
    mem, ctl, tr, metadata = a.memory, a.control, a.transport, a.metadata

    async def bench(ctx):
        stage("Beginning actual image reception")
        ctx.set(tr.maintenance, 1)
        ctx.set(a.boot_namespace, root)
        ctx.set(a.boot_thread_gt, thread & 0xffffffff)
        assert not a.trusted_words and bridge.binding is None
        assert ctx.get(bridge.held) and not ctx.get(bridge.start)
        await send(ctx, tr, header(1, 0, len(data)))
        assert ctx.get(ctl.state) == ctl.LOADING
        ctx.set(a.boot_namespace, 0)
        ctx.set(a.boot_thread_gt, 0)
        await send(ctx, tr, digest)
        await send(ctx, tr, data)
        stage("Image bytes received")
        assert ctx.get(ctl.words_received) == 32768
        assert not ctx.get(metadata.valid) and not ctx.get(a.admitted_epoch)
        assert ctx.get(bridge.held)
        assert ctx.get(core.boot_state) == BootState.IDLE
        assert not ctx.get(core.retire_valid)
        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(bridge.held)
        await send(ctx, tr, header(2, 1))
        stage("FINISH sent; verifying RAM hash and runtime binding")
        saw_metadata = False
        for _ in range(210000):
            if ctx.get(ctl.state) != ctl.VERIFYING:
                break
            saw_metadata |= bool(ctx.get(metadata.busy))
            assert ctx.get(bridge.held)
            assert not ctx.get(bridge.start)
            assert not ctx.get(core.retire_valid)
            await ctx.tick()
        else:
            pytest.fail("Complete-top receive/hash/binding validation timed out")
        assert saw_metadata
        assert ctx.get(ctl.state) == ctl.READY
        assert ctx.get(a.sha.digest) == int.from_bytes(digest, "big")
        assert ctx.get(a.admitted_digest) == int.from_bytes(digest, "big")
        assert ctx.get(a.admitted_epoch) == 1
        assert ctx.get(metadata.valid)
        assert ctx.get(metadata.bound_namespace) == root
        assert ctx.get(metadata.bound_thread) == thread
        stage("RAM hash and runtime binding accepted")
        for _ in range(5):
            assert ctx.get(bridge.held) and not ctx.get(d.start_pending)
            assert not ctx.get(core.retire_valid)
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not ctx.get(mem.cpu_enabled)
            await ctx.tick()

        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.RUNNING
        assert not ctx.get(bridge.held)
        assert ctx.get(d.start_pending) and ctx.get(d.start_epoch) == 1
        assert ctx.get(bridge.start)
        stage("Separate START accepted; awaiting native startup")
        retired, commits = [], []
        start_edges = 0
        caps = thread_words - 12
        allowed_writes = [
            thread_base + (caps - 2) * 4,
            thread_base + (caps - 1) * 4,
            thread_base + 68,
        ]

        async def tick():
            nonlocal start_edges
            start_edges += bool(ctx.get(core.runtime_boot_start))
            assert not ctx.get(bridge.protocol_error)
            assert not ctx.get(bridge.unsupported_mmio)
            assert not ctx.get(core.fault_valid), (ctx.get(core.nia), ctx.get(core.fault))
            assert not ctx.get(core.fault_catastrophic)
            assert not ctx.get(core.ns_wr_en) and not ctx.get(core.clist_wr_en)
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                event = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                assert event[0] == allowed_writes[len(commits)]
                commits.append(event)
            await ctx.tick()

        for _ in range(1600):
            if ctx.get(core.retire_valid):
                assert not ctx.get(core.retire_fault_valid)
                retired.append(ctx.get(core.retire_nia))
                if retired[-1] == entry_base + 8:
                    assert retired == [4, 8, entry_base + 8]
                    assert ctx.get(core.boot_complete)
                    await tick()  # Commit the native IADD before reading DR2.
                    assert ctx.get(core.debug_dr_words[2]) == 37
                    stage("Native IADD committed")
                    break
            await tick()
        else:
            pytest.fail(("Complete-top native startup timed out", retired,
                         ctx.get(core.nia), ctx.get(core.boot_state)))
        assert start_edges == 1 and not ctx.get(d.start_pending)
        assert [address for address, _ in commits] == allowed_writes
        assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
            thread & 0xffffffff, thread_base, thread_auth]
        assert [ctx.get(w) for w in core.debug_cr_words[15]] == [
            0x1a000001 | nv << 16, ns_base, ns_auth]
        assert ctx.get(core.active_thread_base) == thread_base
        assert ctx.get(core.active_thread_owned)
        assert not ctx.get(core.boot_marker_available)
        # The native program now branches to itself without additional writes.
        for address, value in commits:
            ctx.set(a.probe.address, address)
            ctx.set(a.probe.read, 1)
            await tick()
            assert ctx.get(a.probe.rvalid) and not ctx.get(a.probe.rerror)
            assert ctx.get(a.probe.rdata) == value
        ctx.set(a.probe.read, 0)
        assert start_edges == 1

        # One BEGIN, no second image transfer: old bytes do not authorize
        # execution after their epoch/binding has been revoked.
        await send(ctx, tr, header(1, 1, len(data)))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(ctl.epoch) == 2
        assert ctx.get(bridge.held)
        assert not ctx.get(metadata.valid)
        assert not ctx.get(a.admitted_epoch) and not ctx.get(a.admitted_digest)
        assert not ctx.get(d.start_pending) and not ctx.get(bridge.start)
        ctx.set(tr.error, 1)
        await ctx.tick()
        ctx.set(tr.error, 0)
        await ctx.tick()
        assert ctx.get(ctl.state) == ctl.FAILED
        await send(ctx, tr, header(3, 2))
        for _ in range(5):
            assert ctx.get(bridge.held)
            assert not ctx.get(metadata.valid)
            assert not ctx.get(d.start_pending) and not ctx.get(bridge.start)
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not ctx.get(core.retire_valid)
            assert not ctx.get(mem.cpu_enabled)
            assert not ctx.get(mem.fetch.read)
            assert not ctx.get(mem.data.read) and not ctx.get(mem.data.write)
            await ctx.tick()
        stage("Interrupted replacement stayed stopped")

    stage("Installing established elaboration caches")
    _install_amaranth_elaboration_caches()
    stage("Preparing simulator")
    sim = Simulator(d)
    stage("Simulator prepared")
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    stage("Simulation completed")
