#!/usr/bin/env python3
"""Offline native handoff preflight, not a replacement Alice/Mallory image.

Uses the existing V2 RAM admission and unchanged production core. No server,
network, serial, saved-artifact publication or board commands.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hardware.hw_types import PERM_MASK_L
from scripts.prepare_minimal_lazy_image import compile_words, descriptor, gt
from shared.genesis_image import IMAGE_BYTES, image_metadata
from shared.namespace_header import encode_namespace_header

NS_WORDS, SLOTS, THREAD_WORDS = 16384, 64, 1024
SYSTEM_SLOT, SR_SLOT = 7, 4

BOOT_SOURCE = """abstraction test.DualBoot {
capabilities { SELF E, test.SystemThread }
main method Start() {
 LOAD CR1, CR6, #1
 CHANGE CR1
 HARDFAULT "Boot must not resume after SYSTEM handoff"
}
}"""


def controller_source(entered, resumed):
    return f"""abstraction ide.Amoeba {{
capabilities {{
 SELF E, ide.SecurityRegulator E, test.SwitchTargets L, test.Progress RW
}}
main method Start() {{
 LOAD CR2, CR6, #3
 IADD DR2, DR0, #{entered}
 DWRITE DR2, CR2, #0
next_namespace:
 LOAD CR1, CR6, #2
 IADD DR1, DR0, #0
 LOAD CR11, CR6, #1
 CALL CR11, #2
 MCMP DR1, #0
 BRANCHNE switch_failed
 LOAD CR2, CR6, #3
 IADD DR2, DR0, #{resumed}
 DWRITE DR2, CR2, #0
 BRANCH next_namespace
switch_failed:
 HARDFAULT "SWITCHM returned failure"
}}
}}"""


def fresh_thread(entry_gt, home_gt, *, boot=False):
    """Boot has a root sentinel; ordinary CHANGE needs a resumable PC=0 frame."""
    body = [0] * THREAD_WORDS
    caps = THREAD_WORDS - 12
    body[0] = 31 << 27 | 4 << 23 | 32 << 10 | 0x20c
    body[17] = 0x1000 | (caps - 3)
    body[caps - 2:caps + 2] = [
        entry_gt, 0x1000 | ((0x7fff if boot else 0) << 13) | (caps - 1),
        entry_gt, home_gt if boot else 0]
    return body


def compile_sr(source):
    """Read selectors from the compiled API, including private table positions."""
    script = """const C=require('./simulator/cloomc_compiler');
const B=require('./simulator/lump_builder');
const c=new C().compile(JSON.parse(require('fs').readFileSync(0,'utf8')),[]);
if(c.errors.length)throw Error(JSON.stringify(c.errors));
const b=B.buildLump(c);
console.log(JSON.stringify({words:Array.from(b.words),api:B.buildApiDefinition(c,b.words)}));"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, input=json.dumps(source), text=True,
        capture_output=True, timeout=30, check=True)
    compiled = json.loads(result.stdout)
    methods = {m["name"]: m["index"] for m in compiled["api"]["methods"]}
    if any(methods.get(name) != index for index, name in enumerate(
            ("LOADM", "SAVEM", "SWITCHM"))):
        raise ValueError("Reviewed SecurityRegulator selectors changed")
    return compiled["words"], methods


