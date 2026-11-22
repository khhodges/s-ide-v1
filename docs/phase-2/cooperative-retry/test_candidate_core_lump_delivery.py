"""Preloaded-core request and qualified staged LUMP delivery.

Image admission is covered separately by test_candidate_installed_core.py.
This test uses the current fixed-record, 16 KiB staging prototype only.
"""
import hashlib
import struct

from amaranth import Elaboratable, Module
from amaranth.sim import Simulator

from hardware.boot_rom import encode_turing
from hardware.fault_entry import FaultBootBinding
from hardware.hw_types import TuringOpcode
from hardware.integrity32 import integrity32
from candidate_test_support import module
from test_candidate_core import _install_amaranth_elaboration_caches, prepared
from test_candidate_admission import header, load, send
from test_candidate_delivery import record as make_record


def _image_fixture():
    compile_source = module("amoeba_fixture").run_compile
    source = """abstraction trial.InstallDelivery {
        capabilities { SELF E, trial.Other, trial.Device RW, trial.Data R }
        main method Run() {
            LOAD CR3, CR6, #2
            LOAD CR4, CR6, #3
            DREAD DR1, CR4, #0
            DWRITE DR1, CR3, #7
            DREAD DR1, CR4, #1
            DWRITE DR1, CR3, #8
            DREAD DR1, CR4, #2
            DWRITE DR1, CR3, #9
            DREAD DR1, CR4, #3
            DWRITE DR1, CR3, #10
            DREAD DR1, CR4, #4
            DWRITE DR1, CR3, #11
            IADD DR1, DR0, #1
            DWRITE DR1, CR3, #5
        Waiting:
            DREAD DR2, CR3, #1
            ISUB DR8, DR2, #4
            BRANCHNE Waiting
            IADD DR8, DR0, #64
        Consume:
            DREAD DR2, CR3, #0
            ISUB DR8, DR8, #1
            BRANCHNE Consume
            DREAD DR3, CR3, #3
            DWRITE DR3, CR3, #3
            IADD DR10, DR0, #1
        Hold:
            BRANCH Hold
        }
    }"""
    compiled = compile_source(dict(source=source, language="assembly", tier=0))
    assert compiled.get("ok"), compiled

    initial_words, initial_binding = prepared(access=0x12000)
    words = list(initial_words)
    code = list(compiled["words"])
    assert len(code) <= 1024
    # Compiler output is portable. Bind only its declared C-list rows to this
    # disposable application's Namespace, as the native-service fixture does.
    app_self = 0x4a000005
    device_gt = 0x32000007
    data_gt = 0x12000008
    assert code[0] & 0xff == 4
    assert len(code) == 1 << (((code[0] >> 23) & 0xf) + 6)
    code[-4:] = [app_self, 0, device_gt, data_gt]
    words[0x4000 // 4:0x4000 // 4 + len(code)] = code
    words[21] = (words[21] & ~0x1fffff) | (len(code) - 1)
    words[22] = integrity32(words[20], words[21])

    service_base = module("candidate_service").BASE
    service_auth = 63
    words[28:32] = [
        service_base, service_auth,
        integrity32(service_base, service_auth), 0,
    ]

    data_base = 0x15000
    data_auth = 63
    target = 0x4a03000a
    # The fault binding names a DIFFERENT, recovery-only Namespace. Requests
    # originate in the application Namespace restored by ordinary startup.
    app_namespace = 0x022e0001 | (words[5] << 64)
    app_thread = 0x02070004
    data_words = [
        app_namespace & 0xffffffff,
        (app_namespace >> 32) & 0xffffffff,
        (app_namespace >> 64) & 0xffffffff,
        app_thread,
        target,
    ]
    data_location = data_base // 4
    words[32:36] = [
        data_location, data_auth, integrity32(data_location, data_auth), 0,
    ]
    words[data_location:data_location + len(data_words)] = data_words
    words[2] = 7  # Occupied application slots beyond the self entry: 2..8.

    assert app_namespace != initial_binding.namespace
    assert app_thread != initial_binding.thread & 0xffffffff
    assert words[4] == 0 and (words[5] >> 21) & 0x1ff == 46
    assert (words[17] >> 21) & 0x1ff == (app_thread >> 16) & 0x1ff
    assert words[20] * 4 == 0x4000
    assert words[21] & 0x1fffff == len(code) - 1
    assert words[0x3000 // 4 + 242] == app_self
    assert words[0x3000 // 4 + 244] == app_self
    assert code[-4:] == [app_self, 0, device_gt, data_gt]

    received_record = dict(
        make_record(0x12000),
        namespace=app_namespace,
        target=target,
    )
    image_digest = hashlib.sha256(struct.pack("<32768I", *words)).hexdigest()
    binding = FaultBootBinding.from_image(
        words,
        namespace=initial_binding.namespace,
        thread_gt=initial_binding.thread & 0xffffffff,
        image_sha256=image_digest,
        resident_words=initial_binding.resident_words,
        boot_guard=initial_binding.boot_guard,
        memory_bytes=131072,
    )

    return tuple(words), binding, received_record


def _fixture():
    words, binding, received_record = _image_fixture()
    memory = module("candidate_memory").CandidateMemory(init=words)
    delivery = module("candidate_qualified_delivery").QualifiedDelivery(
        memory, [received_record], clock_hz=1000)
    service = module("candidate_service").CandidateService(delivery)
    bridge = module("candidate_core").CandidateCoreBridge(memory, binding, service)
    return memory, delivery, bridge, received_record


class PreloadedDeliveryFixture(Elaboratable):
    def __init__(self):
        self.memory, self.delivery, self.bridge, self.received_record = _fixture()

    def elaborate(self, platform):
        m = Module()
        m.submodules.memory = self.memory
        m.submodules.delivery = self.delivery
        m.submodules.bridge = self.bridge
        receiver = self.delivery.receiver
        m.d.comb += [
            self.memory.cpu_enabled.eq(~self.bridge.held),
            self.memory.maintenance.eq(self.bridge.held),
            self.delivery.enabled.eq(~self.bridge.held),
            self.delivery.epoch.eq(7),
            # The harness immediately accepts the outbound request frame.
            receiver.tx_ack.eq(receiver.tx_req),
        ]
        return m


class InstalledDeliveryFixture(Elaboratable):
    def __init__(self):
        self.words, binding, self.received_record = _image_fixture()
        self.top = module("candidate_core").CandidateCoreTop(
            self.words, binding, clock_hz=1000,
            delivery_records=[self.received_record],
            execution_clock_enabled=False)
        self.admission = self.top.admission
        self.delivery = self.top.delivery
        self.bridge = self.top.bridge

    def elaborate(self, platform):
        m = Module()
        m.submodules.top = self.top
        receiver = self.delivery.receiver
        m.d.comb += receiver.tx_ack.eq(receiver.tx_req)
        return m


def _observe_delivery(dut, sim):
    core = dut.bridge.core
    pop_instruction = encode_turing(TuringOpcode.DREAD, dr_dst=2, dr_src=3)
    consumed_words = []
    completed = []

    async def observe(ctx):
        """Observe committed CPU data; never drive service-owned controls."""
        while True:
            assert not ctx.get(core.fault_catastrophic)
            assert not ctx.get(core.retire_fault_valid), (
                f"Unexpected core fault {ctx.get(core.fault):#x} "
                f"at {ctx.get(core.retire_nia):#x}")
            if ctx.get(dut.delivery.completed):
                completed.append((
                    ctx.get(dut.delivery.receiver.consumed),
                    ctx.get(dut.delivery.owner.transaction),
                ))
            if (ctx.get(core.retire_valid) and
                    ctx.get(core.retire_instr) == pop_instruction):
                await ctx.tick()
                consumed_words.append(ctx.get(core.debug_dr_words[2]))
            else:
                await ctx.tick()

    sim.add_testbench(observe, background=True)
    return consumed_words, completed


async def _send_receiver_bytes(ctx, receiver, data):
    for byte in data:
        ctx.set(receiver.byte, byte)
        ctx.set(receiver.valid, 1)
        await ctx.tick()
        ctx.set(receiver.valid, 0)
        await ctx.tick().repeat(2)


async def _complete_staged_delivery(ctx, dut, delivery_epoch,
                                    consumed_words, completed):
    receiver = dut.delivery.receiver
    core = dut.bridge.core
    service_writes = []
    retired = []
    faults = []
    service_bus = dut.bridge.service.bus
    for _ in range(14000):
        if ctx.get(receiver.state) == receiver.WAITING:
            break
        if ctx.get(core.retire_valid):
            retired.append((ctx.get(core.retire_nia), ctx.get(core.retire_fault_valid)))
        if ctx.get(core.fault_valid) and not ctx.get(core.fault_entry_active):
            faults.append((ctx.get(core.fault), ctx.get(core.imem_addr)))
        if ctx.get(service_bus.ready) and ctx.get(service_bus.write):
            service_writes.append((ctx.get(service_bus.address), ctx.get(service_bus.error)))
        assert not ctx.get(core.fault_catastrophic)
        await ctx.tick()
    else:
        raise AssertionError(
            "Core did not issue the qualified LUMP request: "
            f"pc={ctx.get(core.imem_addr):#x}, "
            f"fault={ctx.get(core.fault)}, "
            f"retired={retired[-12:]}, faults={faults[-4:]}, "
            f"service_writes={service_writes[-12:]}")

    transaction = ctx.get(dut.delivery.owner.transaction)
    assert ctx.get(dut.delivery.owner.owner_namespace) == dut.received_record["namespace"]
    assert ctx.get(dut.delivery.owner.owner_thread) == 0x02070004
    raw = struct.pack("<64I", *dut.received_record["words"])

    def command(op, selector, epoch, txn, length=0):
        return b"CLQ1" + struct.pack(">BBHIII", op, selector, 0, epoch, txn, length)

    await _send_receiver_bytes(
        ctx, receiver, command(1, 3, delivery_epoch, transaction, len(raw)))
    await _send_receiver_bytes(ctx, receiver, raw)
    await _send_receiver_bytes(
        ctx, receiver, command(2, 3, delivery_epoch, transaction))
    for _ in range(1500):
        if ctx.get(receiver.state) == receiver.READY:
            break
        await ctx.tick()
    else:
        raise AssertionError("LUMP did not reach the verified READY state")

    for _ in range(10000):
        if ctx.get(core.debug_dr_words[10]) == 1:
            break
        await ctx.tick()
    else:
        raise AssertionError(
            f"Native consumption did not complete: state={ctx.get(receiver.state)}, "
            f"pc={ctx.get(core.imem_addr):#x}")

    assert consumed_words == dut.received_record["words"]
    assert completed == [(64, transaction)]
    assert not ctx.get(core.fault_catastrophic)


def test_core_requests_and_receives_one_staged_lump():
    dut = PreloadedDeliveryFixture()
    _install_amaranth_elaboration_caches()
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    consumed_words, completed = _observe_delivery(dut, sim)

    async def bench(ctx):
        ctx.set(dut.bridge.held, 0)
        await _complete_staged_delivery(ctx, dut, 7, consumed_words, completed)

    sim.add_testbench(bench)
    sim.run()


def test_installed_image_requests_and_consumes_one_staged_lump():
    dut = InstalledDeliveryFixture()
    _install_amaranth_elaboration_caches()
    sim = Simulator(dut)
    sim.add_clock(1e-6)
    consumed_words, completed = _observe_delivery(dut, sim)

    async def bench(ctx):
        admission = dut.admission
        ctx.set(admission.transport.maintenance, 1)
        image = struct.pack("<32768I", *dut.words)
        installed_epoch = await load(ctx, admission, image)
        assert ctx.get(admission.control.state) == admission.control.READY
        assert ctx.get(admission.control.execution_reset)
        assert ctx.get(admission.staging_ready)

        # Resume the core clock while reset is still asserted, before START.
        ctx.set(dut.bridge.execution_clock_enabled, 1)
        await ctx.tick()
        await send(ctx, admission.transport, header(3, installed_epoch))
        assert ctx.get(admission.control.state) == admission.control.RUNNING
        ctx.set(admission.transport.maintenance, 0)
        await _complete_staged_delivery(
            ctx, dut, ctx.get(dut.delivery.epoch), consumed_words, completed)

    sim.add_testbench(bench)
    sim.run()
