"""Next-bitstream qualification tests: flexible Namespaces, Gates R/W, multi-slot LAZY, INSPECT."""
import base64
import hashlib
import struct
from threading import Lock
from types import SimpleNamespace

import pytest
from amaranth import Module, Signal
from amaranth.sim import Simulator
from flask import Flask

from hardware.direct_receive_protocol import frame as drx_frame
from hardware.genesis_runtime import runtime_module
from hardware.genesis_serial import GenesisSerial
from hardware.genesis_upload import execute
from hardware.test_genesis_runtime_image import image
from server.fpga_memory_condition import build_fpga_memory_condition
from server.genesis_image_install import acknowledge, control_status, register
from shared.genesis_framing import (
    Decoder, Frame, Kind, decode_inspect_body, encode,
)
from shared.genesis_image import PROTOCOL, image_metadata
from shared.namespace_header import NAMESPACE_HEADER_V2_TAG


def _words(raw):
    return list(struct.unpack("<32768I", raw))


def _pack(words):
    return struct.pack("<32768I", *words)


@pytest.mark.parametrize("layout_name,root_base,root_words,peer_base,peer_words", [
    ("two-ns-32k-32k-64k-common", 0, 8192, 0x8000, 8192),
    ("two-ns-64k-32k-32k-common", 0, 16384, 0x10000, 8192),
    ("one-ns-32k-96k-common", 0, 8192, None, None),
    ("one-ns-128k-full", 0, 32768, None, None),
    ("relocated-upper-32k", 0x18000, 8192, 0, 16384),
])
def test_flexible_namespace_admission_and_header_latch(
        layout_name, root_base, root_words, peer_base, peer_words):
    """Flexible 1-or-2-Namespace + common-zone layouts admit with Amoeba & SR and latch NSH2."""
    raw_words = _words(image(namespace_base=root_base, namespace_words=root_words))
    if peer_base is not None:
        peer = _words(image(version=11, namespace_base=peer_base, namespace_words=peer_words))
        pw_start, pw_end = peer_base // 4, peer_base // 4 + peer_words
        raw_words[pw_start:pw_end] = peer[pw_start:pw_end]
    raw = _pack(raw_words)
    meta = image_metadata(raw, namespace_base=root_base, system_slot=6, sr_slot=9)

    mem_mod = runtime_module("candidate_memory")
    md_mod = runtime_module("candidate_boot_metadata")
    m = Module()
    m.submodules.mem = mem = mem_mod.CandidateMemory(init=raw_words)
    m.submodules.md = md = md_mod.CandidateBootMetadata(require_roles=True)
    p, q = md.mem, mem.inspect
    m.d.comb += [
        q.read.eq(p.read), q.address.eq(p.address),
        p.ready.eq(q.ready), p.error.eq(q.error),
        p.rvalid.eq(q.rvalid), p.rerror.eq(q.rerror), p.rdata.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(md.held, 1)
        ctx.set(md.image_verified, 1)
        ctx.set(md.image_epoch, 7)
        ctx.set(md.namespace, int(meta["boot_namespace"], 16))
        ctx.set(md.thread_gt, meta["boot_thread_gt"])
        ctx.set(md.system_slot, 6)
        ctx.set(md.sr_slot, 9)
        ctx.set(md.start, 1)
        await ctx.tick()
        ctx.set(md.start, 0)
        for _ in range(200):
            if ctx.get(md.done):
                break
            await ctx.tick()
        else:
            pytest.fail(f"{layout_name}: CandidateBootMetadata did not finish")
        assert ctx.get(md.valid) == 1 and ctx.get(md.fault) == 0
        at = root_base // 4
        assert ctx.get(md.bound_header_word0) == raw_words[at]
        assert ctx.get(md.bound_header_word1) == NAMESPACE_HEADER_V2_TAG
        assert ctx.get(md.bound_header_word3) == raw_words[at + 3]
        assert ctx.get(md.bound_header_word4) == raw_words[at + 4]
        assert (ctx.get(md.bound_namespace) >> 32) & 0xFFFFFFFF == root_base

    sim.add_testbench(bench)
    sim.run()


def test_direct_receive_custody_gates_r_and_w_in_rtl():
    """Verify Gate R (CPU read/fetch/write exclusion + pending-read guard) and Gate W (drain)."""
    mem_mod = runtime_module("candidate_memory")
    dm_mod = runtime_module("candidate_direct_memory")
    init_words = [0xA5000000 | i for i in range(32768)]
    mem = mem_mod.CandidateMemory(init=init_words)
    direct = dm_mod.CandidateDirectMemory(mem, pool_base=0, pool_words=32768)
    m = Module()
    m.submodules.mem = mem
    m.submodules.direct = direct
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        w = direct.ingress.receiver.window
        ctx.set(mem.cpu_enabled, 1)

        # Gate R pending synchronous read guard: issue an accepted CPU data read
        # into 0x10000 on cycle T-1; on cycle T its response is live so w.start
        # targeting 0x10000 must be rejected!
        ctx.set(mem.data.address, 0x10000)
        ctx.set(mem.data.read, 1)
        await ctx.tick()
        ctx.set(mem.data.read, 0)
        assert ctx.get(mem.data.rvalid) == 1
        assert ctx.get(mem.data.rerror) == 0

        for sig, val in (
            (w.base, 0x10000), (w.allocation_words, 64), (w.payload_words, 64),
            (w.namespace, 1), (w.owner, 0x02000001), (w.slot, 5),
            (w.session, 1), (w.request, 1), (w.ticket, 1),
            (w.authorized, 1), (w.expected_digest, 0),
        ):
            ctx.set(sig, val)
        ctx.set(w.start, 1)
        # Gate R must see reservation_reads_pending == 1 and reject setup!
        assert ctx.get(mem.reservation_reads_pending) == 1
        await ctx.tick()
        ctx.set(w.start, 0)
        assert ctx.get(w.rejected) == 1 and ctx.get(w.owned) == 0

        # Once the synchronous read response drains, setup succeeds cleanly,
        # AND a simultaneous competing CPU write on the setup edge is rejected!
        ctx.set(mem.data.address, 0x10004)
        ctx.set(mem.data.wdata, 0xDEADBEEF)
        ctx.set(mem.data.write, 1)
        ctx.set(w.start, 1)
        assert ctx.get(mem.reservation_reads_pending) == 0
        assert ctx.get(mem.data.error) == 1, "Setup-edge competing CPU write must be rejected"
        await ctx.tick()
        ctx.set(w.start, 0)
        ctx.set(mem.data.write, 0)
        assert ctx.get(w.owned) == 1 and ctx.get(w.start_accepted) == 1

        # While owned, CPU data read, NS read, C-list read, instruction fetch,
        # and CPU write into [0x10000, 0x10100) must all fail closed.
        for port in (mem.data, mem.ns, mem.clist, mem.fetch):
            ctx.set(port.address, 0x10020)
            ctx.set(port.read, 1)
            assert ctx.get(port.error) == 1
            await ctx.tick()
            ctx.set(port.read, 0)
            assert ctx.get(port.rerror) == 1 and ctx.get(port.rdata) == 0

        ctx.set(mem.data.address, 0x10020)
        ctx.set(mem.data.wdata, 0x11223344)
        ctx.set(mem.data.write, 1)
        assert ctx.get(mem.data.error) == 1
        assert ctx.get(mem.commit) == 0
        await ctx.tick()
        ctx.set(mem.data.write, 0)

        # Accesses OUTSIDE the reservation (e.g. 0x00400) continue unblocked!
        ctx.set(mem.data.address, 0x00400)
        ctx.set(mem.data.read, 1)
        assert ctx.get(mem.data.error) == 0
        await ctx.tick()
        ctx.set(mem.data.read, 0)
        assert ctx.get(mem.data.rvalid) == 1 and ctx.get(mem.data.rerror) == 0
        assert ctx.get(mem.data.rdata) == init_words[0x100]

    sim.add_testbench(bench)
    sim.run()


def test_multislot_lazy_receipt_and_readonly_inspect_in_rtl():
    """Verify sequential multi-slot DRX1 LAZY_RECEIPT destination reporting and live INSPECT."""
    mem_mod = runtime_module("candidate_memory")
    dm_mod = runtime_module("candidate_direct_memory")
    mem = mem_mod.CandidateMemory()
    direct = dm_mod.CandidateDirectMemory(mem, pool_base=0, pool_words=32768)
    ctl = SimpleNamespace(
        state=Signal(3, init=0), epoch=Signal(32, init=0),
        HELD=0, LOADING=1, VERIFYING=2, READY=3, RUNNING=4, FAILED=5,
    )
    transport = SimpleNamespace(control=ctl, **{
        name: Signal(width) for name, width in (
            ("response_valid", 1), ("response_operation", 8), ("response_accepted", 1),
            ("maintenance", 1), ("valid", 1), ("byte", 8), ("error", 1),
            ("tx_req", 1), ("tx_ack", 1))})
    app = SimpleNamespace(tx_req=Signal(), tx_data=Signal(8), tx_ack=Signal())
    md = SimpleNamespace(
        valid=Signal(),
        bound_epoch=Signal(32),
        bound_namespace=Signal(96),
        bound_header_word0=Signal(32),
        bound_header_word1=Signal(32),
        bound_header_word3=Signal(32),
        bound_header_word4=Signal(32),
    )
    serial = GenesisSerial(transport, app, clock_hz=10000, lazy=direct, metadata=md)
    m = Module()
    m.submodules.memory = mem
    m.submodules.direct = direct
    m.submodules.serial = serial
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        r, w = direct.ingress.receiver, direct.ingress.receiver.window
        ctx.set(mem.cpu_enabled, 1)
        ctx.set(serial.ready, 1)
        replies = bytearray()
        decoder = Decoder()

        async def tick(count=1):
            for _ in range(count):
                if ctx.get(serial.tx_start):
                    replies.append(ctx.get(serial.tx_data))
                await ctx.tick()

        async def send_frame(wire):
            for byte in wire:
                ctx.set(serial.byte, byte)
                ctx.set(serial.valid, 1)
                await tick()
                ctx.set(serial.valid, 0)
                await tick(16)

        def pop_frames():
            raw = bytes(replies)
            replies.clear()
            return decoder.feed(raw)

        # 1. Read-only INSPECT while IDLE (no admitted image yet).
        await send_frame(encode(Frame.inspect(1)))
        await tick(200)
        got = pop_frames()
        assert len(got) == 1 and got[0].kind == Kind.INSPECT
        d0 = decode_inspect_body(got[0].body)
        assert d0["lifecycle"] == 0 and d0["epoch"] == 0
        assert d0["live_header"]["binding_valid"] is False
        assert d0["live_header"]["root_base"] == 0

        # 2. Simulate admitted RUNNING image (epoch 5, 32 KiB root at 0x0000).
        w0 = (0x1F << 27) | (0 << 23) | (64 << 10) | (1 << 8)  # 8192 words, 64 slots
        ctx.set(ctl.state, 4)
        ctx.set(ctl.epoch, 5)
        ctx.set(md.valid, 1)
        ctx.set(md.bound_epoch, 5)
        ctx.set(md.bound_namespace, 0x0000 << 32)
        ctx.set(md.bound_header_word0, w0)
        ctx.set(md.bound_header_word1, NAMESPACE_HEADER_V2_TAG)
        ctx.set(md.bound_header_word3, 8192 - 256)
        ctx.set(md.bound_header_word4, 0x0040)
        await tick(4)

        await send_frame(encode(Frame.inspect(2)))
        await tick(200)
        got = pop_frames()
        assert len(got) == 1 and got[0].kind == Kind.INSPECT
        d1 = decode_inspect_body(got[0].body)
        assert d1["lifecycle"] == 4 and d1["epoch"] == 5 and not d1["hard_fault"]
        lh = d1["live_header"]
        assert lh["binding_valid"] is True and lh["header_tag_valid"] is True
        assert lh["total_words"] == 8192 and lh["slots"] == 64
        assert lh["table_offset_words"] == 8192 - 256 and lh["boot_entry_byte"] == 0x0040
        assert lh["lazy_verified"] is False

        # 3. Multi-slot DRX1 Lazy Load #1: Slot 5 into 0x8000 (ticket=1), then release.
        for req_id, slot, dest_base, ticket, fill in (
            (10, 5, 0x8000, 1, 0x11),
            (11, 6, 0x10000, 2, 0x22),
        ):
            payload = bytes([(fill + i) & 0xFF for i in range(256)])
            digest = hashlib.sha256(payload).digest()
            for sig, val in (
                (w.base, dest_base), (w.allocation_words, 64), (w.payload_words, 64),
                (w.namespace, 1), (w.owner, 0x02000001), (w.slot, slot),
                (w.session, 9), (w.request, req_id), (w.ticket, ticket),
                (w.authorized, 1), (w.expected_digest, int.from_bytes(digest, "big")),
            ):
                ctx.set(sig, val)
            ctx.set(w.start, 1)
            await tick()
            ctx.set(w.start, 0)
            await tick(2)
            assert ctx.get(w.owned) == 1

            pkt = drx_frame(
                namespace=1, slot=slot, session=9,
                request=req_id, ticket=ticket, payload=payload,
            )
            await send_frame(encode(Frame.lazy(req_id, 5, pkt)))
            await tick(2000)
            got = pop_frames()
            assert got == [Frame.lazy_receipt(req_id, 0, 4, 5, dest_base, 64)]

            # Release custody so the next Lazy slot can be armed.
            ctx.set(r.release, 1)
            await tick()
            ctx.set(r.release, 0)
            await tick(2)
            assert ctx.get(w.owned) == 0

        # 4. Replay of stale ticket=1 must fail closed!
        ctx.set(w.ticket, 1)
        ctx.set(w.start, 1)
        await tick()
        ctx.set(w.start, 0)
        assert ctx.get(w.rejected) == 1 and ctx.get(w.owned) == 0

        # 5. Live INSPECT after both Lazy loads + latched Hard Fault reports
        #    Slot 6 @ 0x10000 (64 words) and state=0x84 without mutating state.
        ctx.set(serial.fault_catastrophic, 1)
        await send_frame(encode(Frame.inspect(12)))
        await tick(200)
        got = pop_frames()
        assert len(got) == 1 and got[0].kind == Kind.INSPECT
        d2 = decode_inspect_body(got[0].body)
        assert d2["state"] == 0x84 and d2["hard_fault"] is True and d2["epoch"] == 5
        lh2 = d2["live_header"]
        assert lh2["lazy_verified"] is True
        assert lh2["last_lazy_base"] == 0x10000
        assert lh2["last_lazy_words"] == 64
        assert lh2["last_lazy_slot"] == 6
        assert lh2["receiver_owned"] is False
        decoder.finish()

    sim.add_testbench(bench)
    sim.run()


def test_bridge_and_server_inspect_and_lazy_destination_across_restart():
    """Verify INSPECT populates live_header after restart and LAZY_RECEIPT sets destination_byte."""
    class InspectSerial:
        def __init__(self):
            self.rx = bytearray()
            self.decoder = Decoder()

        @property
        def in_waiting(self):
            return len(self.rx)

        def read(self, n):
            out = bytes(self.rx[:n])
            del self.rx[:n]
            return out

        def flush(self):
            pass

        def write(self, raw):
            for item in self.decoder.feed(raw):
                req_id = struct.unpack(">I", item.body[:4])[0]
                op = item.body[8]
                if op == 0:
                    self.rx.extend(encode(Frame.reply(req_id, 0, 0, 4, 3)))
                elif op == 5:
                    self.rx.extend(encode(Frame.lazy_receipt(req_id, 0, 4, 3, 0x10000, 64)))
                elif op == 6:
                    w0 = (0x1F << 27) | (0 << 23) | (64 << 10) | (1 << 8)
                    self.rx.extend(encode(Frame.inspect_reply(
                        req_id, 0, 4, 3, 0x0000, w0, NAMESPACE_HEADER_V2_TAG,
                        8192 - 256, 0x0040, 0x10000, 64, 6, 0x0003,
                    )))
            return len(raw)

    # 1. Bridge execute("inspect") decodes live RAM header without image bytes.
    ser = InspectSerial()
    insp = execute(dict(
        protocol=PROTOCOL, action="inspect",
        artifact_sha256="", artifact_size=0,
        artifact_identity=f"{PROTOCOL}:inspect"), ser)
    assert insp["genesis_state"] == "running"
    assert insp["genesis_epoch"] == 3
    assert insp["genesis_hard_fault"] is False
    assert insp["genesis_live_header"]["total_words"] == 8192
    assert insp["genesis_live_header"]["last_lazy_base"] == 0x10000

    # 2. Bridge execute("lazy") extracts exact destination_byte and destination_words.
    pkt = drx_frame(namespace=1, slot=6, session=9, request=4, ticket=1, payload=bytes(256))
    pkt_sha = hashlib.sha256(pkt).hexdigest()
    lazy_res = execute(dict(
        protocol=PROTOCOL, action="lazy", genesis_epoch=3,
        data=base64.b64encode(pkt).decode("ascii"),
        lazy_packet_sha256=pkt_sha, artifact_sha256=pkt_sha,
        artifact_size=len(pkt), artifact_identity=f"{PROTOCOL}:lazy:{pkt_sha}",
        genesis_image_sha256="b" * 64), ser)
    assert lazy_res["genesis_destination_byte"] == 0x10000
    assert lazy_res["genesis_destination_words"] == 64

    # 3. Server /api/namespace-image/genesis-inspect populates build_fpga_memory_condition
    #    even after a server restart (no _wukong_genesis_running retained).
    selected = dict(device_uid="board-next", bridge_session="session-next")
    import time as _time
    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=lambda d: (selected, None),
        _wukong_target_rejection=lambda err: (dict(error=err), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_bridge_lock=Lock(), _wukong_boot_info_lock=Lock(),
        _wukong_pending_cmd=None, _wukong_cmd_id=0, _upload_in_flight=False,
        _wukong_upload_ack={}, _wukong_boot_info={},
        _wukong_last_bridge_poll=_time.time(),
        _wukong_bridge_info={
            "protocol": PROTOCOL, "device_uid": selected["device_uid"],
            "session_id": selected["bridge_session"], "updated_ts": _time.time(),
            "state": "connected", "bridge_version": 34,
        },
    )
    app = Flask(__name__)
    register(app, backend)
    client = app.test_client()
    resp = client.post("/api/namespace-image/genesis-inspect", json=dict(
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert resp.status_code == 200
    dq = backend._wukong_cmd_delivery
    acknowledge(backend, dict(
        id=dq["id"], ok=True,
        target_device_uid=dq["target_device_uid"],
        session_id=dq["target_session_id"],
        artifact_sha256="", artifact_size=0,
        artifact_identity=f"{PROTOCOL}:inspect",
        **insp,
    ), dq)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False

    cond = build_fpga_memory_condition(backend)
    assert cond["condition"] == "live_header_only"
    assert cond["evidence_source"] == "live_uart_inspect"
    assert cond["lifecycle"] == "running"
    assert cond["epoch"] == 3
    assert cond["live_header"]["total_words"] == 8192
    assert cond["live_header"]["last_lazy_base"] == 0x10000
    assert control_status(backend, selected)["last_inspect"]["epoch"] == 3


def test_inspect_invalidation_atomic_lazy_validation_and_ack_diagnostics():
    """Verify stale inspect clears on reload/clear-interrupted, Lazy ack is atomic, and ack diag handles inspect."""
    import time as _time
    from hardware.genesis_ack import _diagnostic

    # 1. hardware/genesis_ack._diagnostic recognizes action="inspect".
    diag = _diagnostic(
        dict(id=7, action="inspect", artifact_sha256=""),
        dict(ok=True, genesis_state="running", genesis_epoch=3,
             genesis_live_header={"binding_valid": True}),
    )
    assert diag["action"] == "inspect"
    assert diag["submittedProofChecks"]["genesis_state"]["matches"] is True
    assert diag["submittedProofChecks"]["genesis_epoch"]["matches"] is True
    assert diag["submittedProofChecks"]["genesis_live_header"]["matches"] is True

    # 2. Stale inspect with hard_fault=True is cleared on install/start and clear_interrupted.
    selected = dict(device_uid="board-clean", bridge_session="session-clean")
    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=lambda d: (selected, None),
        _wukong_target_rejection=lambda err: (dict(error=err), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_bridge_lock=Lock(), _wukong_boot_info_lock=Lock(),
        _wukong_pending_cmd=None, _wukong_cmd_id=0, _upload_in_flight=False,
        _wukong_upload_ack={}, _wukong_boot_info={},
        _wukong_last_bridge_poll=_time.time(),
        _wukong_bridge_info={
            "protocol": PROTOCOL, "device_uid": selected["device_uid"],
            "session_id": selected["bridge_session"], "updated_ts": _time.time(),
            "state": "connected", "bridge_version": 34,
        },
    )
    app = Flask(__name__)
    register(app, backend)
    client = app.test_client()

    # Record an inspect showing hard_fault=True on epoch 3.
    resp = client.post("/api/namespace-image/genesis-inspect", json=dict(
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert resp.status_code == 200
    dq = backend._wukong_cmd_delivery
    acknowledge(backend, dict(
        id=dq["id"], ok=True,
        target_device_uid=dq["target_device_uid"],
        session_id=dq["target_session_id"],
        artifact_sha256="", artifact_size=0,
        artifact_identity=f"{PROTOCOL}:inspect",
        genesis_state="running", genesis_epoch=3, genesis_hard_fault=True,
        genesis_live_header={"binding_valid": True, "header_tag_valid": True},
    ), dq)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    assert control_status(backend, selected)["hard_fault"] is True

    # Reload a fresh clean image -> clears stale _wukong_genesis_last_inspect!
    raw = image(namespace_base=0, namespace_words=8192)
    meta = image_metadata(raw, namespace_base=0, system_slot=6, sr_slot=9)
    ns_id = int(meta["boot_namespace"], 16)
    pkt = drx_frame(namespace=ns_id, slot=6, session=9, request=4, ticket=1, payload=bytes(256))
    pkt_sha = hashlib.sha256(pkt).hexdigest()
    resp = client.post("/api/namespace-image/genesis-install", json=dict(
        genesis_approved=True,
        source_image_base64=base64.b64encode(raw).decode("ascii"),
        lazy_packet_base64=base64.b64encode(pkt).decode("ascii"),
        lazy_packet_sha256=pkt_sha,
        namespace_base=0, system_slot=6, sr_slot=9,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert resp.status_code == 200, resp.get_json()
    assert backend._wukong_genesis_last_inspect is None
    assert control_status(backend, selected)["hard_fault"] is False

    # Confirm epoch 4 install + start -> clean running state, no stale live_header.
    di = backend._wukong_cmd_delivery
    acknowledge(backend, dict(
        id=di["id"], ok=True,
        target_device_uid=di["target_device_uid"],
        session_id=di["target_session_id"],
        artifact_sha256=di["artifact_sha256"],
        artifact_size=di["artifact_size"],
        artifact_identity=di["artifact_identity"],
        genesis_state="ready", genesis_epoch=4, genesis_hard_fault=False,
    ), di)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    resp = client.post("/api/namespace-image/genesis-start", json=dict(
        genesis_approved=True,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert resp.status_code == 200, resp.get_json()
    ds = backend._wukong_cmd_delivery
    acknowledge(backend, dict(
        id=ds["id"], ok=True,
        target_device_uid=ds["target_device_uid"],
        session_id=ds["target_session_id"],
        artifact_sha256=ds["artifact_sha256"],
        artifact_size=ds["artifact_size"],
        artifact_identity=ds["artifact_identity"],
        genesis_state="running", genesis_epoch=4, genesis_hard_fault=False,
    ), ds)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    assert control_status(backend, selected)["hard_fault"] is False
    assert build_fpga_memory_condition(backend)["live_header"] is None

    # 3. Malformed Lazy destination_byte fails atomically without mutating pending/running.
    resp = client.post("/api/namespace-image/genesis-lazy", json=dict(
        genesis_approved=True,
        native_receiver_armed=True,
        genesis_epoch=4,
        image_sha256=di["artifact_sha256"],
        lazy_packet_sha256=pkt_sha,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert resp.status_code == 200, resp.get_json()
    dl = backend._wukong_cmd_delivery
    pending_before = backend._wukong_genesis_pending
    running_before = backend._wukong_genesis_running
    with pytest.raises(ValueError, match="destination_byte"):
        acknowledge(backend, dict(
            id=dl["id"], ok=True,
            target_device_uid=dl["target_device_uid"],
            session_id=dl["target_session_id"],
            artifact_sha256=pkt_sha, artifact_size=len(pkt),
            artifact_identity=f"{PROTOCOL}:lazy:{pkt_sha}",
            genesis_state="running", genesis_epoch=4,
            genesis_lazy="ram-verified",
            genesis_packet_sha256=pkt_sha,
            genesis_image_sha256=di["artifact_sha256"],
            genesis_destination_byte=3,  # invalid: not word-aligned
            genesis_destination_words=64,
        ), dl)
    assert backend._wukong_genesis_pending is pending_before
    assert backend._wukong_genesis_running is running_before

    # 4. clear_interrupted also clears _wukong_genesis_last_inspect so memory condition is unconfirmed.
    backend._wukong_genesis_last_inspect = dict(
        id=99, target=selected, state="running", epoch=4, hard_fault=True,
        live_header={"binding_valid": True}, received_ts=_time.time())
    old_session = "old-session"
    backend._wukong_pending_cmd = None
    backend._wukong_cmd_delivery["target_session_id"] = old_session
    backend._wukong_cmd_delivery["consumed_ts"] = _time.time() - 5
    backend._wukong_genesis_pending["target"] = dict(
        device_uid=selected["device_uid"], bridge_session=old_session)
    resp = client.post("/api/namespace-image/genesis-clear-interrupted", json=dict(
        previous_bridge_stopped=True,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"],
        interrupted_command_id=dl["id"],
        interrupted_session_id=old_session))
    assert resp.status_code == 200, resp.get_json()
    assert backend._wukong_genesis_last_inspect is None
    assert build_fpga_memory_condition(backend)["condition"] == "unconfirmed"

