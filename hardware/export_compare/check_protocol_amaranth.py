"""Amaranth production-top check of the comparison stimulus (short delays).

Uses the sim_genesis_bytes elaboration from hardware/test_genesis_runtime_image.py
to confirm the upload/FINISH/START sequence admits the HDMI image and that the
program writes the HDMI registers and ends in the deliberate BOUNDS fault.
This is a protocol/program pre-check only; the netlist comparison is separate.
"""
import sys
from pathlib import Path

from amaranth.sim import Simulator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hardware.gen_rtlil import install_elaboration_caches
from hardware.guarded_build_profile import GENESIS_NAME, build_inputs
from hardware.hw_types import FaultType
from hardware.wukong_top import ChurchWukongXC7A100T

import gen_stimulus
import hdmi_program


def main():
    parts = gen_stimulus.build(frame_delay=(1, 3), clear_delay=(1, 1000))
    kwargs, _ = build_inputs(GENESIS_NAME)
    kwargs.update(sim_mode=True, sim_genesis_bytes=True, clk_freq=100, baud=1,
                  clock_mode="direct")
    top = ChurchWukongXC7A100T(**kwargs)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    runtime = top.model_runtime
    a, bridge, core = runtime.admission, runtime.bridge, runtime.core
    ctl, rx = a.control, top.sim_genesis_rx
    hdmi = top.model_hdmi

    async def bench(ctx):
        async def send(data):
            for byte in data:
                ctx.set(rx.data, byte)
                ctx.set(rx.valid, 1)
                await ctx.tick()
            ctx.set(rx.valid, 0)
            await ctx.tick()

        await send(parts["status"])
        await ctx.tick().repeat(100)
        up = parts["upload"]
        await send(up[:23])
        await ctx.tick().repeat(20)
        assert ctx.get(bridge.held) and ctx.get(ctl.state) == ctl.LOADING
        ctx.set(bridge.execution_clock_enabled, 0)
        await send(up[23:])
        await ctx.tick().repeat(100)
        assert ctx.get(ctl.words_received) == 32768
        await send(parts["finish"])
        await ctx.tick().repeat(100)
        for _ in range(220000):
            if ctx.get(ctl.state) != ctl.VERIFYING:
                break
            await ctx.tick()
        assert ctx.get(ctl.state) == ctl.READY, ctx.get(ctl.state)
        print("image verified READY", flush=True)
        await ctx.tick().repeat(100)
        ctx.set(bridge.execution_clock_enabled, 1)
        await ctx.tick().repeat(2)
        await send(parts["start"])
        await ctx.tick().repeat(100)
        assert ctx.get(ctl.state) == ctl.RUNNING
        print("RUNNING", flush=True)
        for cycle in range(20000):
            if ctx.get(core.fault_valid):
                fault = ctx.get(core.fault)
                name = {int(f): f.name for f in FaultType}.get(fault)
                print("fault", name, "cycle", cycle,
                      "DR5", ctx.get(core.debug_dr_words[5]),
                      "DR6", hex(ctx.get(core.debug_dr_words[6])), flush=True)
                assert name == "BOUNDS"
                assert ctx.get(core.debug_dr_words[5]) == hdmi_program.SENTINEL
                assert ctx.get(core.debug_dr_words[6]) == 0x00010280
                print("PROTOCOL_PROGRAM_OK")
                return
            await ctx.tick()
        raise AssertionError("program did not reach the deliberate fault")

    sim.add_testbench(bench)
    sim.run()


if __name__ == "__main__":
    main()
