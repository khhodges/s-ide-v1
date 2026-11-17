"""Real reset/CALL/DREAD/DWRITE/RETURN through the isolated evidence decoder."""
import pytest
import hashlib
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.direct_lump_receiver import DirectLumpReceiver
from hardware.receiver_register_ports import ReceiverRegisterPorts
from hardware.receiver_context_binding import ReceiverServiceBinding, ReceiverContextBinding
from hardware.test_sr_make_inform_core import compile_words
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD
from hardware.integrity32 import integrity32
from hardware.hw_types import make_gt, GT_TYPE_INFORM, PERM_MASK_E, FaultType
from hardware.fault_entry import FaultBootBinding

BASE = 0x40010000  # test-only, not a production register assignment
CONTROL = BASE + 256


@pytest.mark.parametrize("case", ["read_slot", "read_status", "write", "reserved_word", "foreign_owner",
    "begin_end", "wrong_ticket", "early_begin", "bad_command", "stage_read", "write_while_held",
    "wrong_end_ticket", "missing_end_args"])
def test_native_evidence(case):
    instruction = "DWRITE DR2, CR1, #0" if case == "write" else f"DREAD DR2, CR1, #{34 if case == 'reserved_word' else 0 if case == 'read_status' else 5}"
    body = instruction + "\n IADD DR1, DR0, #0"
    def arguments(ticket):
        return f"""IADD DR2, DR0, #9
 DWRITE DR2, CR2, #1
 DWRITE DR0, CR2, #2
 IADD DR2, DR0, #4
 DWRITE DR2, CR2, #3
 IADD DR2, DR0, #{ticket}
 DWRITE DR2, CR2, #4
 DWRITE DR0, CR2, #5"""
    if case in ("begin_end", "wrong_ticket", "early_begin", "write_while_held",
                "wrong_end_ticket", "missing_end_args"):
        body = arguments(2 if case == "wrong_ticket" else 1) + """
 IADD DR2, DR0, #1
 DWRITE DR2, CR2, #0
 DREAD DR7, CR2, #0
 DREAD DR9, CR2, #6
 IADD DR1, DR7, #0"""
        if case in ("begin_end", "wrong_end_ticket", "missing_end_args"):
            if case != "missing_end_args":
                body += "\n " + arguments(2 if case == "wrong_end_ticket" else 1)
            body += """
 IADD DR2, DR0, #2
 DWRITE DR2, CR2, #0
 DREAD DR1, CR2, #0
 DREAD DR10, CR2, #6"""
        if case == "write_while_held":
            body += "\n DWRITE DR0, CR1, #0"
    elif case == "bad_command":
        body = "IADD DR2, DR0, #99\n DWRITE DR2, CR2, #0"
    elif case == "stage_read":
        body = "DREAD DR2, CR2, #1"
    reader = compile_words(f"""abstraction test.ReceiverReader {{
capabilities {{ SELF E, test.ReceiverEvidence RW, test.ReceiverControl RW }}
method Inspect() {{
 LOAD CR1, CR6, #1
 LOAD CR2, CR6, #2
 {body}
 RETURNAL #0
}}
}}""")
    caller = compile_words("""abstraction test.ReceiverCaller {
capabilities { SELF E, test.ReceiverReader E }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 IADD DR15, DR0, #99
done:
 BRANCH done
}
}""")
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    for base, words in [(0x2000, caller), (0x6000, reader)]:
        mem.update({base + i * 4: word for i, word in enumerate(words)})
    for slot, location, limit, version in [(3, 0x800, len(caller)-1, 73),
                                          (4, 0x1800, len(reader)-1, 7),
                                          (14, BASE, 63, 0), (15, CONTROL, 7, 0)]:
        authority = limit | (version << 21)
        mem.update({slot*16: location, slot*16+4: authority,
                    slot*16+8: integrity32(location, authority), slot*16+12: 0})
    sr_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_E, 4, 7)
    for base, words, caps in [(0x2000, caller, [0x4a490003, sr_gt]),
                             (0x6000, reader, [sr_gt, make_gt(GT_TYPE_INFORM, 3, 14),
                                              make_gt(GT_TYPE_INFORM, 3, 15)])]:
        for i, cap in enumerate(caps):
            mem[base + (len(words)-len(caps)+i)*4] = cap
    image = [mem.get(i*4, 0) for i in range(32768)]
    binding = ReceiverServiceBinding.from_image(image, namespace_base=0, system_slot=3, sr_slot=4)
    boot = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64),
        thread_gt=0x03a30002, image_sha256=binding.system.image_sha256,
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, fault_boot_binding=boot,
                      checked_memory=True, memory_bytes=131072)
    origin = ReceiverContextBinding([binding])
    receiver = DirectLumpReceiver(pool_base=0x8000, pool_words=256)
    ports = ReceiverRegisterPorts(core, receiver, origin, services=[binding.services],
                                  evidence_base=BASE, inspection_base=CONTROL)
    top = Module()
    top.submodules.core, top.submodules.origin = core, origin
    top.submodules.receiver, top.submodules.ports = receiver, ports
    ram_data, ram_valid = Signal(32), Signal()
    top.d.comb += [
        origin.namespace_view.eq(core.receiver_namespace_view),
        origin.code_view.eq(core.receiver_code_view), origin.thread_view.eq(core.receiver_thread_view),
        core.device_read_fault.eq(ports.read_fault),
        core.device_write_fault.eq(ports.write_fault),
        core.dmem_rd_data.eq(Mux(ports.read_valid, ports.read_data, ram_data)),
        core.dmem_rd_valid.eq(ports.read_valid | ram_valid),
    ]
    async def bench(ctx):
        w = receiver.window
        # Trusted setup fixture, NOT proof of native SYSTEM setup integration.
        owner = 0x03a30002 | (0x1000 << 32) | ((255 | (419 << 21)) << 64)
        if case == "foreign_owner":
            owner ^= 4 << 32  # identical GT, different physical Thread view
        for signal, value in [(w.authorized, 1), (w.fabric_quiescent, 1),
            (w.namespace, binding.namespace_identity), (w.owner, owner), (w.slot, 5),
            (w.session, 9), (w.request, 4), (w.ticket, 1), (w.base, 0x8000),
            (w.expected_digest, int.from_bytes(hashlib.sha256(bytes(range(256))).digest(), "big")),
            (w.allocation_words, 64), (w.payload_words, 64), (w.start, 1)]:
            ctx.set(signal, value)
        await ctx.tick()
        ctx.set(w.start, 0)
        if case in ("begin_end", "wrong_ticket", "write_while_held", "wrong_end_ticket", "missing_end_args"):
            # Real receive/write/hash through the controller, before boot.
            # This is not native SYSTEM setup or whole-fabric arbitration proof.
            h, sent, pending_read = receiver.hasher, 0, None
            for signal, value in [(w.packet_namespace, binding.namespace_identity),
                (w.packet_slot, 5), (w.packet_session, 9), (w.packet_request, 4),
                (w.packet_ticket, 1), (w.mem_ready, 1), (w.mem_done, 1), (h.read_ready, 1)]:
                ctx.set(signal, value)
            payload = bytes(range(256))
            for _ in range(2000):
                ctx.set(w.word_valid, sent < 64)
                ctx.set(w.word_offset, sent)
                ctx.set(w.word_data, int.from_bytes(payload[sent*4:sent*4+4], "little"))
                if sent < 64 and ctx.get(w.word_ready):
                    sent += 1
                if ctx.get(w.mem_valid):
                    mem[ctx.get(w.mem_address)] = ctx.get(w.mem_data)
                ctx.set(h.data_valid, pending_read is not None)
                if pending_read is not None:
                    ctx.set(h.data, mem[pending_read])
                    pending_read = None
                if ctx.get(h.read_valid):
                    pending_read = ctx.get(h.address)
                if ctx.get(receiver.verified):
                    break
                await ctx.tick()
            else:
                pytest.fail("fixture receipt did not verify")
            ctx.set(w.word_valid, 0)
            ctx.set(h.data_valid, 0)
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        saw_probe = False
        for cycle in range(30000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            saw_probe |= bool(ctx.get(ports.selected))
            if ctx.get(core.fault_valid):
                assert case in ("write", "reserved_word", "foreign_owner", "bad_command", "stage_read", "write_while_held")
                assert saw_probe
                assert ctx.get(core.fault) == (FaultType.PERM_W if case in ("write", "bad_command", "write_while_held") else FaultType.PERM_R)
                assert ctx.get(core.debug_dr_words[15]) != 99
                assert not ctx.get(core.device_write_request)
                if case == "write_while_held":
                    assert ctx.get(receiver.inspection_held)
                    assert ctx.get(w.owned)
                return
            if ctx.get(core.debug_dr_words[15]) == 99:
                assert case in ("read_slot", "read_status", "begin_end", "wrong_ticket", "early_begin",
                                "wrong_end_ticket", "missing_end_args")
                assert saw_probe
                if case in ("read_slot", "read_status"):
                    assert ctx.get(core.debug_dr_words[1]) == 0
                    assert ctx.get(core.debug_dr_words[2]) == (5 if case == "read_slot" else 3)
                    assert not ctx.get(receiver.verified)  # successful read ≠ verified payload
                else:
                    assert ctx.get(core.debug_dr_words[1]) == (0 if case == "begin_end" else 1)
                    began = case in ("begin_end", "wrong_end_ticket", "missing_end_args")
                    assert ctx.get(core.debug_dr_words[7]) == (0 if began else 1)
                    assert ctx.get(core.debug_dr_words[9]) == int(began)
                    assert ctx.get(receiver.inspection_held) == (case in ("wrong_end_ticket", "missing_end_args"))
                    assert ctx.get(w.owned)
                assert ctx.get(core.debug_cr_words[1][0]) != make_gt(GT_TYPE_INFORM, 3, 14)
                assert ctx.get(core.debug_cr_words[2][0]) != make_gt(GT_TYPE_INFORM, 3, 15)
                return
            selected = ctx.get(ports.selected)
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) and not selected else None
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                address_wr = ctx.get(core.dmem_addr)
                assert not BASE <= address_wr < BASE + 256
                if not CONTROL <= address_wr < CONTROL + 32:
                    mem[address_wr] = ctx.get(core.dmem_wr_data)
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(ram_valid, address is not None)
            ctx.set(ram_data, data)
        pytest.fail("native evidence access did not finish")
    sim = Simulator(top)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
