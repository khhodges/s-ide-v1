"""Offline RTL simulation and pin-uniqueness tests for Wukong V3 GMII/MII Ethernet."""
from pathlib import Path
import re
import struct
import zlib

import pytest
from amaranth import ClockDomain, Module
from amaranth.sim import Simulator

from hardware.genesis_eth import (
    ETH_CAP_VALUE,
    ETH_CAPABILITIES,
    ETH_CMD_ACK_ERR,
    ETH_CMD_MDIO_READ,
    ETH_CMD_MDIO_WRITE,
    ETH_CMD_RESET_PHY,
    ETH_CMD_RX_POP,
    ETH_CMD_TX_CLEAR,
    ETH_CMD_TX_SEND,
    ETH_COMMAND,
    ETH_CONFIG,
    ETH_ERR_HALF_DUPLEX,
    ETH_ERR_INVALID_LEN,
    ETH_ERR_MODE_LOCKED,
    ETH_ERR_OK,
    ETH_ERROR,
    ETH_MDIO_ADDR,
    ETH_MDIO_DATA,
    ETH_RX_DATA,
    ETH_RX_DROPS,
    ETH_RX_LEN,
    ETH_SPEED_1000M,
    ETH_SPEED_100M,
    ETH_STATUS,
    ETH_TX_DATA,
    ETH_TX_LEN,
    GenesisEth,
)
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module


ROOT = Path(__file__).resolve().parents[1]


def _eth_fcs(payload: bytes) -> bytes:
    return struct.pack("<I", zlib.crc32(payload) & 0xFFFFFFFF)


async def _mmio_write(ctx, bus, addr, data):
    ctx.set(bus.address, addr)
    ctx.set(bus.wdata, data)
    ctx.set(bus.write, 1)
    ctx.set(bus.read, 0)
    await ctx.tick()
    err = ctx.get(bus.error)
    ctx.set(bus.write, 0)
    return err


async def _mmio_read(ctx, bus, addr):
    ctx.set(bus.address, addr)
    ctx.set(bus.read, 1)
    ctx.set(bus.write, 0)
    await ctx.tick()
    ctx.set(bus.read, 0)
    assert ctx.get(bus.rvalid) == 1
    return ctx.get(bus.rdata), ctx.get(bus.rerror)


