import pytest
from amaranth.sim import Simulator
from hardware.integrity32 import integrity32
from hardware.receiver_context_binding import ReceiverServiceBinding, ReceiverContextBinding


def binding():
    words = [0] * 32768
    words[:4] = [(31 << 27) | (16 << 10) | (1 << 8), 123, 456, 789]
    for slot, location, limit, seq in [(1, 0, 63, 7), (3, 1024, 63, 8), (4, 2048, 63, 9)]:
        authority = limit | (seq << 21)
        words[slot * 4:slot * 4 + 4] = [location, authority, integrity32(location, authority), 0]
    words[1024] = words[2048] = (31 << 27) | (1 << 10) | 1
    return ReceiverServiceBinding.from_image(words, namespace_base=0, system_slot=3, sr_slot=4)


@pytest.mark.parametrize("bad", [None, "system", "ns_base", "ns_limit", "ns_version",
    "code_base", "code_limit", "code_version", "e_instead_of_x", "null_thread"])
def test_full_views_not_equal_slot_numbers(bad):
    b = binding()
    d = ReceiverContextBinding([b])
    ns = 0x02070001 | ((63 | (7 << 21)) << 64)
    record = b.system if bad == "system" else b.sr
    code = record.execution_gt | (record.execution_base << 32) | (
        (record.execution_limit | (((record.execution_gt >> 16) & 511) << 21)) << 64)
    async def bench(ctx):
        ctx.set(d.namespace_view, ns)
        ctx.set(d.code_view, code)
        ctx.set(d.thread_view, 0x02000002 | (0x30000 << 32) | (255 << 64))
        changes = {
            "ns_base": (d.namespace_view, ns ^ (4 << 32)),
            "ns_limit": (d.namespace_view, ns ^ (1 << 64)),
            "ns_version": (d.namespace_view, ns ^ (1 << 85)),
            "code_base": (d.code_view, code ^ (4 << 32)),
            "code_limit": (d.code_view, code ^ (1 << 64)),
            "code_version": (d.code_view, code ^ (1 << 85)),
            "e_instead_of_x": (d.code_view, code | (1 << 27)),
            "null_thread": (d.thread_view, 0),
        }
        allowed = bad in (None, "system")
        if not allowed:
            ctx.set(*changes[bad])
        assert ctx.get(d.valid) == allowed
        if allowed:
            assert ctx.get(d.namespace) == b.namespace_identity
            assert ctx.get(d.service) == record.execution_gt | (1 << 27)
        else:
            assert ctx.get(d.namespace) == ctx.get(d.service) == ctx.get(d.thread) == 0
    sim = Simulator(d)
    sim.add_testbench(bench)
    sim.run()
