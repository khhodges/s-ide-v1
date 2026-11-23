"""Image-defined Namespace bounds; no live image or board operations."""
import struct

import pytest
from amaranth import Module
from amaranth.sim import Simulator

from hardware.genesis_runtime import runtime_module
from hardware.namespace_v2_bootstrap import NamespaceV2Bootstrap
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import image_metadata
from shared.namespace_header import encode_namespace_header


def words_of(raw):
    return list(struct.unpack("<32768I", raw))


def packed(words):
    return struct.pack("<32768I", *words)


@pytest.mark.parametrize("base,extent", [
    (0, 32768), (0, 8192), (65536, 16384), (32768, 8192), (98304, 8192),
])
def test_root_geometry_is_derived_from_selected_header(base, extent):
    raw = image(namespace_base=base, namespace_words=extent)
    meta = image_metadata(raw, namespace_base=base)
    root = int(meta["boot_namespace"], 16)
    assert root >> 32 & 0xffffffff == base
    assert meta["metadata_bytes"][4:8] == struct.pack("<I", base)
    assert meta["namespace_base"] == base
    assert meta["artifact_size"] == 131072
    if base:
        assert meta["artifact_identity"].endswith(f":root={base:08x}")


def test_two_independently_placed_namespaces_do_not_imply_fixed_halves():
    first = words_of(image(37, namespace_words=8192))
    second = words_of(image(81, version=19, namespace_base=65536,
                            namespace_words=8192))
    first[16384:24576] = second[16384:24576]
    # Independent contents remain outside both Namespace allocations.
    first[8192:8196] = [0xabcdef12, 0x11223344, 0x55667788, 0x99aabbcc]
    raw = packed(first)
    a = image_metadata(raw)
    b = image_metadata(raw, namespace_base=65536)
    assert a["artifact_sha256"] == b["artifact_sha256"]
    assert a["artifact_identity"] != b["artifact_identity"]
    assert a["boot_namespace"] != b["boot_namespace"]


@pytest.mark.parametrize("base", [-4, 1, True, 131072, 0xffffffff])
def test_impossible_root_addresses_fail_before_indexing(base):
    with pytest.raises(ValueError, match="Namespace base"):
        image_metadata(image(), namespace_base=base)


@pytest.mark.parametrize("case", [
    "extent_outside_ram", "header_base", "wrong_tail", "thread_before_root",
    "thread_after_root", "entry_before_root",
])
def test_host_and_rtl_reject_bad_layouts(case):
    run_validators(32768, 8192, case)


@pytest.mark.parametrize("base,extent", [
    (0, 32768), (0, 8192), (32768, 8192), (65536, 16384), (98304, 8192),
])
def test_admission_and_native_bootstrap_use_the_same_live_geometry(base, extent):
    run_validators(base, extent)


def run_validators(base, extent, invalid=None):
    words = words_of(image(namespace_base=base, namespace_words=extent))
    at = base // 4
    if invalid == "extent_outside_ram":
        words[at:at + 16] = encode_namespace_header(base, 32768, 256, base + 16384)
    elif invalid == "header_base":
        words[at + 2] = 0
    elif invalid == "wrong_tail":
        words[at + 3] -= 4
    elif invalid in ("thread_before_root", "thread_after_root"):
        from hardware.integrity32 import integrity32
        descriptor = at + extent - 8
        words[descriptor] = at - 64 if invalid == "thread_before_root" else at + extent
        words[descriptor + 2] = integrity32(words[descriptor], words[descriptor + 1])
    elif invalid == "entry_before_root":
        words[at + 4] = base - 4
    original = image_metadata(image(namespace_base=base, namespace_words=extent),
                              namespace_base=base)
    if invalid:
        with pytest.raises(ValueError):
            image_metadata(packed(words), namespace_base=base)
    m = Module()
    memory = runtime_module("candidate_memory")
    m.submodules.mem = mem = memory.CandidateMemory(init=words)
    m.submodules.metadata = metadata = runtime_module(
        "candidate_boot_metadata").CandidateBootMetadata()
    m.submodules.bootstrap = bootstrap = NamespaceV2Bootstrap(32768)
    # Run both independently against the same RAM, with explicit arbitration.
    from amaranth import Mux, Signal
    bootstrap_owner = Signal()
    q, p = mem.inspect, metadata.mem
    m.d.comb += [
        q.read.eq(Mux(bootstrap_owner, bootstrap.mem_rd_en, p.read)),
        q.address.eq(Mux(bootstrap_owner, bootstrap.mem_addr, p.address)),
        p.ready.eq(q.ready & ~bootstrap_owner),
        p.error.eq(q.error & ~bootstrap_owner),
        p.rvalid.eq(q.rvalid & ~bootstrap_owner),
        p.rerror.eq(q.rerror & ~bootstrap_owner), p.rdata.eq(q.rdata),
        bootstrap.mem_valid.eq(q.rvalid & bootstrap_owner),
        bootstrap.mem_error.eq(bootstrap_owner & (
            (q.ready & q.error) | (q.rvalid & q.rerror))),
        bootstrap.mem_data.eq(q.rdata),
    ]
    sim = Simulator(m)
    sim.add_clock(1e-6)

    async def bench(ctx):
        root = int(original["boot_namespace"], 16)
        ctx.set(metadata.held, 1)
        ctx.set(metadata.image_verified, 1)  # Preloaded, read-only fixture.
        ctx.set(metadata.image_epoch, 3)
        ctx.set(metadata.namespace, root)
        ctx.set(metadata.thread_gt, original["boot_thread_gt"])
        ctx.set(metadata.start, 1)
        await ctx.tick()
        ctx.set(metadata.start, 0)
        for _ in range(150):
            if ctx.get(metadata.done):
                break
            if ctx.get(q.read):
                assert base <= ctx.get(q.address) < 131072
            await ctx.tick()
        else:
            pytest.fail("Metadata validator did not finish")
        assert bool(ctx.get(metadata.valid)) == (invalid is None)
        if not invalid:
            assert ctx.get(metadata.bound_namespace) == root
            assert ctx.get(metadata.bound_table_offset) == extent - 1024
        # Descriptor-specific admission failures need not be duplicated by
        # the Namespace-only bootstrap, which does not validate Boot.Thread.
        if invalid in ("thread_before_root", "thread_after_root"):
            return
        ctx.set(bootstrap_owner, 1)
        ctx.set(bootstrap.binding_valid, 1)
        ctx.set(bootstrap.binding_namespace, root)
        ctx.set(bootstrap.binding_epoch, 3)
        ctx.set(bootstrap.image_epoch, 3)
        ctx.set(bootstrap.start, 1)
        await ctx.tick()
        ctx.set(bootstrap.start, 0)
        for _ in range(150):
            if ctx.get(bootstrap.done) or ctx.get(bootstrap.fault):
                break
            if ctx.get(q.read):
                assert base <= ctx.get(q.address) < 131072
            await ctx.tick()
        else:
            pytest.fail("Native Namespace reader did not finish")
        assert bool(ctx.get(bootstrap.valid)) == (invalid is None)
        if not invalid:
            assert ctx.get(bootstrap.namespace_base_byte) == base
            assert ctx.get(bootstrap.namespace_extent_words) == extent
    sim.add_testbench(bench)
    sim.run()
