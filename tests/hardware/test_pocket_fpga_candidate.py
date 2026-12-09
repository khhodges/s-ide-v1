"""Pocket calculator FPGA candidate checks and Genesis RTL replay.

Exercises exact saved library inputs, portable vs localized derivative
separation, capacity/compatibility checks, device-authority isolation,
Genesis bundle admission, and exact-byte Genesis RTL replay (including
Lazy DRX1 delivery of calculator.Pocket and GenesisUART Text output).
Never contacts a server, serial port, or physical board.
"""
import base64
import hashlib
import json
import struct
from pathlib import Path

import pytest
from amaranth.sim import Simulator

from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative
from hardware.integrity32 import integrity32
from scripts.prepare_pocket_fpga_candidate import (
    APPROVED_ARTIFACTS, CALLER_SLOT, DEFAULT_RUN_TAG, LUMPS_DIR, NS_WORDS,
    POCKET_SLOT, POCKET_TARGET_BASE, POCKET_TARGET_WORDS, SR_SLOT, SYSTEM_SLOT,
    build, write_bundle,
)
from server.genesis_image_install import _approved_lazy_packet
from shared.genesis_framing import Decoder, Frame, Kind, encode
from shared.genesis_image import IMAGE_BYTES, PROTOCOL, image_metadata


@pytest.fixture(scope="module")
def candidate():
    return build(DEFAULT_RUN_TAG)


def _entry(raw, slot):
    return struct.unpack_from("<4I", raw, 4 * (NS_WORDS - (slot + 1) * 4))


def test_exact_saved_inputs_and_portable_vs_localized_separation(candidate):
    raw, payload, packet, bundle, report = candidate
    assert len(raw) == IMAGE_BYTES == 131072
    assert len(payload) == POCKET_TARGET_WORDS * 4 == 32768
    assert report["hardwareChanged"] is False
    assert report["physicalOperationsPerformed"] is False
    assert report["installationAllowed"] is False
    assert report["activationAllowed"] is False

    # Verify immutable library files on disk remain untouched and match exact hashes.
    for name, spec in APPROVED_ARTIFACTS.items():
        saved = (LUMPS_DIR / spec["filename"]).read_bytes()
        assert hashlib.sha256(saved).hexdigest() == spec["binary_hash"]

    by_name = {item["name"]: item for item in report["artifactSelections"]}
    caller = by_name["example.PocketV1"]
    pocket = by_name["calculator.Pocket"]

    # Portable originals are distinct from destination-local derivatives.
    assert caller["portableBinarySha256"] != caller["localizedDerivativeSha256"]
    assert pocket["portableBinarySha256"] != pocket["localizedDerivativeSha256"]
    assert pocket["localizedDerivativeSha256"] != pocket["lazyPayloadSha256"]
    assert caller["boundCalls"] == 6 and caller["localizedTupleAccesses"] == 118
    assert pocket["boundCalls"] == 0 and pocket["localizedTupleAccesses"] == 656

    # Neither calculator artifact holds any MMIO or device authority.
    assert caller["deviceAuthority"] == "none"
    assert pocket["deviceAuthority"] == "none"
    assert "NONE" in report["outputInterface"]["displayDeviceAuthority"]

    # Verify example.PocketV1 C-list in the image has only SELF E and calculator.Pocket E.
    caller_desc = _entry(raw, CALLER_SLOT)
    caller_words = struct.unpack_from(f"<{((caller_desc[1] & 0x1FFFFF) + 1)}I", raw, caller_desc[0] * 4)
    assert (caller_words[0] & 255) == 2
    assert (caller_words[-2] & 0xFFFF) == CALLER_SLOT
    assert (caller_words[-1] & 0xFFFF) == POCKET_SLOT

    # Verify calculator.Pocket is initially absent in RAM (cw=0 valid absent header + zeroed body).
    absent_header = struct.unpack_from("<I", raw, POCKET_TARGET_BASE)[0]
    assert (absent_header >> 27) == 31 and ((absent_header >> 10) & 0x1FFF) == 0
    assert not any(raw[POCKET_TARGET_BASE + 4:POCKET_TARGET_BASE + len(payload)])