def test_phy_reset_and_clause22_mdio_read_write():
    """Verify PHYRSTB pulse + settle wait and Clause 22 MDIO write & tri-state read."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("eth_mmio")
    eth = GenesisEth(bus, reset_cycles=4, post_reset_cycles=6, mdc_half_div=2, fifo_depth=64)
    m = Module()
    m.domains += ClockDomain("eth_tx", reset_less=True)
    m.domains += ClockDomain("eth_rx", reset_less=True)
    m.submodules.eth = eth
    sim = Simulator(m)
    sim.add_clock(40e-9, domain="sync")
    sim.add_clock(8e-9, domain="eth_tx")
    sim.add_clock(8e-9, domain="eth_rx")

    async def bench(ctx):
        ctx.set(eth.enabled, 1)
        ctx.set(eth.mdio_i, 1)

        # 1. During reset hold, phy_rst_n=0 and phy_ready=0.
        assert ctx.get(eth.phy_rst_n) == 0
        st, err = await _mmio_read(ctx, bus, ETH_STATUS)
        assert err == 0 and (st & 1) == 0
        cap, err = await _mmio_read(ctx, bus, ETH_CAPABILITIES)
        assert err == 0 and cap == ETH_CAP_VALUE

        # Advance through reset hold + settle wait -> phy_rst_n=1 and phy_ready=1.
        for _ in range(15):
            await ctx.tick()
        assert ctx.get(eth.phy_rst_n) == 1
        st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
        assert (st & 1) == 1

        # 2. Clause 22 MDIO write to PHY=1, reg=0 (BMCR), data=0x1140.
        assert await _mmio_write(ctx, bus, ETH_MDIO_ADDR, (1 << 8) | 0) == 0
        assert await _mmio_write(ctx, bus, ETH_MDIO_DATA, 0x1140) == 0
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_MDIO_WRITE) == 0

        captured_write = []
        prev_mdc = 0
        for _ in range(400):
            mdc = ctx.get(eth.mdc)
            if mdc == 1 and prev_mdc == 0:
                assert ctx.get(eth.mdio_oe) == 1
                captured_write.append(ctx.get(eth.mdio_o))
            prev_mdc = mdc
            await ctx.tick()
            st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
            if (st & (1 << 8)) and not (st & (1 << 7)):
                break
        else:
            pytest.fail("MDIO write did not complete")
        assert len(captured_write) == 64
        # Preamble (32x1) + ST(01) + OP(01) + PHY(00001) + REG(00000) + TA(10) + DATA(0x1140)
        word_low32 = int("".join(str(b) for b in captured_write[32:]), 2)
        expected_low32 = (0b01 << 30) | (0b01 << 28) | (1 << 23) | (0 << 18) | (0b10 << 16) | 0x1140
        assert word_low32 == expected_low32

        # 3. Clause 22 MDIO read from PHY=1, reg=2 (RTL8211EG PHYID1 = 0x001C).
        phy_response = 0x001C
        assert await _mmio_write(ctx, bus, ETH_MDIO_ADDR, (1 << 8) | 2) == 0
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_MDIO_READ) == 0

        bit_num = 0
        prev_mdc = 0
        saw_tristate_turnaround = False
        for _ in range(400):
            mdc = ctx.get(eth.mdc)
            if mdc == 0 and prev_mdc == 1:
                bit_num += 1
            if bit_num >= 46:
                assert ctx.get(eth.mdio_oe) == 0, "MDIO must tri-state during read TA/DATA"
                saw_tristate_turnaround = True
            if 48 <= bit_num < 64:
                resp_bit = (phy_response >> (63 - bit_num)) & 1
                ctx.set(eth.mdio_i, resp_bit)
            else:
                ctx.set(eth.mdio_i, 1)
            prev_mdc = mdc
            await ctx.tick()
            st = ctx.get(eth.mdio.busy)
            if bit_num >= 63 and st == 0:
                break
        assert saw_tristate_turnaround
        rdata, err = await _mmio_read(ctx, bus, ETH_MDIO_DATA)
        assert err == 0 and rdata == 0x001C

        # 4. Soft PHY reset drops phy_rst_n back to 0.
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_RESET_PHY) == 0
        await ctx.tick()
        assert ctx.get(eth.phy_rst_n) == 0

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("speed_sel,wire_period_ns", [
    (ETH_SPEED_1000M, 8.0),   # 1000M full-duplex 8-bit GMII (125 MHz)
    (ETH_SPEED_100M, 40.0),   # 100M full-duplex 4-bit MII (25 MHz)
])
def test_gmii_and_mii_full_duplex_tx_rx_loopback(speed_sel, wire_period_ns):
    """Verify full-duplex TX -> wire loopback -> RX in both 1000M GMII and 100M MII modes."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("eth_mmio")
    eth = GenesisEth(bus, reset_cycles=2, post_reset_cycles=2, mdc_half_div=1, fifo_depth=256)
    m = Module()
    m.domains += ClockDomain("eth_tx", reset_less=True)
    m.domains += ClockDomain("eth_rx", reset_less=True)
    m.submodules.eth = eth
    # Wire TX directly into RX (same clock rate in loopback)
    m.d.comb += [
        eth.rxd.eq(eth.txd),
        eth.rx_dv.eq(eth.tx_en),
        eth.rx_er.eq(eth.tx_er),
    ]
    sim = Simulator(m)
    sim.add_clock(40e-9, domain="sync")
    sim.add_clock(wire_period_ns * 1e-9, domain="eth_tx")
    sim.add_clock(wire_period_ns * 1e-9, domain="eth_rx")

    # 64-byte Ethernet payload (dst + src + ethertype + body)
    frame_bytes = bytes(
        [0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF,
         0x02, 0x43, 0x4D, 0x00, 0x00, 0x03,
         0x08, 0x00] + [(0x30 + i) & 0xFF for i in range(50)]
    )
    assert len(frame_bytes) == 64

    async def bench(ctx):
        ctx.set(eth.enabled, 1)
        for _ in range(10):
            await ctx.tick()

        # Enable full-duplex at selected speed.
        cfg = 1 | (speed_sel << 1) | (1 << 3)
        assert await _mmio_write(ctx, bus, ETH_CONFIG, cfg) == 0
        for _ in range(10):
            await ctx.tick()

        # Write frame words to private TX buffer and send.
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_TX_CLEAR) == 0
        for off in range(0, len(frame_bytes), 4):
            word = struct.unpack("<I", frame_bytes[off:off + 4])[0]
            assert await _mmio_write(ctx, bus, ETH_TX_DATA, word) == 0
        assert await _mmio_write(ctx, bus, ETH_TX_LEN, len(frame_bytes)) == 0
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_TX_SEND) == 0

        # Wait for RX frame to arrive across CDC and verify FCS cleanly.
        for _ in range(1200):
            await ctx.tick()
            st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
            if st & (1 << 6):
                break
        else:
            pytest.fail(f"Loopback frame not received for speed_sel={speed_sel}")

        rx_len, err = await _mmio_read(ctx, bus, ETH_RX_LEN)
        assert err == 0 and rx_len == len(frame_bytes)
        received = bytearray()
        for _ in range(len(frame_bytes) // 4):
            w, err = await _mmio_read(ctx, bus, ETH_RX_DATA)
            assert err == 0
            received.extend(struct.pack("<I", w))
        assert bytes(received) == frame_bytes

        drops, _ = await _mmio_read(ctx, bus, ETH_RX_DROPS)
        assert drops == 0
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_RX_POP) == 0
        st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
        assert (st & (1 << 6)) == 0

    sim.add_testbench(bench)
    sim.run()


