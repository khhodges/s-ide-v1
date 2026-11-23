"""Real SPI pins/card-model tests; no response/status injection into the RTL."""
import pytest
from amaranth.sim import Simulator

from hardware.genesis_runtime import runtime_module
from hardware.genesis_sd import (
    GenesisSD, SD_COMMAND, SD_STATUS, SD_ERROR, SD_BLOCK, SD_DATA, SD_INDEX,
    SD_BLOCK_COUNT, SD_BLOCK_BYTES,
)
from hardware.sd_protocol import (
    INIT, READ, WRITE, SYNC, ACK, CLEAR_BUFFER, REWIND, RESET,
    NO_CARD, NOT_READY, BLOCK_RANGE, BUFFER_INCOMPLETE, WRITE_PROTECTED,
    UNSUPPORTED_CARD, TIMEOUT, CARD_STATUS, CRC, WRITE_REJECTED, REMOVED, RESET_ABORTED,
)
from hardware.sd_card_testbench import SDCardModel, SDBus
from hardware.gen_rtlil import install_elaboration_caches


def fixture(*, fault=None, protected=False, transfer_divider=2):
    port = runtime_module("candidate_memory").Port("sd_test")
    # Speed up only SPI wire timing. All timeout ratios retain the approved
    # clock_hz-derived bounds. Production uses the fixed 128/4 dividers.
    d = GenesisSD(port, clock_hz=10000, init_divider=2,
                  transfer_divider=transfer_divider)
    install_elaboration_caches()
    sim = Simulator(d)
    sim.add_clock(1e-6)
    card = SDCardModel(d, fault=fault, protected=protected)
    sim.add_testbench(card.run, background=True)
    return d, sim, card


async def initialize(ctx, d, *, error=0):
    b = SDBus(ctx, d)
    ctx.set(d.enabled, 1)
    ctx.set(d.card_present, 1)
    await ctx.tick().repeat(4)
    await b.write(SD_COMMAND, INIT)
    await b.complete(error)
    return b


def test_real_spi_init_read_write_sync_and_buffer_byte_order():
    d, sim, card = fixture()

    async def bench(ctx):
        b = await initialize(ctx, d)
        assert ctx.get(d.ready)
        assert card.startup_clocks >= 80
        assert not card.bad_command_crc
        assert await b.read(SD_BLOCK_COUNT) == 32768
        assert await b.read(SD_BLOCK_BYTES) == 512
        # Pending results cannot be overwritten by a new operation.
        await b.write(SD_COMMAND, READ, valid=False)
        await b.write(SD_BLOCK, 7, valid=False)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_BLOCK, 7)
        await b.write(SD_COMMAND, READ)
        await b.read(SD_DATA, valid=False)
        await b.write(SD_BLOCK, 8, valid=False)
        await b.write(SD_COMMAND, CLEAR_BUFFER, valid=False)
        await b.complete()
        assert ctx.get(d.read_valid)
        expected = card.sectors[7]
        words = []
        for _ in range(128):
            words.append(await b.read(SD_DATA))
        actual = b"".join(w.to_bytes(4, "little") for w in words)
        assert actual == expected
        assert await b.read(SD_INDEX) == 128
        await b.read(SD_DATA, valid=False)
        await b.write(SD_COMMAND, REWIND, valid=False)  # ACK required first.
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, REWIND)
        assert await b.read(SD_DATA) == int.from_bytes(expected[:4], "little")
        await b.write(SD_COMMAND, CLEAR_BUFFER)
        await b.read(SD_DATA, valid=False)
        payload = bytes((i * 17 + 93) & 255 for i in range(512))
        for i in range(128):
            await b.write(SD_DATA, int.from_bytes(payload[i*4:i*4+4], "little"))
        assert await b.read(SD_INDEX) == 128 and ctx.get(d.write_full)
        await b.write(SD_DATA, 0, valid=False)
        await b.write(SD_BLOCK, 11)
        await b.write(SD_COMMAND, WRITE)
        await b.write(SD_DATA, 0, valid=False)
        await b.complete()
        assert card.writes == [(11, payload, True)]
        assert card.sectors[11] == payload
        assert not ctx.get(d.write_full)
        assert card.commands[-1] == (13, 0)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, WRITE)
        await b.complete(BUFFER_INCOMPLETE)
        assert len(card.writes) == 1
        assert ctx.get(d.ready), "Preflight failure must preserve initialization"
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, SYNC)
        await b.complete()
        assert card.commands[-1] == (13, 0)
        await ctx.tick().repeat(20)
        assert ctx.get(d.done) and not ctx.get(d.error)
        assert not card.bad_command_crc

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("fault,error", [
    ("bad_r7", UNSUPPORTED_CARD), ("sdsc", UNSUPPORTED_CARD),
    ("sdxc", UNSUPPORTED_CARD), ("no_crc_support", UNSUPPORTED_CARD),
    ("csd_internal_crc", CRC), ("csd_crc", CRC),
    ("no_response", TIMEOUT), ("init_idle", TIMEOUT),
    ("init_crc_status", CRC),
])
def test_initialization_failures(fault, error):
    d, sim, card = fixture(fault=fault)

    async def bench(ctx):
        b = await initialize(ctx, d, error=error)
        assert not ctx.get(d.ready)
        assert await b.read(SD_BLOCK_COUNT) == 0
        assert not ctx.get(d.read_valid)
        assert not card.bad_command_crc

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("fault,error,operation", [
    ("read_crc", CRC, READ), ("read_status", CARD_STATUS, READ),
    ("command_crc_status", CRC, READ), ("no_token", TIMEOUT, READ),
    ("write_rejected", WRITE_REJECTED, WRITE), ("write_busy", TIMEOUT, WRITE),
    ("card_status", CARD_STATUS, WRITE), ("sync_busy", TIMEOUT, SYNC),
])
def test_transfer_failures_and_bounded_waits(fault, error, operation):
    d, sim, card = fixture()

    async def bench(ctx):
        b = await initialize(ctx, d)
        await b.write(SD_COMMAND, ACK)
        if operation == WRITE:
            await b.write(SD_COMMAND, CLEAR_BUFFER)
            for i in range(128):
                await b.write(SD_DATA, i)
        await b.write(SD_BLOCK, 7)
        card.fault = fault
        await b.write(SD_COMMAND, operation)
        await b.complete(error)
        assert not ctx.get(d.ready) and not ctx.get(d.read_valid)
        assert not ctx.get(d.write_full)
        await b.read(SD_DATA, valid=False)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, READ)
        await b.complete(NOT_READY)
        assert not card.bad_command_crc

    sim.add_testbench(bench)
    sim.run()


