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
    APPROVED_ARTIFACTS, CALLER_COMPACT_WORDS, CALLER_SLOT, DEFAULT_RUN_TAG,
    LAYOUT_PROFILES, LUMPS_DIR, NS_WORDS, POCKET_COMPACT_TARGET_WORDS,
    POCKET_SLOT, POCKET_TARGET_BASE, POCKET_TARGET_WORDS, SR_SLOT,
    SYSTEM_SLOT, build, resolve_layout, write_bundle,
)
from server.design_simulation import api_only, runtime_only
from server.genesis_image_install import _approved_lazy_packet
from shared.genesis_framing import Decoder, Frame, Kind, encode
from shared.genesis_image import IMAGE_BYTES, PROTOCOL, image_metadata

RELOCATED_RUN_TAG = "20261209c004a1b2"
RELOCATED_DIV0_RUN_TAG = "20261209c005e2e5"
RELOCATED_FAULT_RUN_TAG = "20261209c006f010"


@pytest.fixture(scope="module")
def candidate():
    return build(DEFAULT_RUN_TAG)


@pytest.fixture(scope="module")
def relocated_candidate():
    return build(RELOCATED_RUN_TAG, layout="relocated-upper")


@pytest.fixture(scope="module")
def relocated_div0_candidate():
    return build(RELOCATED_DIV0_RUN_TAG, layout="relocated-upper", trial_mode="intermediates-and-div0")


@pytest.fixture(scope="module")
def relocated_fault_candidate():
    return build(RELOCATED_FAULT_RUN_TAG, layout="relocated-upper", trial_mode="integrity-hard-fault")


@pytest.fixture(scope="module")
def compact_candidate():
    return build(DEFAULT_RUN_TAG, packaging="compact-runtime")


def _entry(raw, slot, namespace_base=0):
    base_word = namespace_base // 4
    return struct.unpack_from("<4I", raw, 4 * (base_word + NS_WORDS - (slot + 1) * 4))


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


def test_relocated_upper_layout_rebinds_immutable_lumps_without_mutation(candidate, relocated_candidate):
    """Rebinding into upper 64 KiB Namespace + distinct slots/versions/heap preserves portable bytes."""
    raw1, pay1, pkt1, _b1, r1 = candidate
    raw2, pay2, pkt2, b2, r2 = relocated_candidate
    cfg = resolve_layout("relocated-upper")

    assert len(raw2) == IMAGE_BYTES == 131072
    assert len(pay2) == POCKET_TARGET_WORDS * 4 == 32768
    assert r2["layoutProfile"] == "relocated-upper"
    assert r2["genesisImage"]["namespaceBase"] == 0x10000
    assert r2["genesisImage"]["systemSlot"] == cfg["system_slot"] == 10
    assert r2["genesisImage"]["srSlot"] == cfg["sr_slot"] == 6
    assert ":root=00010000:system=10:sr=6" in r2["genesisImage"]["artifactIdentity"]

    # Portable originals in server/lumps/ remain byte-for-byte identical.
    for name, spec in APPROVED_ARTIFACTS.items():
        saved = (LUMPS_DIR / spec["filename"]).read_bytes()
        assert hashlib.sha256(saved).hexdigest() == spec["binary_hash"]

    by_name1 = {item["name"]: item for item in r1["artifactSelections"]}
    by_name2 = {item["name"]: item for item in r2["artifactSelections"]}
    for name in ("example.PocketV1", "calculator.Pocket"):
        assert by_name2[name]["portableBinarySha256"] == by_name1[name]["portableBinarySha256"]
        assert by_name2[name]["localizedDerivativeSha256"] != by_name1[name]["localizedDerivativeSha256"]
        assert by_name2[name]["deviceAuthority"] == "none"
    assert hashlib.sha256(pay2).hexdigest() != hashlib.sha256(pay1).hexdigest()
    assert hashlib.sha256(pkt2).hexdigest() != hashlib.sha256(pkt1).hexdigest()

    # Relocated C-list in upper Namespace uses Slot 9 (caller) and Slot 11 (pocket) with new versions.
    caller_desc = _entry(raw2, cfg["caller_slot"], namespace_base=cfg["namespace_base"])
    caller_words = struct.unpack_from(f"<{((caller_desc[1] & 0x1FFFFF) + 1)}I", raw2, caller_desc[0] * 4)
    assert (caller_words[0] & 255) == 2
    assert (caller_words[-2] & 0xFFFF) == cfg["caller_slot"]
    assert ((caller_words[-2] >> 16) & 511) == cfg["versions"]["caller"]
    assert (caller_words[-1] & 0xFFFF) == cfg["pocket_slot"]
    assert ((caller_words[-1] >> 16) & 511) == cfg["versions"]["pocket"]

    # Relocated Lazy target at 0x17800 is initially absent (cw=0 valid absent header + zeroed body).
    target_base = cfg["pocket_target_base"]
    absent_header = struct.unpack_from("<I", raw2, target_base)[0]
    assert (absent_header >> 27) == 31 and ((absent_header >> 10) & 0x1FFF) == 0
    assert not any(raw2[target_base + 4:target_base + len(pay2)])

    # Relocated CR5 heap reservations use distinct non-zero base offsets.
    res_by_name = {item["name"]: item for item in r2["heapAllocations"]["reservations"]}
    assert res_by_name["example.PocketV1"]["baseOffset"] == cfg["caller_heap_base"] == 128
    assert res_by_name["calculator.Pocket"]["baseOffset"] == cfg["pocket_heap_base"] == 160
    assert r2["footprint"]["capacityChecksPassed"] is True

    # Genesis image metadata & DRX1 packet admission accept the upper Namespace layout.
    metadata = image_metadata(
        raw2, namespace_base=cfg["namespace_base"],
        system_slot=cfg["system_slot"], sr_slot=cfg["sr_slot"],
    )
    assert metadata["namespace_base"] == 0x10000
    assert metadata["artifact_sha256"] == r2["genesisImage"]["artifactSha256"]
    validated_packet, _ = _approved_lazy_packet(
        b2["lazy_packet_base64"], b2["lazy_packet_sha256"], metadata,
    )
    assert validated_packet == pkt2