def test_capacity_genesis_metadata_and_bundle_admission(candidate, tmp_path):
    raw, payload, packet, bundle, report = candidate
    fp = report["footprint"]
    assert fp["capacityChecksPassed"] is True
    assert fp["envelopeBytes"] == 131072
    assert fp["primaryAllocatedBytes"] <= fp["primaryCapacityBytes"] == 65536
    assert fp["primaryFreeHeadroomBytes"] > 0
    assert fp["totalAllocatedBytes"] <= 131072

    heap = report["heapAllocations"]
    assert heap["threadName"] == "Boot.Thread"
    assert heap["reservedWords"] == 102
    assert heap["usableHeapWords"] == 962
    assert heap["freeHeapWords"] == 860

    # Genesis image metadata & server DRX1 packet admission checks.
    metadata = image_metadata(raw, namespace_base=0, system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)
    assert metadata["artifact_sha256"] == report["genesisImage"]["artifactSha256"]
    assert metadata["metadata_bytes"].hex() == report["genesisImage"]["metadataHex"]
    validated_packet, validated_digest = _approved_lazy_packet(
        bundle["lazy_packet_base64"], bundle["lazy_packet_sha256"], metadata,
    )
    assert validated_packet == packet
    assert validated_digest == hashlib.sha256(packet).hexdigest()

    # Inert bundle has no board identity, session, or approval.
    assert bundle["format"] == "church-genesis-image-bundle/v1"
    for forbidden in ("target_device_uid", "target_session_id", "genesis_approved"):
        assert forbidden not in bundle

    # Immutable bundle writer refuses overwrite.
    out = tmp_path / "pocket-candidate"
    written = write_bundle(out, DEFAULT_RUN_TAG)
    assert (out / "image.bin").read_bytes() == raw
    assert (out / "calculator.Pocket.drx1").read_bytes() == packet
    assert json.loads((out / "pocket-fpga-image-bundle.json").read_text()) == bundle
    assert written["genesisImage"]["artifactSha256"] == report["genesisImage"]["artifactSha256"]
    with pytest.raises(ValueError, match="immutable"):
        write_bundle(out, DEFAULT_RUN_TAG)