def test_bus_faults_absent_media_preflight_protection_and_reset():
    d, sim, card = fixture(protected=True)

    async def bench(ctx):
        b = SDBus(ctx, d)
        ctx.set(d.enabled, 1)
        await b.write(SD_COMMAND, READ)
        await b.complete(NO_CARD)
        assert not card.commands
        await b.write(SD_COMMAND, ACK)
        for address in range(SD_COMMAND, 0x40000340):
            if address not in range(SD_COMMAND, SD_BLOCK_BYTES + 1, 4):
                await b.read(address, valid=False)
                await b.write(address, 1, valid=False)
        await b.read(SD_COMMAND, valid=False)
        for address in (SD_STATUS, SD_ERROR, SD_INDEX, SD_BLOCK_COUNT, SD_BLOCK_BYTES):
            await b.write(address, 1, valid=False)
        for value in (0, 9, 0x10001, 0xffffffff):
            await b.write(SD_COMMAND, value, valid=False)
        await b.write(SD_COMMAND, REWIND, valid=False)
        # Full-duplex bus requests are invalid and must be side-effect-free.
        ctx.set(d.bus.address, SD_COMMAND)
        ctx.set(d.bus.wdata, INIT)
        ctx.set(d.bus.read, 1)
        ctx.set(d.bus.write, 1)
        assert ctx.get(d.bus.error)
        await ctx.tick()
        ctx.set(d.bus.read, 0)
        ctx.set(d.bus.write, 0)
        assert not ctx.get(d.busy)
        b = await initialize(ctx, d)
        assert (await b.read(SD_STATUS)) & 128
        await b.write(SD_COMMAND, ACK)
        before = len(card.commands)
        await b.write(SD_COMMAND, WRITE)
        await b.complete(WRITE_PROTECTED)  # Protection before incomplete buffer.
        assert len(card.commands) == before and ctx.get(d.ready)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_BLOCK, 32768)
        await b.write(SD_COMMAND, READ)
        await b.complete(BLOCK_RANGE)
        assert len(card.commands) == before and ctx.get(d.ready)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, RESET)
        assert not ctx.get(d.done) and not ctx.get(d.ready)
        assert await b.read(SD_BLOCK) == 0 and await b.read(SD_INDEX) == 0
        ctx.set(d.enabled, 0)
        ctx.set(d.bus.read, 1)
        assert not ctx.get(d.bus.ready)
        await ctx.tick()
        ctx.set(d.bus.read, 0)
        ctx.set(d.enabled, 1)
        ctx.set(d.reset, 1)
        await ctx.tick()
        assert not ctx.get(d.bus.rvalid)
        assert ctx.get(d.cs_n) and not ctx.get(d.sck)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("action", ["remove", "reset", "global_reset"])
