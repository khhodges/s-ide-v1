"""Exact target SR bytes through reset, CALL and RETURN; no debug CR writes."""
import json
import subprocess
from pathlib import Path

import pytest
from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.integrity32 import integrity32
from hardware.hw_types import make_gt, GT_TYPE_INFORM, M_BIT_PORT, PERM_MASK_E
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD
from hardware.configured_m_control import MControlRecipient
from hardware.receiver_context_binding import ReceiverServiceBinding
from hardware.guarded_direct_receiver import ImageBoundDirectReceiver
from amaranth import Module
from hardware.fault_entry import FaultBootBinding


def compile_words(source):
    script = """const C=require('./simulator/cloomc_compiler');
const B=require('./simulator/lump_builder');
const c=new C().compile(JSON.parse(require('fs').readFileSync(0,'utf8')),[]);
if(c.errors.length)throw Error(JSON.stringify(c.errors));
console.log(JSON.stringify(Array.from(B.buildLump(c).words)));"""
    return json.loads(subprocess.check_output(
        ["node", "-e", script], input=json.dumps(source), text=True))


@pytest.mark.parametrize("case", ["complete", "unfinished", "absent", "stale", "null", "inform"])
def test_native_make_inform(case):
    sr = compile_words(Path("simulator/cloomc/security_regulator.cloomc").read_text())
    seq = 6 if case == "stale" else 7
    form = 1 if case == "inform" else 2
    value = 0 if case == "null" else (0x10000000 | (form << 25) | (seq << 16) | 5)
    caller = compile_words(f"""abstraction test.SRCaller {{
capabilities {{ SELF E, ide.SecurityRegulator E, ide.MControl W }}
method Run() {{
    IADD DR2, DR0, #{value >> 16}
    SHL DR2, DR2, #16
    IADD DR2, DR2, #{value & 65535}
    DWRITE DR2, CR5, #0
    LOAD CR11, CR6, #2
    IADD DR6, DR0, #257
    SHL DR6, DR6, #6
    IADD DR6, DR6, #32
    DWRITE DR6, CR11, #0
    LOAD CR1, CR5, #0
    DWRITE DR0, CR5, #0
    IADD DR1, DR0, #1
    LOAD CR11, CR6, #1
    CALL CR11, #8
    IADD DR15, DR0, #99
done:
    BRANCH done
}}
}}""")
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    for base, words in [(0x2000, caller), (0x6000, sr)]:
        for i, word in enumerate(words):
            mem[base + 4 * i] = word
    def descriptor(slot, location, limit, version):
        authority = limit | (version << 21)
        mem.update({slot * 16: location, slot * 16 + 4: authority,
                    slot * 16 + 8: integrity32(location, authority), slot * 16 + 12: 0})
    descriptor(3, 0x800, len(caller) - 1, 73)
    descriptor(4, 0x1800, len(sr) - 1, 7)
    descriptor(5, 0x1400, 63, 7)
    descriptor(13, M_BIT_PORT, 0, 0)
    if case == "unfinished":
        mem[5 * 16 + 8] ^= 1
    if case == "absent":
        for i in range(4):
            mem[5 * 16 + i * 4] = 0
    mem[0x5000] = 0xf8000100
    sr_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_E, 4, 7)
    control = make_gt(GT_TYPE_INFORM, 2, 13, 0)
    ns_gt = make_gt(GT_TYPE_INFORM, 3, 1, 46)
    for base, words, caps in [
        (0x2000, caller, [0x4a490003, sr_gt, control]),
        (0x6000, sr, [sr_gt, control, ns_gt]),
    ]:
        for i, cap in enumerate(caps):
            mem[base + (len(words) - len(caps) + i) * 4] = cap
    # Only destination-local c-list binding differs from the compiler output.
    assert [mem[0x6000 + 4 * i] for i in range(len(sr) - 3)] == sr[:-3]
    target_before = [mem[80 + i * 4] for i in range(4)]
    image = [mem.get(i * 4, 0) for i in range(32768)]
    recipients = [MControlRecipient.from_image(image, namespace_base=0, slot=n)
                  for n in (3, 4)]
    binding = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64),
        thread_gt=0x03a30002, image_sha256=recipients[0].image_sha256,
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, m_control_recipients=recipients,
                      fault_boot_binding=binding, checked_memory=True, memory_bytes=131072)
    origin_binding = ReceiverServiceBinding.from_image(
        image, namespace_base=0, system_slot=3, sr_slot=4)
    receiver = ImageBoundDirectReceiver(
        core, bindings=[origin_binding], pool_base=0x8000, pool_words=256)
    origin = receiver.origin
    top = Module()
    top.submodules.core = core
    top.submodules.receiver = receiver
    sim = Simulator(top)
    sim.add_clock(1e-6)
    async def bench(ctx):
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        # No CPU aperture decoder exists yet: requests cannot acquire authority
        # just because the core happens to be executing SR.
        ctx.set(receiver.guarded.access.setup, 1)
        saw_sr_origin = False
        for cycle in range(40000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            assert not ctx.get(core.fault_valid), (case, cycle, hex(pc), ctx.get(core.fault))
            assert not ctx.get(receiver.guarded.access.allow_setup)
            assert not ctx.get(receiver.guarded.ingress.receiver.window.owned)
            if ctx.get(origin.valid):
                assert ctx.get(origin.namespace) == origin_binding.namespace_identity
                assert ctx.get(origin.thread) == ctx.get(core.receiver_thread_view)
                if ctx.get(origin.service) == sr_gt:
                    saw_sr_origin = True
            if ctx.get(core.debug_dr_words[15]) == 99:
                assert saw_sr_origin
                # Bootstrap restores an XR view, not the configured E-only
                # service's X view. Do not silently widen service authority.
                assert ctx.get(core.receiver_code_view) & 0xffffffff == 0x52490003
                assert not ctx.get(origin.valid)
                assert ctx.get(origin.service) == 0
                status = {"unfinished": 8, "absent": 8, "stale": 7, "null": 3}.get(case, 0)
                assert ctx.get(core.debug_dr_words[1]) == status
                expected = (value & ~(3 << 25)) | (1 << 25) if case == "complete" else value
                assert ctx.get(core.debug_cr_words[1][0]) == expected
                if case == "complete":
                    assert ctx.get(core.debug_cr_words[1][1]) == 0x5000
                    assert ctx.get(core.debug_cr_words[1][2]) == 63 | (7 << 21)
                assert [mem[80 + i * 4] for i in range(4)] == target_before
                assert mem[ctx.get(core.debug_cr_words[5][1])] == 0
                assert not ctx.get(core.dbg_m_bit_state) & (1 << 5)
                return
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                mem[ctx.get(core.dmem_addr)] = ctx.get(core.dmem_wr_data)
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(core.dmem_rd_valid, address is not None)
            ctx.set(core.dmem_rd_data, data)
        pytest.fail("native SR call did not return")
    sim.add_testbench(bench)
    sim.run()
