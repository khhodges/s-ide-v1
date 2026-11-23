"""Native repeated reuse and explicit fail-stop phase interruption evidence.

The harness sends wire bytes and observes RAM commits. It never authorizes
retirement, installs a GT, repairs state or fabricates a verification outcome.
"""
import struct
import json
from collections import deque

import pytest
from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame as drx_frame
from hardware.gen_rtlil import install_elaboration_caches
from hardware.genesis_lazy_testbench import PreloadedNative
from hardware.hw_types import FaultType, PERM_MASK_R, PERM_MASK_X
from hardware.integrity32 import integrity32
from hardware.native_reuse_image import BASE, CAPACITY, NS_WORDS, STATE, SYSTEM_BASE, build, gt
from shared.genesis_framing import Frame, encode


CASES = ("repeat", "retirement", "released", "clearing", "receiving",
         "hashing", "inspection", "publication", "published")


@pytest.mark.parametrize("options", [
    {"repeated": True},
    {"interruption": "unknown"},
    {"interruption": "inspection"},
    {"replacement": True, "repeated": True, "interruption": "inspection"},
])
def test_unsupported_lifecycle_fixture_combinations_are_rejected(options):
    with pytest.raises(ValueError):
        build(**options)


@pytest.mark.parametrize("case", CASES)
def test_native_reuse_lifecycle(case):
    repeated = case == "repeat"
    interruption = None if case in ("repeat", "receiving", "hashing") else case
    raw, metadata, profile, _ = build(
        replacement=True, repeated=repeated, interruption=interruption)
    specs = profile["rounds"] if repeated else [profile["delivery"]]
    if case == "hashing":
        from hardware.native_reuse_delivery import sources
        from hardware.native_reuse_lifecycle import instruction_map
        spec = specs[0]
        system, _, _ = sources(
            struct.unpack(f"<{len(spec['payload']) // 4}I", spec["payload"]),
            int(metadata["boot_namespace"], 16), base=BASE, capacity=CAPACITY,
            ticket=spec["ticket"])
        profile["instruction_map"] = instruction_map(system, SYSTEM_BASE)
    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    rt = top.model_runtime
    md, mem, core = rt.admission.metadata, rt.admission.memory, rt.core
    bridge = rt.bridge
    receiver = rt.direct.ingress.receiver
    window = receiver.window

    async def bench(ctx):
        ram = list(struct.unpack("<32768I", raw))
        commits, events, zeros = [], [], [[] for _ in specs]
        round_index, cycle = 0, 0
        owned_before = False
        verified_before = False
        publications, releases, executions = [], [], []
        retired_rows = []
        armed = []
        fault = None
        history = deque(maxlen=12)

        def offset(slot):
            return (NS_WORDS[0] - (slot + 1) * 4) * 4

        def observe():
            nonlocal cycle, owned_before, verified_before, fault
            spec = specs[round_index]
            owned = bool(ctx.get(window.owned))
            if owned and not owned_before:
                assert len(zeros[round_index]) == CAPACITY
                assert len(set(zeros[round_index])) == CAPACITY
                assert ctx.get(window.frozen_base) == BASE
                assert ctx.get(window.frozen_allocation) == CAPACITY
                assert ctx.get(window.frozen_slot) == spec["slot"]
                assert ctx.get(window.frozen_ticket) == spec["ticket"]
                armed.append(cycle)
                events.append(("armed", round_index, cycle))
            if not owned and owned_before:
                assert len(publications) == round_index + 1
                releases.append(cycle)
            owned_before = owned
            verified = bool(ctx.get(receiver.verified))
            if verified and not verified_before:
                assert ctx.get(receiver.measured_digest) == int.from_bytes(spec["digest"], "big")
                events.append(("verified", round_index, cycle))
            verified_before = verified
            if ctx.get(mem.commit):
                address, value = ctx.get(mem.commit_address), ctx.get(mem.commit_data)
                ram[address // 4] = value
                commits.append((cycle, address, value))
                if BASE <= address < BASE + CAPACITY * 4:
                    if len(armed) == round_index:
                        assert value == 0
                        assert ctx.get(core.debug_cr_words[14][0]) == gt(11, PERM_MASK_X)
                        if repeated and not zeros[round_index]:
                            old_slot = 5 if round_index == 0 else 26
                            old = offset(old_slot) // 4
                            before = retired_rows[round_index]
                            assert ram[old] == 0
                            assert ram[old + 1] == before[1] and ram[old + 3] == before[3]
                            assert ram[old + 2] == integrity32(0, before[1])
                            assert ram[(STATE + 32) // 4] == spec["ticket"]
                            assert ram[(STATE + 36) // 4] == 1
                            assert any(a == STATE + 36 and v == 2 for _, a, v in commits)
                            for register, fields in enumerate(core.debug_cr_words):
                                token, base, auth = [ctx.get(x) for x in fields]
                                end = base + ((auth & 0x1FFFFF) + 1) * 4
                                if token and base < BASE + CAPACITY * 4 and BASE < end:
                                    assert register == 8 and token == gt(17, 3)
                        zeros[round_index].append(address)
                    else:
                        assert owned
                if address == offset(spec["slot"]) + 8 and value:
                    assert len(publications) == round_index
                    assert ctx.get(rt.receiver_origin.is_sr)
                    assert ctx.get(receiver.inspection_held) and ctx.get(window.drained)
                    assert value == integrity32(BASE // 4, (len(spec["payload"]) // 4 - 1) | 7 << 21)
                    assert ram[BASE // 4 + len(spec["payload"]) // 4 - 2:
                               BASE // 4 + len(spec["payload"]) // 4] == [spec["own"], spec["lazy"]]
                    publications.append(cycle)
                    events.append(("published", round_index, cycle))
            if ctx.get(core.retire_valid) and BASE <= ctx.get(core.retire_nia) < BASE + len(spec["payload"]):
                assert not owned and len(releases) == round_index + 1
                assert len(publications) == round_index + 1
                executions.append((round_index, cycle))
            if repeated and ctx.get(core.retire_valid):
                pc = ctx.get(core.retire_nia)
                history.append((hex(pc), profile["instruction_map"].get(pc, ""),
                                [ctx.get(core.debug_dr_words[i]) for i in (2, 3, 5, 8, 9, 14, 15)]))
            if ctx.get(core.fault_valid) and fault is None:
                fault = (cycle, ctx.get(core.fault), ctx.get(core.imem_addr))
                if repeated:
                    print(json.dumps({"fault": fault, "history": list(history),
                                      "dr": [ctx.get(x) for x in core.debug_dr_words]}),
                          flush=True)
            cycle += 1

        async def tick(count=1):
            for _ in range(count):
                observe()
                await ctx.tick()

        async def send(data):
            for byte in data:
                ctx.set(top.sim_genesis_rx.data, byte)
                ctx.set(top.sim_genesis_rx.valid, 1)
                await tick()
                ctx.set(top.sim_genesis_rx.valid, 0)
                await tick(16)

        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Explicit preloaded-only qualification.
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(metadata["boot_namespace"], 16))
        ctx.set(md.thread_gt, metadata["boot_thread_gt"])
        ctx.set(md.system_slot, 7)
        ctx.set(md.sr_slot, 4)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(500):
            if ctx.get(md.valid) or ctx.get(md.fault):
                break
            await ctx.tick()
        assert ctx.get(md.valid) and not ctx.get(md.fault)
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)

        for index, spec in enumerate(specs):
            round_index = index
            old = offset(5 if index == 0 else 26) // 4
            retired_rows.append(ram[old:old + 4])
            # A single model, image epoch and running Thread survive both cycles.
            for _ in range(170000):
                if ctx.get(window.owned) or fault:
                    break
                await tick()
            else:
                raise AssertionError((case, "neither armed nor faulted", index,
                                      hex(ctx.get(core.imem_addr)),
                                      [ctx.get(x) for x in core.debug_dr_words]))
            if fault:
                break
            await tick()
            packet = encode(Frame.lazy(4 + index, 1, drx_frame(
                namespace=int(metadata["boot_namespace"], 16), slot=spec["slot"],
                session=9, request=4, ticket=spec["ticket"], payload=spec["payload"])))
            if case == "receiving":
                await send(packet[:len(packet) * 3 // 4])
                await tick(512)
                assert 0 < ctx.get(window.completed_words) < len(spec["payload"]) // 4
                assert ctx.get(window.owned)
                assert not ctx.get(receiver.hasher.busy) and not ctx.get(receiver.verified)
                assert not publications and not executions and fault is None
                print("receiving: partial frame retained custody without hashing or publication", flush=True)
                return
            if case == "hashing":
                await send(packet)
                assert ctx.get(receiver.hasher.busy)
                assert not ctx.get(receiver.verified) and not publications
                # Existing external transport-recovery input (BREAK path), not
                # an internal verification/fault/custody signal.
                ctx.set(top.serial.recover, 1)
                await tick()
                ctx.set(top.serial.recover, 0)
            else:
                await send(packet[:-1])
                await tick(40)
                assert not ctx.get(receiver.verified) and not publications[index:]
                await send(packet[-1:])
            for _ in range(70000):
                if fault:
                    break
                if repeated and index == 0 and any(
                        a == profile_work_counter and v == 1 for _, a, v in commits):
                    assert any(i == 0 for i, _ in executions)
                    break
                if (repeated and index == 1 and ctx.get(core.retire_valid) and
                        ctx.get(core.debug_cr_words[14][0]) == gt(7, PERM_MASK_R | PERM_MASK_X) and
                        ctx.get(core.debug_dr_words[15]) == 199):
                    assert ctx.get(core.debug_dr_words[2]) == 99
                    break
                await tick()
            else:
                raise AssertionError((case, "cycle did not finish", index,
                                      hex(ctx.get(core.imem_addr)),
                                      [ctx.get(x) for x in core.debug_dr_words]))
            if fault:
                break

        if repeated:
            assert fault is None, (fault, list(history))
            assert len(armed) == len(publications) == len(releases) == 2
            assert {i for i, _ in executions} == {0, 1}
            assert len(zeros[0]) == len(zeros[1]) == CAPACITY
            for i in range(2):
                first_execution = next(c for r, c in executions if r == i)
                assert armed[i] < publications[i] < releases[i] < first_execution
            assert releases[0] < next(c for c, a, _ in commits
                                     if a == BASE and c > releases[0])
            assert ram[(STATE + 32) // 4] == 44
            assert ram[(STATE + 20) // 4] == 45
            for i, slot in enumerate((5, 26)):
                at = offset(slot) // 4
                assert ram[at] == 0 and ram[at + 1] == retired_rows[i][1]
                assert ram[at + 3] == retired_rows[i][3]
                assert ram[at + 2] == integrity32(0, ram[at + 1])
            assert not ctx.get(window.owned) and not ctx.get(receiver.inspection_held)
            print("repeat: one image/Thread reused the full pool twice; tickets 43/44, target results 88/99", flush=True)
        else:
            assert fault and fault[1] == FaultType.INVALID_OP, (case, fault)
            expected = ('HARDFAULT "retirement or replacement delivery failed"'
                        if case == "hashing" else
                        'HARDFAULT "disposable lifecycle interruption"')
            assert profile["instruction_map"].get(fault[2]) == expected, fault
            assert not executions
            count_at_fault = len(commits)
            await tick(256)
            assert not any(BASE <= a < BASE + CAPACITY * 4 or
                           STATE <= a < STATE + 256 or
                           offset(26) <= a < offset(26) + 16
                           for _, a, _ in commits[count_at_fault:])
            if case == "retirement":
                assert not armed and not zeros[0] and not publications
                assert ram[offset(5) // 4] == BASE // 4
                assert ram[offset(5) // 4 + 2] == 0
                assert ram[(STATE + 36) // 4] == 1 and ram[(STATE + 32) // 4] == 42
            elif case == "released":
                assert not armed and not zeros[0] and not publications
                assert ram[(STATE + 36) // 4] == 2 and ram[(STATE + 32) // 4] == 42
            elif case == "clearing":
                assert not armed and len(zeros[0]) == 1 and not publications
                assert ram[(STATE + 36) // 4] == 1 and ram[(STATE + 32) // 4] == 43
            elif case == "hashing":
                assert ctx.get(window.owned) and ctx.get(window.state) == window.FAILED
                assert not ctx.get(receiver.verified) and not ctx.get(receiver.inspection_held)
                assert not publications
            else:
                assert ctx.get(window.owned) and ctx.get(receiver.inspection_held)
                assert ctx.get(receiver.verified)
                assert len(publications) == (1 if case == "published" else 0)
                if case == "publication":
                    assert ram[offset(26) // 4] == BASE // 4
                    assert ram[offset(26) // 4 + 2] == 0
            print(f"{case}: native HARDFAULT stopped the operation; partial state retained, no target executed", flush=True)

    # Private scalar round counter; never a host-fed outcome or allocator grant.
    profile_work_counter = 0xF100 + 63 * 4
    sim.add_testbench(bench)
    sim.run()
