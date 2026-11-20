"""Disposable native SWITCH/CHANGE replay; no image repair or live services.

The caller supplies accepted instruction inputs and an already-running context.
This is unit-level RTL evidence, not decoder, boot, or application qualification.
"""
import struct

from amaranth import Module
from amaranth.sim import Simulator

from hardware.change import ChurchChange
from hardware.decoder import ChurchDecoder
from hardware.hw_types import ChurchOpcode
from hardware.switch import ChurchSwitch


def replay(raw, crs, *, nia, code_base):
    """Run one accepted SWITCH against exact little-endian composition bytes."""
    memory = list(struct.unpack(f"<{len(raw) // 4}I", raw))
    crs = list(crs)
    change = ChurchChange(resident_word_locations=True, capacity_words=32768)
    switch = ChurchSwitch(resident_word_locations=True, capacity_words=32768)
    m = Module()
    m.submodules.change = change
    m.submodules.switch = switch
    m.submodules.decoder = decoder = ChurchDecoder()
    m.d.comb += [
        switch.cr_src.eq(decoder.cr_src),
        switch.target.eq(decoder.cr_dst),
        # This fixture supports only DR0 + unsigned compact immediate.
        switch.index.eq(decoder.immediate[4:14]),
        change.change_start.eq(switch.handoff_start),
        change.ordinary.eq(1),
        change.namespace_handoff.eq(switch.handoff_start),
        change.incoming_namespace.eq(switch.incoming_namespace),
        change.nia_current.eq(switch.accepted_nia),
        change.flags_in.eq(switch.accepted_flags),
        switch.handoff_done.eq(change.change_complete),
        switch.handoff_fault.eq(change.change_fault),
        switch.handoff_fault_type.eq(change.fault_type),
    ]
    result = dict(reads=[], writes=[], crs=crs, nia=[], consumed=False)

    def offset(address):
        assert address % 4 == 0 and 0 <= address < len(raw), hex(address)
        return address // 4

    async def bench(ctx):
        pending = None
        ctx.set(change.mem_wr_done, 1)
        ctx.set(change.active_thread_owned, 1)
        ctx.set(change.active_thread_base, (crs[12] >> 32) & 0xffffffff)
        ctx.set(change.code_base, code_base)
        instruction = memory[offset(nia)]
        ctx.set(decoder.instruction, instruction)
        ctx.set(decoder.instr_valid, 1)
        await ctx.delay(1e-9)
        assert ctx.get(decoder.exec_enable)
        assert ctx.get(decoder.is_church_op)
        assert ctx.get(decoder.church_op) == ChurchOpcode.SWITCH
        assert not ctx.get(decoder.fault_valid)
        # Invalid destination encodings must reach SWITCH unchanged and fault
        # before index use. Never translate legacy bytes into a valid opcode.
        if ctx.get(decoder.cr_dst) == 0:
            assert instruction & 0x400f == 0, "Replay supports only unsigned DR0 indexing"
        ctx.set(switch.cr6_m, 1)
        ctx.set(switch.target_m, 1)
        ctx.set(switch.nia_current, nia)
        for cycle in range(3000):
            ctx.set(switch.switch_start, cycle == 0)
            for unit in (change, switch):
                ctx.set(unit.cr15_namespace.as_value(), crs[15])
                ctx.set(unit.mem_rd_data, memory[offset(pending)] if pending is not None else 0)
                ctx.set(unit.mem_rd_valid, pending is not None)
                ctx.set(unit.cr_rd_data.as_value(), crs[ctx.get(unit.cr_rd_addr)])
            ctx.set(change.cr12_thread.as_value(), crs[12])
            ctx.set(change.dr_rd_data, ctx.get(change.dr_rd_addr) + 100)
            await ctx.delay(1e-9)
            for unit in (change, switch):
                ctx.set(unit.cr_rd_data.as_value(), crs[ctx.get(unit.cr_rd_addr)])
            await ctx.delay(1e-9)
            pending = (ctx.get(change.mem_rd_addr) if ctx.get(change.mem_rd_en) else
                       ctx.get(switch.mem_addr) if ctx.get(switch.mem_rd_en) else None)
            if pending is not None:
                offset(pending)
                result["reads"].append(pending)
            if ctx.get(change.mem_wr_en):
                address = ctx.get(change.mem_wr_addr)
                memory[offset(address)] = ctx.get(change.mem_wr_data)
                result["writes"].append(("mem", address))
            if ctx.get(change.cr_wr_en):
                address = ctx.get(change.cr_wr_addr)
                crs[address] = ctx.get(change.cr_wr_data.as_value())
                result["writes"].append(("cr", address))
            if ctx.get(change.nia_restore_en):
                result["nia"].append(ctx.get(change.nia_restore_val))
            if ctx.get(change.change_fault) or ctx.get(switch.switch_fault):
                result["fault"] = (ctx.get(change.fault_type) if ctx.get(change.change_fault)
                                   else ctx.get(switch.fault_type))
                result["stage"] = "change" if ctx.get(change.change_fault) else "switch"
                return
            if ctx.get(switch.switch_complete):
                result["fault"] = 0
                result["consumed"] = bool(ctx.get(switch.m_consume_en))
                return
            await ctx.tick()
        raise AssertionError("Prepared pair SWITCH did not terminate in 3000 cycles")

    sim = Simulator(m)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    result["raw"] = struct.pack(f"<{len(memory)}I", *memory)
    return result
