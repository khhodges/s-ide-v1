"""Native TX/STATUS through V2 capability loading, routing and modeled UART.

Disposable RAM is preloaded; the fixture supplies the image-verified
precondition. Installer replies are synthetic; no CSI3 transfer or board I/O.
"""
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing, make_gt
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_leds import LED0
from hardware.genesis_runtime import runtime_module
from hardware.genesis_uart import UART_TX
from hardware.hw_types import (
    ChurchOpcode, FaultType, GT_TYPE_INFORM, PERM_MASK_R, PERM_MASK_W, TuringOpcode,
)
from hardware.integrity32 import integrity32
from hardware.test_genesis_runtime_image import image
from hardware.test_genesis_uart import peripherals, serial_fixture
from shared.genesis_image import image_metadata
from shared.genesis_framing import Frame, encode


@pytest.mark.parametrize("case", ["normal", "read_only", "bounds", "invalid_value", "reserved"])
def test_native_uart_tx_status_and_capability_denials(case):
    memory = runtime_module("candidate_memory")
    words = list(struct.unpack("<32768I", image()))
    entry = words[4] // 4
    egt = words[entry + 255]
    uart_gt = make_gt(GT_TYPE_INFORM,
                     PERM_MASK_R | (0 if case == "read_only" else PERM_MASK_W), 3, 5)
    led_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_R | PERM_MASK_W, 4, 9)
    address = UART_TX + (8 if case == "reserved" else 0)

    def descriptor(slot, base, authority):
        at = len(words) - (slot + 1) * 4
        words[at:at + 4] = [base, authority, integrity32(base, authority), 0]

    # MMIO bases are byte addresses, unlike resident RAM descriptor bases.
    descriptor(3, address, 5 << 21 | (0 if case == "bounds" else 1))
    descriptor(4, LED0, 9 << 21 | 1)
    body = [
        2,
        encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4),
        encode_church(ChurchOpcode.LOAD, cr_dst=4, cr_src=6, imm=2 << 4),
        encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=3, imm=1 << 4),
        encode_turing(TuringOpcode.IADD, dr_dst=1, imm=256 if case == "invalid_value" else 65),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3),
        encode_turing(TuringOpcode.DREAD, dr_dst=3, dr_src=3, imm=1 << 4),
        encode_turing(TuringOpcode.IADD, dr_dst=6, imm=1),
        encode_turing(TuringOpcode.DWRITE, dr_dst=6, dr_src=4),
        encode_turing(TuringOpcode.IADD, dr_dst=5, imm=77),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    words[entry] = 31 << 27 | 2 << 23 | len(body) << 10 | 3
    words[entry + 1:entry + 1 + len(body)] = body
    words[entry + 253:entry + 256] = [egt, uart_gt, led_gt]
    prepared = image_metadata(struct.pack("<32768I", *words))
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    devices = peripherals()
    m.submodules.bridge = bridge = runtime_module("candidate_core").CandidateCoreBridge(
        mem, runtime_metadata=metadata, runtime_namespace_v2=True, peripherals=devices)
    route, _, wire, observer = serial_fixture(m, devices, framed=True)
    core, q, mp = bridge.core, mem.inspect, metadata.mem
    m.d.comb += [
        mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
        q.read.eq(mp.read), q.address.eq(mp.address),
        mp.ready.eq(q.ready), mp.error.eq(q.error),
        mp.rvalid.eq(q.rvalid), mp.rerror.eq(q.rerror), mp.rdata.eq(q.rdata),
        devices.leds.catastrophic.eq(core.fault_catastrophic),
    ]
    install_elaboration_caches()
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)  # Explicit preloaded-fixture precondition.
        ctx.set(metadata.image_epoch, 9)
        ctx.set(metadata.namespace, int(prepared["boot_namespace"], 16))
        ctx.set(metadata.thread_gt, prepared["boot_thread_gt"])
        ctx.set(metadata.start, 1)
        await ctx.tick()
        ctx.set(metadata.start, 0)
        for _ in range(110):
            if ctx.get(metadata.done):
                break
            await ctx.tick()
        else:
            pytest.fail("UART fixture metadata did not bind")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(bridge.held, 0)
        ctx.set(metadata.held, 0)
        await ctx.tick().repeat(2)
        assert not ctx.get(core.retire_valid)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        p = devices.bus
        accepted, observed, errors, statuses = [], [], [], []
        for cycle in range(2200):
            assert not ctx.get(bridge.protocol_error)
            assert not ctx.get(observer.error)
            if ctx.get(route.tx_start):
                accepted.append(ctx.get(route.tx_data))
            if ctx.get(observer.valid):
                observed.append(ctx.get(observer.data))
            if ctx.get(p.ready) and ctx.get(p.error):
                errors.append((ctx.get(p.address), ctx.get(p.wdata)))
            if ctx.get(devices.uart.bus.rvalid) and not ctx.get(devices.uart.bus.rerror):
                statuses.append(ctx.get(devices.uart.bus.rdata))
            if ctx.get(core.fault_valid):
                diagnostic = {
                    "case": case, "cycle": cycle, "fault": ctx.get(core.fault),
                    "pc": hex(ctx.get(core.retire_nia)),
                    "instruction": hex(ctx.get(core.retire_instr)),
                    "CR3": [hex(ctx.get(w)) for w in core.debug_cr_words[3]],
                    "CR6": [hex(ctx.get(w)) for w in core.debug_cr_words[6]],
                    "address": hex(ctx.get(p.address)),
                    "pending": ctx.get(devices.uart.pending),
                    "accepted": accepted, "errors": errors,
                }
                assert case != "normal", diagnostic
                assert accepted == [] and observed == [], diagnostic
                if case in ("read_only", "bounds"):
                    assert ctx.get(core.fault) == (
                        FaultType.PERM_W if case == "read_only" else FaultType.BOUNDS
                    ), diagnostic
                    assert errors == [], diagnostic
                elif case == "invalid_value":
                    assert errors == [(UART_TX, 256)], diagnostic
                else:
                    assert [a for a, _ in errors] == [UART_TX + 12], diagnostic
                await ctx.tick()
                assert not ctx.get(devices.uart.pending)
                assert ctx.get(devices.leds.on) == 0
                return
            assert not ctx.get(core.fault_catastrophic)
            expected_wire = list(encode(Frame.application(65)))
            if (ctx.get(core.debug_dr_words[5]) == 77 and observed == expected_wire and
                    not ctx.get(wire.busy) and not ctx.get(wire.done)):
                assert case == "normal"
                assert accepted == expected_wire and errors == []
                assert statuses == [0, 1]
                assert ctx.get(core.debug_dr_words[2]) == 0
                assert ctx.get(core.debug_dr_words[3]) == 1
                assert ctx.get(devices.leds.on) == 1
                assert not ctx.get(devices.uart.pending)
                return
            await ctx.tick()
        pytest.fail(("Native UART timed out", case, accepted, observed, errors, statuses))

    sim.add_testbench(bench)
    sim.run()
