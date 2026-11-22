"""Runtime-addressed fault writes in physical synchronous banked test RAM.

The fixture owns the RAM port and supplies safe plus frozen fault inputs.
This does not authenticate a Boot binding, validate a Thread's continuation,
save the outgoing Thread, or connect recovery/activation through ChurchCore.
"""
import pytest
from amaranth import Module, Signal
from amaranth.sim import Simulator

from hardware.fault_stash import FaultStash
from candidate_test_support import module


@pytest.mark.parametrize("case,base,count", [
    ("low", 0x1004, 256),
    ("high", 0x18000, 512),
    ("cross_bank", 0xfc04, 512),
    ("exact_end", 0x1fc00, 256),
    ("misaligned", 0x1005, 256),
    ("outside", 0x20000, 256),
    ("cross_end", 0x1fc04, 256),
    ("bad_size", 0x1004, 255),
    ("zero_size", 0x1004, 0),
    ("wide_size", 0x1004, 0x40000000),
    ("wide_base", 0xfffffc00, 256),
    ("unsafe_start", 0x18000, 512),
    ("lose_safe", 0x18000, 512),
    ("denied_write", 0x18000, 512),
    ("missing_response", 0x18000, 512),
    ("bad_readback", 0x18000, 512),
])
def test_runtime_fault_stash(case, base, count):
    memory = module("candidate_memory")
    original = [0x51000000 | i for i in range(memory.ALLOCATION_BYTES // 4)]
    valid = case not in {
        "misaligned", "outside", "cross_end", "bad_size", "zero_size",
        "wide_size", "wide_base",
    }
    if valid:
        t, caps = base // 4, count - 12
        # Retained Boot continuation and state must survive fault-field stores.
        original[t] = ((31 << 27) | ((count.bit_length() - 7) << 23) |
                       (32 << 10) | 0x20c)
        original[t + 17] = 0x50001000 | (caps - 7)
        original[t + caps - 6] = 0x4a490014
        original[t + caps - 5] = 0x50003000 | (caps - 3)
        original[t + caps] = 0x4a490014
    m = Module()
    m.submodules.memory = mem = memory.CandidateMemory(init=original)
    m.submodules.writer = writer = FaultStash(
        runtime_binding=True, memory_bytes=memory.ALLOCATION_BYTES)
    deny, drop, mismatch = (Signal(name=name) for name in ("deny", "drop", "mismatch"))
    p = mem.data
    m.d.comb += [
        mem.cpu_enabled.eq(1), p.address.eq(writer.address),
        p.read.eq(writer.read_en), p.write.eq(writer.write_en & ~deny),
        p.wdata.eq(writer.write_data),
        writer.write_granted.eq(p.write & p.ready & ~p.error &
                                mem.commit & (mem.commit_source == 2)),
        writer.read_valid.eq(p.rvalid & ~p.rerror & ~drop),
        writer.read_data.eq(p.rdata ^ mismatch),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        commits, reads = [], []
        source_thread, source_ns = 0x020b0004, 0x02070001
        fault_code, fault_pc, fault_instruction = 7, 0x1c008, 0xf7000000
        caps = count - 12
        expected = [
            (base + (caps + 1) * 4, source_thread),
            (base + (caps + 2) * 4, source_ns),
            (base + 8, fault_code), (base + 12, fault_pc),
            (base + 20, fault_instruction), (base + 16, 0), (base + 24, 0),
        ] if valid else []

        async def tick():
            assert not ctx.get(mem.ns.write) and not ctx.get(mem.clist.write)
            if ctx.get(p.read) or ctx.get(p.write):
                assert ctx.get(p.ready) and not ctx.get(p.error)
            if ctx.get(mem.commit):
                assert valid and ctx.get(writer.safe)
                assert ctx.get(mem.commit_source) == 2
                event = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                assert event == expected[len(commits)]
                commits.append(event)
            if ctx.get(p.read):
                assert ctx.get(writer.safe)
                address = ctx.get(p.address)
                assert address == commits[-1][0]
                reads.append(address)
            await ctx.tick()

        ctx.set(writer.runtime_thread_base, base)
        ctx.set(writer.runtime_thread_words, count)
        ctx.set(writer.thread_gt, source_thread)
        ctx.set(writer.namespace_gt, source_ns)
        ctx.set(writer.fault_code, fault_code)
        ctx.set(writer.fault_address, fault_pc)
        ctx.set(writer.fault_instruction, fault_instruction)
        ctx.set(writer.safe, case != "unsafe_start")
        ctx.set(writer.start, 1)
        await tick()  # Accept geometry before changing live binding inputs.
        ctx.set(writer.start, 0)
        ctx.set(writer.runtime_thread_base, 0xfffffc01)
        ctx.set(writer.runtime_thread_words, 1)
        injected = False
        for _ in range(60):
            if ctx.get(writer.done) or ctx.get(writer.catastrophic):
                break
            if not injected:
                if len(commits) == 4 and ctx.get(writer.write_en):
                    if case == "denied_write":
                        ctx.set(deny, 1)
                        injected = True
                    elif case == "lose_safe":
                        ctx.set(writer.safe, 0)
                        injected = True
                if len(commits) == 5 and ctx.get(p.rvalid):
                    if case == "missing_response":
                        ctx.set(drop, 1)
                        injected = True
                    elif case == "bad_readback":
                        ctx.set(mismatch, 1)
                        injected = True
            await tick()
        else:
            pytest.fail("Runtime fault writer did not reach a terminal state")
        success = case in {"low", "high", "cross_bank", "exact_end"}
        assert bool(ctx.get(writer.done)) == success
        assert bool(ctx.get(writer.catastrophic)) != success
        if success:
            assert commits == expected
            assert reads == [address for address, _ in expected]
        elif not valid or case == "unsafe_start":
            assert not commits and not reads
        else:
            assert injected
            expected_count = 4 if case in {"denied_write", "lose_safe"} else 5
            assert len(commits) == expected_count

        # Neither restored safety nor repeated start may retry a terminal stash.
        ctx.set(writer.safe, 1)
        ctx.set(deny, 0)
        ctx.set(drop, 0)
        ctx.set(mismatch, 0)
        ctx.set(writer.runtime_thread_base, 0x8000)
        ctx.set(writer.runtime_thread_words, 256)
        ctx.set(writer.start, 1)
        for _ in range(5):
            assert not ctx.get(writer.write_en) and not ctx.get(writer.read_en)
            await tick()
            assert bool(ctx.get(writer.done)) == success
            assert bool(ctx.get(writer.catastrophic)) != success

        # Read actual RAM: every continuation/home/flag word is checked, as
        # well as guard words outside the selected allocation.
        locations = {0, 4, memory.ALLOCATION_BYTES - 4}
        if valid:
            locations.update(range(base, base + count * 4, 4))
            locations.add(base - 4)
            if base + count * 4 < memory.ALLOCATION_BYTES:
                locations.add(base + count * 4)
        changes = dict(commits)
        for address in sorted(locations):
            ctx.set(mem.inspect.address, address)
            ctx.set(mem.inspect.read, 1)
            await tick()
            assert ctx.get(mem.inspect.rvalid) and not ctx.get(mem.inspect.rerror)
            assert ctx.get(mem.inspect.rdata) == changes.get(address, original[address // 4])
        ctx.set(mem.inspect.read, 0)

    sim.add_testbench(bench)
    sim.run()
