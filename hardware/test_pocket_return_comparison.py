"""Bounded observation of a known difference, NOT a parity acceptance test.

No engine patches, debug register writes, downloaded images or board access.
Run: python3 -m pytest -p no:cacheprovider hardware/test_pocket_return_comparison.py -s -q
"""
import hashlib
import json
import struct
import subprocess

from amaranth.sim import Simulator
from hardware.core import ChurchCore
from hardware.integrity32 import integrity32
from hardware.fault_entry import FaultBootBinding
from hardware.test_phase2_guarded_llr import guarded_fixture, GUARD


def test_observe_pocket_return_register_difference():
    js = json.loads(subprocess.check_output(
        ["node", "tests/simulator/probe_pocket_return.js"], text=True))
    program = js["program"]
    assert hashlib.sha256(b"".join(struct.pack("<I", w)
        for w in program["caller"] + program["callee"])).hexdigest() == program["sha256"]
    mem = guarded_fixture()
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    caller_base, callee_base = 0x2000, 0x6000

    def install(base, body, caps):
        # Explicit private 64-word LUMPs: header, dispatch, exact shared body,
        # zero padding and destination-local c-list. No compiler translation.
        words = [0] * 64
        words[0] = (31 << 27) | ((len(body) + 1) << 10) | len(caps)
        words[1] = 2
        words[2:2 + len(body)] = body
        words[64 - len(caps):] = caps
        mem.update({base + i * 4: word for i, word in enumerate(words)})
        assert [mem[base + 8 + i * 4] for i in range(len(body))] == body

    caller_gt, callee_gt = 0x4A490003, 0x4A070004
    install(caller_base, program["caller"], [caller_gt, callee_gt])
    install(callee_base, program["callee"], [callee_gt])
    for slot, base, seq in [(3, caller_base, 73), (4, callee_base, 7)]:
        authority = 63 | (seq << 21)
        mem.update({slot * 16: base // 4, slot * 16 + 4: authority,
                    slot * 16 + 8: integrity32(base // 4, authority), slot * 16 + 12: 0})
    image = [mem.get(i * 4,0) for i in range(32768)]
    initial_digest = hashlib.sha256(b"".join(struct.pack("<I",w) for w in image)).hexdigest()
    binding = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64),
        thread_gt=0x03a30002, image_sha256=initial_digest,
        resident_words=True, boot_guard=GUARD, memory_bytes=131072)
    core = ChurchCore(expected_boot_guard=GUARD, fault_boot_binding=binding,
                      checked_memory=True, memory_bytes=131072)
    observations = {}
    executed = []
    counts = {"calls":0, "returns":0}
    call_pc = caller_base + 8 + program["callIndex"] * 4
    return_pc = callee_base + 8 + program["returnIndex"] * 4
    continuation_pc = caller_base + 8 + program["continuationIndex"] * 4

    async def bench(ctx):
        def snapshot():
            return {
                "dr":[ctx.get(core.debug_dr_words[i]) for i in range(1,11)],
                **{f"cr{i}":[ctx.get(w) for w in core.debug_cr_words[i]]
                   for i in (5,6,14)},
                "flags":[ctx.get(core.flags[f]) for f in ("N","Z","C","V")],
            }
        ctx.set(core.defer_fault_reset, 1)
        ctx.set(core.boot_start, 1)
        for cycle in range(12000):
            pc = ctx.get(core.imem_addr)
            ctx.set(core.imem_fetch_address, pc)
            ctx.set(core.imem_from_reset_rom, pc < 12)
            ctx.set(core.imem_data, {4:0x27000001,8:0x17000001}.get(pc,mem.get(pc,0)))
            ctx.set(core.imem_valid, 1)
            assert not ctx.get(core.fault_valid), (cycle, hex(pc), ctx.get(core.fault))
            assert not ctx.get(core.retire_fault_valid)
            assert not ctx.get(core.ns_wr_en)
            assert not ctx.get(core.clist_wr_en)
            if pc == call_pc and "before_call" not in observations:
                observations["before_call"] = snapshot()
            if pc == return_pc and "before_return" not in observations:
                observations["before_return"] = snapshot()
            if ctx.get(core.retire_valid):
                retired_pc = ctx.get(core.retire_nia)
                if (caller_base + 8 <= retired_pc < continuation_pc or
                        callee_base + 8 <= retired_pc <= return_pc):
                    executed.append(ctx.get(core.retire_instr))
                if retired_pc == call_pc:
                    counts["calls"] += 1
                if retired_pc == return_pc:
                    counts["returns"] += 1
                if retired_pc == continuation_pc:
                    # Continuation acceptance, after clocked RETURN/cLoad
                    # effects; never infer success from RETURN telemetry alone.
                    observations["after_return"] = snapshot()
                    observations["cycles"] = cycle
                    return
            address = ctx.get(core.dmem_addr) if ctx.get(core.dmem_rd_en) else None
            data = mem.get(address,0)
            if ctx.get(core.dmem_wr_en):
                mem[ctx.get(core.dmem_addr)] = ctx.get(core.dmem_wr_data)
            await ctx.tick()
            ctx.set(core.boot_start,0)
            ctx.set(core.dmem_rd_valid,address is not None)
            ctx.set(core.dmem_rd_data,data)
        raise AssertionError("Bounded full-core CALL/RETURN observation timed out")

    sim = Simulator(core)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
    assert executed == js["executed"], "compare actual instruction observations, no translation"
    assert counts == {"calls":1,"returns":1}
    before, callee, after = (observations[k] for k in
        ("before_call","before_return","after_return"))
    assert before["dr"] == list(range(101,111))
    assert callee["dr"] == list(range(201,211))
    assert after["dr"] == list(range(201,211))
    for field in ("cr5","cr6","flags"):
        assert after[field] == before[field], (field,before[field],after[field])
    assert after["cr14"][1:] == before["cr14"][1:]
    # Record, do not conceal, the existing RTL X -> XR reconstructed view.
    # This probe does not assert full simulator/RTL capability-view parity.
    assert before["cr14"][0] == 0x42490003
    assert after["cr14"][0] == 0x52490003
    assert before["cr6"][0] == caller_gt
    assert callee["cr6"][0] == callee_gt
    assert after["cr14"][1] == caller_base + 4  # RTL executable view excludes header.
    mismatches = [i+1 for i,(a,b) in enumerate(zip(
        js["snapshots"]["after_return"]["dr"],after["dr"])) if a != b]
    assert mismatches == []
    print("\nRETURN COMPARISON: matching tested DR results, not full engine parity")
    print(json.dumps({"program_sha256":program["sha256"],
        "rtl_private_image_sha256":initial_digest,
        "simulator":js["snapshots"], "rtl":observations,
        "rtl_counts":counts,"different_data_registers":mismatches,
        "parity":False,"physical_fpga_tested":False},sort_keys=True))
