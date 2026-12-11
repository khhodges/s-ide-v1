"""Native HDMI monitor diagnostic: extended patterns and framed status output."""
import hashlib
import json
import struct

from amaranth import Module
from amaranth.sim import Simulator

from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module
from hardware.genesis_uart import UART_TX
from hardware.hw_types import FaultType
from hardware.test_genesis_runtime_image import image
from hardware.test_genesis_uart import serial_fixture
from hardware.export_compare import hdmi_program
from scripts.prepare_hdmi_monitor_image import (
    DISPLAY_REPEATS, FRAME_DELAY, build_bundle,
)
from shared.genesis_framing import Frame, encode
from shared.genesis_image import image_metadata


def test_extended_hdmi_diagnostic_reports_status_over_application_frames():
    memory = runtime_module("candidate_memory")
    words = hdmi_program.install(
        image(), frame_delay=(1, 4), clear_delay=(1, 3),
        pattern_repeats=2, report_status=True)
    prepared = image_metadata(struct.pack("<32768I", *words))
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    devices = GenesisPeripherals(memory.Port("native_devices"), port_factory=memory.Port)
    m.submodules.bridge = bridge = runtime_module("candidate_core").CandidateCoreBridge(
        mem, runtime_metadata=metadata, runtime_namespace_v2=True, peripherals=devices)
    route, _, wire, observer = serial_fixture(m, devices, framed=True)
    core, q, mp = bridge.core, mem.inspect, metadata.mem
    m.d.comb += [
        mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
        q.read.eq(mp.read), q.address.eq(mp.address),
        mp.ready.eq(q.ready), mp.error.eq(q.error),
        mp.rvalid.eq(q.rvalid), mp.rerror.eq(q.rerror), mp.rdata.eq(q.rdata),
        devices.leds.catastrophic.eq(core.fault_catastrophic),
    ]
    install_elaboration_caches()
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)
        ctx.set(metadata.image_epoch, 9)
        ctx.set(metadata.namespace, int(prepared["boot_namespace"], 16))
        ctx.set(metadata.thread_gt, prepared["boot_thread_gt"])
        ctx.set(metadata.start, 1)
        await ctx.tick()
        ctx.set(metadata.start, 0)
        for _ in range(110):
            if ctx.get(metadata.done):
                break
            await ctx.tick()
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(bridge.held, 0)
        ctx.set(metadata.held, 0)
        await ctx.tick().repeat(2)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)

        app_wire = []
        bus_writes = []
        for _ in range(100_000):
            assert not ctx.get(bridge.protocol_error)
            assert not ctx.get(observer.error)
            if ctx.get(observer.valid):
                app_wire.append(ctx.get(observer.data))
            p = devices.bus
            if ctx.get(p.ready) and p.write and ctx.get(p.error):
                raise AssertionError(
                    f"Rejected MMIO write at {ctx.get(p.address):#x}")
            if ctx.get(p.ready) and p.write:
                bus_writes.append((ctx.get(p.address), ctx.get(p.wdata)))
            if ctx.get(core.fault_valid):
                expected_text = (
                    "HDMI STATUS[15:0]=0000000000000001 "
                    "(bits 0=enable, 1=HPD, 2=vblank, 15:8=frame count)\n"
                ).encode()
                expected_wire = b"".join(
                    encode(Frame.application(byte)) for byte in expected_text)
                assert bytes(app_wire) == expected_wire
                assert ctx.get(core.fault) == FaultType.BOUNDS
                assert ctx.get(core.debug_dr_words[4]) == 1
                assert ctx.get(core.debug_dr_words[5]) == hdmi_program.SENTINEL
                assert ctx.get(core.debug_dr_words[6]) == 0x00010280
                assert (UART_TX, ord("H")) in bus_writes
                return
            await ctx.tick()
        raise AssertionError("HDMI status report or final BOUNDS fault timed out")

    sim.add_testbench(bench)
    sim.run()


def test_extended_bundle_is_hashed_and_declares_software_only_profile():
    bundle = build_bundle()
    raw = __import__("base64").b64decode(bundle["source_image_base64"], validate=True)
    assert len(raw) == 131_072
    assert hashlib.sha256(raw).hexdigest() == bundle["artifact_sha256"]
    assert (bundle["system_slot"], bundle["sr_slot"]) == (6, 9)
    assert bundle["diagnostic"]["frame_delay"] == list(FRAME_DELAY)
    assert bundle["diagnostic"]["display_repeats"] == DISPLAY_REPEATS
    assert bundle["diagnostic"]["status_output"].startswith("HDMI STATUS[15:0]")
    assert "no FPGA" not in json.dumps(bundle).lower()
