import pytest
from amaranth.sim import Simulator
from hardware.receiver_access_gate import ReceiverAccessGate


@pytest.mark.parametrize("case", ["system", "sr", "foreign_namespace", "foreign_thread",
    "unknown_service", "stale_service", "oversized", "write", "unowned", "thread_base", "thread_limit", "foreign_master"])
def test_evidence_access(case):
    d = ReceiverAccessGate([(1, 0x4a070003, 0x4a080004), (2, 0x4a070003, 0x4a080004)])
    async def bench(ctx):
        for signal, value in [(d.core_request, 1), (d.context_namespace, 1), (d.context_thread, 0x02000002),
            (d.context_service, 0x4a080004 if case == "sr" else 0x4a070003),
            (d.request_namespace, 1), (d.request_owner, 0x02000002),
            (d.frozen_namespace, 1), (d.frozen_owner, 0x02000002), (d.owned, 1),
            (d.evidence_data, 123), (d.read, 1)]:
            ctx.set(signal, value)
        changes = {
            "foreign_namespace": (d.context_namespace, 2),
            "foreign_thread": (d.context_thread, 0x02000005),
            "unknown_service": (d.context_service, 0x4a070006),
            "stale_service": (d.context_service, 0x4a060003),
            "oversized": (d.index, 34), "write": (d.write, 1),
            "unowned": (d.owned, 0),
            "thread_base": (d.context_thread, 0x02000002 | (4096 << 32)),
            "thread_limit": (d.context_thread, 0x02000002 | (255 << 64)),
            "foreign_master": (d.core_request, 0),
        }
        if case in changes:
            ctx.set(*changes[case])
        allowed = case in ("system", "sr")
        assert ctx.get(d.read_valid) == allowed
        assert ctx.get(d.fault) == (not allowed)
        assert ctx.get(d.read_data) == (123 if allowed else 0)
        ctx.set(d.read, 0)
        ctx.set(d.cancel, 1)
        assert ctx.get(d.allow_cancel) == (case in ("system", "oversized"))
    sim = Simulator(d)
    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("role", ["sr", "system", "foreign_thread", "foreign_master", "foreign_namespace"])
def test_inspection_requires_sr_owner(role):
    d = ReceiverAccessGate([(1, 0x4a070003, 0x4a080004)])
    owner = 0x02000002 | (0x30000 << 32) | (255 << 64)
    async def bench(ctx):
        for signal, value in [(d.core_request, role != "foreign_master"),
            (d.context_namespace, 2 if role == "foreign_namespace" else 1),
            (d.context_thread, owner ^ (4 << 32) if role == "foreign_thread" else owner),
            (d.context_service, 0x4a070003 if role == "system" else 0x4a080004),
            (d.owned, 1), (d.frozen_namespace, 1), (d.frozen_owner, owner)]:
            ctx.set(signal, value)
        for request, allow in [(d.begin_inspection, d.allow_begin_inspection),
                               (d.end_inspection, d.allow_end_inspection)]:
            ctx.set(request, 1)
            assert ctx.get(allow) == (role == "sr")
            assert ctx.get(d.fault) == (role != "sr")
            ctx.set(d.read, 1)
            assert ctx.get(d.fault)
            assert not ctx.get(allow)
            ctx.set(d.read, 0)
            ctx.set(request, 0)
    sim = Simulator(d)
    sim.add_testbench(bench)
    sim.run()


def test_setup_cannot_name_another_owner():
    d = ReceiverAccessGate([(1, 0x4a070003, 0x4a080004)])
    async def bench(ctx):
        ctx.set(d.core_request, 1)
        ctx.set(d.context_namespace, 1)
        ctx.set(d.context_thread, 0x02000002)
        ctx.set(d.context_service, 0x4a070003)
        ctx.set(d.request_namespace, 1)
        ctx.set(d.request_owner, 0x02000003)
        ctx.set(d.setup, 1)
        assert ctx.get(d.fault)
        assert not ctx.get(d.allow_setup)
        ctx.set(d.request_owner, 0x02000002)
        assert ctx.get(d.allow_setup)
        ctx.set(d.release, 1)
        assert ctx.get(d.fault)
        assert not ctx.get(d.allow_setup)
        assert not ctx.get(d.allow_release)
        ctx.set(d.release, 0)
        ctx.set(d.context_service, 0x4a080004)
        assert ctx.get(d.fault)
        assert not ctx.get(d.allow_setup)
    sim = Simulator(d)
    sim.add_testbench(bench)
    sim.run()