def build(*, peer_receiver_probe=False):
    source = {
        "boot": BOOT_SOURCE,
        "primary": controller_source(11, 12),
        "peer": controller_source(21, 22),
        "sr": (ROOT / "simulator/cloomc/security_regulator.cloomc").read_text(),
    }
    if peer_receiver_probe:
        source["sr"] = source["sr"].replace(
            "SELF E, ide.MControl W, ide.Namespace RW",
            "SELF E, ide.MControl W, ide.Namespace RW, test.Receiver RW")
        # The selector write is a real native operation by the peer SR.
        # It requests no receive transaction or authority mutation.
        source["sr"] = source["sr"].rstrip()[:-1] + """
method ProbeReceiver() {
 LOAD CR11, CR6, #3
 IADD DR6, DR0, #512
 DWRITE DR6, CR11, #9
 IADD DR1, DR0, #0
 RETURN
}
}"""
    sr_words, methods = compile_sr(source["sr"])
    if peer_receiver_probe:
        source["peer"] = source["peer"].replace(
            "next_namespace:\n",
            f" LOAD CR11, CR6, #1\n CALL CR11, #{methods['ProbeReceiver']}\nnext_namespace:\n")
    code = {name: sr_words if name == "sr" else compile_words(text)
            for name, text in source.items()}
    words = [0] * (IMAGE_BYTES // 4)
    regions, progress, metadata = [], {}, []

    def put(start, body, name, namespace):
        end = start + len(body)
        if start < 0 or end > len(words) or any(
                start < r["endWord"] and r["startWord"] < end for r in regions):
            raise ValueError(f"Overlapping or escaped allocation: {name}")
        words[start:end] = body
        regions.append(dict(name=name, namespace=namespace,
                            startWord=start, endWord=end, bytes=len(body) * 4))

    def entry(base, slot, desc):
        start = base + NS_WORDS - (slot + 1) * 4
        words[start:start + 4] = desc

    for number, label in enumerate(("primary", "peer")):
        base = number * NS_WORDS
        cursor = base + 16
        boot_gt, root_gt, sr_gt = gt(3, version=3), gt(7, version=3), gt(4, version=7)
        boot_thread, system_thread = gt(1, rights=0, version=11), gt(2, rights=0, version=0)
        bodies = [
            (1, fresh_thread(boot_gt, boot_thread, boot=True), 11, "Boot.Thread"),
            (2, fresh_thread(root_gt, system_thread), 0, "SYSTEM.Thread"),
            (3, list(code["boot"][:-2]) + [boot_gt, system_thread], 3, "test.DualBoot"),
            (7, list(code[label][:-4]) + [
                root_gt, sr_gt, gt(16, rights=PERM_MASK_L), gt(17, rights=3)],
             3, "ide.Amoeba (handoff preflight)"),
            (4, list(code["sr"][:-(4 if peer_receiver_probe else 3)]) + [
                sr_gt, gt(13, rights=2), gt(12, rights=3, version=46)] +
                ([gt(14, rights=3)] if peer_receiver_probe else []),
             7, "ide.SecurityRegulator"),
            (16, [gt(15, rights=0, version=7)], 0, "test.SwitchTargets"),
            (17, [0], 0, "test.Progress"),
        ]
        if (code["boot"][0] & 255 != 2 or code[label][0] & 255 != 4 or
                code["sr"][0] & 255 != (4 if peer_receiver_probe else 3)):
            raise ValueError("Compiled C-list differs from the explicit preflight bindings")
        for slot, body, sequence, name in bodies:
            if cursor + len(body) > base + NS_WORDS - SLOTS * 4:
                raise ValueError("Native residents do not fit their Namespace")
            put(cursor, body, name, label)
            entry(base, slot, descriptor(cursor, len(body), sequence))
            if slot == 3:
                boot_at = cursor
            if slot == 17:
                progress[label] = cursor * 4
            cursor += len(body)
        put(base, encode_namespace_header(base * 4, NS_WORDS, SLOTS, boot_at * 4),
            "Namespace V2 header", label)
        # Tables are a separate checked allocation; descriptors were authored above.
        table = base + NS_WORDS - SLOTS * 4
        put(table, words[table:base + NS_WORDS], "Namespace table", label)
        entry(base, 0, descriptor(base, SLOTS * 4, 7))
        entry(base, 12, descriptor(base, NS_WORDS, 46))
        entry(base, 13, descriptor(0xffffff1c, 1))
        if peer_receiver_probe:
            entry(base, 14, descriptor(0x40000000, 1024))
        entry(base, 15, descriptor((1 - number) * NS_WORDS, SLOTS * 4, 7))

    raw = struct.pack("<32768I", *words)
    for base in (0, NS_WORDS):
        current = image_metadata(raw, namespace_base=base * 4,
                                 system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)
        metadata.append({k: v for k, v in current.items() if k != "metadata_bytes"})
    return raw, dict(
        format="church.dual-namespace-native-preflight/v1",
        artifactSha256=hashlib.sha256(raw).hexdigest(), imageBytes=len(raw),
        namespaceBase=0, systemSlot=SYSTEM_SLOT, srSlot=SR_SLOT,
        namespaceMetadata=metadata, sources=source,
        regions=sorted(regions, key=lambda r: r["startWord"]),
        progressByteAddresses=progress,
        expectedNativeProgress=[11, 21, 12, 22],
        authority=dict(mControlHolder="ide.SecurityRegulator",
                       controllerMControl=False, switchSource="explicit L list"),
        scope="Reciprocal SYSTEM-Thread SWITCHM precondition only; not the saved application",
        peerReceiverProbe=peer_receiver_probe,
        securityRegulatorSelectors=methods,
        applicationImagePrepared=False, savedDesignsChanged=False,
        installationAllowed=False, activationAllowed=False,
        physicalOperationsPerformed=False, hardwareChanged=False,
        exclusions=["Alice/Mallory execution", "worker scheduling", "Lazy fetching"],
    )


def probe(raw, report):
    """Observe the actual unchanged core; return the first fault, never recover."""
    from amaranth.sim import Simulator
    from hardware.gen_rtlil import install_elaboration_caches
    from hardware.genesis_lazy_testbench import PreloadedNative
    from hardware.hw_types import FaultType

    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    core, md, bridge = top.core, top.metadata, top.bridge
    result = dict(passed=False, boundary="preloaded diagnostic, not framed install or physical execution",
                  nativeProgress=[], fault=None, physicalOperationsPerformed=False,
                  receiverRequests=[], boundReceiverContextCount=0,
                  hardwareChanged=False, artifactSha256=report["artifactSha256"])
    meta = image_metadata(raw, system_slot=SYSTEM_SLOT, sr_slot=SR_SLOT)

    async def bench(ctx):
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Explicit fixture precondition, not upload evidence.
        ctx.set(md.image_epoch, 1)
        ctx.set(md.namespace, int(meta["boot_namespace"], 16))
        ctx.set(md.thread_gt, meta["boot_thread_gt"])
        ctx.set(md.system_slot, SYSTEM_SLOT)
        ctx.set(md.sr_slot, SR_SLOT)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(1000):
            if ctx.get(md.valid) or ctx.get(md.fault):
                break
            await ctx.tick()
        if not ctx.get(md.valid) or ctx.get(md.fault):
            result["fault"] = dict(stage="metadata", fault=True)
            return
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        addresses = set(report["progressByteAddresses"].values())
        banks = getattr(top.origin, "banks", (top.origin,))
        for cycle in range(40000):
            result["boundReceiverContextCount"] = sum(
                bool(ctx.get(bank.configured)) for bank in banks)
            receiver = bridge.receiver
            if ctx.get(receiver.selected) and ctx.get(core.device_write_probe):
                result["receiverRequests"].append(dict(
                    cycle=cycle, byteAddress=ctx.get(core.device_write_address),
                    data=ctx.get(core.device_write_data),
                    namespaceWords=[ctx.get(w) for w in core.debug_cr_words[15]],
                    codeGt=f"{ctx.get(core.debug_cr_words[14][0]):08x}",
                    originValid=bool(ctx.get(top.origin.valid)),
                    originIsSr=bool(ctx.get(top.origin.is_sr)),
                    rejected=bool(ctx.get(receiver.write_fault)),
                ))
            if ctx.get(core.fault_valid):
                code = ctx.get(core.fault)
                result["fault"] = dict(
                    stage="native execution", code=code, name=FaultType(code).name,
                    instructionByteAddress=ctx.get(core.imem_addr),
                    faultInstructionLatchAtObservation=f"{ctx.get(core.fault_instr):08x}",
                    # The first fault pulse can precede the snapshot latch.
                    # This is a byte lookup, not claimed retirement evidence.
                    instructionAtObservedFetchAddress=(
                        f"{struct.unpack_from('<I', raw, ctx.get(core.imem_addr))[0]:08x}"
                        if 0 <= ctx.get(core.imem_addr) <= len(raw) - 4 else None),
                    threadGt=f"{ctx.get(core.debug_cr_words[12][0]):08x}",
                    namespaceWords=[ctx.get(w) for w in core.debug_cr_words[15]],
                    cycle=cycle)
                return
            if ctx.get(top.mem.commit) and ctx.get(top.mem.commit_address) in addresses:
                value = ctx.get(top.mem.commit_data)
                result["nativeProgress"].append(value)
                if result["nativeProgress"] == report["expectedNativeProgress"]:
                    result["passed"] = True
                    result["cycles"] = cycle
                    return
                if result["nativeProgress"] != report["expectedNativeProgress"][:len(result["nativeProgress"])]:
                    result["fault"] = dict(stage="progress", unexpectedValue=value)
                    return
            await ctx.tick()
        result["fault"] = dict(stage="observer", reason="No reciprocal completion within observer budget")

    sim.add_testbench(bench)
    sim.run()
    return result


def write_bundle(output, *, run_probe=True, peer_receiver_probe=False):
    output = Path(output)
    generated = (ROOT / "generated-artifacts").resolve()
    if not output.resolve().is_relative_to(generated) or output.resolve() == generated:
        raise ValueError("Preflight output must be a new directory under generated-artifacts")
    if output.exists() or output.is_symlink():
        raise ValueError("Refusing to overwrite an immutable preflight bundle")
    raw, report = build(peer_receiver_probe=peer_receiver_probe)
    output.mkdir(parents=True)
    (output / "image.bin").write_bytes(raw)
    for name, source in report["sources"].items():
        (output / f"{name}.cloomc").write_text(source)
    (output / "candidate.json").write_text(json.dumps(report, indent=2))
    if run_probe:
        result = probe(raw, report)
        (output / "native-preflight.json").write_text(json.dumps(result, indent=2))
        return report, result
    return report, None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    parser.add_argument("--peer-receiver-probe", action="store_true")
    args = parser.parse_args()
    report, result = write_bundle(args.output, peer_receiver_probe=args.peer_receiver_probe)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 2)
