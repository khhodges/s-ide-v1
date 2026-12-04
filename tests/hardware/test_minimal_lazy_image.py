"""Exact minimal software image through the unchanged production runtime.

No physical device, serial port, server import, RTL modification or bitstream
build. Preloaded mode is a diagnostic precondition; wire mode exercises the
actual framed install/READY/separate START path as well.
"""
import hashlib
import json
import struct
from pathlib import Path

import pytest
from amaranth.sim import Simulator

from scripts.prepare_minimal_lazy_image import (
    NS_WORDS, SLOTS, TARGET_BASE, build, write_bundle,
)
from hardware.direct_receive_protocol import frame as direct_frame
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.integrity32 import integrity32
from hardware.hw_types import ChurchOpcode
from hardware.wukong_top import ChurchWukongXC7A100T
from shared.genesis_framing import Frame, encode
from shared.genesis_image import frame, image_metadata
from shared.minimal_lazy_uart import PAYLOAD_SHA256


@pytest.fixture(scope="module", params=["original", "changed"])
def candidate(request):
    return build(payload_revision=request.param)


def test_exact_minimal_image_has_disjoint_compact_residents_and_absent_payload(candidate):
    raw, payload, report = candidate
    assert len(raw) == 131072 and len(payload) == 256
    assert report["artifactSha256"] == hashlib.sha256(raw).hexdigest()
    assert report["payloadSha256"] == hashlib.sha256(payload).hexdigest()
    assert report["fixedAssignment"]["payloadWords"] == len(payload) // 4
    assert report["fixedAssignment"]["payloadSha256"] == report["payloadSha256"]
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    assert metadata["metadata_bytes"].hex() == report["metadataHex"]
    assert not any(raw[TARGET_BASE:TARGET_BASE + len(payload)])
    regions = report["regions"]
    assert all(a["endWord"] <= b["startWord"] for a, b in zip(regions, regions[1:]))
    words = struct.unpack("<32768I", raw)
    for ns_base in (0, NS_WORDS):
        assert words[ns_base + 1] == 0x4e534832
        assert words[ns_base + 3] == NS_WORDS - SLOTS * 4
    # The target is an identity-bearing absent assignment, not a resident body.
    target = NS_WORDS - 6 * 4
    assert struct.pack("<4I", *words[target:target + 4]).rstrip(b"\0") == b"test.Installed"
    system = words[NS_WORDS - 8 * 4]
    count = 1 << (((words[system] >> 23) & 15) + 6)
    assert words[system] & 255 == 6
    assert words[system + count - 6 + 2] == 0, "SYSTEM must not receive M-control authority"
    assert report["authority"]["mControlHolder"] == "ide.SecurityRegulator"
    assert report["installationAllowed"] is report["activationAllowed"] is False


def test_bundle_never_overwrites_existing_candidate(tmp_path, candidate):
    folder = tmp_path / "candidate"
    report = write_bundle(folder, build_candidate=lambda: candidate)
    original = (folder / "image.bin").read_bytes()
    assert hashlib.sha256(original).hexdigest() == report["artifactSha256"]
    assert set(report["sourceHashes"]) == {"system", "sr", "peer", "payload"}
    with pytest.raises(ValueError, match="immutable"):
        write_bundle(folder)
    assert (folder / "image.bin").read_bytes() == original
    assert set(candidate[2]["sources"]) == {"system", "sr", "peer", "payload"}


def test_base_profiles_preserve_original_and_change_only_software():
    original, first, first_report = build()
    changed, second, second_report = build(payload_revision="changed")
    assert hashlib.sha256(original).hexdigest() == (
        "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0")
    assert hashlib.sha256(first).hexdigest() == PAYLOAD_SHA256
    assert original != changed and first != second
    assert first_report["payloadRevision"] == "original"
    assert second_report["payloadRevision"] == "changed"
    assert first_report["success"]["payloadResult"] == 77
    assert second_report["success"]["payloadResult"] == 78
    for key in ("regions", "authority", "namespaceIdentity", "target"):
        assert first_report[key] == second_report[key]
    # The assignment changes in native source, not an FPGA elaboration input.
    for name in ("system", "sr", "payload"):
        assert first_report["sources"][name] != second_report["sources"][name]
    assert first_report["sources"]["peer"] == second_report["sources"]["peer"]
    with pytest.raises(ValueError, match="Unknown fixed payload revision"):
        build(payload_revision="latest")


