"""Fast bridge-level check that the HDMI diagnostic program behaves as intended.

Uses the same fixture shape as hardware/test_genesis_leds.py (real V2 metadata
validator, CandidateCoreBridge and GenesisPeripherals) with short delays, and
records every MMIO write/read and the first fault.
"""
import json
import struct
import sys
from pathlib import Path

from amaranth import Module
from amaranth.sim import Simulator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_hdmi import HDMI_CTRL
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module
from hardware.hw_types import FaultType
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata

import hdmi_program


def main():
    memory = runtime_module("candidate_memory")
    words = hdmi_program.install(image(), frame_delay=(1, 3), clear_delay=(1, 1000))
    prepared = image_metadata(struct.pack("<32768I", *words))
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    devices = GenesisPeripherals(memory.Port("native_devices"), port_factory=memory.Port)
    m.submodules.bridge = bridge = runtime_module("candidate_core").CandidateCoreBridge(
        mem, runtime_metadata=metadata, runtime_namespace_v2=True, peripherals=devices)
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
    result = {}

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
        writes, reads, rejected = [], [], []
        p = devices.bus
        for cycle in range(12000):
            if ctx.get(p.ready) and ctx.get(p.write):
                event = (hex(ctx.get(p.address)), hex(ctx.get(p.wdata)), cycle)
                (rejected if ctx.get(p.error) else writes).append(event)
            if ctx.get(p.rvalid) and not ctx.get(p.rerror):
                reads.append(hex(ctx.get(p.rdata)))
            if ctx.get(core.fault_valid):
                fault = ctx.get(core.fault)
                result.update(
                    cycle=cycle, fault=fault,
                    fault_name={int(f): f.name for f in FaultType}.get(fault),
                    writes=writes, reads=reads, rejected=rejected,
                    dr4=hex(ctx.get(core.debug_dr_words[4])),
                    dr5=ctx.get(core.debug_dr_words[5]),
                    dr6=hex(ctx.get(core.debug_dr_words[6])))
                return
            await ctx.tick()
        result.update(timeout=True, writes=writes, reads=reads, rejected=rejected)

    sim.add_testbench(bench)
    sim.run()
    print(json.dumps(result, indent=1))
    names = {HDMI_CTRL + 4 * i: n for i, n in enumerate(
        ("CTRL", "STATUS", "CURSOR", "CHAR", "BG", "CAPS"))}
    expected = [("CTRL", 0x1), ("CTRL", 0xF), ("CURSOR", 0x102)] + [
        ("CHAR", ord(c) | 0xF00) for c in hdmi_program.TEXT] + [("CHAR", hdmi_program.ACCENT)]
    got = [(names[int(a, 16)], int(v, 16)) for a, v, _ in result["writes"]]
    assert got == expected, got
    assert not result["rejected"]
    assert result["fault_name"] == "BOUNDS", result
    assert result["dr5"] == hdmi_program.SENTINEL
    assert int(result["dr6"], 16) == 0x00010280
    print("BRIDGE_PROGRAM_OK")


if __name__ == "__main__":
    main()
