"""Reset-admitted full-core CR5 tuple readback; no debug register injection."""
import json
import subprocess

from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.integrity32 import integrity32
from hardware.hw_types import make_gt, GT_TYPE_INFORM, M_BIT_PORT
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD
from hardware.configured_m_control import MControlRecipient
from hardware.fault_entry import FaultBootBinding


def test_cr5_tuple_outform_readback_clears_cache_and_consumes_m():
    source = """abstraction test.Tuple {
capabilities { SELF E, ide.MControl W }
method Run() {
    LOAD CR11, CR6, #1
    IADD DR2, DR0, #9
    SHL DR2, DR2, #16
    IADD DR3, DR0, #132
    SHL DR3, DR3, #24
    IADD DR2, DR2, DR3
    IADD DR2, DR2, #42
    DWRITE DR2, CR5, #0
    IADD DR6, DR0, #257
    SHL DR6, DR6, #6
    IADD DR6, DR6, #32
    DWRITE DR6, CR11, #0
    LOAD CR1, CR5, #0
    DWRITE DR6, CR11, #0
    SAVE CR1, CR5, #0
    DREAD DR7, CR5, #0
    DWRITE DR0, CR5, #0
    IADD DR15, DR0, #99
done:
    BRANCH done
}
}"""
    js = """const C=require('./simulator/cloomc_compiler');
const b=require('./simulator/lump_builder');
const c=new C().compile(JSON.parse(process.argv[1]),[]);
if(c.errors.length)throw Error(JSON.stringify(c.errors));
console.log(JSON.stringify(Array.from(b.buildLump(c).words)));"""
    words = json.loads(subprocess.check_output(
        ["node", "-e", js, json.dumps(source)], text=True))
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)  # 128 KiB aperture
    for i, word in enumerate(words):
        mem[0x2000 + i * 4] = word
    # Retain the fixture's admitted executable identity, update its extent.
    authority = (len(words) - 1) | (73 << 21)
    mem.update({48: 0x800, 52: authority, 56: integrity32(0x800, authority)})
    mem.update({208: M_BIT_PORT, 212: 0,
                216: integrity32(M_BIT_PORT, 0), 220: 0})
    mem[0x2000 + (len(words) - 2) * 4] = 0x4A490003
    mem[0x2000 + (len(words) - 1) * 4] = make_gt(GT_TYPE_INFORM, 2, 13, 0, 0)
    image = [mem.get(i * 4, 0) for i in range(32768)]
    recipient = MControlRecipient.from_image(image, namespace_base=0, slot=3)
    binding = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64),
        thread_gt=0x03a30002, image_sha256=recipient.image_sha256,
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, m_control_recipients=[recipient],
                      fault_boot_binding=binding, checked_memory=True,
                      memory_bytes=131072)
    sim = Simulator(core)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        for cycle in range(8000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            assert not ctx.get(core.fault_valid), (
                cycle, hex(pc), ctx.get(core.fault), ctx.get(core.boot_state),
                [hex(ctx.get(w)) for w in core.debug_cr_words[15]],
                hex(ctx.get(core.dmem_addr)))
            if ctx.get(core.debug_dr_words[15]) == 99:
                assert ctx.get(core.debug_cr_words[1][0]) == 0x8409002A
                assert ctx.get(core.debug_cr_words[1][1]) == 0
                assert ctx.get(core.debug_cr_words[1][2]) == 0
                assert ctx.get(core.debug_dr_words[7]) == 0x0409002A
                assert not (ctx.get(core.dbg_m_bit_state) & (1 << 5))
                assert mem[ctx.get(core.debug_cr_words[5][1])] == 0
                return
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                mem[ctx.get(core.dmem_addr)] = ctx.get(core.dmem_wr_data)
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(core.dmem_rd_valid, address is not None)
            ctx.set(core.dmem_rd_data, data)
        raise AssertionError("CR5 tuple readback timed out")

    sim.add_testbench(bench)
    sim.run()