def test_retained_changed_bundle_rebuilds_exactly(tmp_path):
    retained = Path(__file__).resolve().parents[2] / "diagnostics/minimal-lazy-changed"
    rebuilt = tmp_path / "changed"
    report = write_bundle(rebuilt, build_candidate=lambda: build(payload_revision="changed"))
    for name in ("image.bin", "test.Installed.le.bin", "test.Installed.drx1",
                 "candidate.json", "system.cloomc", "sr.cloomc", "peer.cloomc",
                 "payload.cloomc"):
        assert (retained / name).read_bytes() == (rebuilt / name).read_bytes()
    assert json.loads((retained / "candidate.json").read_text()) == report


@pytest.mark.parametrize("admission", ["preloaded", "wire"])
def test_minimal_image_native_lazy_install_call_and_return(candidate, admission):
    run_native_lazy_trial(candidate, admission)


def run_native_lazy_trial(candidate, admission, *, uart_records=None):
    """Shared offline runner; UART mode also waits for complete native records."""
    raw, payload, report = candidate
    expected_result = report["success"]["payloadResult"]
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    if admission == "preloaded":
        top = PreloadedNative(raw)
    else:
        kwargs, _ = build_inputs(GENESIS_NAME)
        kwargs.update(sim_mode=True, sim_genesis_bytes=True, clk_freq=1000,
                      baud=1, clock_mode="direct")
        top = ChurchWukongXC7A100T(**kwargs)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime, rx = top.model_runtime, top.sim_genesis_rx
    admission_top, bridge, core = runtime.admission, runtime.bridge, runtime.core
    ctl, receiver = admission_top.control, runtime.direct.ingress.receiver
    window, memory = receiver.window, admission_top.memory
    descriptor_at = (NS_WORDS - 24) * 4

    async def bench(ctx):
        publications, retired_target, target_returns = [], [], []
        if uart_records is not None:
            from shared.genesis_framing import Decoder, Kind
            from shared.minimal_lazy_uart import MilestoneParser, StreamContext
            decoder = Decoder()
            context = StreamContext("model-board", "model-session",
                                    hashlib.sha256(raw).hexdigest(), 1)
            parser = MilestoneParser(
                report["runTag"], report["namespaceIdentity"], context,
                payload_sha256=report["payloadSha256"])
            output = []
            tx = top.serial if admission == "preloaded" else top.sim_genesis_tx
            tx_start = tx.tx_start if admission == "preloaded" else tx.start
            tx_data = tx.tx_data if admission == "preloaded" else tx.data

        def observe():
            assert not ctx.get(core.fault_valid), (
                f"native fault {ctx.get(core.fault)} at {ctx.get(core.imem_addr):#x}; "
                f"status={ctx.get(core.debug_dr_words[1])}, "
                f"role={ctx.get(runtime.receiver_origin.service):#x}")
            if ctx.get(memory.commit) and ctx.get(ctl.state) == ctl.RUNNING:
                address, value = ctx.get(memory.commit_address), ctx.get(memory.commit_data)
                if descriptor_at <= address < descriptor_at + 16:
                    if publications and address in (descriptor_at + 4, descriptor_at + 12):
                        return  # Existing Inform resolution updates authority/cache.
                    assert ctx.get(runtime.receiver_origin.is_sr), (
                        "Only native SR may publish the target descriptor")
                    if address == descriptor_at + 8 and value:
                        assert ctx.get(receiver.inspection_held) and ctx.get(window.drained)
                        assert value == integrity32(TARGET_BASE // 4, (len(payload)//4 - 1) | 7 << 21)
                        publications.append(value)
            if (ctx.get(core.retire_valid) and
                    TARGET_BASE <= ctx.get(core.retire_nia) < TARGET_BASE + len(payload)):
                assert publications and not ctx.get(window.owned)
                assert not ctx.get(receiver.inspection_held)
                retired_target.append(ctx.get(core.retire_nia))
                if ctx.get(core.retire_instr) >> 27 == ChurchOpcode.RETURN:
                    target_returns.append(ctx.get(core.retire_nia))
            if uart_records is not None and ctx.get(tx_start):
                for decoded in decoder.feed(bytes([ctx.get(tx_data)])):
                    if decoded.kind != Kind.APPLICATION:
                        continue  # Validated installer replies, not app evidence.
                    text = decoded.body.decode("ascii")
                    output.append(text)
                    stages = parser.feed(text, context=context, sequence=len(output))
                    for stage in stages:
                        if stage == "ARMED":
                            assert ctx.get(window.owned) and not publications
                            assert not retired_target and not ctx.get(receiver.verified)
                        elif stage == "RECEIPT":
                            assert ctx.get(receiver.verified) and ctx.get(window.owned)
                            assert not publications and not retired_target
                        elif stage == "RELEASED":
                            assert len(publications) == 1 and not retired_target
                            assert not ctx.get(window.owned)
                            assert not ctx.get(receiver.inspection_held)
                        elif stage == "DONE":
                            assert target_returns and ctx.get(core.debug_dr_words[15]) == 99
                            assert ctx.get(core.debug_dr_words[1]) == 0
                            assert ctx.get(core.debug_dr_words[2]) == expected_result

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
            md = admission_top.metadata
            ctx.set(md.held, 1)
            ctx.set(md.image_verified, 1)  # Explicit diagnostic precondition only.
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
            for _ in range(220000):
                if ctx.get(ctl.state) not in (ctl.LOADING, ctl.VERIFYING):
                    break
                await tick()
            assert ctx.get(ctl.state) == ctl.READY
            assert ctx.get(bridge.held) and not ctx.get(core.retire_valid)
            # Byte-level acceleration removes the real UART round-trip delay.
            # Wait for the actual independent metadata/role binding, not an
            # arbitrary sleep or a fabricated admission signal.
            for _ in range(500):
                if ctx.get(admission_top.metadata.valid):
                    break
                await tick()
            assert ctx.get(admission_top.metadata.valid)
            assert not ctx.get(admission_top.metadata.fault)
            assert ctx.get(admission_top.metadata.bound_system) == metadata["runtime_system_view"]
            assert ctx.get(admission_top.metadata.bound_sr) == metadata["runtime_sr_view"]
            await tick(100)  # Existing serial reply drain before next command.
            print("minimal image: full framed upload reached READY without execution", flush=True)
            ctx.set(bridge.execution_clock_enabled, 1)
            await send(encode(Frame.command(3, frame(3, 1))))
            await tick(100)
        assert ctx.get(ctl.state) == ctl.RUNNING
        for _ in range(30000):
            if (parser.armed if uart_records is not None else ctx.get(window.owned)):
                break
            await tick()
        else:
            pytest.fail(f"Native receiver not armed at {ctx.get(core.imem_addr):#x}")
        assert ctx.get(window.frozen_base) == TARGET_BASE
        assert ctx.get(window.frozen_words) == len(payload) // 4
        assert ctx.get(window.frozen_expected_digest) == int.from_bytes(hashlib.sha256(payload).digest(), "big")
        print("minimal image: native controller armed the absent target", flush=True)
        packet = direct_frame(
            namespace=int(metadata["boot_namespace"], 16), slot=5, session=9,
            request=4, ticket=1, payload=payload)
        wire = encode(Frame.lazy(4, 1, packet))
        await send(wire[:-1], gap=16)
        await tick(800)
        assert not publications and not retired_target
        assert not ctx.get(receiver.verified)
        if uart_records is not None:
            assert parser.stages == ("ARMED",), "Partial Lazy frame cannot produce RECEIPT"
        await send(wire[-1:])
        for _ in range(100000):
            if (ctx.get(core.debug_dr_words[15]) == 99 and
                    (uart_records is None or parser.done)):
                assert ctx.get(core.debug_dr_words[1]) == 0
                assert ctx.get(core.debug_dr_words[2]) == expected_result
                assert len(publications) == 1 and retired_target
                assert target_returns
                assert not ctx.get(window.owned) and not ctx.get(receiver.inspection_held)
                assert not ctx.get(runtime.direct.memory_error)
                assert not ctx.get(bridge.protocol_error)
                if uart_records is not None:
                    assert "".join(output) == "".join(uart_records)
                    parser.finish()
                    decoder.finish()
                    # Completion is retained after every DONE byte, not merely
                    # observed transiently before the logger finishes.
                    for _ in range(300):
                        await tick()
                        assert ctx.get(core.debug_dr_words[15]) == 99
                        assert ctx.get(core.debug_dr_words[1]) == 0
                        assert ctx.get(core.debug_dr_words[2]) == expected_result
                print("minimal image: native SR published; payload ran and returned successfully", flush=True)
                return
            await tick()
        pytest.fail(f"No native completion at {ctx.get(core.imem_addr):#x}")

    sim.add_testbench(bench)
    sim.run()