def test_genesis_rtl_replay_lazy_pocket_and_uart_text_output(candidate):
    """Replay exact candidate bytes + DRX1 Lazy packet on the existing Genesis RTL."""
    raw, payload, packet, _bundle, report = candidate
    metadata = image_metadata(raw, namespace_base=0, system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)

    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime, rx = top.model_runtime, top.sim_genesis_rx
    a, bridge, core = runtime.admission, runtime.bridge, runtime.core
    r = runtime.direct.ingress.receiver
    w, mem = r.window, a.memory
    serial = top.serial

    observed_app_bytes = bytearray()
    decoder = Decoder()
    descriptor_at = 4 * (NS_WORDS - (POCKET_SLOT + 1) * 4)
    publications = []
    localized_writes = []

    async def bench(ctx):
        def observe():
            if ctx.get(core.fault_valid):
                raise AssertionError(
                    f"RTL fault={ctx.get(core.fault)} pc={ctx.get(core.imem_addr):#x} "
                    f"DR1={ctx.get(core.debug_dr_words[1])} DR8={ctx.get(core.debug_dr_words[8])} "
                    f"w_state={ctx.get(w.state)} w_owned={ctx.get(w.owned)} "
                    f"w_done={ctx.get(w.completed_words)} digest_err={ctx.get(r.digest_error)} "
                    f"f_ns={ctx.get(w.frozen_namespace):#x} p_ns={ctx.get(w.packet_namespace):#x} "
                    f"f_slot={ctx.get(w.frozen_slot)} p_slot={ctx.get(w.packet_slot)} "
                    f"f_sess={ctx.get(w.frozen_session)} p_sess={ctx.get(w.packet_session)} "
                    f"f_req={ctx.get(w.frozen_request)} p_req={ctx.get(w.packet_request)} "
                    f"f_tkt={ctx.get(w.frozen_ticket)} p_tkt={ctx.get(w.packet_ticket)} "
                    f"uart_so_far={observed_app_bytes.decode('ascii', 'replace')!r}"
                )
            if ctx.get(serial.tx_start):
                byte = ctx.get(serial.tx_data)
                for frame_obj in decoder.feed(bytes([byte])):
                    if frame_obj.kind == Kind.APPLICATION:
                        observed_app_bytes.append(frame_obj.body[0])
            if ctx.get(mem.commit):
                addr, val = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                if ctx.get(r.inspection_held) and POCKET_TARGET_BASE <= addr < POCKET_TARGET_BASE + len(payload):
                    localized_writes.append((addr, val))
                if descriptor_at <= addr < descriptor_at + 16:
                    if addr == descriptor_at + 8 and val:
                        expected_seal = integrity32(
                            POCKET_TARGET_BASE // 4,
                            (POCKET_TARGET_WORDS - 1) | (7 << 21),
                        )
                        assert val == expected_seal
                        publications.append(val)

        async def tick(count=1):
            for _ in range(count):
                observe()
                await ctx.tick()

        # Bind V2 boot metadata (preloaded fixture precondition, same as test_genesis_lazy_native).
        md = a.metadata
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
        ctx.set(md.thread_gt, metadata["boot_thread_gt"])
        ctx.set(md.system_slot, SYSTEM_SLOT)
        ctx.set(md.sr_slot, SR_SLOT)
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

        # Wait for calculator.System to emit ARMED and arm GenesisReceiver for Slot 5.
        for _ in range(40000):
            if ctx.get(w.owned):
                break
            await tick()
        assert ctx.get(w.owned), f"Receiver never armed; uart={observed_app_bytes!r}"
        assert f"PKT1|{DEFAULT_RUN_TAG}|ARMED\n".encode("ascii") in observed_app_bytes

        # Stream exact canonical DRX1 Lazy packet (32,768-byte calculator.Pocket payload).
        # Use a 1-clock idle gap between bytes (real UART is ~434 clocks/byte) so
        # GenesisSerial registers lazy_active before DRX1 byte 0 and CandidateMemory commits each word.
        wire_lazy = encode(Frame.lazy(1, 1, packet))
        for byte in wire_lazy:
            ctx.set(rx.data, byte)
            ctx.set(rx.valid, 1)
            await tick()
            ctx.set(rx.valid, 0)
            await tick(1)
        await tick()
        print(f"DRX1 streamed ({len(wire_lazy)} bytes)", flush=True)

        # Wait for RAM SHA-256 verification, SR publication, custody release, full Pocket
        # calculation (Multiply/Add/Subtract/Divide/Negate/Display), and UART Text emission.
        last_line_count = 0
        for step in range(400000):
            lines_now = observed_app_bytes.decode("ascii", "replace").splitlines()
            if len(lines_now) > last_line_count:
                for ln in lines_now[last_line_count:]:
                    print(f"[tick {step}] UART: {ln}", flush=True)
                last_line_count = len(lines_now)
            dr15 = ctx.get(core.debug_dr_words[15])
            if dr15 in (98, 99):
                await tick(200)
                break
            if step and step % 50000 == 0:
                print(
                    f"[tick {step}] pc={ctx.get(core.imem_addr):#x} verified={ctx.get(r.verified)} "
                    f"w_state={ctx.get(w.state)} w_done={ctx.get(w.completed_words)} "
                    f"pubs={len(publications)} dr1={ctx.get(core.debug_dr_words[1])} dr15={dr15}",
                    flush=True,
                )
            await tick()
        else:
            raise AssertionError(
                f"Calculator RTL replay timed out; DR15={ctx.get(core.debug_dr_words[15])}, "
                f"DR1={ctx.get(core.debug_dr_words[1])}, DR8={ctx.get(core.debug_dr_words[8])}, "
                f"w_state={ctx.get(w.state)} w_done={ctx.get(w.completed_words)} "
                f"verified={ctx.get(r.verified)} pubs={len(publications)}, "
                f"uart={observed_app_bytes.decode('ascii', 'replace')!r}"
            )
        assert ctx.get(core.debug_dr_words[15]) == 99, (
            f"Calculator returned error (DR15={ctx.get(core.debug_dr_words[15])}, "
            f"DR1={ctx.get(core.debug_dr_words[1])}); uart={observed_app_bytes.decode('ascii', 'replace')!r}"
        )

        assert len(publications) == 1, "calculator.Pocket must be published once by SR"
        assert len(localized_writes) == 1, "SR must localize calculator.Pocket SELF E row once"
        assert not ctx.get(w.owned), "Receiver custody must be released before execution"
        text_out = observed_app_bytes.decode("ascii")
        lines = [line for line in text_out.splitlines() if line]
        assert lines == report["outputInterface"]["expectedRecords"], lines

    sim.add_testbench(bench)
    sim.run()
