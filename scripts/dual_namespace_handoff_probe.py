"""Observe native execution and feed framed bytes; never patch model memory."""
import hashlib
import struct

from hardware.direct_receive_protocol import frame as drx_frame
from shared.genesis_framing import Frame, encode
from shared.genesis_image import image_metadata


def delivery_bytes(payload, report):
    """Exact offline byte inputs; outer epoch is the fixture's admitted epoch."""
    wire_payload = payload
    if report["case"] == "corrupt_payload":
        wire_payload = bytes([payload[0] ^ 1]) + payload[1:]
    packet = drx_frame(
        namespace=int(report["namespaceIdentity"], 16), slot=5,
        session=9, request=4, ticket=1, payload=wire_payload)
    return packet, encode(Frame.lazy(1, 1, packet))


def probe(raw, payload, report):
    from amaranth.sim import Simulator
    from hardware.gen_rtlil import install_elaboration_caches
    from hardware.genesis_lazy_testbench import PreloadedNative
    from hardware.hw_types import FaultType

    if hashlib.sha256(raw).hexdigest() != report["artifactSha256"]:
        raise ValueError("Image changed before native observation")
    if hashlib.sha256(payload).hexdigest() != report["payloadSha256"]:
        raise ValueError("Payload changed before native observation")
    top = PreloadedNative(raw)
    install_elaboration_caches()
    sim = Simulator(top)
    sim.add_clock(1e-6)
    core, md, bridge = top.core, top.metadata, top.bridge
    receiver = top.direct.ingress.receiver
    window = receiver.window
    meta = image_metadata(raw, system_slot=7, sr_slot=4)
    _, wire = delivery_bytes(payload, report)
    result = dict(
        passed=False, case=report["case"],
        artifactSha256=report["artifactSha256"],
        payloadSha256=report["payloadSha256"],
        boundary=report["boundary"], hardwareChanged=False, physicalCommandsSent=0,
        nativeProgress=[], fault=None, invariantFailure=None,
        verifiedCycle=None, releaseCycle=None, inspectionEndCycle=None,
        mailboxCommits=[], peerPublication=[], primaryTargetChanges=[],
        payloadRetirements=[], payloadWrites=0, nativePeerResult=None,
        receiverRequestsFromPeer=0, configuredReceiverContexts=0,
        bytesFed=0, initiallyAbsent=False,
    )
    start, end = report["targetBase"], report["targetBase"] + len(payload)
    table = {report["peerEntryByteAddress"] + 4*i:
             struct.unpack_from("<I", raw, report["peerEntryByteAddress"] + 4*i)[0]
             for i in range(4)}
    primary_table = {report["primaryEntryByteAddress"] + 4*i:
                     struct.unpack_from("<I", raw, report["primaryEntryByteAddress"] + 4*i)[0]
                     for i in range(4)}

    async def bench(ctx):
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)  # Preloaded-image precondition, not CSI3 evidence.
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
            result["fault"] = dict(stage="metadata")
            return
        await ctx.tick().repeat(3)
        ctx.set(md.held, 0)
        ctx.set(bridge.held, 0)
        ctx.set(bridge.start, 1)
        await ctx.tick()
        ctx.set(bridge.start, 0)
        result["initiallyAbsent"] = not any(raw[start:end])
        owned, inspecting, byte_index, cooldown, feeding = False, False, 0, 0, False
        progress = set(report["progressByteAddresses"].values())
        for cycle in range(120000):
            result["configuredReceiverContexts"] = int(bool(ctx.get(top.origin.configured)))
            ns_base = ctx.get(core.debug_cr_words[15][1])
            code_gt = ctx.get(core.debug_cr_words[14][0])
            now_owned, now_inspecting = bool(ctx.get(window.owned)), bool(ctx.get(receiver.inspection_held))
            if ctx.get(receiver.verified) and result["verifiedCycle"] is None:
                result["verifiedCycle"] = cycle
            if inspecting and not now_inspecting:
                result["inspectionEndCycle"] = cycle
            if owned and not now_owned and result["releaseCycle"] is None:
                result["releaseCycle"] = cycle
            owned, inspecting = now_owned, now_inspecting
            if ctx.get(bridge.receiver.selected) and ns_base == 65536:
                result["receiverRequestsFromPeer"] += 1
            if ctx.get(core.fault_valid):
                code = ctx.get(core.fault)
                try:
                    name = FaultType(code).name
                except ValueError:
                    name = f"UNRECOGNIZED_{code}"
                address = ctx.get(core.imem_addr)
                result["fault"] = dict(
                    cycle=cycle, code=code, name=name, namespaceBase=ns_base,
                    executingGt=f"{code_gt:08x}", observedFetchAddress=address,
                    instructionAtObservedFetchAddress=(
                        f"{struct.unpack_from('<I', raw, address)[0]:08x}"
                        if 0 <= address <= len(raw)-4 else None))
                return

            if ctx.get(top.mem.commit):
                address, value = ctx.get(top.mem.commit_address), ctx.get(top.mem.commit_data)
                event = dict(cycle=cycle, address=address, value=value,
                             namespaceBase=ns_base, executingGt=f"{code_gt:08x}",
                             source=ctx.get(top.mem.commit_source), custodyOwned=now_owned)
                if start <= address < end:
                    result["payloadWrites"] += 1
                if report["mailboxBase"] <= address < report["mailboxBase"] + 4*len(report["handoffRecord"]):
                    result["mailboxCommits"].append(event)
                    if now_owned or result["releaseCycle"] is None or ns_base != 0 or (code_gt & 0xffff) != 7:
                        result["invariantFailure"] = "Mailbox written before release or outside primary SYSTEM"
                        return
                if address in table:
                    previous, table[address] = table[address], value
                    if previous != value:
                        result["peerPublication"].append(event)
                        if now_owned or result["releaseCycle"] is None or ns_base != 65536 or (code_gt & 0xffff) != 4:
                            result["invariantFailure"] = "Peer binding changed without released custody and peer SR"
                            return
                if address in primary_table:
                    previous, primary_table[address] = primary_table[address], value
                    if previous != value:
                        result["primaryTargetChanges"].append(event)
                        result["invariantFailure"] = "Primary published the target instead of the peer"
                        return
                if address in progress:
                    result["nativeProgress"].append(value)
                    if value == 41:
                        result["nativePeerResult"] = dict(
                            dr1=ctx.get(core.debug_dr_words[1]),
                            dr2=ctx.get(core.debug_dr_words[2]), namespaceBase=ns_base)
                    if result["nativeProgress"] == report["expectedNativeProgress"]:
                        actual = [table[report["peerEntryByteAddress"] + 4*i] for i in range(4)]
                        expected = report["peerDescriptor"]
                        # The ordinary post-publication LOAD may clear cache bits
                        # without creating a new authoritative publication.
                        result["finalPeerDescriptor"] = actual
                        result["passed"] = bool(
                            result["payloadRetirements"] and actual == expected and
                            result["nativePeerResult"] == dict(dr1=0, dr2=78, namespaceBase=65536))
                        result["cycles"] = cycle
                        if not result["passed"]:
                            result["invariantFailure"] = "Completion lacked exact peer execution/binding evidence"
                        return
                    if result["nativeProgress"] != report["expectedNativeProgress"][:len(result["nativeProgress"])]:
                        result["invariantFailure"] = "Unexpected native progress"
                        return
            if ctx.get(core.retire_valid):
                pc = ctx.get(core.retire_nia)
                if start <= pc < end:
                    result["payloadRetirements"].append(dict(cycle=cycle, pc=pc, namespaceBase=ns_base))
                    if now_owned or ns_base != 65536 or not result["peerPublication"]:
                        result["invariantFailure"] = "Target retired before release/peer publication or in wrong Namespace"
                        return

            # Offer bytes only after real native setup owns the reservation.
            # This driver never writes RAM, Namespace rows or execution context.
            if now_owned:
                feeding = True
            if feeding and byte_index < len(wire):
                if cooldown == 0:
                    ctx.set(top.sim_genesis_rx.data, wire[byte_index])
                    ctx.set(top.sim_genesis_rx.valid, 1)
                    byte_index += 1
                    result["bytesFed"] = byte_index
                    cooldown = 16
                else:
                    ctx.set(top.sim_genesis_rx.valid, 0)
                    cooldown -= 1
            else:
                ctx.set(top.sim_genesis_rx.valid, 0)
            await ctx.tick()
        result["fault"] = dict(stage="observer", reason="Native handoff did not complete within observer budget")

    sim.add_testbench(bench)
    sim.run()
    return result
