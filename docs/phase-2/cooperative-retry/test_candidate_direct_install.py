"""Native fixed-profile installation on banked RAM; no live/board operations."""
import hashlib

from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame
from hardware.integrity32 import integrity32
from hardware.test_wukong_upload_fsm import _install_amaranth_elaboration_caches
from candidate_test_support import module


def test_native_direct_installation_on_banked_ram():
    fixture = module("candidate_direct_install_fixture")
    image = fixture.prepare()
    dut = fixture.NativeDirectInstall(image)
    _install_amaranth_elaboration_caches()
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    wire = frame(namespace=image.services.namespace_identity, slot=5,
                 session=9, request=4, ticket=1, payload=image.payload)
    base = fixture.DESTINATION
    count = len(image.payload_words)

    async def bench(ctx):
        core, mem = dut.core, dut.memory
        u = dut.adapter.ingress
        r, w = u.receiver, u.receiver.window
        await ctx.tick().repeat(3)
        ctx.set(dut.held, 0)
        sent = 0
        received, localized, target_retired = [], [], []
        # Observation only: this mirrors actual commits; it never serves reads.
        descriptor = list(image.words[20:24])
        peer = list(image.words[24:28])
        publications = 0
        saw_setup = saw_verified = saw_held = False
        tail = []
        for cycle in range(100000):
            ctx.set(u.byte_valid, sent < len(wire))
            if sent < len(wire):
                ctx.set(u.byte, wire[sent])
                if ctx.get(u.byte_ready):
                    sent += 1
            assert not ctx.get(dut.bus_error), f"Unaccepted CPU RAM request at cycle {cycle}"
            assert not ctx.get(dut.adapter.memory_error)
            assert not ctx.get(u.protocol_error)
            assert not ctx.get(core.fault_catastrophic)
            assert not ctx.get(core.fault_valid), (
                f"Native fault {ctx.get(core.fault):#x} at {ctx.get(core.imem_addr):#x}; "
                f"received={len(received)}, localized={localized}, "
                f"owned={ctx.get(w.owned)}, held={ctx.get(r.inspection_held)}, tail={tail}")
            if ctx.get(w.start_accepted):
                saw_setup = True
                assert ctx.get(w.frozen_namespace) == image.services.namespace_identity
                assert ctx.get(w.frozen_base) == base
                assert ctx.get(w.frozen_words) == count
                assert ctx.get(w.frozen_owner) != 0
            saw_verified |= bool(ctx.get(r.verified))
            held = bool(ctx.get(r.inspection_held))
            saw_held |= held
            if ctx.get(mem.commit):
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                source = ctx.get(mem.commit_source)
                assert address < 0x20000, "Unexpected staging write"
                if base <= address < base + count*4:
                    assert source == 4, "CPU/host bypassed receiver custody"
                    if held:
                        assert saw_verified and ctx.get(w.drained) == 0
                        localized.append((address, value))
                    else:
                        assert not saw_verified
                        received.append((address, value))
                if 80 <= address < 96:
                    unchanged_location = (publications == 1 and address == 84 and
                                          value == descriptor[1])
                    if ((address < 92 and not unchanged_location) or
                            (address == 92 and publications == 0)):
                        assert held and ctx.get(w.drained)
                        assert len(localized) == 2
                    descriptor[(address-80)//4] = value
                    if address == 88 and value == integrity32(descriptor[0], descriptor[1]):
                        assert descriptor[:3] == [
                            base // 4, (count-1) | (7 << 21),
                            integrity32(base // 4, (count-1) | (7 << 21))]
                        publications += 1
                if 96 <= address < 112:
                    peer[(address-96)//4] = value
                    assert peer == list(image.words[24:28]), "Peer entry changed"
            if ctx.get(core.retire_valid):
                nia = ctx.get(core.retire_nia)
                tail.append(hex(nia))
                tail = tail[-8:]
                if base <= nia < base + count*4:
                    assert not ctx.get(w.owned), "Target executed before custody release"
                    assert publications == 1, "Target executed before SR publication"
                    target_retired.append(nia)
            if ctx.get(core.debug_dr_words[15]) == 99:
                assert ctx.get(core.debug_dr_words[1]) == 0
                assert ctx.get(core.debug_dr_words[2]) == 77
                assert ctx.get(core.debug_dr_words[0]) == 0
                assert saw_setup and saw_verified and saw_held
                assert not ctx.get(w.owned) and not ctx.get(r.inspection_held)
                assert sent == len(wire)
                assert publications == 1 and len(target_retired) >= 3
                assert descriptor[:3] == [
                    base // 4, (count-1) | (7 << 21),
                    integrity32(base // 4, (count-1) | (7 << 21))]
                assert received == [(base+i*4, value)
                                    for i, value in enumerate(image.payload_words)]
                assert localized == [
                    (base+(count-2+i)*4, value)
                    for i, value in enumerate(image.expected_caps)]
                assert peer == list(image.words[24:28])
                assert ctx.get(r.measured_digest) == int.from_bytes(
                    hashlib.sha256(image.payload).digest(), "big")
                return
            await ctx.tick()
        raise AssertionError(
            f"No native completion: pc={ctx.get(core.imem_addr):#x}, "
            f"received={len(received)}, localized={localized}, "
            f"publications={publications}, sent={sent}/{len(wire)}")

    sim.add_testbench(bench)
    sim.run()
