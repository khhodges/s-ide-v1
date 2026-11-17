import hashlib
import pytest
from amaranth.sim import Simulator
from hardware.direct_receive_sha256 import DirectReceiveSHA256


@pytest.mark.parametrize("words", [16, 64, 128, 32768])
def test_actual_ram_hash(words):
    dut = DirectReceiveSHA256()
    payload = bytes((i * 13 + 7) & 255 for i in range(words * 4))
    expected = int.from_bytes(hashlib.sha256(payload).digest(), "big")
    async def bench(ctx):
        ctx.set(dut.base, 0x1000)
        ctx.set(dut.words, words)
        ctx.set(dut.start, 1)
        await ctx.tick()
        ctx.set(dut.start, 0)
        ctx.set(dut.base, 0xfffffffc)  # accepted inputs are frozen
        ctx.set(dut.words, 0)
        pending = None
        reads = 0
        for cycle in range(words * 16 + 1000):
            ctx.set(dut.read_ready, cycle % 3 != 0)
            ctx.set(dut.data_valid, 0)
            if pending is not None and cycle % 5 == 0:
                ctx.set(dut.data_valid, 1)
                ctx.set(dut.data, int.from_bytes(payload[pending:pending + 4], "little"))
                pending = None
            if ctx.get(dut.read_valid) and ctx.get(dut.read_ready):
                assert pending is None
                pending = ctx.get(dut.address) - 0x1000
                assert 0 <= pending < len(payload)
                reads += 1
            if ctx.get(dut.done):
                assert not ctx.get(dut.error)
                assert ctx.get(dut.digest) == expected
                assert reads == words
                return
            await ctx.tick()
        pytest.fail("SHA timeout")
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
