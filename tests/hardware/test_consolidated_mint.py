"""Exact native code in disposable byte-addressed RTL memory; no live writes."""
import json
import subprocess
from pathlib import Path
import pytest
from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.integrity32 import integrity32
from hardware.sim_boot_helpers import boot_core
from hardware.boot_rom import BOOT_PROGRAM
from tests.hardware.phase1_support import set_cr
from shared.namespace_header import pack_namespace_word0
from tests.hardware.test_mint_create_core import gt

ROOT = Path(__file__).resolve().parents[2]
THREAD, CALLER, MINT, MANAGER = 0x1000, 0x2000, 0x4000, 0x8000
META, PMSTATE, POOL = 0xC000, 0xD000, 0xE000
SLOT, HISTORY, TICKETS = 39, 16, 300


@pytest.fixture(scope="module")
def images():
    return json.loads(subprocess.check_output(
        ["node", str(Path(__file__).with_name("consolidated_mint_image.js"))],
        cwd=ROOT, text=True, timeout=30))


def run(images, scenario, corrupt=None):
    mem = dict.fromkeys(range(0, 0x10000, 4), 0)
    code = {}

    def put(base, values):
        for i, value in enumerate(values):
            mem[base + i * 4] = value

    def ns(slot, base, size):
        put(slot * 16, [base, size - 1, integrity32(base, size - 1), 0])

    def program(slot, base, words, caps):
        size = 64
        while size < len(words) + len(caps):
            size *= 2
        assert base + size * 4 <= {MINT: MANAGER, MANAGER: 0xB000,
                                  CALLER: MINT}[base]
        header = (31 << 27) | ((size.bit_length() - 7) << 23)
        header |= (len(words) - 1) << 10 | len(caps)
        put(base, [header] + words[1:])
        put(base + (size - len(caps)) * 4, caps)
        ns(slot, base, size)
        code.update({base + i * 4: w for i, w in enumerate(words) if i})

    put(0, [pack_namespace_word0(16384, 256), 0, 0, 0])
    ns(1, 0, 1024)
    ns(2, THREAD, 256)
    program(9, MINT, images["mint"],
            [gt(9, 32), gt(43, 3), gt(47, 8), gt(45, 3), gt(21, 32)])
    program(21, MANAGER, images["manager"],
            [gt(21, 32), gt(46, 3), gt(44, 3)])
    program(20, CALLER, images["callers"][scenario],
            [gt(20, 32), gt(9, 32), gt(45, 1), gt(48, 3), gt(49, 8), gt(21, 32)])
    for slot, base, size in [(43, META, 1024), (44, POOL, 256),
                             (45, 0, 1024), (46, PMSTATE, 256),
                             (47, META + 1023 * 4, 1),
                             (48, 0xB000, 1), (49, 0xB000, 1)]:
        ns(slot, base, size)
    put(META, [(31 << 27) | (4 << 23), TICKETS, 256, 7, 8, 0, HISTORY, SLOT])
    mem[META + (HISTORY + SLOT) * 4] = 512
    if corrupt == "overlap":
        mem[META + 4] = HISTORY
    if corrupt == "fixed":
        mem[META + 7 * 4] = 2
    put(PMSTATE, [0, 0, 256, POOL, 8, 1])
    for a in range(POOL, POOL + 1024, 4):
        mem[a] = 0xDEADBEEF
    put(THREAD, [(31 << 27) | (2 << 23) | (32 << 10) | (2 << 8) | 12])
    mem[THREAD + 17 * 4] = 0x10F1
    put(THREAD + 242 * 4, [gt(20, 32), (0x7FFF << 13) | 0x10F3, gt(20, 32)])
    before = mem.copy()
    core = ChurchCore(iot_profile=False)
    result = {"returns": [], "fault": None, "retired": []}

    async def bench(ctx):
        await boot_core(ctx, core)
        await set_cr(ctx, core, 15, 0, 0, 1023)
        await set_cr(ctx, core, 12, gt(2), 0, 0)
        ctx.set(core.defer_fault_reset, 1)
        boot = [0xAF004000, BOOT_PROGRAM[1], BOOT_PROGRAM[2]]
        pending = None
        for _ in range(500000):
            address = ctx.get(core.imem_addr)
            ctx.set(core.imem_data, boot[address // 4] if address < 12 else mem.get(address, 0))
            ctx.set(core.imem_valid, 1)
            ctx.set(core.dmem_rd_valid, pending is not None)
            ctx.set(core.dmem_rd_data, mem.get(pending, 0))
            await ctx.delay(1e-9)
            read = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            if read is not None:
                assert read in mem and read % 4 == 0
            assert not ctx.get(core.ns_wr_en)
            assert not ctx.get(core.clist_wr_en)
            if ctx.get(core.dmem_wr_en):
                write_address = ctx.get(core.dmem_addr)
                assert write_address in mem and write_address % 4 == 0
                assert write_address not in code, "immutable code"
                mem[write_address] = ctx.get(core.dmem_wr_data)
            if ctx.get(core.fault_valid):
                result["fault"] = (ctx.get(core.fault), address)
                result["fault_registers"] = [ctx.get(w) for w in core.debug_dr_words]
                break
            if ctx.get(core.retire_valid):
                pc, word = ctx.get(core.retire_nia), ctx.get(core.retire_instr)
                if pc in code:
                    assert word == code[pc], "no instruction translation"
                result["retired"].append(pc)
                # First caller instruction after each returned native Mint CALL.
                if CALLER <= pc < MINT and result.get("in_mint"):
                    result["returns"].append({
                        "status": ctx.get(core.debug_dr_words[1]),
                        "gt": ctx.get(core.debug_cr_words[1][0]),
                        "heap": ctx.get(core.debug_dr_words[5]),
                        "mem": mem.copy(),
                    })
                    result["in_mint"] = False
                if MINT <= pc < MANAGER:
                    result["in_mint"] = True
                if word == 0:
                    break
            pending = read
            await ctx.tick()
        else:
            pytest.fail(f"execution budget exceeded at {address:#x}")
        result["mem"] = mem
        result["registers"] = [ctx.get(w) for w in core.debug_dr_words]

    sim = Simulator(core)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    allowed = set(range(THREAD, THREAD + 1024, 4))
    allowed |= set(range(META, META + 4096, 4))
    allowed |= set(range(PMSTATE, PMSTATE + 1024, 4))
    allowed |= set(range(POOL, POOL + 1024, 4))
    allowed |= set(range(SLOT * 16, SLOT * 16 + 16, 4))
    allowed.add(0xB000)
    assert all(mem[a] == w for a, w in before.items() if a not in allowed)
    return result


@pytest.mark.parametrize("scenario", ["create", "release", "reuse"])
def test_lifecycle(images, scenario):
    r = run(images, scenario)
    assert r["fault"] is None, (r["fault"], r.get("fault_registers"), r["retired"][-12:])
    assert len(r["returns"]) == {"create": 1, "release": 2, "reuse": 3}[scenario]
    assert all(x["status"] == 0 for x in r["returns"])
    assert all(x["heap"] == 0 for x in r["returns"])
    assert all(r["mem"][THREAD + (18 + i) * 4] == 0 for i in range(3))
    assert r["returns"][0]["gt"] == gt(SLOT, 3, b=1)
    assert r["returns"][0]["mem"][META + (TICKETS + SLOT) * 4] == 1
    assert any(MANAGER <= pc < 0xB000 for pc in r["retired"])
    if scenario != "create":
        assert r["returns"][1]["gt"] == 0
        assert r["returns"][1]["mem"][META + (TICKETS + SLOT) * 4] == 0
    if scenario == "reuse":
        assert r["returns"][2]["gt"] == gt(SLOT, 3, 1, 1)
        assert r["returns"][2]["mem"][META + (TICKETS + SLOT) * 4] == 2
        assert r["mem"][POOL] == 123


@pytest.mark.parametrize("scenario", ["null", "conversion", "stale"])
def test_rejections(images, scenario):
    r = run(images, scenario)
    assert r["fault"] is not None


@pytest.mark.parametrize("corrupt", ["overlap", "fixed"])
def test_invalid_layout_cannot_allocate(images, corrupt):
    r = run(images, "create", corrupt)
    assert r["fault"] is not None
    assert r["mem"][PMSTATE + 4] == 0, "no physical allocation"
    assert r["mem"][PMSTATE + 20] == 1, "no ticket consumed"


@pytest.mark.parametrize("scenario,status,size,capacity", [
    ("preflight", 0, 8, 8),
    ("preflight_full", 18, 257, 0),
])
def test_native_preflight_does_not_reserve(images, scenario, status, size, capacity):
    r = run(images, scenario)
    assert r["fault"] is None, r["fault"]
    assert r["registers"][1:4] == [status, size, capacity]
    assert r["registers"][5] == 0
    expected_state = [0, 0, 256, POOL, 8, 1] + [0] * 250
    assert [r["mem"][PMSTATE + i * 4] for i in range(256)] == expected_state
    assert all(r["mem"][POOL + i * 4] == 0xDEADBEEF for i in range(256))
