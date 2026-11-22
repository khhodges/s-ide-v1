"""CSI3 image installation followed by one core-requested LUMP delivery.

This exercises the current staged, fixed-record prototype only. It does not
qualify direct reception, dynamic Namespace allocation, retirement, or release
security.
"""
import hashlib
import struct

from amaranth import Elaboratable, Module
from amaranth.sim import Simulator

from hardware.fault_entry import FaultBootBinding
from hardware.integrity32 import integrity32
from candidate_test_support import module
from test_candidate_admission import header, load, send
from test_candidate_core import _install_amaranth_elaboration_caches, prepared
from test_candidate_delivery import record as make_record


def _fixture():
    compile_source = module("amoeba_fixture").run_compile
    source = """abstraction trial.InstallDelivery {
        capabilities { SELF E, trial.Other R, trial.Device RW }
        main method Run() {
            LOAD CR3, CR6, #2
            LOAD CR4, CR6, #1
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
    data_words = [
        initial_binding.namespace & 0xffffffff,
        (initial_binding.namespace >> 32) & 0xffffffff,
        (initial_binding.namespace >> 64) & 0xffffffff,
        initial_binding.thread & 0xffffffff,
        target,
    ]
    data_location = data_base // 4
    words[24:28] = [
        data_location, data_auth, integrity32(data_location, data_auth), 0,
    ]
    words[data_location:data_location + len(data_words)] = data_words

    received_record = dict(
        make_record(0x12000),
        namespace=initial_binding.namespace,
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
    top = module("candidate_core").CandidateCoreTop(
        tuple(words), binding, clock_hz=1000, delivery_records=[received_record])
    return top, tuple(words), received_record


class InstallAndDeliveryFixture(Elaboratable):
    def __init__(self):
        self.top, self.words, self.received_record = _fixture()

    def elaborate(self, platform):
        m = Module()
        m.submodules.top = self.top
        receiver = self.top.delivery.receiver
        # The local test harness immediately accepts the outbound request frame.
        m.d.comb += receiver.tx_ack.eq(receiver.tx_req)
        return m


def test_installed_core_requests_and_receives_one_staged_lump():
    dut = InstallAndDeliveryFixture()
    _install_amaranth_elaboration_caches()
    sim = Simulator(dut)
    sim.add_clock(1e-6)

    async def send_receiver_bytes(ctx, receiver, data):
        for byte in data:
            ctx.set(receiver.byte, byte)
            ctx.set(receiver.valid, 1)
            await ctx.tick()
            ctx.set(receiver.valid, 0)
            await ctx.tick().repeat(2)

    async def bench(ctx):
        top = dut.top
        admission = top.admission
        ctx.set(admission.transport.maintenance, 1)
        image_bytes = struct.pack("<32768I", *dut.words)
        epoch = await load(ctx, admission, image_bytes)
        assert ctx.get(admission.control.state) == admission.control.READY

        await send(ctx, admission.transport, header(3, epoch))
        assert ctx.get(admission.control.state) == admission.control.RUNNING

        delivery = top.delivery
        receiver = delivery.receiver
        for _ in range(20000):
            if ctx.get(receiver.state) == receiver.WAITING:
                break
            assert not ctx.get(top.core.fault_catastrophic)
            await ctx.tick()
        else:
            raise AssertionError("Core did not issue the qualified LUMP request")

        transaction = ctx.get(delivery.owner.transaction)
        raw = struct.pack("<64I", *dut.received_record["words"])

        def command(op, selector, transfer_epoch, txn, length=0):
            return b"CLQ1" + struct.pack(
                ">BBHIII", op, selector, 0, transfer_epoch, txn, length)

        # The one-record qualified table maps to selector 3.
        await send_receiver_bytes(
            ctx, receiver, command(1, 3, epoch, transaction, len(raw)))
        await send_receiver_bytes(ctx, receiver, raw)
        await send_receiver_bytes(ctx, receiver, command(2, 3, epoch, transaction))
        for _ in range(2000):
            if ctx.get(receiver.state) == receiver.READY:
                break
            await ctx.tick()
        else:
            raise AssertionError("LUMP did not reach the verified READY state")

        delivered = []
        for expected in dut.received_record["words"]:
            assert ctx.get(receiver.word) == expected
            delivered.append(ctx.get(receiver.word))
            ctx.set(receiver.pop, 1)
            await ctx.tick()
            ctx.set(receiver.pop, 0)
            await ctx.tick()
        assert delivered == dut.received_record["words"]

        ctx.set(receiver.commit_transaction, transaction)
        ctx.set(receiver.commit, 1)
        await ctx.tick()
        ctx.set(receiver.commit, 0)
        assert ctx.get(receiver.state) == receiver.CONSUMED
        assert ctx.get(delivery.completed)
        assert not ctx.get(top.core.fault_catastrophic)

    sim.add_testbench(bench)
    sim.run()
