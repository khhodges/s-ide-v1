"""Bounded receiver/MMIO/serial tests; protected context is a unit precondition."""
import hashlib
import struct
import base64
from types import SimpleNamespace

import pytest
from amaranth import Module, Signal
from amaranth.sim import Simulator

from hardware.direct_receive_protocol import frame as drx_frame
from hardware.genesis_receiver import DATA, SELECTOR, STATE, TRANSACTION, GenesisReceiver
from hardware.genesis_runtime import runtime_module
from hardware.genesis_serial import GenesisSerial
from shared.genesis_framing import Decoder, Frame, encode


def core_signals():
    return SimpleNamespace(**{name: Signal(width) for name, width in (
        ("device_read_probe", 1), ("device_write_probe", 1),
        ("device_read_accepted", 1), ("device_write_accepted", 1),
        ("device_read_address", 32), ("device_write_address", 32),
        ("device_write_data", 32))})


@pytest.mark.parametrize("case", [
    "valid", "no_role", "other_thread", "bad_selector",
    "evidence_write", "command_via_data", "outside_selected_bounds", "incomplete_setup",
    "accepted_context_frozen", "independent_pool", "ram_end",
    "outside_ram", "range_overflow", "unaligned", "zero_capacity",
    "payload_exceeds_capacity",
])
def test_four_word_adapter_enforces_context_and_native_setup(case):
    from hardware.direct_lump_receiver import DirectLumpReceiver
    origin = SimpleNamespace(**{
        name: Signal(width) for name, width in (
            ("namespace", 128), ("thread", 96), ("service", 32),
            ("valid", 1), ("is_system", 1), ("is_sr", 1))})
    core = core_signals()
    receiver = DirectLumpReceiver(pool_base=0, pool_words=32768)
    dut = GenesisReceiver(core, receiver, origin)
    m = Module()
    m.submodules.receiver, m.submodules.mmio = receiver, dut
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(dut.enabled, 1)
        ctx.set(origin.namespace, 1)
        ctx.set(origin.thread, 0x02000001)
        ctx.set(origin.service, 0x4a000007)
        ctx.set(origin.valid, case != "no_role")
        ctx.set(origin.is_system, 1)
        ram_cases = ("independent_pool", "ram_end", "outside_ram",
                     "range_overflow", "unaligned", "zero_capacity",
                     "payload_exceeds_capacity")
        ctx.set(dut.setup.minimum_base, 0 if case in ram_cases else 4096)
        ctx.set(dut.setup.maximum_end, 131072 if case in ram_cases else 8192)
        ctx.set(receiver.window.fabric_quiescent, 1)

        async def write(address, data, fault=False):
            ctx.set(core.device_write_address, address)
            ctx.set(core.device_write_data, data)
            ctx.set(core.device_write_probe, 1)
            assert bool(ctx.get(dut.write_fault)) == fault
            ctx.set(core.device_write_accepted, not fault)
            await ctx.tick()
            ctx.set(core.device_write_probe, 0)
            ctx.set(core.device_write_accepted, 0)
            await ctx.tick().repeat(2)

        if case in ("no_role", "bad_selector"):
            await write(SELECTOR, 0x200 if case == "no_role" else 0x400, fault=True)
            assert not ctx.get(receiver.window.owned)
            return
        await write(SELECTOR, 0x200)
        if case == "command_via_data":
            await write(DATA, 1, fault=True)
            assert not ctx.get(receiver.window.owned)
            return
        if case == "other_thread":
            ctx.set(origin.thread, 0x02000002)
            await write(TRANSACTION, 1, fault=True)
            return
        if case == "evidence_write":
            await write(SELECTOR, 0)
            await write(DATA, 77, fault=True)
            return
        base = {
            "outside_selected_bounds": 8000, "independent_pool": 0x10000,
            "ram_end": 131072 - 256, "outside_ram": 131072,
            "range_overflow": 0xFFFFFF00, "unaligned": 0x10001,
        }.get(case, 4096)
        capacity = {"range_overflow": 0x40000000, "zero_capacity": 0,
                    "payload_exceeds_capacity": 32}.get(case, 64)
        fields = [5, 9, 0, 4, 1, 0, base, capacity, 64] + [0] * 8
        for index, value in enumerate(fields, 1):
            if case == "incomplete_setup" and index == 17:
                continue
            await write(SELECTOR, 0x200 | index)
            await write(DATA, value)
        if case == "accepted_context_frozen":
            ctx.set(core.device_write_address, TRANSACTION)
            ctx.set(core.device_write_data, 1)
            ctx.set(core.device_write_probe, 1)
            ctx.set(core.device_write_accepted, 1)
            assert not ctx.get(dut.write_fault)
            await ctx.tick()
            ctx.set(core.device_write_probe, 0)
            ctx.set(core.device_write_accepted, 0)
            ctx.set(origin.thread, 0x02000002)
            ctx.set(origin.valid, 0)
            await ctx.tick().repeat(3)
            assert ctx.get(receiver.window.owned)
            assert ctx.get(receiver.window.frozen_owner) == 0x02000001
            assert ctx.get(receiver.window.frozen_namespace) == 1
            return
        await write(TRANSACTION, 1)
        ctx.set(core.device_read_address, STATE)
        ctx.set(core.device_read_probe, 1)
        ctx.set(core.device_read_accepted, 1)
        assert not ctx.get(dut.read_fault)
        await ctx.tick()
        assert ctx.get(dut.read_valid)
        expected = 0 if case in ("valid", "independent_pool", "ram_end") else 1
        assert ctx.get(dut.read_data) == expected
        assert bool(ctx.get(receiver.window.owned)) == (expected == 0)
        if expected == 0:
            assert ctx.get(receiver.window.frozen_base) == base

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("case", [
    "valid", "corrupt", "wrong_ticket", "truncated", "extra", "stale_epoch",
])
def test_framed_delivery_hashes_actual_ram_only_after_exact_closure(case):
    memory = runtime_module("candidate_memory")
    direct_module = runtime_module("candidate_direct_memory")
    mem = memory.CandidateMemory()
    direct = direct_module.CandidateDirectMemory(mem, pool_base=0, pool_words=32768)
    ctl = SimpleNamespace(state=Signal(3, init=4), epoch=Signal(32, init=3),
                          READY=3, RUNNING=4, FAILED=5)
    transport = SimpleNamespace(control=ctl, **{
        name: Signal(width) for name, width in (
            ("response_valid", 1), ("response_operation", 8), ("response_accepted", 1),
            ("maintenance", 1), ("valid", 1), ("byte", 8), ("error", 1),
            ("tx_req", 1), ("tx_ack", 1))})
    app = SimpleNamespace(tx_req=Signal(), tx_data=Signal(8), tx_ack=Signal())
    serial = GenesisSerial(transport, app, clock_hz=10000, lazy=direct)
    m = Module()
    m.submodules.memory, m.submodules.direct, m.submodules.serial = mem, direct, serial
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        payload = bytes(range(256))
        digest = hashlib.sha256(payload).digest()
        r, w = direct.ingress.receiver, direct.ingress.receiver.window
        ctx.set(mem.cpu_enabled, 1)
        ctx.set(serial.ready, 1)
        for signal, value in (
                (w.base, 0x8000), (w.allocation_words, 64), (w.payload_words, 64),
                (w.namespace, 1), (w.owner, 0x02000001), (w.slot, 5), (w.session, 9),
                (w.request, 4), (w.ticket, 1), (w.authorized, 1),
                (w.expected_digest, int.from_bytes(digest, "big"))):
            ctx.set(signal, value)
        ctx.set(w.start, 1)
        await ctx.tick()
        ctx.set(w.start, 0)
        await ctx.tick().repeat(2)
        assert ctx.get(w.owned)
        replies, writes = bytearray(), []

        async def tick(count=1):
            for _ in range(count):
                if ctx.get(serial.tx_start):
                    replies.append(ctx.get(serial.tx_data))
                if ctx.get(mem.commit):
                    writes.append((ctx.get(mem.commit_address), ctx.get(mem.commit_data)))
                await ctx.tick()

        wire_payload = bytes([payload[0] ^ 1]) + payload[1:] if case == "corrupt" else payload
        packet = drx_frame(namespace=1, slot=5, session=9, request=4,
                           ticket=2 if case == "wrong_ticket" else 1,
                           payload=wire_payload)
        wire = encode(Frame.lazy(17, 2 if case == "stale_epoch" else 3, packet))
        content = wire[:-1] + b"\x01" if case == "extra" else wire[:-1]
        if case == "truncated":
            content = content[:-20]

        async def send(data):
            for byte in data:
                ctx.set(serial.byte, byte)
                ctx.set(serial.valid, 1)
                await tick()
                ctx.set(serial.valid, 0)
                await tick(16)

        await send(content)
        if case in ("valid", "corrupt"):
            assert not ctx.get(r.verified) and not ctx.get(r.hasher.busy)
            await tick(800)
            assert not ctx.get(r.verified) and not ctx.get(r.hasher.busy)
        if case == "truncated":
            await tick(20001)
        else:
            await send(wire[-1:])
            await tick(2000)
        assert ctx.get(w.owned), "Transport cannot release native custody"
        assert bool(ctx.get(r.verified)) == (case == "valid")
        if case == "valid":
            assert ctx.get(r.measured_digest) == int.from_bytes(digest, "big")
            assert writes == [(0x8000 + i*4, int.from_bytes(payload[i*4:i*4+4], "little"))
                              for i in range(64)]
        else:
            assert not ctx.get(r.inspection_held)
        if case in ("stale_epoch", "wrong_ticket"):
            assert not writes, "Unmatched transfer reached RAM"
        if case in ("valid", "corrupt", "wrong_ticket", "stale_epoch"):
            decoded = Decoder().feed(bytes(replies))
            assert decoded == [Frame.lazy_receipt(
                17, int(case != "valid"), 4, 3,
                0x8000 if case == "valid" else 0,
                64 if case == "valid" else 0)]

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("state,epoch,expected", [(4, 3, True), (3, 3, False), (4, 2, False)])
def test_host_delivery_uses_correlated_exchange_and_exact_running_epoch(monkeypatch, state, epoch, expected):
    from hardware import genesis_upload
    from shared.genesis_image import PROTOCOL
    packet = drx_frame(namespace=1, slot=5, session=9, request=4,
                       ticket=1, payload=bytes(range(256)))
    digest = hashlib.sha256(packet).hexdigest()
    calls = []

    class Link:
        def exchange(self, command, **kwargs):
            calls.append((command, kwargs))
            return state, epoch

    monkeypatch.setattr(genesis_upload, "get_link", lambda _: Link())
    request = dict(protocol=PROTOCOL, action="lazy", genesis_epoch=3,
                   data=base64.b64encode(packet).decode(),
                   lazy_packet_sha256=digest, artifact_sha256=digest,
                   artifact_size=len(packet),
                   artifact_identity=f"{PROTOCOL}:lazy:{digest}",
                   genesis_image_sha256="a" * 64)
    if expected:
        result = genesis_upload.execute(request, object())
        assert result["genesis_lazy"] == "ram-verified"
        assert result["genesis_packet_sha256"] == digest
        assert calls[1][0] == Frame.lazy(1, 3, packet).body[4:]
        assert calls[1][1]["epoch"] == 3
    else:
        with pytest.raises(ValueError, match="exact RUNNING"):
            genesis_upload.execute(request, object())
        assert len(calls) == 1


