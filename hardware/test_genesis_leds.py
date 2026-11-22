"""LED bus/pin checks and native capability-checked execution.

Native fixtures preload disposable RAM and supply the verified-image
precondition. They use the real V2 metadata validator and runtime bridge, not
the slow CSI3 installer. No physical pin, UART, or full Namespace acceptance.
"""
import json
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing, make_gt
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_leds import GenesisLEDs, LED0, LED1
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module
from hardware.hw_types import (
    ChurchOpcode, FaultType, GT_TYPE_INFORM, PERM_MASK_R, PERM_MASK_W, TuringOpcode,
)
from hardware.integrity32 import integrity32
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata


def test_led_registers_reject_invalid_access_and_preserve_status_priority():
    p = runtime_module("candidate_memory").Port("led_test")
    leds = GenesisLEDs(p)
    sim = Simulator(leds)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(leds.enabled, 1)
        ctx.set(leds.reset, 1)
        await ctx.tick()
        assert ctx.get(leds.on) == 0 and ctx.get(leds.pins) == 3
        ctx.set(leds.reset, 0)

        async def write(address, value, *, valid=True):
            before = ctx.get(leds.on)
            ctx.set(p.address, address)
            ctx.set(p.wdata, value)
            ctx.set(p.write, 1)
            assert ctx.get(p.ready) and bool(ctx.get(p.error)) != valid
            await ctx.tick()
            ctx.set(p.write, 0)
            if not valid:
                assert ctx.get(leds.on) == before

        async def read(address, expected=None):
            ctx.set(p.address, address)
            ctx.set(p.read, 1)
            assert ctx.get(p.ready)
            assert bool(ctx.get(p.error)) == (expected is None)
            await ctx.tick()
            ctx.set(p.read, 0)
            # Change the next address: the registered response must still
            # belong to the request accepted on the preceding edge.
            ctx.set(p.address, LED1 if address == LED0 else LED0)
            assert ctx.get(p.rvalid)
            assert bool(ctx.get(p.rerror)) == (expected is None)
            if expected is not None:
                assert ctx.get(p.rdata) == expected

        await write(LED0, 1)
        assert ctx.get(leds.on) == 1 and ctx.get(leds.pins) == 2
        await write(LED1, 1)
        await read(LED0, 1)
        await read(LED1, 1)
        await write(LED0, 0)
        assert ctx.get(leds.on) == 2 and ctx.get(leds.pins) == 1
        for address in (
                LED0 + 1, LED0 + 2, LED0 + 3, LED0 + 8, LED0 + 12,
                0x4000001c, 0x40000040, 0x40000060, 0x40001000,
                0x40010000, 0):
            await write(address, 1, valid=False)
            await read(address)
        for value in (2, 3, 0xffffffff):
            await write(LED1, value, valid=False)
        ctx.set(p.address, LED0)
        ctx.set(p.read, 1)
        ctx.set(p.write, 1)
        assert ctx.get(p.error)
        await ctx.tick()
        assert ctx.get(leds.on) == 2
        ctx.set(p.read, 0)
        ctx.set(p.write, 0)
        # Status may override pins, never the application register values.
        for status in (leds.install_error, leds.catastrophic):
            ctx.set(status, 1)
            assert ctx.get(leds.pins) == 0 and ctx.get(leds.on) == 2
            ctx.set(status, 0)
            assert ctx.get(leds.pins) == 1
        ctx.set(leds.enabled, 0)
        ctx.set(p.write, 1)
        assert not ctx.get(p.ready)
        await ctx.tick()
        assert ctx.get(leds.on) == 2
        ctx.set(leds.enabled, 1)
        ctx.set(leds.reset, 1)
        assert not ctx.get(p.ready)
        await ctx.tick()
        assert ctx.get(leds.on) == 0 and ctx.get(leds.pins) == 3
        assert not ctx.get(p.rvalid)
        ctx.set(p.write, 0)
        ctx.set(leds.reset, 0)
        assert ctx.get(leds.pins) == 3

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("case", [
    "normal", "wide_thread", "read_only", "bounds", "bad_value", "reserved",
])
def test_native_v2_core_led_writes_reads_and_denials(case):
    memory = runtime_module("candidate_memory")
    raw = image(thread_words=512 if case == "wide_thread" else 256)
    words = list(struct.unpack("<32768I", raw))
    entry = words[4] // 4
    gt = make_gt(GT_TYPE_INFORM,
                 PERM_MASK_R | (0 if case == "read_only" else PERM_MASK_W), 3, 5)
    address = LED0 + (8 if case == "reserved" else 0)
    authority = 5 << 21 | (0 if case == "bounds" else 1)
    at = len(words) - 4 * 4  # V2 slot 3, not forward slot 3.
    words[at:at + 4] = [
        address, authority, integrity32(address, authority), 0]
    body = [
        2,
        encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4),
        encode_turing(TuringOpcode.IADD, dr_dst=1, imm=2 if case == "bad_value" else 1),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3),
        encode_turing(TuringOpcode.DWRITE, dr_dst=1, dr_src=3, imm=1 << 4),
        encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=3),
        encode_turing(TuringOpcode.DREAD, dr_dst=3, dr_src=3, imm=1 << 4),
        encode_turing(TuringOpcode.DWRITE, dr_dst=0, dr_src=3),
        encode_turing(TuringOpcode.DREAD, dr_dst=4, dr_src=3),
        encode_turing(TuringOpcode.IADD, dr_dst=5, imm=77),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ]
    egt = words[entry + 255]
    words[entry] = 31 << 27 | 2 << 23 | len(body) << 10 | 2
    words[entry + 1:entry + 1 + len(body)] = body
    words[entry + 254:entry + 256] = [egt, gt]
    prepared = image_metadata(struct.pack("<32768I", *words))

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    devices = GenesisPeripherals(memory.Port("native_devices"), port_factory=memory.Port)
    leds = devices.leds
    m.submodules.bridge = bridge = runtime_module("candidate_core").CandidateCoreBridge(
        mem, runtime_metadata=metadata, runtime_namespace_v2=True, peripherals=devices)
    core, q, mp = bridge.core, mem.inspect, metadata.mem
    m.d.comb += [
        mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
        q.read.eq(mp.read), q.address.eq(mp.address),
        mp.ready.eq(q.ready), mp.error.eq(q.error),
        mp.rvalid.eq(q.rvalid), mp.rerror.eq(q.rerror), mp.rdata.eq(q.rdata),
        leds.catastrophic.eq(core.fault_catastrophic),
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
            pytest.fail("Native LED fixture metadata did not bind")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(bridge.held, 0)
        ctx.set(metadata.held, 0)
        await ctx.tick().repeat(2)
        assert not ctx.get(core.retire_valid)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        writes, reads, rejected, retired = [], [], [], []
        p = devices.bus
        for cycle in range(1800):
            assert not ctx.get(bridge.protocol_error)
            if ctx.get(core.retire_valid):
                retired.append({
                    "cycle": cycle,
                    "nia": hex(ctx.get(core.retire_nia)),
                    "instruction": hex(ctx.get(core.retire_instr)),
                    "fault": ctx.get(core.retire_fault_code),
                    "fault_valid": ctx.get(core.retire_fault_valid),
                })
                retired = retired[-12:]
            if ctx.get(p.ready) and ctx.get(p.write):
                event = (ctx.get(p.address), ctx.get(p.wdata))
                (rejected if ctx.get(p.error) else writes).append(event)
            if ctx.get(p.rvalid) and not ctx.get(p.rerror):
                reads.append(ctx.get(p.rdata))
            if ctx.get(core.fault_valid):
                fault = ctx.get(core.fault)
                print("FIRST_NATIVE_LED_FAULT " + json.dumps({
                    "case": case, "cycle": cycle, "fault_code": fault,
                    "fault_name": {int(f): f.name for f in FaultType}.get(fault, "UNKNOWN"),
                    "fetch_address": hex(ctx.get(core.imem_addr)),
                    "fetch_instruction": hex(ctx.get(core.imem_data)),
                    "retire_nia": hex(ctx.get(core.retire_nia)),
                    "retire_instruction": hex(ctx.get(core.retire_instr)),
                    "retire_valid": ctx.get(core.retire_valid),
                    "retire_fault_valid": ctx.get(core.retire_fault_valid),
                    "retired": retired,
                    "capabilities": {
                        f"CR{i}": [hex(ctx.get(w)) for w in core.debug_cr_words[i]]
                        for i in (3, 6, 12, 14, 15)},
                    "m_flag": ctx.get(core.debug_m_flag),
                    "metadata_valid": ctx.get(metadata.valid),
                    "memory_reject": ctx.get(core.memory_reject),
                    "unsupported_mmio": ctx.get(bridge.unsupported_mmio),
                    "fault_entry_active": ctx.get(core.fault_entry_active),
                    "mmio": {name: hex(ctx.get(getattr(p, name))) for name in
                             ("address", "wdata", "read", "write", "ready", "error",
                              "rvalid", "rerror", "rdata")},
                    "writes": writes, "reads": reads, "rejected": rejected,
                    "led_on": ctx.get(leds.on),
                    "fixture": {
                        "entry_byte_address": hex(entry * 4),
                        "entry_header": hex(words[entry]),
                        "clist_rows": [hex(w) for w in words[entry + 254:entry + 256]],
                        "device_descriptor": [hex(w) for w in words[at:at + 4]]},
                }, indent=2, sort_keys=True), flush=True)
                assert case not in ("normal", "wide_thread")
                expected = [(LED0, 1)] if case == "bounds" else []
                assert writes == expected
                if case in ("read_only", "bounds"):
                    assert ctx.get(core.fault) == (
                        FaultType.PERM_W if case == "read_only" else FaultType.BOUNDS)
                else:
                    assert rejected == [(address, 2 if case == "bad_value" else 1)]
                await ctx.tick()
                assert ctx.get(leds.on) == (1 if case == "bounds" else 0)
                return
            assert not ctx.get(core.fault_catastrophic)
            if ctx.get(core.debug_dr_words[5]) == 77:
                assert case in ("normal", "wide_thread")
                assert writes == [(LED0, 1), (LED1, 1), (LED0, 0)]
                assert reads == [1, 1, 0]
                assert [ctx.get(core.debug_dr_words[i]) for i in (2, 3, 4)] == [1, 1, 0]
                assert ctx.get(leds.on) == 2 and ctx.get(leds.pins) == 1
                # Replacement/reset must clear prior application LED state.
                ctx.set(bridge.held, 1)
                await ctx.tick()
                assert ctx.get(leds.on) == 0 and ctx.get(leds.pins) == 3
                return
            await ctx.tick()
        pytest.fail(("Native LED execution timed out", case, writes, reads))

    sim.add_testbench(bench)
    sim.run()
