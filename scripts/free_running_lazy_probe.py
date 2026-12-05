"""Bounded offline observer; all service work executes as native instructions."""
import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.prepare_free_running_lazy import TARGET_BASE, build, digest
from shared.genesis_image import image_metadata


def probe(candidate, *, wait_turns=3, complete_turns=3, max_cycles=300000):
    from amaranth.sim import Simulator
    from hardware.direct_receive_protocol import frame as drx_frame
    from hardware.gen_rtlil import install_elaboration_caches
    from hardware.genesis_lazy_testbench import PreloadedNative
    from shared.genesis_framing import Decoder, Frame, Kind, encode

    raw, payload, report = candidate
    if digest(raw) != report["artifactSha256"] or digest(payload) != report["payloadSha256"]:
        raise ValueError("Candidate identity changed")
    if wait_turns < 3 or complete_turns < 3:
        raise ValueError("Observation must include at least three worker/caller turns")
    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    md, core, bridge, memory = top.metadata, top.core, top.bridge, top.mem
    meta = image_metadata(raw, system_slot=7, sr_slot=4)
    packet = drx_frame(namespace=int(report["namespaceIdentity"], 16),
                       slot=5, session=9, request=4, ticket=1, payload=payload)
    wire = encode(Frame.lazy(1, 1, packet))
    result = dict(
        passed=False, evidenceBoundary="offline preloaded native RTL model, not physical acceptance",
        hardwareChanged=False, physicalCommandsSent=0,
        artifactSha256=digest(raw), payloadSha256=digest(payload),
        uartText="", fault=None, failure=None, requestCycle=None, armedCycle=None,
        deliveryCycle=None, releasedCycle=None, waitWorkerTurns=0, callerTurns=0,
        workerTurns=0, postReleaseWorkerTurns=0,
        payloadWrites=0, bytesFed=0, originalCallRetirements=[],
        targetRetirements=0, progressWrites=[], lastObservation=None,
    )

    async def bench(ctx):
        decoder = Decoder()
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Explicit preloaded-fixture assumption.
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(meta["boot_namespace"], 16))
        ctx.set(md.thread_gt, meta["boot_thread_gt"])
        ctx.set(md.system_slot, 7)
        ctx.set(md.sr_slot, 4)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(1000):
            if ctx.get(md.valid) or ctx.get(md.fault):
                break
            await ctx.tick()
        if not ctx.get(md.valid) or ctx.get(md.fault):
            result["failure"] = "metadata admission failed"
            return
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        offset, cooldown, text_offset = 0, 0, 0
        request = f"FR1|{report['runTag']}|REQUEST|slot=5"
        armed = f"FR1|{report['runTag']}|ARMED"
        released = f"FR1|{report['runTag']}|RELEASED"
        worker = f"FR1|{report['runTag']}|WORKER"
        returned = f"FR1|{report['runTag']}|CALL_RETURNED"
        requester_call = None
        counters = {report["progressBase"]: 0, report["progressBase"] + 4: 0}
        for cycle in range(max_cycles):
            nia = ctx.get(core.imem_addr)
            token = ctx.get(core.debug_cr_words[12][0])
            if cycle % 1000 == 0:
                result["lastObservation"] = dict(
                    cycle=cycle, nia=nia, thread=f"{token:08x}",
                    cr6=f"{ctx.get(core.debug_cr_words[6][0]):08x}")
            if ctx.get(core.fault_valid):
                result["fault"] = dict(cycle=cycle, code=ctx.get(core.fault),
                                       nia=nia, thread=f"{token:08x}")
                return
            # Record the real CALL instruction observed at the requester's PC,
            # not a host-injected or translated handoff.
            if token & 0xffff == 8 and report["userCodeBase"] <= nia < report["workerCodeBase"]:
                word = struct.unpack_from("<I", raw, nia)[0]
                if word >> 24 == 0x17 and requester_call is None:
                    requester_call = nia
                    result["originalCallAddress"] = nia
            if ctx.get(core.retire_valid):
                address = ctx.get(core.retire_nia)
                if requester_call is not None and address == requester_call:
                    result["originalCallRetirements"].append(cycle)
                    if result["releasedCycle"] is None:
                        result["failure"] = "Original CALL retired before release"
                        return
                if TARGET_BASE <= address < TARGET_BASE + len(payload):
                    result["targetRetirements"] += 1
                    if result["releasedCycle"] is None:
                        result["failure"] = "Target executed before release"
                        return
            if ctx.get(memory.commit):
                address, value = ctx.get(memory.commit_address), ctx.get(memory.commit_data)
                if TARGET_BASE <= address < TARGET_BASE + len(payload):
                    result["payloadWrites"] += 1
                    if result["deliveryCycle"] is None:
                        result["failure"] = "Target changed before delivery"
                        return
                if report["progressBase"] <= address < report["progressBase"] + 8:
                    expected_thread = 9 if address == report["progressBase"] else 8
                    if (token & 0xffff != expected_thread or value != counters[address] + 1
                            or (expected_thread == 8 and result["releasedCycle"] is None)):
                        result["failure"] = "Progress counter owner/order violation"
                        return
                    counters[address] = value
                    result["progressWrites"].append(dict(
                        cycle=cycle, address=address, value=value, thread=f"{token:08x}",
                        beforeDelivery=result["deliveryCycle"] is None))
            if ctx.get(top.serial.tx_start):
                for frame in decoder.feed(bytes([ctx.get(top.serial.tx_data)])):
                    if frame.kind == Kind.APPLICATION:
                        result["uartText"] += frame.body.decode("ascii")
                while "\n" in result["uartText"][text_offset:]:
                    end = result["uartText"].index("\n", text_offset)
                    line = result["uartText"][text_offset:end]
                    text_offset = end + 1
                    if line == request:
                        if result["requestCycle"] is not None:
                            result["failure"] = "Duplicate request"
                            return
                        result["requestCycle"] = cycle
                    elif line == armed:
                        result["armedCycle"] = cycle
                    elif line == released:
                        result["releasedCycle"] = cycle
                    elif line == worker:
                        result["workerTurns"] += 1
                        if result["deliveryCycle"] is None:
                            result["waitWorkerTurns"] += 1
                        if result["releasedCycle"] is not None:
                            result["postReleaseWorkerTurns"] += 1
                    elif line == returned:
                        result["callerTurns"] += 1
            if (result["deliveryCycle"] is None and result["requestCycle"] is not None
                    and result["armedCycle"] is not None
                    and result["waitWorkerTurns"] >= wait_turns):
                result["deliveryCycle"] = cycle
            if result["deliveryCycle"] is not None and offset < len(wire):
                if cooldown == 0:
                    ctx.set(top.sim_genesis_rx.data, wire[offset])
                    ctx.set(top.sim_genesis_rx.valid, 1)
                    offset += 1
                    result["bytesFed"] = offset
                    cooldown = 16
                else:
                    ctx.set(top.sim_genesis_rx.valid, 0)
                    cooldown -= 1
            else:
                ctx.set(top.sim_genesis_rx.valid, 0)
            if (result["callerTurns"] >= complete_turns
                    and result["postReleaseWorkerTurns"] >= complete_turns):
                result["passed"] = (
                    result["requestCycle"] is not None and result["releasedCycle"] is not None
                    and len(result["originalCallRetirements"]) >= complete_turns
                    and result["targetRetirements"] > 0)
                return
            await ctx.tick()
        result["failure"] = "Bounded observer expired; native waiting has no timeout"

    sim.add_testbench(bench)
    sim.run()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-tag", default="0102030405060708")
    args = parser.parse_args()
    output = Path(args.output)
    if output.exists():
        raise SystemExit("Evidence output already exists")
    result = probe(build(args.run_tag))
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("uartText", "progressWrites")}, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