def _run_genesis_rtl_replay(candidate_tuple, cfg, *, expect_hard_fault=False):
    """Replay exact candidate bytes + DRX1 Lazy packet on the existing Genesis RTL."""
    raw, payload, packet, _bundle, report = candidate_tuple
    ns_base = cfg["namespace_base"]
    ns_base_word = ns_base // 4
    system_slot = cfg["system_slot"]
    sr_slot = cfg["sr_slot"]
    pocket_slot = cfg["pocket_slot"]
    pocket_target_base = cfg["pocket_target_base"]
    pocket_version = cfg["versions"]["pocket"]
    prefix = report["outputInterface"]["expectedRecords"][0].split("|", 1)[0]
    run_tag = report["runTag"]

    metadata = image_metadata(raw, namespace_base=ns_base, system_slot=system_slot, sr_slot=sr_slot)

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
    descriptor_at = 4 * (ns_base_word + NS_WORDS - (pocket_slot + 1) * 4)
    publications = []
    localized_writes = []
    fault_info = {}

    async def bench(ctx):
        def observe():
            if ctx.get(core.fault_valid):
                if expect_hard_fault and len(publications) == 1 and f"{prefix}|{run_tag}|FAULT_TEST_START\n".encode("ascii") in observed_app_bytes:
                    if not fault_info:
                        fault_info["fault"] = ctx.get(core.fault)
                        fault_info["pc"] = ctx.get(core.imem_addr)
                    return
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
                if ctx.get(r.inspection_held) and pocket_target_base <= addr < pocket_target_base + len(payload):
                    localized_writes.append((addr, val))
                if descriptor_at <= addr < descriptor_at + 16:
                    if addr == descriptor_at + 8 and val:
                        expected_seal = integrity32(
                            pocket_target_base // 4,
                            ((len(payload) // 4) - 1) | (pocket_version << 21),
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
        ctx.set(md.system_slot, system_slot)
        ctx.set(md.sr_slot, sr_slot)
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

        # Wait for calculator.System to emit ARMED and arm GenesisReceiver for pocket_slot.
        for _ in range(40000):
            if ctx.get(w.owned):
                break
            await tick()
        assert ctx.get(w.owned), f"Receiver never armed; uart={observed_app_bytes!r}"
        assert f"{prefix}|{run_tag}|ARMED\n".encode("ascii") in observed_app_bytes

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
            if expect_hard_fault and fault_info:
                await tick(500)
                break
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

        assert len(publications) == 1, "calculator.Pocket must be published once by SR"
        assert len(localized_writes) == 1, "SR must localize calculator.Pocket SELF E row once"
        assert not ctx.get(w.owned), "Receiver custody must be released before execution"
        text_out = observed_app_bytes.decode("ascii")
        lines = [line for line in text_out.splitlines() if line]
        if expect_hard_fault:
            assert fault_info, "Expected native Hard Fault on corrupted R1 Decimal10 check word"
            assert not any("UNEXPECTED_RETURN" in line for line in lines), lines
            assert ctx.get(core.debug_dr_words[15]) != 98
        else:
            assert ctx.get(core.debug_dr_words[15]) == 99, (
                f"Calculator returned error (DR15={ctx.get(core.debug_dr_words[15])}, "
                f"DR1={ctx.get(core.debug_dr_words[1])}); uart={observed_app_bytes.decode('ascii', 'replace')!r}"
            )
        assert lines == report["outputInterface"]["expectedRecords"], lines

    sim.add_testbench(bench)
    sim.run()


def test_genesis_rtl_replay_lazy_pocket_and_uart_text_output(candidate):
    """Replay exact primary candidate bytes + DRX1 Lazy packet on the existing Genesis RTL."""
    _run_genesis_rtl_replay(candidate, resolve_layout("primary"))


def test_genesis_rtl_replay_relocated_upper_layout(relocated_candidate):
    """Replay relocated upper-Namespace (0x10000) + different-slot candidate on the existing Genesis RTL."""
    _run_genesis_rtl_replay(relocated_candidate, resolve_layout("relocated-upper"))


def test_genesis_rtl_replay_relocated_upper_intermediates_and_div0(relocated_candidate, relocated_div0_candidate):
    """Replay relocated upper-Namespace intermediate CR5 heap + division-by-zero DR1=0x3 trial on Genesis RTL."""
    assert relocated_div0_candidate[2] == relocated_candidate[2], "Relocated DRX1 Lazy packet must match Trial 4 exactly"
    _run_genesis_rtl_replay(relocated_div0_candidate, resolve_layout("relocated-upper"))


def test_genesis_rtl_replay_relocated_upper_integrity_hard_fault(relocated_candidate, relocated_fault_candidate):
    """Replay relocated upper-Namespace corrupted Decimal10 check-word Hard Fault trial on Genesis RTL."""
    assert relocated_fault_candidate[2] == relocated_candidate[2], "Relocated DRX1 Lazy packet must match Trial 4 exactly"
    _run_genesis_rtl_replay(relocated_fault_candidate, resolve_layout("relocated-upper"), expect_hard_fault=True)


def test_compact_runtime_derivative_contract_and_savings(compact_candidate):
    """Verify code-plus-C-list compaction, power-of-two sizing, and cryptographic provenance."""
    raw, payload, packet, bundle, report = compact_candidate
    assert len(raw) == IMAGE_BYTES == 131072
    assert len(payload) == POCKET_COMPACT_TARGET_WORDS * 4 == 16384
    assert report["packaging"] == "compact-runtime"

    # Immutable library files remain untouched.
    for name, spec in APPROVED_ARTIFACTS.items():
        saved = (LUMPS_DIR / spec["filename"]).read_bytes()
        assert hashlib.sha256(saved).hexdigest() == spec["binary_hash"]

    # Footprint drops calculator from 40 KiB to 18 KiB (22 KiB saved; 25+ KiB free in Primary NS).
    fp = report["footprint"]
    assert fp["capacityChecksPassed"] is True
    assert fp["calculatorTotalBytes"] == 18432
    assert fp["apiOnlyCalculatorBytes"] == 40960
    assert fp["bytesSavedByCompaction"] == 22528
    assert fp["primaryFreeHeadroomBytes"] >= 25536

    by_name = {item["name"]: item for item in report["artifactSelections"]}
    caller = by_name["example.PocketV1"]
    pocket = by_name["calculator.Pocket"]
    assert caller["sizeBytes"] == CALLER_COMPACT_WORDS * 4 == 2048
    assert pocket["sizeBytes"] == POCKET_COMPACT_TARGET_WORDS * 4 == 16384
    assert pocket["lazyDelivery"]["words"] == 4096
    assert pocket["lazyDelivery"]["srLocalizesSelfRow"] == 4095

    # Verify exact C-list relocation and zeroed middle words (no 0xAB API frame) in RAM bytes.
    caller_desc = _entry(raw, CALLER_SLOT)
    caller_alloc = (caller_desc[1] & 0x1FFFFF) + 1
    assert caller_alloc == 512
    caller_words = struct.unpack_from(f"<{caller_alloc}I", raw, caller_desc[0] * 4)
    caller_cw, caller_cc = (caller_words[0] >> 10) & 8191, caller_words[0] & 255
    assert caller_cc == 2
    assert (caller_words[-2] & 0xFFFF) == CALLER_SLOT
    assert (caller_words[-1] & 0xFFFF) == POCKET_SLOT
    assert all(w == 0 for w in caller_words[caller_cw + 1 : caller_alloc - caller_cc])

    pocket_words = struct.unpack(f"<{POCKET_COMPACT_TARGET_WORDS}I", payload)
    pocket_cw, pocket_cc = (pocket_words[0] >> 10) & 8191, pocket_words[0] & 255
    assert pocket_cc == 1 and pocket_words[-1] == 0
    assert all(w == 0 for w in pocket_words[pocket_cw + 1 : POCKET_COMPACT_TARGET_WORDS - pocket_cc])

    # Verify cryptographic provenance links runtime hashes back to immutable portable originals.
    for item in (caller, pocket):
        prov = item["runtimeProvenance"]
        assert prov["format"] == "church.runtime-derivative-provenance/v1"
        assert prov["packaging"] == "compact-runtime"
        assert prov["portableBinarySha256"] == item["portableBinarySha256"]
        assert prov["runtimeLittleEndianSha256"] == item["localizedDerivativeSha256"]
        assert len(prov["bindingPlanSha256"]) == 64
        assert prov["bytesSavedVsApiOnly"] > 0
    assert pocket["runtimeProvenance"]["lazyPayloadSha256"] == hashlib.sha256(payload).hexdigest()
    assert len(bundle.get("runtime_provenance", [])) == 2

    # Direct runtime_only() idempotence & parity check on an immutable saved LUMP.
    portable_caller = (LUMPS_DIR / APPROVED_ARTIFACTS["example.PocketV1"]["filename"]).read_bytes()
    api_ver = api_only(portable_caller)
    rt_ver = runtime_only(api_ver)
    assert len(rt_ver) == 2048
    assert runtime_only(rt_ver) == rt_ver


def test_genesis_rtl_replay_compact_runtime_pocket_and_uart_text_output(compact_candidate):
    """Replay the 18 KiB compact-runtime calculator candidate + 16 KiB DRX1 Lazy packet on unchanged Genesis RTL."""
    _run_genesis_rtl_replay(compact_candidate, resolve_layout("primary"))


def test_genesis_rtl_replay_compact_runtime_integrity_fault(compact_candidate):
    """Corrupting 1 bit of the 16 KiB compact DRX1 payload must trigger digest_error and block publication."""
    raw, payload, packet, _bundle, report = compact_candidate
    cfg = resolve_layout("primary")
    metadata = image_metadata(raw, namespace_base=0, system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)

    # Corrupt 1 bit inside the 16 KiB compact payload while keeping canonical DRX1 framing.
    bad_payload = bytearray(payload)
    bad_payload[128] ^= 0x01
    from hardware.direct_receive_protocol import frame as direct_frame
    bad_packet = direct_frame(
        namespace=int(metadata["boot_namespace"], 16),
        slot=POCKET_SLOT,
        session=cfg["drx_session"],
        request=cfg["drx_request"],
        ticket=cfg["drx_ticket"],
        payload=bytes(bad_payload),
    )

    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime, rx = top.model_runtime, top.sim_genesis_rx
    a, bridge, core = runtime.admission, runtime.bridge, runtime.core
    r = runtime.direct.ingress.receiver
    w, mem = r.window, a.memory
    descriptor_at = 4 * (NS_WORDS - (POCKET_SLOT + 1) * 4)
    publications = []

    async def bench(ctx):
        async def tick(count=1):
            for _ in range(count):
                if ctx.get(mem.commit):
                    addr, val = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                    if addr == descriptor_at + 8 and val:
                        publications.append(val)
                await ctx.tick()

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

        for _ in range(40000):
            if ctx.get(w.owned):
                break
            await tick()
        assert ctx.get(w.owned)

        wire_bad = encode(Frame.lazy(1, 1, bad_packet))
        for byte in wire_bad:
            ctx.set(rx.data, byte)
            ctx.set(rx.valid, 1)
            await tick()
            ctx.set(rx.valid, 0)
            await tick(1)

        for _ in range(80000):
            if ctx.get(r.digest_error) and ctx.get(core.fault_valid):
                break
            await tick()

        assert ctx.get(r.digest_error) == 1, "Corrupted 16 KiB compact payload must fail RAM SHA-256 verification"
        assert len(publications) == 0, "Corrupted compact Lazy payload must never be published by SR"
        assert ctx.get(core.debug_dr_words[15]) != 99, "Corrupted compact Lazy payload must never reach completion"

    sim.add_testbench(bench)
    sim.run()