@pytest.mark.parametrize("field,value", [
    ("lazy_packet_sha256", "0" * 64),
    ("artifact_sha256", "0" * 64),
    ("artifact_size", 1),
    ("artifact_identity", "other"),
    ("genesis_image_sha256", True),
    ("genesis_image_sha256", "invalid"),
])
def test_host_lazy_command_rejects_packet_identity_mismatch_before_serial(monkeypatch, field, value):
    from hardware import genesis_upload
    from shared.genesis_image import PROTOCOL
    packet = drx_frame(namespace=1, slot=5, session=9, request=4,
                       ticket=1, payload=bytes(range(256)))
    digest = hashlib.sha256(packet).hexdigest()
    data = dict(
        protocol=PROTOCOL, action="lazy", genesis_epoch=3,
        data=base64.b64encode(packet).decode(),
        lazy_packet_sha256=digest, artifact_sha256=digest,
        artifact_size=len(packet), artifact_identity=f"{PROTOCOL}:lazy:{digest}",
        genesis_image_sha256="a" * 64)
    data[field] = value
    with pytest.raises(ValueError, match="packet identity"):
        genesis_upload.execute(data, object())


@pytest.mark.parametrize("reply", [(3, 3), (4, 2)])
def test_host_refuses_lazy_completion_outside_running_epoch(monkeypatch, reply):
    from hardware import genesis_upload
    from shared.genesis_image import PROTOCOL
    packet = drx_frame(namespace=1, slot=5, session=9, request=4,
                       ticket=1, payload=bytes(range(256)))
    digest = hashlib.sha256(packet).hexdigest()
    replies = iter([(4, 3), reply])

    class Link:
        def exchange(self, command, **kwargs):
            return next(replies)

    monkeypatch.setattr(genesis_upload, "get_link", lambda _: Link())
    data = dict(
        protocol=PROTOCOL, action="lazy", genesis_epoch=3,
        data=base64.b64encode(packet).decode(),
        lazy_packet_sha256=digest, artifact_sha256=digest,
        artifact_size=len(packet), artifact_identity=f"{PROTOCOL}:lazy:{digest}",
        genesis_image_sha256="a" * 64)
    with pytest.raises(ValueError, match="RAM verification"):
        genesis_upload.execute(data, object())


@pytest.mark.parametrize("packet", [
    b"", b"DRX1", b"nope" + bytes(300),
    b"DRX1" + bytes(44) + bytes(256),
])
def test_host_refuses_malformed_drx_before_serial_io(packet):
    with pytest.raises(ValueError):
        Frame.lazy(1, 3, packet)
