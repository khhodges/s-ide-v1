import gc
import warnings

from amaranth.sim import Simulator
from amaranth.hdl import UnusedElaboratable
import pytest

from hardware.sd_spi import SDSPIByte
from hardware.sd_card_testbench import crc


@pytest.mark.parametrize("fast,divider", [(False, 128), (True, 4)])
def test_production_dividers_mode_zero_and_latched_operands(fast, divider):
    d = SDSPIByte()
    sim = Simulator(d)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(d.fast, fast)
        ctx.set(d.tx, 0xa5)
        ctx.set(d.miso, 0)
        ctx.set(d.start, 1)
        await ctx.tick()
        ctx.set(d.start, 0)
        # Changing live inputs must not change accepted byte/clock parameters.
        ctx.set(d.tx, 0)
        ctx.set(d.fast, not fast)
        sent, rises, falls, previous = [], [], [], 0
        response = 0x3c
        for cycle in range(divider * 8 + 2):
            clock = ctx.get(d.sck)
            if clock and not previous:
                sent.append(ctx.get(d.mosi))
                rises.append(cycle)
            elif not clock and previous:
                falls.append(cycle)
            previous = clock
            if ctx.get(d.done):
                break
            # Drive MISO for the bit that will be sampled on the next rise.
            if not clock and len(sent) < 8:
                ctx.set(d.miso, (response >> (7 - len(sent))) & 1)
            await ctx.tick()
        assert sent == [int(bit) for bit in f"{0xa5:08b}"]
        assert len(rises) == len(falls) == 8
        assert rises[0] == divider // 2
        assert all(b - a == divider for a, b in zip(rises, rises[1:]))
        assert all(b - a == divider // 2 for a, b in zip(rises, falls))
        assert ctx.get(d.rx) == response
        assert ctx.get(d.ready) and not ctx.get(d.sck)
        ctx.set(d.start, 1)
        await ctx.tick()
        ctx.set(d.reset, 1)
        assert not ctx.get(d.sck) and ctx.get(d.mosi)
        await ctx.tick()
        assert not ctx.get(d.done) and not ctx.get(d.ready)
        ctx.set(d.reset, 0)
        assert ctx.get(d.ready)

    sim.add_testbench(bench)
    sim.run()


def test_crc_card_model_uses_standard_vectors_and_invalid_dividers_reject():
    assert crc(bytes.fromhex("4000000000"), 7, 0x09) << 1 | 1 == 0x95
    assert crc(bytes.fromhex("48000001aa"), 7, 0x09) << 1 | 1 == 0x87
    assert crc(b"123456789", 16, 0x1021) == 0x31c3
    # Rejected construction intentionally never elaborates the partial
    # object; collect it here rather than leak expected warnings to later tests.
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnusedElaboratable)
        for divider in (0, 1, 3, -2):
            with pytest.raises(ValueError):
                SDSPIByte(init_divider=divider)
        gc.collect()
