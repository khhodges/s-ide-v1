"""Protected runtime role mechanics; no controller provenance or live grant proof."""
from amaranth import Module
from amaranth.back import rtlil
from amaranth.sim import Simulator
import pytest

from hardware.receiver_access_gate import ReceiverAccessGate
from hardware.runtime_receiver_context import RuntimeReceiverContext, RuntimeReceiverContexts


@pytest.mark.parametrize("kwargs", [
    {},
    {"checked_memory": True, "m_control_recipients": ()},
])
def test_runtime_m_control_requires_checked_exclusive_configuration(kwargs):
    from hardware.core import ChurchCore
    with pytest.raises(ValueError, match="Runtime M-control"):
        ChurchCore(runtime_m_control=True, **kwargs)


def record(base=0, version=7, slot=7, sr_slot=4):
    def code(at, index, seq):
        return (0x42000000 | seq << 16 | index |
                at << 32 | (63 | seq << 21) << 64)
    return dict(identity=0x112233445566778899aabbccddeeff00 | base,
                namespace=(0x1a000000 | version << 16 |
                           base << 32 | (1023 | version << 21) << 64),
                system=code(base + 4100, slot, version + 1),
                sr=code(base + 8196, sr_slot, version + 2))


def test_same_runtime_matcher_accepts_two_sets_without_software_constants():
    m = Module()
    m.submodules.origin = o = RuntimeReceiverContext()
    m.submodules.gate = gate = ReceiverAccessGate(None)
    m.d.comb += gate.bind_runtime(o) + [
        gate.context_namespace.eq(o.namespace), gate.context_thread.eq(o.thread),
        gate.context_service.eq(o.service),
        gate.request_namespace.eq(o.namespace), gate.request_owner.eq(o.thread),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(o.image_valid, 1)
        ctx.set(gate.core_request, 1)
        thread = 0x02090001 | 0x3000 << 32 | (255 | 9 << 21) << 64
        ctx.set(o.thread_view, thread)
        for epoch, r in enumerate((record(), record(65536, 19, 21, 15)), 1):
            ctx.set(o.held, 1)
            ctx.set(o.image_epoch, epoch)
            for name, value in r.items():
                ctx.set(getattr(o, "binding_" + name), value)
            ctx.set(o.namespace_view, r["namespace"])
            ctx.set(o.code_view, r["system"])
            ctx.set(gate.setup, 1)
            assert not ctx.get(gate.allow_setup)
            ctx.set(o.load, 1)
            await ctx.tick()
            ctx.set(o.load, 0)
            assert ctx.get(o.accepted) and not ctx.get(o.rejected)
            assert not ctx.get(o.valid) and not ctx.get(gate.allow_setup)
            for name in r:
                ctx.set(getattr(o, "binding_" + name), 0)
            ctx.set(o.held, 0)
            assert ctx.get(o.valid) and ctx.get(o.is_system) and not ctx.get(o.is_sr)
            assert ctx.get(o.namespace) == r["identity"]
            assert ctx.get(o.thread) == thread
            assert ctx.get(gate.allow_setup)
            # The actual RETURN path reconstructs RX from the same canonical
            # admitted X view. Setup still requires the complete exact view.
            ctx.set(o.code_view, r["system"] | (1 << 28))
            assert ctx.get(o.valid) and ctx.get(o.is_system)
            assert ctx.get(gate.allow_setup)
            ctx.set(o.code_view, r["system"])
            ctx.set(gate.frozen_namespace, r["identity"])
            ctx.set(gate.frozen_owner, thread)
            ctx.set(gate.owned, 1)
            ctx.set(gate.setup, 0)
            ctx.set(gate.release, 1)
            assert ctx.get(gate.allow_release)
            ctx.set(o.code_view, r["sr"])
            assert ctx.get(o.valid) and ctx.get(o.is_sr)
            assert not ctx.get(gate.allow_release)
            ctx.set(gate.release, 0)
            ctx.set(gate.begin_inspection, 1)
            assert ctx.get(gate.allow_begin_inspection)
            ctx.set(o.code_view, r["sr"] | (1 << 28))
            assert ctx.get(o.valid) and ctx.get(o.is_sr)
            assert ctx.get(gate.allow_begin_inspection)
            ctx.set(o.code_view, r["sr"])
            # Matching slot bits alone never qualify an execution view.
            for view in (r["sr"], r["sr"] | (1 << 28)):
                for mask in (1, 1 << 16, 1 << 27, 1 << 29, 1 << 30,
                             1 << 31, 4 << 32, 1 << 64, 1 << 85, 1 << 95):
                    ctx.set(o.code_view, view ^ mask)
                    assert not ctx.get(o.valid) and not ctx.get(gate.allow_begin_inspection)
            ctx.set(o.code_view, r["sr"])
            for mask in (1, 1 << 16, 4 << 32, 1 << 64, 1 << 85, 1 << 95):
                ctx.set(o.namespace_view, r["namespace"] ^ mask)
                assert not ctx.get(o.valid) and not ctx.get(gate.allow_begin_inspection)
            ctx.set(o.namespace_view, r["namespace"])
            # A different physical Thread may be a qualified actor, but is
            # not the frozen owner of this receiver transfer.
            ctx.set(o.thread_view, thread ^ (4 << 32))
            assert ctx.get(o.valid) and not ctx.get(gate.allow_begin_inspection)
            ctx.set(o.thread_view, thread)
            ctx.set(gate.core_request, 0)
            assert not ctx.get(gate.allow_begin_inspection)
            ctx.set(gate.core_request, 1)
            assert ctx.get(gate.allow_begin_inspection)
            ctx.set(gate.begin_inspection, 0)
            ctx.set(gate.owned, 0)
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("case", [
    "not_held", "custody", "invalid_image", "same_slot", "bad_code",
    "bad_ns_version", "bad_code_version", "bad_code_end", "null_identity",
    "rx_role_record",
])
def test_unsafe_or_malformed_runtime_configuration_is_rejected(case):
    o = RuntimeReceiverContext()
    sim = Simulator(o)
    sim.add_clock(1e-6)

    async def bench(ctx):
        r = record()
        ctx.set(o.held, case != "not_held")
        ctx.set(o.custody_active, case == "custody")
        ctx.set(o.image_valid, case != "invalid_image")
        if case == "same_slot":
            r["sr"] = r["system"]
        elif case == "bad_code":
            r["system"] |= 1 << 27  # Inform parameter GT, not protected X view.
        elif case == "rx_role_record":
            r["system"] |= 1 << 28  # Binding records remain canonical X only.
        elif case == "bad_ns_version":
            r["namespace"] ^= 1 << 85
        elif case == "bad_code_version":
            r["system"] ^= 1 << 85
        elif case == "bad_code_end":
            r["system"] = ((r["system"] & ~(((1 << 32) - 1) << 32)) |
                           0x1fffc << 32)
        elif case == "null_identity":
            r["identity"] = 0
        for name, value in r.items():
            ctx.set(getattr(o, "binding_" + name), value)
        ctx.set(o.namespace_view, r["namespace"])
        ctx.set(o.code_view, r["system"])
        ctx.set(o.thread_view, 0x02090001)
        ctx.set(o.load, 1)
        await ctx.tick()
        ctx.set(o.load, 0)
        ctx.set(o.held, 0)
        assert ctx.get(o.rejected) and not ctx.get(o.accepted)
        assert not ctx.get(o.configured) and not ctx.get(o.valid)
        assert ctx.get(o.namespace) == ctx.get(o.thread) == ctx.get(o.service) == 0
    sim.add_testbench(bench)
    sim.run()


def test_epoch_or_image_loss_cannot_resurrect_previous_roles():
    o = RuntimeReceiverContext()
    sim = Simulator(o)
    sim.add_clock(1e-6)

    async def bench(ctx):
        r = record()
        for name, value in r.items():
            ctx.set(getattr(o, "binding_" + name), value)
        ctx.set(o.namespace_view, r["namespace"])
        ctx.set(o.code_view, r["system"])
        ctx.set(o.thread_view, 0x02090001)
        for loss in ("epoch", "image", "image_during_rejected_load"):
            ctx.set(o.held, 1)
            ctx.set(o.image_valid, 1)
            ctx.set(o.image_epoch, 9)
            ctx.set(o.load, 1)
            await ctx.tick()
            ctx.set(o.load, 0)
            ctx.set(o.held, 0)
            assert ctx.get(o.valid)
            if loss == "epoch":
                ctx.set(o.image_epoch, 10)
            else:
                ctx.set(o.image_valid, 0)
                ctx.set(o.load, loss.endswith("load"))
            assert not ctx.get(o.valid)
            await ctx.tick()
            ctx.set(o.load, 0)
            ctx.set(o.image_epoch, 9)
            ctx.set(o.image_valid, 1)
            assert not ctx.get(o.configured) and not ctx.get(o.valid)
    sim.add_testbench(bench)
    sim.run()


def test_rejected_reconfiguration_preserves_the_existing_owner_record():
    o = RuntimeReceiverContext()
    sim = Simulator(o)
    sim.add_clock(1e-6)

    async def bench(ctx):
        old, new = record(), record(65536, 19, 21, 15)
        ctx.set(o.image_valid, 1)
        ctx.set(o.held, 1)
        ctx.set(o.image_epoch, 9)
        for name, value in old.items():
            ctx.set(getattr(o, "binding_" + name), value)
        ctx.set(o.load, 1)
        await ctx.tick()
        ctx.set(o.load, 0)
        ctx.set(o.namespace_view, old["namespace"])
        ctx.set(o.code_view, old["system"])
        ctx.set(o.thread_view, 0x02090001)
        for name, value in new.items():
            ctx.set(getattr(o, "binding_" + name), value)
        for held, custody in ((False, False), (True, True)):
            ctx.set(o.held, held)
            ctx.set(o.custody_active, custody)
            ctx.set(o.load, 1)
            await ctx.tick()
            ctx.set(o.load, 0)
            assert ctx.get(o.rejected) and not ctx.get(o.accepted)
            assert ctx.get(o.configured)
            ctx.set(o.held, 0)
            assert ctx.get(o.valid) and ctx.get(o.namespace) == old["identity"]
            ctx.set(o.namespace_view, new["namespace"])
            ctx.set(o.code_view, new["system"])
            assert not ctx.get(o.valid)
            ctx.set(o.namespace_view, old["namespace"])
            ctx.set(o.code_view, old["system"])
    sim.add_testbench(bench)
    sim.run()


def test_runtime_export_has_no_constructor_software_records():
    def export():
        o = RuntimeReceiverContexts()
        return rtlil.convert(o, name="runtime_receiver", ports=[
            o.load, o.binding_index, o.held, o.custody_active, o.image_valid, o.image_epoch,
            o.binding_identity, o.binding_namespace, o.binding_system, o.binding_sr,
            o.namespace_view, o.code_view, o.thread_view, o.valid,
            o.is_system, o.is_sr, o.namespace, o.thread, o.service,
            o.accepted, o.rejected, o.configured])
    assert export() == export()


def test_two_namespace_banks_coexist_and_ambiguous_origins_never_authorize():
    o = RuntimeReceiverContexts()
    sim = Simulator(o)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(o.held, 1)
        ctx.set(o.image_valid, 1)
        ctx.set(o.image_epoch, 9)
        records = (record(), record(65536, 19, 21, 15))

        async def provision(index, r):
            ctx.set(o.binding_index, index)
            for name, value in r.items():
                ctx.set(getattr(o, "binding_" + name), value)
            ctx.set(o.load, 1)
            await ctx.tick()
            ctx.set(o.load, 0)

        for i, r in enumerate(records):
            await provision(i, r)
            assert ctx.get(o.accepted) and not ctx.get(o.rejected)
        ctx.set(o.held, 0)
        ctx.set(o.thread_view, 0x02090001)
        for r in (*records, records[0]):
            ctx.set(o.namespace_view, r["namespace"])
            ctx.set(o.code_view, r["system"])
            assert ctx.get(o.valid) and ctx.get(o.is_system)
            assert ctx.get(o.namespace) == r["identity"]
            ctx.set(o.code_view, r["sr"])
            assert ctx.get(o.valid) and ctx.get(o.is_sr)
        # A trusted-controller error cannot silently select the first/last
        # matching record and thereby choose an arbitrary identity or role.
        ctx.set(o.held, 1)
        duplicate = {**records[0], "identity": 12345}
        await provision(1, duplicate)
        ctx.set(o.held, 0)
        ctx.set(o.namespace_view, records[0]["namespace"])
        ctx.set(o.code_view, records[0]["system"])
        assert not ctx.get(o.valid)
        assert not ctx.get(o.is_system) and not ctx.get(o.is_sr)
        assert ctx.get(o.namespace) == ctx.get(o.thread) == ctx.get(o.service) == 0
        ctx.set(o.held, 1)
        await provision(2, records[1])
        assert ctx.get(o.rejected) and not ctx.get(o.accepted)
    sim.add_testbench(bench)
    sim.run()
