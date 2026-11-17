from amaranth.sim import Simulator
from hardware.guarded_direct_receiver import GuardedDirectReceiver


def test_control_is_structurally_gated():
    d = GuardedDirectReceiver(pool_base=0x1000, pool_words=128,
        services=[(1, 0x4a070003, 0x4a080004), (2, 0x4a070003, 0x4a080004)])
    a, w = d.access, d.ingress.receiver.window
    async def bench(ctx):
        for signal, value in [(a.core_request, 1), (w.namespace, 1), (w.owner, 0x02000002),
            (w.slot, 3), (w.base, 0x1000), (w.allocation_words, 64),
            (w.payload_words, 64), (w.session, 9), (w.request, 4), (w.ticket, 1),
            (w.fabric_quiescent, 1), (a.context_namespace, 1),
            (a.context_thread, 0x02000002), (a.context_service, 0x4a080004),
            (a.setup, 1)]:
            ctx.set(signal, value)
        await ctx.tick()
        assert ctx.get(a.fault)  # SR cannot allocate/arm on SYSTEM's behalf
        assert not ctx.get(w.owned)
        ctx.set(a.context_service, 0x4a070003)
        await ctx.tick()
        ctx.set(a.setup, 0)
        assert ctx.get(w.owned)
        ctx.set(a.context_namespace, 2)
        ctx.set(a.cancel, 1)
        await ctx.tick().repeat(3)
        assert ctx.get(a.fault)
        assert ctx.get(w.state) == w.RECEIVING
        ctx.set(a.cancel, 0)
        ctx.set(a.read, 1)
        assert ctx.get(a.fault)
        assert not ctx.get(a.read_valid)
        ctx.set(a.context_namespace, 1)
        ctx.set(a.context_service, 0x4a080004)
        ctx.set(a.index, 5)
        assert ctx.get(a.read_valid)
        assert ctx.get(a.read_data) == 3
        ctx.set(a.write, 1)
        assert ctx.get(a.fault)
        assert not ctx.get(a.read_valid)
        ctx.set(a.write, 0)
        ctx.set(a.read, 0)
        ctx.set(a.context_service, 0x4a070003)
        ctx.set(a.cancel, 1)
        await ctx.tick()
        ctx.set(a.cancel, 0)
        await ctx.tick().repeat(2)
        assert ctx.get(w.drained)
        ctx.set(a.release, 1)
        await ctx.tick()
        assert not ctx.get(w.owned)
    sim = Simulator(d)
    sim.add_clock(1e-6)
    sim.add_testbench(bench)
    sim.run()
