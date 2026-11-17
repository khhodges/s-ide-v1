import hashlib
import pytest
from amaranth.sim import Simulator
from hardware.direct_receive_protocol import frame
from hardware.direct_receive_uart import DirectReceiveUART
from tests.hardware.receiver_inspection_checks import check_inspection

NS = (1 << 127) | 123


@pytest.mark.parametrize("case", ["valid", "inspection", "larger", "magic", "namespace", "slot_high", "session",
    "request", "ticket", "length", "payload_corrupt", "truncated", "overrun"])
def test_uart_ingress_to_ram_hash(case):
    words = 256 if case == "larger" else 64
    d = DirectReceiveUART(pool_base=0x1000, pool_words=256)
    r, w, h = d.receiver, d.receiver.window, d.receiver.hasher
    payload = bytes(range(256)) * (words // 64)
    wire = bytearray(frame(namespace=NS, slot=3, session=9, request=4, ticket=1, payload=payload))
    changed = {"magic": 0, "namespace": 19, "slot_high": 22, "session": 24,
               "request": 32, "ticket": 36, "length": 44, "payload_corrupt": 50}
    if case in changed:
        wire[changed[case]] ^= 1
    if case == "truncated":
        wire = wire[:-1]
    async def bench(ctx):
        for signal, value in [(w.authorized, 1), (w.fabric_quiescent, 1),
            (w.namespace, NS), (w.slot, 3), (w.owner, 0x02000002),
            (w.session, 9), (w.request, 4), (w.ticket, 1),
            (w.base, 0x1000), (w.allocation_words, words), (w.payload_words, words),
            (w.expected_digest, int.from_bytes(hashlib.sha256(payload).digest(), "big")),
            (w.start, 1)]:
            ctx.set(signal, value)
        await ctx.tick()
        ctx.set(w.start, 0)
        ctx.set(r.inspection_session, 9)
        ctx.set(r.inspection_request, 4)
        ctx.set(r.inspection_ticket, 1)
        for command in (r.begin_inspection, r.end_inspection):
            ctx.set(command, 1)
            assert ctx.get(r.inspection_rejected)
            await ctx.tick()
            assert not ctx.get(r.inspection_held)
            assert not ctx.get(r.inspection_accepted)
            ctx.set(command, 0)
        cursor, read, writes = 0, None, []
        ram = {}
        for cycle in range(12000):
            ctx.set(d.byte_valid, cursor < len(wire))
            if cursor < len(wire):
                ctx.set(d.byte, wire[cursor])
            if cursor < len(wire) and ctx.get(d.byte_ready):
                cursor += 1
            ctx.set(d.byte_error, case == "overrun" and cursor >= 50)
            ctx.set(w.mem_ready, cycle % 3 == 0)
            ctx.set(w.mem_done, cycle % 3 == 0)
            if ctx.get(w.mem_valid) and ctx.get(w.mem_ready):
                addr, data = ctx.get(w.mem_address), ctx.get(w.mem_data)
                assert 0x1000 <= addr < 0x1000 + words * 4
                ram[addr] = data
                writes.append(addr)
            ctx.set(h.read_ready, 1)
            ctx.set(h.data_valid, read is not None)
            if read is not None:
                ctx.set(h.data, ram[read])
                read = None
            if ctx.get(h.read_valid):
                read = ctx.get(h.address)
            ctx.set(r.begin_inspection, ctx.get(h.busy))
            if ctx.get(h.busy):
                assert ctx.get(r.inspection_rejected)
                assert not ctx.get(r.inspection_held)
            if ctx.get(d.protocol_error):
                assert case not in ("valid", "inspection", "larger", "payload_corrupt", "truncated")
                if case != "overrun":
                    assert not writes
                assert not ctx.get(r.verified)
                return
            if ctx.get(r.verified) or ctx.get(r.digest_error):
                assert case in ("valid", "inspection", "larger", "payload_corrupt")
                assert ctx.get(r.verified) == (case in ("valid", "inspection", "larger"))
                assert len(writes) == words
                if case == "payload_corrupt":
                    ctx.set(r.begin_inspection, 1)
                    assert ctx.get(r.inspection_rejected)
                    await ctx.tick()
                    assert not ctx.get(r.inspection_held)
                    ctx.set(r.begin_inspection, 0)
                if case == "inspection":
                    await check_inspection(ctx, d)
                    return
                # A duplicate after complete receipt cannot restart the writer.
                ctx.set(d.byte_valid, 1)
                ctx.set(d.byte, 0x44)
                await ctx.tick()
                assert ctx.get(d.byte_rejected)
                assert not ctx.get(w.mem_valid)
                return
            if case == "truncated" and cycle == 2000:
                assert not ctx.get(r.verified)
                assert len(writes) == 63
                ctx.set(d.cancel, 1)
                await ctx.tick().repeat(3)
                assert ctx.get(w.drained)
                assert ctx.get(w.owned)
                return
            await ctx.tick()
        pytest.fail("UART test timed out")
    sim = Simulator(d)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