def test_rx_error_rejection_cpu_buffer_protection_and_mode_guards():
    """Verify bad FCS/RX_ER/undersize rejection, CPU-owned buffer protection, and half-duplex denial."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("device_mmio")
    eth = GenesisEth(port_cls("eth_mmio"), reset_cycles=2, post_reset_cycles=2,
                     mdc_half_div=1, fifo_depth=256)
    periph = GenesisPeripherals(bus, port_factory=port_cls, eth=eth)
    m = Module()
    m.domains += ClockDomain("eth_tx", reset_less=True)
    m.domains += ClockDomain("eth_rx", reset_less=True)
    m.submodules.periph = periph
    sim = Simulator(m)
    sim.add_clock(40e-9, domain="sync")
    sim.add_clock(8e-9, domain="eth_tx")
    sim.add_clock(8e-9, domain="eth_rx")

    good_payload = bytes([0xAA] * 60)
    good_wire = b"\x55" * 7 + b"\xD5" + good_payload + _eth_fcs(good_payload)
    bad_fcs_wire = good_wire[:-1] + bytes([good_wire[-1] ^ 0xFF])
    short_wire = b"\x55" * 7 + b"\xD5" + bytes([0xBB] * 20) + _eth_fcs(bytes([0xBB] * 20))

    async def inject_gmii(ctx, raw_wire, *, rx_er_at=None):
        for idx, b in enumerate(raw_wire):
            ctx.set(eth.rxd, b)
            ctx.set(eth.rx_dv, 1)
            ctx.set(eth.rx_er, 1 if idx == rx_er_at else 0)
            await ctx.tick("eth_rx")
        ctx.set(eth.rx_dv, 0)
        ctx.set(eth.rx_er, 0)
        for _ in range(12):
            await ctx.tick("eth_rx")

    async def bench(ctx):
        ctx.set(periph.enabled, 1)
        for _ in range(10):
            await ctx.tick()

        # 1. Unmapped MMIO address fails closed.
        _, err = await _mmio_read(ctx, bus, 0x400004FC)
        assert err == 1

        # 2. Half-duplex enable is rejected.
        assert await _mmio_write(ctx, bus, ETH_CONFIG, 1 | (ETH_SPEED_1000M << 1)) == 0
        code, _ = await _mmio_read(ctx, bus, ETH_ERROR)
        assert code == ETH_ERR_HALF_DUPLEX
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_ACK_ERR) == 0

        # 3. Enable 1000M full-duplex; speed change while enabled is rejected.
        assert await _mmio_write(ctx, bus, ETH_CONFIG, 1 | (ETH_SPEED_1000M << 1) | (1 << 3)) == 0
        assert await _mmio_write(ctx, bus, ETH_CONFIG, 1 | (ETH_SPEED_100M << 1) | (1 << 3)) == 0
        code, _ = await _mmio_read(ctx, bus, ETH_ERROR)
        assert code == ETH_ERR_MODE_LOCKED
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_ACK_ERR) == 0

        # Invalid TX length rejected cleanly.
        assert await _mmio_write(ctx, bus, ETH_TX_LEN, 8) == 0
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_TX_SEND) == 0
        code, _ = await _mmio_read(ctx, bus, ETH_ERROR)
        assert code == ETH_ERR_INVALID_LEN
        assert await _mmio_write(ctx, bus, ETH_COMMAND, ETH_CMD_ACK_ERR) == 0
        code, _ = await _mmio_read(ctx, bus, ETH_ERROR)
        assert code == ETH_ERR_OK

        for _ in range(8):
            await ctx.tick()

        # 4. Bad FCS, RX_ER, and undersize frames are all rejected and counted in ETH_RX_DROPS.
        await inject_gmii(ctx, bad_fcs_wire)
        await inject_gmii(ctx, good_wire, rx_er_at=20)
        await inject_gmii(ctx, short_wire)
        for _ in range(200):
            await ctx.tick()
        st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
        assert (st & (1 << 6)) == 0, "Errored frames must never assert rx_ready"
        drops, _ = await _mmio_read(ctx, bus, ETH_RX_DROPS)
        assert drops == 3

        # 5. Deliver a good frame (0xAA..), then a second good frame (0xCC..) BEFORE CPU pops:
        #    CPU-owned buffer must remain 0xAA.. and drops increments to 4!
        await inject_gmii(ctx, good_wire)
        for _ in range(200):
            await ctx.tick()
            st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
            if st & (1 << 6):
                break
        else:
            pytest.fail("First good frame not received")

        second_payload = bytes([0xCC] * 60)
        second_wire = b"\x55" * 7 + b"\xD5" + second_payload + _eth_fcs(second_payload)
        await inject_gmii(ctx, second_wire)
        for _ in range(200):
            await ctx.tick()

        first_word, err = await _mmio_read(ctx, bus, ETH_RX_DATA)
        assert err == 0 and first_word == 0xAAAAAAAA, "CPU-owned RX buffer was overwritten!"
        drops, _ = await _mmio_read(ctx, bus, ETH_RX_DROPS)
        assert drops == 4

    sim.add_testbench(bench)
    sim.run()


def test_wukong_v3_ethernet_xdc_pins_are_unique_and_non_overlapping():
    """Verify all 28 Wukong V3 Bank-34 Ethernet pins match the review and never collide."""
    def parse_xdc(relative):
        pins = {}
        for props, port in re.findall(
                r"set_property\s+-dict\s+\{([^}]+)\}\s+\[get_ports\s+\{\s*(\w+)\s*\}\]",
                (ROOT / relative).read_text()):
            m_pin = re.search(r"\bPACKAGE_PIN\s+(\w+)", props)
            m_std = re.search(r"\bIOSTANDARD\s+(\w+)", props)
            assert m_pin and m_std and m_std[1] == "LVCMOS33"
            assert port not in pins
            pins[port] = m_pin[1]
        return pins

    base = parse_xdc("hardware/wukong_xc7a100t.xdc")
    sd = parse_xdc("hardware/genesis_wukong_v3_sd_candidate.xdc")
    eth = parse_xdc("hardware/genesis_wukong_v3_eth_candidate.xdc")
    assert len(eth) == 28
    assert base["uart_tx_pin"] == "E3" and base["uart_rx_pin"] == "F3"

    reserved_sd = {"M7", "H6"}  # SD DAT1 / DAT2
    all_pins = list(base.values()) + list(sd.values()) + list(eth.values()) + list(reserved_sd)
    assert len(all_pins) == len(set(all_pins)), "Duplicate FPGA package pin detected!"


def test_rx_fifo_overflow_emits_eof_bad_and_preserves_next_valid_frame():
    """Verify RX FIFO overflow mid-frame never concatenates partial bytes onto the next valid frame."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("eth_mmio")
    # 64-entry RX FIFO: a 128-byte frame overflows mid-frame at 125 MHz (5x sync),
    # while a subsequent 60-byte valid frame fits cleanly at full 125 MHz GMII rate.
    eth = GenesisEth(bus, reset_cycles=2, post_reset_cycles=2,
                     mdc_half_div=1, fifo_depth=64)
    m = Module()
    m.domains += ClockDomain("eth_tx", reset_less=True)
    m.domains += ClockDomain("eth_rx", reset_less=True)
    m.submodules.eth = eth
    sim = Simulator(m)
    sim.add_clock(40e-9, domain="sync")
    sim.add_clock(8e-9, domain="eth_tx")
    sim.add_clock(8e-9, domain="eth_rx")

    frame1 = bytes([0x11] * 128)
    wire1 = b"\x55" * 7 + b"\xD5" + frame1 + _eth_fcs(frame1)
    frame2 = bytes([0x22] * 60)
    wire2 = b"\x55" * 7 + b"\xD5" + frame2 + _eth_fcs(frame2)

    async def inject(ctx, wire):
        for b in wire:
            ctx.set(eth.rxd, b)
            ctx.set(eth.rx_dv, 1)
            ctx.set(eth.rx_er, 0)
            await ctx.tick("eth_rx")
        ctx.set(eth.rx_dv, 0)
        for _ in range(20):
            await ctx.tick("eth_rx")

    async def bench(ctx):
        ctx.set(eth.enabled, 1)
        for _ in range(8):
            await ctx.tick()
        assert await _mmio_write(ctx, bus, ETH_CONFIG, 1 | (ETH_SPEED_1000M << 1) | (1 << 3)) == 0
        for _ in range(8):
            await ctx.tick()

        # 1. Inject 128-byte frame1 (0x11..) at 125 MHz: overflows the 64-entry FIFO.
        await inject(ctx, wire1)
        for _ in range(120):
            await ctx.tick()
        st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
        assert (st & (1 << 6)) == 0, "Overflowed frame1 must not set rx_ready"
        drops, _ = await _mmio_read(ctx, bus, ETH_RX_DROPS)
        assert drops >= 1

        # 2. Inject valid 60-byte frame2 (0x22..) at full 125 MHz GMII rate:
        #    FLUSH_EOF_BAD must have delimited frame1 so frame2 arrives intact.
        await inject(ctx, wire2)
        for _ in range(160):
            await ctx.tick()
            st, _ = await _mmio_read(ctx, bus, ETH_STATUS)
            if st & (1 << 6):
                break
        else:
            pytest.fail("Valid frame2 after overflow was not received cleanly")

        rx_len, err = await _mmio_read(ctx, bus, ETH_RX_LEN)
        assert err == 0 and rx_len == 60
        got = bytearray()
        for _ in range(15):
            w, err = await _mmio_read(ctx, bus, ETH_RX_DATA)
            assert err == 0
            got.extend(struct.pack("<I", w))
        assert bytes(got) == frame2

    sim.add_testbench(bench)
    sim.run()



def test_wukong_v3_ethernet_xdc_defines_phy_clocks_and_glitch_free_select_exception():
    """PHY clocks are defined, and only the glitch-free S select arc is excluded."""
    text = (ROOT / "hardware/genesis_wukong_v3_eth_candidate.xdc").read_text()
    assert re.search(r"create_clock -name eth_rxclk -period 8\.000 \[get_ports eth_rxclk\]", text)
    assert re.search(r"create_clock -name eth_txclk -period 40\.000 \[get_ports eth_txclk\]", text)
    assert "set_clock_groups -physically_exclusive -group [get_clocks eth_tx_mii] -group [get_clocks eth_tx_gmii]" in text
    assert "set_clock_groups -asynchronous" not in text
    false_paths = re.findall(r"^set_false_path .*$", text, re.M)
    assert false_paths == [
        "set_false_path -to [get_pins -filter {REF_PIN_NAME =~ S*} -of_objects [get_cells eth_txclk_mux]]"]
    assert text.count("set_bus_skew 8.000") == 4
    runtime = (ROOT / "hardware/genesis_runtime.py").read_text()
    assert '"BUFGMUX_CTRL", i_I0=mii_txclk_bufg' in runtime and '"BUFGMUX",' not in runtime
