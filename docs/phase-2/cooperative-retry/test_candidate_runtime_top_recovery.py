"""Received image -> actual RAM SHA -> START -> native fault and continuation.

One relocated layout and one invalid instruction, without injected verification,
CPU state, fault signals, recovery completion, RAM initialization or backend
errors. Sender authentication, Lazy Load and physical qualification are outside
this test; the fixture supplies trusted controller metadata and maintenance.
"""
import hashlib
import struct
from time import monotonic

import pytest
from amaranth.sim import Simulator

from hardware.boot_rom import encode_turing
from hardware.hw_types import BootState, FaultType, TuringOpcode
from hardware.integrity32 import integrity32
from hardware.test_wukong_upload_fsm import _install_amaranth_elaboration_caches
from candidate_test_support import module
from test_candidate_admission import header, send
from test_candidate_runtime_core_boot import _runtime_core_image


def test_received_image_recovers_retained_boot_continuation():
    started_at = monotonic()

    def stage(message):
        print(f"[runtime-recovery {monotonic() - started_at:.2f}s] {message}", flush=True)

    (words, root, thread, ns_base, boot_base, boot_words,
     nv, tv, ev, ns_auth, thread_auth, entry_base, egt) = _runtime_core_image("relocated_32k")
    source_base, source_code, source_words = 0x14000, 0x1d000, 256
    sv, cv, dv = 37, 91, 55
    source_gt, source_egt = 0x02000004 | sv << 16, 0x4a000015 | cv << 16
    source_auth = sv << 21 | (source_words - 1)
    caps, source_caps = boot_words - 12, source_words - 12
    data_base = 0x12000

    def descriptor(slot, base, authority):
        i = ns_base // 4 + slot * 4
        words[i:i + 4] = [base // 4, authority, integrity32(base // 4, authority), 0]

    # Same saved native program as the passing bridge-level recovery case.
    descriptor(4, source_base, source_auth)
    descriptor(21, source_code, cv << 21 | 255)
    descriptor(7, data_base, dv << 21 | 63)
    words[entry_base // 4:entry_base // 4 + 6] = [
        (31 << 27) | (2 << 23) | (5 << 10) | 2, 2,
        0x070b0010, 0x27008000,
        encode_turing(TuringOpcode.IADD, dr_dst=7, dr_src=0, imm=91),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[entry_base // 4 + 254:entry_base // 4 + 256] = [egt, source_gt]
    s = source_base // 4
    words[s] = (31 << 27) | (2 << 23) | (32 << 10) | 0x20c
    words[s + 17] = 0x1000 | (source_caps - 3)
    words[s + source_caps - 2:s + source_caps + 1] = [
        source_egt, 0x1000 | (source_caps - 1), source_egt]
    source_instruction = 0xf7000000
    words[source_code // 4:source_code // 4 + 2] = [
        (31 << 27) | (2 << 23) | (1 << 10) | 1, source_instruction]
    words[source_code // 4 + 255] = source_egt
    words[data_base // 4] = 0x89abcdef
    original = tuple(words)
    image = struct.pack("<32768I", *words)
    digest = hashlib.sha256(image).digest()
    expected_digest = int.from_bytes(digest, "big")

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
        await send(ctx, tr, header(1, 0, len(image)))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(ctl.epoch) == 1
        ctx.set(a.boot_namespace, 0)
        ctx.set(a.boot_thread_gt, 0)
        await send(ctx, tr, digest)
        await send(ctx, tr, image)
        stage("Image bytes received")
        assert ctx.get(ctl.words_received) == 32768
        assert ctx.get(bridge.held) and not ctx.get(metadata.valid)
        assert not ctx.get(a.admitted_epoch) and not ctx.get(core.retire_valid)
        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(bridge.held)
        await send(ctx, tr, header(2, 1))
        stage("FINISH sent; verifying RAM hash and runtime binding")
        saw_metadata = False
        for _ in range(210000):
            if ctx.get(ctl.state) != ctl.VERIFYING:
                break
            saw_metadata |= bool(ctx.get(metadata.busy))
            assert ctx.get(bridge.held) and not ctx.get(bridge.start)
            assert not ctx.get(core.retire_valid)
            await ctx.tick()
        else:
            pytest.fail("Received recovery image validation timed out")
        assert saw_metadata and ctx.get(ctl.state) == ctl.READY
        assert ctx.get(a.sha.digest) == expected_digest
        assert ctx.get(a.admitted_digest) == expected_digest
        assert ctx.get(a.admitted_epoch) == 1
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        assert ctx.get(metadata.bound_namespace) == root
        assert ctx.get(metadata.bound_thread) == thread
        stage("RAM hash and runtime binding accepted")
        for _ in range(5):
            assert ctx.get(bridge.held) and not ctx.get(d.start_pending)
            assert ctx.get(core.boot_state) == BootState.IDLE
            assert not ctx.get(core.retire_valid)
            await ctx.tick()
        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.RUNNING and not ctx.get(bridge.held)
        assert ctx.get(d.start_pending) and ctx.get(bridge.start)
        stage("Separate START accepted")

        commits, retired, starts = [], [], []
        fault_seen, recovery_done = False, False
        start_index, source_namespace = None, None
        frame_addresses, frozen_words = (), {}
        namespace_word1 = ns_base + 4 * 16 + 4

        async def tick():
            assert ctx.get(ctl.state) == ctl.RUNNING and ctx.get(ctl.epoch) == 1
            assert ctx.get(a.admitted_epoch) == 1 and ctx.get(metadata.valid)
            assert ctx.get(metadata.bound_epoch) == 1
            assert not ctx.get(bridge.held)
            assert not ctx.get(bridge.protocol_error) and not ctx.get(bridge.unsupported_mmio)
            assert not ctx.get(core.fault_catastrophic)
            assert not ctx.get(core.ns_wr_en) and not ctx.get(core.clist_wr_en)
            if ctx.get(core.runtime_boot_start):
                starts.append(ctx.get(d.start_epoch))
            if ctx.get(mem.commit):
                assert ctx.get(mem.commit_source) == 2
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                if address == namespace_word1:
                    # Legitimate LOAD G-bit writeback, not a blanket Namespace allowance.
                    assert not fault_seen and value == source_auth
                else:
                    assert (boot_base <= address < boot_base + boot_words * 4 or
                            source_base <= address < source_base + source_words * 4)
                commits.append((address, value))
            if fault_seen:
                assert ctx.get(core.boot_state) == BootState.COMPLETE
                assert not ctx.get(core.boot_marker_available)
            await ctx.tick()

        for cycle in range(6000):
            if ctx.get(core.retire_valid):
                pc = ctx.get(core.retire_nia)
                if ctx.get(core.retire_fault_valid):
                    assert not fault_seen, (cycle, pc, retired)
                    assert pc == source_code + 4
                    assert ctx.get(core.fault) == FaultType.INVALID_OP
                    assert ctx.get(core.active_thread_base) == source_base
                    assert ctx.get(core.active_thread_slot) == 4
                    assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
                        source_gt, source_base, source_auth]
                    assert [ctx.get(w) for w in core.debug_cr_words[15]] == [
                        0x1a000001 | nv << 16, ns_base, ns_auth]
                    source_namespace = ctx.get(core.debug_cr_words[15][0])
                    fault_seen, start_index = True, len(commits)
                    frozen_words = dict(commits)
                    sto = frozen_words[boot_base + 68] & 0xfff
                    frame_addresses = (
                        boot_base + (sto + 1) * 4, boot_base + (sto + 2) * 4,
                        boot_base + caps * 4)
                    assert (frozen_words[frame_addresses[1]] >> 13) & 0x7fff == 3
                    stage("Native invalid instruction faulted in the second Thread")
                else:
                    assert pc != source_code + 4, "Faulting instruction retired as success"
                    retired.append(pc)
                    if pc == entry_base + 16:
                        assert fault_seen and recovery_done
                        for startup_pc in (4, 8, entry_base + 8, entry_base + 12):
                            assert retired.count(startup_pc) == 1, retired
                        assert ctx.get(core.active_thread_base) == boot_base
                        assert [ctx.get(w) for w in core.debug_cr_words[12]] == [
                            thread & 0xffffffff, boot_base, thread_auth]
                        assert ctx.get(core.debug_dr_words[1]) == FaultType.INVALID_OP
                        assert ctx.get(core.debug_dr_words[2]) == source_code + 4
                        assert ctx.get(core.debug_dr_words[3]) == 1
                        assert ctx.get(core.debug_dr_words[4]) == source_instruction
                        assert ctx.get(core.debug_dr_words[5]) == 0
                        assert ctx.get(core.debug_cr_words[1][0]) == source_gt
                        assert ctx.get(core.debug_cr_words[2][0]) == source_namespace
                        await tick()
                        assert ctx.get(core.debug_dr_words[7]) == 91
                        stage("Retained Boot continuation committed native IADD")
                        break
            if ctx.get(core.fault_entry_done):
                assert fault_seen and not recovery_done
                assert ctx.get(core.imem_addr) == entry_base + 16
                recovery_done = True
                stage("Native recovery completed at the retained continuation")
            await tick()
        else:
            pytest.fail(("Complete-top native recovery timed out", retired,
                         ctx.get(core.nia), ctx.get(core.fault)))

        assert starts == [1] and not ctx.get(d.start_pending)
        recovery = commits[start_index:]
        assert recovery[:2] == [
            (boot_base + (caps + 1) * 4, source_gt),
            (boot_base + (caps + 2) * 4, source_namespace)]
        assert not any(address in frame_addresses for address, _ in recovery)
        assert any(source_base <= address < source_base + source_words * 4
                   for address, _ in recovery)
        expected = dict(commits)
        locations = set(frame_addresses)
        locations.update(range(ns_base + 4 * 16, ns_base + 5 * 16, 4))
        locations.update(address for address, _ in recovery)
        locations.add(data_base)
        commit_count = len(commits)
        for address in sorted(locations):
            ctx.set(a.probe.read, 1)
            ctx.set(a.probe.address, address)
            assert ctx.get(a.probe.ready)
            await tick()
            assert ctx.get(a.probe.rvalid) and not ctx.get(a.probe.rerror)
            value = ctx.get(a.probe.rdata)
            assert value == expected.get(address, original[address // 4])
            if address in frame_addresses:
                assert value == frozen_words.get(address, original[address // 4])
        ctx.set(a.probe.read, 0)
        assert len(commits) == commit_count and starts == [1]
        assert ctx.get(a.admitted_digest) == expected_digest
        stage("Diagnostic stores and unchanged saved frame verified in actual RAM")

    stage("Installing established elaboration caches")
    _install_amaranth_elaboration_caches()
    stage("Preparing simulator")
    sim = Simulator(d)
    stage("Simulator prepared")
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    stage("Simulation completed")
