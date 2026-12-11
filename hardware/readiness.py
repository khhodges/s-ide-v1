"""Shared source-freshness and layout checks for hardware build artifacts."""

from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Source manifests — complete transitive closure of Python files that affect
# each generated output artifact.  Any file listed here, when changed, must
# trigger regeneration of the corresponding artifact.
#
# CORE_SOURCES: every hardware/*.py module imported (directly or transitively)
# when gen_verilog.py is executed, plus gen_verilog.py itself (whose
# post-processing logic — e.g. _fix_macc_cells — also affects the output).
# readiness.py is excluded: it provides the fingerprinting mechanism only and
# has no effect on the generated Verilog/RTLIL circuit.
#
# WUKONG_SOURCES: CORE_SOURCES plus gen_rtlil.py (which has its own
# post-processing) and the Wukong-only modules imported at generation time
# (wukong_top.py imports uart_tx.py and uart_rx.py).
# ---------------------------------------------------------------------------

CORE_SOURCES: tuple[str, ...] = (
    "hardware/ascending_authority.py",
    "hardware/ascending_namespace.py",
    "hardware/boot_pair_guard.py",
    "hardware/boot_thread_activation.py",
    "hardware/boot_thread_validation.py",
    "hardware/ordinary_change.py",
    "hardware/reset_marker.py",
    "hardware/boot_change.py",
    "hardware/boot_rom.py",
    "hardware/call.py",
    "hardware/change.py",
    "hardware/church_outform.py",
    "hardware/cload.py",
    "hardware/core.py",
    "hardware/decoder.py",
    "hardware/dread.py",
    "hardware/dwrite.py",
    "hardware/fused_unit.py",
    "hardware/gc_unit.py",
    "hardware/gen_verilog.py",
    "hardware/hw_types.py",
    "hardware/integrity32.py",
    "hardware/irq_dispatch.py",
    "hardware/lambda_unit.py",
    "hardware/layouts.py",
    "hardware/load.py",
    "hardware/mload.py",
    "hardware/mload_seq.py",
    "hardware/msave.py",
    "hardware/ns_gate.py",
    "hardware/outform.py",
    "hardware/outform_iot.py",
    "hardware/perm_check.py",
    "hardware/pet_name_mem.py",
    "hardware/registers.py",
    "hardware/ret.py",
    "hardware/save.py",
    "hardware/stack_frame.py",
    "hardware/switch.py",
    "hardware/tperm.py",
    "hardware/thread_design.py",
)

WUKONG_SOURCES: tuple[str, ...] = CORE_SOURCES + (
    "hardware/guarded_build_profile.py",
    "hardware/profiles/new_layout_guarded.json",
    "docs/phase-1/reload-evidence/new-layout-amoeba-runtime/candidate-le.bin",
    "hardware/sparse_memory_init.py",
    "hardware/gen_rtlil.py",
    "hardware/uart_rx.py",
    "hardware/uart_tx.py",
    "hardware/wukong_top.py",
)

