"""Native V2 core uses the Artix7 GT and actual SPI card-model transfers."""
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.boot_rom import encode_church, encode_turing, make_gt
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.genesis_runtime import runtime_module
from hardware.genesis_sd import GenesisSD, SD_COMMAND, SD_DATA, SD_INDEX
from hardware.hw_types import (
    ChurchOpcode, CondCode, FaultType, GT_TYPE_INFORM,
    PERM_MASK_R, PERM_MASK_W, TuringOpcode,
)
from hardware.integrity32 import integrity32
from hardware.sd_card_testbench import SDCardModel
from hardware.sd_protocol import INIT, READ, WRITE, ACK, CLEAR_BUFFER
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata


@pytest.mark.parametrize("case", ["normal", "read_only", "bounds", "reserved"])
def test_native_artix7_gt_sd_sector_write_read_and_denials(case):
    memory = runtime_module("candidate_memory")
    words = list(struct.unpack("<32768I", image()))
    entry, egt = words[4] // 4, words[4096 + 255]
    rights = PERM_MASK_R | (0 if case == "read_only" else PERM_MASK_W)
    artix_gt = make_gt(GT_TYPE_INFORM, rights, 3, 5)
    authority = 5 << 21 | (0xbf if case == "bounds" else 0x3ff)
    at = len(words) - 4 * 4
    words[at:at + 4] = [
        0x40000000, authority, integrity32(0x40000000, authority), 0]
    body = [2, encode_church(ChurchOpcode.LOAD, cr_dst=3, cr_src=6, imm=1 << 4)]

    def set_value(value):
        body.append(encode_turing(TuringOpcode.IADD, dr_dst=1, imm=value))

    def write(offset, *, register=1):
        body.append(encode_turing(
            TuringOpcode.DWRITE, dr_dst=register, dr_src=3, imm=offset << 4))

    def command(value):
        set_value(value)
        write(0xc8 if case == "reserved" else 0xc0)

    def poll(status):
        body.extend([
            encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=3, imm=0xc1 << 4),
            encode_turing(TuringOpcode.ISUB, dr_dst=3, dr_src=2, imm=status),
            # BRANCH is relative to its own NIA: return two words to DREAD,
            # not three words to the non-idempotent COMMAND write.
            encode_turing(TuringOpcode.BRANCH, CondCode.NE, imm=-2),
        ])

    command(INIT)
    poll(11)  # PRESENT | READY | DONE, no ERROR.
    command(ACK)
    command(CLEAR_BUFFER)
    set_value(111)
    for _ in range(128):
        write(0xc4)
    body.append(encode_turing(TuringOpcode.DREAD, dr_dst=4, dr_src=3, imm=0xc5 << 4))
    set_value(11)
    write(0xc3)
    command(WRITE)
    poll(11)
    command(ACK)
    command(READ)
    poll(43)  # Also READ_VALID.
    body.extend([
        encode_turing(TuringOpcode.DREAD, dr_dst=6, dr_src=3, imm=0xc4 << 4),
        encode_turing(TuringOpcode.DREAD, dr_dst=7, dr_src=3, imm=0xc4 << 4),
        encode_turing(TuringOpcode.IADD, dr_dst=5, imm=77),
        encode_turing(TuringOpcode.BRANCH, imm=-1),
    ])
    assert len(body) < 253
    words[entry] = 31 << 27 | 2 << 23 | len(body) << 10 | 2
    words[entry + 1:entry + 1 + len(body)] = body
    words[entry + 254:entry + 256] = [egt, artix_gt]
    prepared = image_metadata(struct.pack("<32768I", *words))

    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    port = memory.Port
    # Wire timing acceleration only; the native core and protocol remain real.
    sd = GenesisSD(port("sd_mmio"), clock_hz=10000, init_divider=2, transfer_divider=2)
    devices = GenesisPeripherals(port("sd_native"), port_factory=port,
                                 clock_hz=10000, sd=sd)
    m.submodules.bridge = bridge = runtime_module("candidate_core").CandidateCoreBridge(
        mem, runtime_metadata=metadata, runtime_namespace_v2=True, peripherals=devices)
    core, q, mp = bridge.core, mem.inspect, metadata.mem
    m.d.comb += [
        mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
        q.read.eq(mp.read), q.address.eq(mp.address),
        mp.ready.eq(q.ready), mp.error.eq(q.error),
        mp.rvalid.eq(q.rvalid), mp.rerror.eq(q.rerror), mp.rdata.eq(q.rdata),
    ]
    install_elaboration_caches()
    sim = Simulator(m)
    sim.add_clock(1e-6)
    card = SDCardModel(devices.sd)
    sim.add_testbench(card.run, background=True)

    async def bench(ctx):
        ctx.set(devices.sd.card_present, 1)
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)  # Private preloaded image precondition.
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
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        ctx.set(bridge.held, 0)
        ctx.set(metadata.held, 0)
        await ctx.tick().repeat(2)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        requests, errors = [], []
        for cycle in range(50000):
            p = devices.bus
            if ctx.get(p.ready):
                requests.append((ctx.get(p.address), bool(ctx.get(p.write))))
                if ctx.get(p.error):
                    errors.append(ctx.get(p.address))
            if ctx.get(core.fault_valid):
                if case == "normal":
                    print("Native SD first fault:", {
                        "requests": requests[-6:], "errors": errors,
                        "bus": (hex(ctx.get(p.address)), ctx.get(p.wdata),
                                ctx.get(p.read), ctx.get(p.write), ctx.get(p.error)),
                        "device_enabled": ctx.get(devices.sd.enabled),
                        "sd_ready": ctx.get(devices.sd.bus.ready),
                        "sd_error": ctx.get(devices.sd.bus.error),
                        "core_address": hex(ctx.get(core.dmem_addr)),
                        "core_write": ctx.get(core.device_write_request),
                    })
                assert case != "normal", (
                    cycle, ctx.get(core.fault), hex(ctx.get(core.retire_nia)),
                    hex(ctx.get(core.retire_instr)), ctx.get(devices.sd.error),
                    [hex(ctx.get(w)) for w in core.debug_cr_words[3]],
                    requests[-6:])
                if case in ("read_only", "bounds"):
                    assert ctx.get(core.fault) == (
                        FaultType.PERM_W if case == "read_only" else FaultType.BOUNDS)
                    assert not requests
                else:
                    assert errors == [0x40000320]
                assert not card.commands
                return
            assert not ctx.get(core.fault_catastrophic)
            if ctx.get(core.debug_dr_words[5]) == 77:
                assert case == "normal"
                assert not errors and not card.bad_command_crc
                assert ctx.get(core.debug_dr_words[4]) == 128
                assert ctx.get(core.debug_dr_words[6]) == 111
                assert ctx.get(core.debug_dr_words[7]) == 111
                payload = (111).to_bytes(4, "little") * 128
                assert card.writes == [(11, payload, True)]
                assert card.sectors[11] == payload
                assert requests.count((SD_DATA, True)) == 128
                assert requests.count((SD_DATA, False)) == 2
                assert (SD_INDEX, False) in requests
                assert card.commands[-1] == (17, 11)
                return
            await ctx.tick()
        pytest.fail(f"Native SD fixture did not finish: {case}, "
                    f"status={ctx.get(devices.sd.error)}, commands={card.commands[-4:]}")

    sim.add_testbench(bench)
    sim.run()