@pytest.mark.parametrize("phase", [
    "startup", "init_command", "read_token", "read_data", "read_crc",
    "write_data", "write_response", "write_busy", "sync_busy",
])
def test_abort_during_active_phases_cannot_publish_success(action, phase):
    d, sim, card = fixture()

    async def bench(ctx):
        operation = (INIT if phase in ("startup", "init_command") else
                     READ if phase.startswith("read") else
                     SYNC if phase == "sync_busy" else WRITE)
        if operation == INIT:
            b = SDBus(ctx, d)
            ctx.set(d.enabled, 1)
            ctx.set(d.card_present, 1)
            await ctx.tick().repeat(4)
        else:
            b = await initialize(ctx, d)
            await b.write(SD_COMMAND, ACK)
            await b.write(SD_BLOCK, 7)
            if operation == WRITE:
                await b.write(SD_COMMAND, CLEAR_BUFFER)
                for i in range(128):
                    await b.write(SD_DATA, i)
        if phase == "read_token":
            card.fault = "no_token"
        elif phase in ("write_busy", "sync_busy"):
            card.fault = phase
        await b.write(SD_COMMAND, operation)
        if phase == "startup":
            await ctx.tick().repeat(20)
        elif phase == "init_command":
            for _ in range(2000):
                if card.commands:
                    break
                await ctx.tick()
            assert card.commands
        elif phase in ("read_data", "read_crc"):
            count = 0
            for _ in range(20000):
                count += bool(ctx.get(d.protocol.buffer_wen))
                if count >= (512 if phase == "read_crc" else 1):
                    break
                await ctx.tick()
            assert count >= (512 if phase == "read_crc" else 1)
        elif phase in ("write_response", "write_busy"):
            for _ in range(20000):
                if card.writes:
                    break
                await ctx.tick()
            assert card.writes
            if phase == "write_busy":
                await ctx.tick().repeat(100)
        else:
            await ctx.tick().repeat(300)
        assert ctx.get(d.busy)
        if action == "remove":
            ctx.set(d.card_present, 0)
            await b.complete(REMOVED)
        elif action == "reset":
            await b.write(SD_COMMAND, RESET)
            await b.complete(RESET_ABORTED)
        else:
            ctx.set(d.reset, 1)
            await ctx.tick()
            assert not ctx.get(d.done) and not ctx.get(d.busy)
            ctx.set(d.reset, 0)
        assert not ctx.get(d.ready) and not ctx.get(d.read_valid)
        assert not ctx.get(d.write_full)
        await ctx.tick().repeat(100)
        assert not ctx.get(d.ready) and not ctx.get(d.busy)
        assert ctx.get(d.cs_n) and not ctx.get(d.sck)
        await b.read(SD_DATA, valid=False)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("operation", [READ, WRITE])
def test_whole_transfer_deadline_is_not_extended_by_progress(operation):
    # Deliberately slow the wire below the support bound: continuous payload
    # progress must not postpone the fixed 1.5-second operation deadline.
    d, sim, card = fixture(transfer_divider=4)

    async def bench(ctx):
        b = await initialize(ctx, d)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_BLOCK, 7)
        if operation == WRITE:
            await b.write(SD_COMMAND, CLEAR_BUFFER)
            for i in range(128):
                await b.write(SD_DATA, i)
        await b.write(SD_COMMAND, operation)
        for elapsed in range(15003):
            if ctx.get(d.done):
                break
            await ctx.tick()
        assert 14999 <= elapsed <= 15001
        await b.complete(TIMEOUT)
        assert not ctx.get(d.ready) and not ctx.get(d.read_valid)
        assert not ctx.get(d.write_full)

    sim.add_testbench(bench)
    sim.run()


def test_idle_removal_retains_result_but_reinsertion_requires_init():
    d, sim, card = fixture()

    async def bench(ctx):
        b = await initialize(ctx, d)
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_BLOCK, 7)
        await b.write(SD_COMMAND, READ)
        await b.complete()
        assert ctx.get(d.read_valid)
        ctx.set(d.card_present, 0)
        await ctx.tick().repeat(5)
        assert ctx.get(d.done) and ctx.get(d.error) == 0
        assert not ctx.get(d.ready) and not ctx.get(d.read_valid)
        assert await b.read(SD_BLOCK_COUNT) == 0
        await b.read(SD_DATA, valid=False)
        ctx.set(d.card_present, 1)
        await ctx.tick().repeat(5)
        await b.write(SD_COMMAND, ACK)
        before = len(card.commands)
        await b.write(SD_COMMAND, READ)
        await b.complete(NOT_READY)
        assert len(card.commands) == before
        await b.write(SD_COMMAND, ACK)
        await b.write(SD_COMMAND, INIT)
        await b.complete()
        assert ctx.get(d.ready)

    sim.add_testbench(bench)
    sim.run()