# Separate from historical image-pinned inputs. Includes the production
# elaboration closure, including the dynamically imported CSI3 blocks, but
# never an application image, saved LUMP, catalog or boot configuration.
GENESIS_SOURCES: tuple[str, ...] = CORE_SOURCES + (
    "docs/phase-2/cooperative-retry/amoeba_protocol.py",
    "docs/phase-2/cooperative-retry/amoeba_receiver.py",
    "docs/phase-2/cooperative-retry/candidate_admission.py",
    "docs/phase-2/cooperative-retry/candidate_boot_metadata.py",
    "docs/phase-2/cooperative-retry/candidate_core.py",
    "docs/phase-2/cooperative-retry/candidate_delivery.py",
    "docs/phase-2/cooperative-retry/candidate_direct_memory.py",
    "docs/phase-2/cooperative-retry/candidate_memory.py",
    "docs/phase-2/cooperative-retry/candidate_qualified_delivery.py",
    "docs/phase-2/cooperative-retry/candidate_service.py",
    "docs/phase-2/cooperative-retry/candidate_transfer_owner.py",
    "docs/phase-2/cooperative-retry/starter_lifecycle.py",
    "docs/phase-2/cooperative-retry/starter_sha256.py",
    "docs/phase-2/cooperative-retry/starter_transport.py",
    "hardware/__init__.py",
    "hardware/configured_m_control.py",
    "hardware/direct_lump_receiver.py",
    "hardware/direct_receive_sha256.py",
    "hardware/direct_receive_uart.py",
    "hardware/direct_receive_window.py",
    "hardware/eth_gmii_mac.py",
    "hardware/fault_entry.py",
    "hardware/fault_stash.py",
    "hardware/gen_rtlil.py",
    "hardware/genesis_break_rx.py",
    "hardware/genesis_build_inputs.py",
    "hardware/genesis_build_verify.py",
    "hardware/genesis_command_rx.py",
    "hardware/genesis_eth.py",
    "hardware/genesis_hdmi.py",
    "hardware/genesis_frame_tx.py",
    "hardware/genesis_leds.py",
    "hardware/genesis_peripherals.py",
    "hardware/genesis_receiver.py",
    "hardware/genesis_runtime.py",
    "hardware/genesis_sd.py",
    "hardware/genesis_serial.py",
    "hardware/genesis_uart.py",
    "hardware/hdmi_tmds.py",
    "hardware/guarded_build_profile.py",
    "hardware/namespace_v2_bootstrap.py",
    "hardware/readiness.py",
    "hardware/receiver_access_gate.py",
    "hardware/receiver_evidence_port.py",
    "hardware/receiver_inspection_port.py",
    "hardware/receiver_register_ports.py",
    "hardware/receiver_setup_port.py",
    "hardware/runtime_receiver_context.py",
    "hardware/sd_protocol.py",
    "hardware/sd_spi.py",
    "hardware/sparse_memory_init.py",
    "hardware/uart_packet_arbiter.py",
    "hardware/uart_rx.py",
    "hardware/uart_tx.py",
    "hardware/wukong_top.py",
    "server/__init__.py",
    "server/boot_constants.py",
    "server/boot_image.py",
    "server/bootstrap_identity.py",
    "server/idx1_profile.py",
    "server/lump_approvals.py",
    "server/lump_integrity.py",
    "server/namespace_authority.py",
    "shared/architecture_contracts.py",
    "shared/genesis_image.py",
    "shared/namespace_header.py",
)


def source_fingerprint(paths: tuple[str, ...]) -> str:
    """Return a deterministic digest of the source inputs for an artifact."""
    digest = hashlib.sha256()
    for relative in paths:
        path = ROOT / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def artifact_stamp(paths: tuple[str, ...]) -> str:
    return f"CM-HARDWARE-SOURCES-SHA256: {source_fingerprint(paths)}"


def stamp_text(
    text: str, paths: tuple[str, ...], comment_prefix: str = "// "
) -> str:
    """Add/replace the freshness marker without changing generated semantics."""
    marker = artifact_stamp(paths)
    lines = text.splitlines(keepends=True)
    prefixes = ("// ", "# ")
    lines = [
        line for line in lines
        if not any(line.startswith(prefix + "CM-HARDWARE-SOURCES-SHA256:")
                   for prefix in prefixes)
    ]
    return comment_prefix + marker + "\n" + "".join(lines)


def artifact_is_fresh(path: Path, paths: tuple[str, ...]) -> tuple[bool, str]:
    if not path.exists():
        return False, f"{path} is missing"
    first_line = path.open("r", encoding="utf-8", errors="replace").readline().strip()
    expected = artifact_stamp(paths)
    if first_line not in ("// " + expected, "# " + expected):
        return False, f"{path} has no current hardware source fingerprint"
    return True, f"{path} matches current hardware sources"
