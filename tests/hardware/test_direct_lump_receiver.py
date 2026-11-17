import hashlib
import pytest
from amaranth.sim import Simulator
from hardware.direct_lump_receiver import DirectLumpReceiver


@pytest.mark.parametrize("case", ["valid", "bad_digest", "cancel_hash", "localize"])
def test_received_ram_evidence(case):
    dut = DirectLumpReceiver(pool_base=0x1000, pool_words=128)
    w, h = dut.window, dut.hasher
    data = bytes(range(256))
    expected = int.from_bytes(hashlib.sha256(data).digest(), "big")
    async def bench(ctx):
        for signal, value in [(w.base, 0x1000), (w.allocation_words, 128 if case == "localize" else 64),
                (w.payload_words, 64), (w.authorized, 1), (w.fabric_quiescent, 1),
                (w.namespace, 0x1234), (w.packet_namespace, 0x1234),
                (w.slot, 3), (w.packet_slot, 3),
                (w.owner, 0x02000002 | (0x30000 << 32) | (255 << 64)),
                (w.session, 1), (w.request, 1), (w.ticket, 1),
                (w.packet_session, 1), (w.packet_request, 1), (w.packet_ticket, 1),
                (w.expected_digest, expected ^ (case == "bad_digest")), (w.start, 1)]:
            ctx.set(signal, value)
        await ctx.tick()
        ctx.set(w.start, 0)
        ctx.set(w.expected_digest, 0)  # must not change the accepted digest
        ram = {}
        sent = 0
        pending = None
        cancelled = False
        for cycle in range(4000):
            ctx.set(w.word_valid, sent < 64)
            ctx.set(w.word_offset, sent)
            ctx.set(w.word_data, int.from_bytes(data[sent * 4:sent * 4 + 4], "little"))
            ctx.set(w.mem_ready, 1)
            ctx.set(w.mem_done, 1)
            if ctx.get(w.word_valid) and ctx.get(w.word_ready):
                sent += 1
            if ctx.get(w.mem_valid):
                ram[ctx.get(w.mem_address)] = ctx.get(w.mem_data)
            ctx.set(h.read_ready, 1)
            ctx.set(h.data_valid, pending is not None)
            if pending is not None:
                ctx.set(h.data, ram[pending])
                pending = None
            if ctx.get(h.read_valid):
                pending = ctx.get(h.address)
            if ctx.get(h.busy):
                assert not ctx.get(w.mem_valid)
                ctx.set(w.other_valid, 1)
                ctx.set(w.other_address, 0x1000)
                assert ctx.get(w.other_rejected)
                assert not ctx.get(dut.verified)
                if case == "cancel_hash" and not cancelled:
                    ctx.set(w.cancel, 1)
                    ctx.set(dut.release, 1)
                    assert ctx.get(dut.control_rejected)
                    cancelled = True
            if cancelled and not ctx.get(h.busy):
                assert not ctx.get(dut.verified)
                assert ctx.get(w.owned)
                return
            if ctx.get(dut.verified) or ctx.get(dut.digest_error):
                assert ctx.get(dut.verified) == (case in ("valid", "localize"))
                assert ctx.get(dut.digest_error) == (case == "bad_digest")
                assert ctx.get(dut.measured_digest) == expected
                assert ctx.get(w.owned)
                for index, value in [(1, 0x1234), (5, 3), (7, 0x1000), (9, 64),
                                     (10, 64), (14, 1), (16, (expected ^ (case == "bad_digest")) >> 224),
                                     (31, expected & 0xffffffff), (32, 0x30000), (33, 255)]:
                    ctx.set(dut.evidence_index, index)
                    assert ctx.get(dut.evidence_word) == value
                if case == "localize":
                    from tests.hardware.receiver_localization_checks import check_localization
                    await check_localization(ctx, dut)
                return
            await ctx.tick()
            ctx.set(w.cancel, 0)
            ctx.set(dut.release, 0)
        pytest.fail("receive/hash did not finish")
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
