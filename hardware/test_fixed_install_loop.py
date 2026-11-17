"""One native installation, not generic linking or a production fabric proof."""
import pytest
from amaranth import Module, Mux, Signal
from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.configured_m_control import MControlRecipient
from hardware.direct_receive_uart import DirectReceiveUART
from hardware.direct_receive_protocol import frame
from hardware.receiver_context_binding import ReceiverServiceBinding, ReceiverContextBinding
from hardware.receiver_register_ports import ReceiverRegisterPorts, validate_receiver_map
from hardware.receiver_setup_port import ReceiverSetupPort
from hardware.fault_entry import FaultBootBinding
from hardware.hw_types import make_gt, GT_TYPE_INFORM, PERM_MASK_E, M_BIT_PORT
from hardware.integrity32 import integrity32
from hardware.fixed_install_trial import PAYLOAD_SOURCE, sources, name_words
from hardware.test_sr_make_inform_core import compile_words
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD

EVIDENCE, INSPECTION, SETUP = 0x40010000, 0x40010100, 0x40010200


@pytest.mark.parametrize("case", ["success", "bad_payload", "wrong_assignment", "delayed_write", "wrong_setup_caller"])
def test_native_fixed_installation(case):
    mem = guarded_fixture()
    # This new image has no borrowed fixture's User Thread/target in CR1/CR2.
    mem[0x1000+245*4] = 0
    mem[0x1000+246*4] = 0
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    namespace = sum(mem.get(i*4, 0) << (32*i) for i in range(4))
    words = compile_words(PAYLOAD_SOURCE)
    sr_source, system_source, payload, expected_caps = sources(words, namespace)
    sr, system = compile_words(sr_source), compile_words(system_source)
    assert len(sr) <= 2048 and len(system) <= 2048
    boot = compile_words("""abstraction test.Boot {
capabilities { SELF E, test.System E }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 IADD DR15, DR0, #99
done:
 BRANCH done
}
}""")
    def descriptor(slot, base, limit, version):
        authority = limit | (version << 21)
        mem.update({slot*16: base, slot*16+4: authority,
                    slot*16+8: integrity32(base, authority), slot*16+12: 0})
    for slot, base, code, seq in [(3, 0x2000, boot, 73), (7, 0x4000, system, 3), (4, 0x6000, sr, 7)]:
        mem.update({base+i*4: word for i, word in enumerate(code)})
        descriptor(slot, base//4, len(code)-1, seq)
    for slot, name in [(5, "test.Installed"), (6, "test.LazyPeer")]:
        for i, word in enumerate(name_words(name)):
            mem[slot*16+i*4] = word
    if case == "wrong_assignment":
        mem[6*16] ^= 1
    before = {address: mem[address] for address in range(80, 112, 4)}
    for slot, base, limit in [(13, M_BIT_PORT, 0), (14, EVIDENCE, 33),
                              (15, INSPECTION, 15), (16, SETUP, 31)]:
        descriptor(slot, base, limit, 0)
    def gt(slot, rights, version=0):
        return make_gt(GT_TYPE_INFORM, rights, slot, version)
    sr_gt, system_gt = gt(4, PERM_MASK_E, 7), gt(7, PERM_MASK_E, 3)
    for base, code, caps in [
        (0x2000, boot, [gt(3, PERM_MASK_E, 73), system_gt]),
        (0x4000, system, [system_gt, sr_gt, gt(13, 2), gt(14, 1), gt(16, 3)]),
        (0x6000, sr, [sr_gt, gt(13, 2), gt(1, 3, 46), gt(14, 1), gt(15, 3)]),
    ]:
        for i, value in enumerate(caps):
            mem[base+(len(code)-len(caps)+i)*4] = value
    image = [mem.get(i*4, 0) for i in range(32768)]
    binding = ReceiverServiceBinding.from_image(image, namespace_base=0,
                                               system_slot=3 if case == "wrong_setup_caller" else 7, sr_slot=4)
    recipients = [MControlRecipient.from_image(image, namespace_base=0, slot=n) for n in (7, 4)]
    fault_boot = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64), thread_gt=0x03a30002,
        image_sha256=binding.system.image_sha256, resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, fault_boot_binding=fault_boot,
                      m_control_recipients=recipients, checked_memory=True, memory_bytes=131072)
    origin = ReceiverContextBinding([binding])
    validate_receiver_map(EVIDENCE, INSPECTION, SETUP)
    uart = DirectReceiveUART(pool_base=0x8000, pool_words=4096)
    receiver = uart.receiver
    ports = ReceiverRegisterPorts(core, receiver, origin, services=[binding.services],
                                  evidence_base=EVIDENCE, inspection_base=INSPECTION)
    setup = ReceiverSetupPort(core, receiver, origin, services=[binding.services], base=SETUP)
    top = Module()
    top.submodules.core, top.submodules.origin, top.submodules.uart = core, origin, uart
    top.submodules.ports, top.submodules.setup = ports, setup
    ram_data, ram_valid = Signal(32), Signal()
    top.d.comb += [
        origin.namespace_view.eq(core.receiver_namespace_view), origin.code_view.eq(core.receiver_code_view),
        origin.thread_view.eq(core.receiver_thread_view),
        core.device_read_fault.eq(ports.read_fault | setup.read_fault),
        core.device_write_fault.eq(ports.write_fault | setup.write_fault),
        core.dmem_rd_data.eq(Mux(ports.read_valid, ports.read_data,
                                Mux(setup.read_valid, setup.read_data, ram_data))),
        core.dmem_rd_valid.eq(ports.read_valid | setup.read_valid | ram_valid),
    ]
    wire_payload = payload if case != "bad_payload" else bytes([payload[0] ^ 1]) + payload[1:]
    wire = frame(namespace=namespace, slot=5, session=9, request=4, ticket=1, payload=wire_payload)

    async def bench(ctx):
        w, h = receiver.window, receiver.hasher
        # Dedicated initially-free test range; this does not prove all-writer
        # arbitration, allocator admission or production reservation safety.
        ctx.set(w.fabric_quiescent, 1)
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        ctx.set(h.read_ready, 1)
        sent, pending_read, delayed = 0, None, 0
        writes, published, saw_held = [], False, False
        sr_tail = []
        for cycle in range(100000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4: 0x27000001, 8: 0x17000001}.get(pc, mem.get(pc, 0)))
            ctx.set(core.imem_valid, 1)
            ctx.set(uart.byte_valid, sent < len(wire))
            ctx.set(uart.byte, wire[sent] if sent < len(wire) else 0)
            if sent < len(wire) and ctx.get(uart.byte_ready):
                sent += 1
            held = bool(ctx.get(receiver.inspection_held))
            if ctx.get(core.retire_valid) and ctx.get(origin.service) == sr_gt:
                sr_tail.append((hex(ctx.get(core.retire_nia)),
                                [hex(ctx.get(core.debug_dr_words[i])) for i in (1, 2, 3)]))
                sr_tail = sr_tail[-6:]
            saw_held |= held
            wait = case == "delayed_write" and held and ctx.get(w.mem_valid) and delayed < 40
            if wait:
                delayed += 1
            ctx.set(w.mem_ready, not wait)
            ctx.set(w.mem_done, not wait)
            if ctx.get(w.mem_valid) and not wait:
                address, data = ctx.get(w.mem_address), ctx.get(w.mem_data)
                assert 0x8000 <= address < 0x8000 + len(payload)
                mem[address] = data
                if held:
                    writes.append((address, data))
            ctx.set(h.data_valid, pending_read is not None)
            if pending_read is not None:
                ctx.set(h.data, mem[pending_read])
                pending_read = None
            if ctx.get(h.read_valid):
                pending_read = ctx.get(h.address)
            # A competing write to the reservation is never admitted, even
            # while the dedicated SR writer is stalled.
            ctx.set(w.other_valid, held)
            ctx.set(w.other_address, 0x8000)
            ctx.set(w.other_data, 0xdeadbeef)
            if held:
                assert ctx.get(w.other_rejected) and not ctx.get(w.other_ready)
                assert ctx.get(w.owned)
            if ctx.get(core.fault_valid):
                if case == "wrong_setup_caller":
                    assert ctx.get(core.fault) == 2
                    assert not ctx.get(w.owned) and not writes and not sent
                    assert all(mem[a] == value for a, value in before.items())
                    return
                pytest.fail(f"native fault {ctx.get(core.fault)} pc={pc:#x} cycle={cycle} "
                            f"origin={ctx.get(origin.service):#x} code={ctx.get(core.receiver_code_view):#x} "
                            f"owned={ctx.get(w.owned)} held={held}")
            if ctx.get(core.debug_dr_words[15]) == 99:
                if case in ("success", "delayed_write"):
                    assert ctx.get(core.debug_dr_words[1]) == 0, (
                        ctx.get(receiver.verified), ctx.get(receiver.digest_error), sr_tail)
                    assert ctx.get(core.debug_dr_words[2]) == 77
                    assert published and saw_held and not ctx.get(w.owned)
                    assert writes == [(0x8000+(len(words)-2+i)*4, value) for i, value in enumerate(expected_caps)]
                    expected = words[:-2] + expected_caps
                    assert [mem[0x8000+i*4] for i in range(len(words))] == expected
                    assert mem[80] == 0x2000 and mem[84] == ((len(words)-1) | (7 << 21))
                    assert mem[88] == integrity32(mem[80], mem[84])
                    # Normal execution may populate the non-authoritative W3 cache.
                    assert not ctx.get(receiver.inspection_held)
                    assert ctx.get(core.debug_dr_words[0]) == 0
                    if case == "delayed_write":
                        assert delayed == 40
                else:
                    assert ctx.get(core.debug_dr_words[1]) != 0
                    assert not published and not writes and not saw_held
                    assert all(mem[a] == value for a, value in before.items())
                    assert ctx.get(w.owned)  # no unsafe automatic reuse on failure
                assert [mem[96+i*4] for i in range(4)] == [before[96+i*4] for i in range(4)]
                return
            selected = ctx.get(ports.selected) | ctx.get(setup.selected)
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) and not selected else None
            data = mem.get(address, 0)
            if ctx.get(core.dmem_wr_en):
                target, value = ctx.get(core.dmem_addr), ctx.get(core.dmem_wr_data)
                if not 0x40000000 <= target < 0x80000000:
                    assert not 0x8000 <= target < 0x8000 + len(payload), "CPU bypassed custody"
                    cache_rewrite = published and target == 84 and value == mem[84]
                    if (80 <= target < 92 and not cache_rewrite) or (target == 92 and not published):
                        assert held and ctx.get(w.drained), (
                            "publication escaped custody or raced writes", hex(target), hex(value),
                            hex(mem.get(target, 0)), published, hex(pc))
                        assert len(writes) == 2
                    mem[target] = value
                    if target == 88 and value == integrity32(mem[80], mem[84]):
                        assert mem[80] == 0x2000
                        published = True
            await ctx.tick()
            ctx.set(core.boot_start, 0)
            ctx.set(ram_valid, address is not None)
            ctx.set(ram_data, data)
        pytest.fail(f"native loop timed out, pc={ctx.get(core.imem_addr):#x}, UART={ctx.get(uart.state)}")
    sim = Simulator(top)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
