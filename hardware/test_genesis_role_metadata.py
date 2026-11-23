"""Exact-byte SYSTEM/SR selection, isolated from server state and hardware."""
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.genesis_runtime import runtime_module
from hardware.integrity32 import integrity32
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata


def prepared(raw, base=0, system=6, sr=9):
    return image_metadata(raw, namespace_base=base, system_slot=system, sr_slot=sr)


def corrupt_role(words, case, base, extent):
    descriptor = base // 4 + extent - 7 * 4
    location = words[descriptor]
    if case == "seal":
        words[descriptor + 2] ^= 1
        return
    if case == "cache_token":
        words[descriptor + 3] = 1
    elif case == "foreign":
        words[descriptor + 1] |= 1 << 31
    elif case == "sequence":
        words[descriptor + 1] |= 511 << 21
    elif case == "before_header":
        words[descriptor] = base // 4 + 15
    elif case == "past_table":
        words[descriptor] = base // 4 + extent - 1024
    elif case == "overflow":
        words[descriptor] = 0xffffffff
    elif case == "thread_header":
        words[location] |= 2 << 8
    elif case == "empty_code":
        words[location] &= ~(8191 << 10)
    elif case == "code_beyond_limit":
        words[location] |= 8191 << 10
    else:
        raise AssertionError(case)
    words[descriptor + 2] = integrity32(
        words[descriptor], words[descriptor + 1])


@pytest.mark.parametrize("base,extent", [(0, 8192), (65536, 16384), (98304, 8192)])
@pytest.mark.parametrize("case", [
    "valid", "cache_token", "seal", "foreign", "sequence", "before_header",
    "past_table", "overflow", "thread_header", "empty_code", "code_beyond_limit",
])
def test_host_and_ram_validate_exact_role_views(base, extent, case):
    raw = image(namespace_base=base, namespace_words=extent)
    original = prepared(raw, base)
    words = list(struct.unpack("<32768I", raw))
    valid = case in ("valid", "cache_token")
    if case != "valid":
        corrupt_role(words, case, base, extent)
        changed = struct.pack("<32768I", *words)
        if valid:
            assert prepared(changed, base)["runtime_system_view"] == original["runtime_system_view"]
        else:
            with pytest.raises(ValueError):
                prepared(changed, base)
    m = Module()
    memory = runtime_module("candidate_memory")
    m.submodules.memory = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata(require_roles=True)
    q, p = mem.inspect, metadata.mem
    m.d.comb += [
        q.read.eq(p.read), q.address.eq(p.address),
        p.ready.eq(q.ready), p.error.eq(q.error),
        p.rvalid.eq(q.rvalid), p.rerror.eq(q.rerror), p.rdata.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)
        ctx.set(metadata.image_epoch, 27)
        ctx.set(metadata.namespace, int(original["boot_namespace"], 16))
        ctx.set(metadata.thread_gt, original["boot_thread_gt"])
        ctx.set(metadata.system_slot, 6)
        ctx.set(metadata.sr_slot, 9)
        ctx.set(metadata.start, 1)
        await ctx.tick()
        ctx.set(metadata.start, 0)
        # Inputs are not authority after acceptance. The whole transaction,
        # including both selectors, must be retained until it completes.
        ctx.set(metadata.system_slot, 31)
        ctx.set(metadata.sr_slot, 32)
        for _ in range(400):
            if ctx.get(metadata.done):
                break
            await ctx.tick()
        else:
            pytest.fail("Role metadata validation did not finish")
        assert bool(ctx.get(metadata.valid)) == valid
        if valid:
            assert ctx.get(metadata.bound_system) == original["runtime_system_view"]
            assert ctx.get(metadata.bound_sr) == original["runtime_sr_view"]
            assert ctx.get(metadata.bound_epoch) == 27
            ctx.set(metadata.image_epoch, 28)
            await ctx.tick()
        assert valid or ctx.get(metadata.fault)
        assert not ctx.get(metadata.valid)
        assert not ctx.get(metadata.bound_system)
        assert not ctx.get(metadata.bound_sr)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("system,sr", [
    (None, None), (6, None), (None, 9), (6, 6), (0, 9), (1, 9), (2, 9),
    (256, 9), (6, 256), (True, 9), (6, "9"),
])
def test_invalid_host_selectors_cannot_acquire_role_authority(system, sr):
    if system is None and sr is None:
        # Pure legacy inspection may omit both. The production upload API
        # rejects that case separately before any serial command.
        assert image_metadata(image())["runtime_system_view"] is None
    else:
        with pytest.raises(ValueError):
            prepared(image(), system=system, sr=sr)


def test_role_configuration_is_part_of_the_prepared_command_identity():
    raw = image()
    normal, swapped = prepared(raw), prepared(raw, system=9, sr=6)
    assert normal["artifact_sha256"] == swapped["artifact_sha256"]
    assert normal["artifact_identity"] != swapped["artifact_identity"]
    assert normal["metadata_bytes"] != swapped["metadata_bytes"]


@pytest.mark.parametrize("system,sr", [
    (6, 9), (0x123, 0x1abc), (0x2006, 9), (6, 0x01000009),
])
def test_transport_preserves_all_six_words_without_truncating_invalid_selectors(system, sr):
    from shared.genesis_image import frame
    transport = runtime_module("starter_transport").StarterTransport(
        clock_hz=100, general_image=True, combined_image=True, boot_metadata_frame=True)
    sim = Simulator(transport)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(transport.maintenance, 1)
        root = (0x02350000, 0x00010000, 0x06a003ff)
        for byte in frame(1, 0, 131072) + struct.pack(
                "<6I", *root, 0x02490001, system, sr):
            ctx.set(transport.valid, 1)
            ctx.set(transport.byte, byte)
            await ctx.tick()
        ctx.set(transport.valid, 0)
        assert ctx.get(transport.boot_metadata_valid)
        assert ctx.get(transport.boot_namespace) == (
            root[0] | root[1] << 32 | root[2] << 64)
        assert ctx.get(transport.boot_thread_gt) == 0x02490001
        # Invalid upper bits become an invalid selector, not an aliased role.
        assert ctx.get(transport.system_slot) == (system if system < 8192 else 0)
        assert ctx.get(transport.sr_slot) == (sr if sr < 8192 else 0)

    sim.add_testbench(bench)
    sim.run()


@pytest.mark.parametrize("system,sr", [(0, 0), (0, 9), (6, 0), (6, 6), (2, 9)])
def test_production_role_omissions_fail_before_any_ram_read(system, sr):
    meta = prepared(image())
    d = runtime_module("candidate_boot_metadata").CandidateBootMetadata(require_roles=True)
    sim = Simulator(d)
    sim.add_clock(1e-6)

    async def bench(ctx):
        ctx.set(d.held, 1)
        ctx.set(d.image_verified, 1)
        ctx.set(d.namespace, int(meta["boot_namespace"], 16))
        ctx.set(d.thread_gt, meta["boot_thread_gt"])
        ctx.set(d.system_slot, system)
        ctx.set(d.sr_slot, sr)
        ctx.set(d.start, 1)
        await ctx.tick()
        ctx.set(d.start, 0)
        assert ctx.get(d.done) and ctx.get(d.fault)
        assert ctx.get(d.error) == d.IDENTITY
        assert not ctx.get(d.mem.read)
        assert not ctx.get(d.valid)
        assert not ctx.get(d.bound_system) and not ctx.get(d.bound_sr)

    sim.add_testbench(bench)
    sim.run()
