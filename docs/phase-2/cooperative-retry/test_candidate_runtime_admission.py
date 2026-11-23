"""Received CSI3 bytes/metadata -> actual RAM SHA -> runtime Boot binding -> READY.

The fixture supplies the existing transport's maintenance precondition. This
does not authenticate the sender, wire a core, or substitute a host-computed
hash result for the RTL RAM hash.
"""
import hashlib
import struct

import pytest

from candidate_test_support import module, v2_boot_image
from test_candidate_admission import header, inspect, run, send


@pytest.mark.parametrize("case", ["valid", "bad_binding"])
def test_received_runtime_binding_and_invalidation(case):
    fixture = v2_boot_image()
    words = fixture["words"]
    root, thread, thread_gt = (
        fixture["root"], fixture["thread"], fixture["thread_gt"])
    thread_base, thread_words = fixture["thread_base"], fixture["thread_words"]
    if case == "bad_binding":
        words[(fixture["root_descriptor"] + 8) // 4] ^= 1
    data = struct.pack("<32768I", *words)
    digest = hashlib.sha256(data).digest()
    d = module("candidate_admission").CandidateAdmission(
        clock_hz=100, runtime_binding=True, boot_metadata_frame=True)
    metadata = d.metadata

    async def bench(ctx):
        tr, ctl = d.transport, d.control
        assert not d.trusted_words
        ctx.set(tr.maintenance, 1)
        # These legacy controller inputs must not supply the framed metadata.
        ctx.set(d.boot_namespace, 0)
        ctx.set(d.boot_thread_gt, 0)
        assert not ctx.get(metadata.valid)
        await send(ctx, tr, header(1, 0, len(data)))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(ctl.epoch) == 1
        # CSI3 carries the Boot pair and both image-selected role slots.
        root_words = (root & 0xffffffff, (root >> 32) & 0xffffffff,
                      (root >> 64) & 0xffffffff, thread_gt, 7, 9)
        await send(ctx, tr, struct.pack("<6I", *root_words))
        assert ctx.get(tr.boot_metadata_valid)
        assert ctx.get(tr.boot_namespace) == root
        assert ctx.get(tr.boot_thread_gt) == thread_gt
        assert ctx.get(tr.system_slot) == 7
        assert ctx.get(tr.sr_slot) == 9
        await send(ctx, tr, digest)
        await send(ctx, tr, data)
        assert ctx.get(ctl.words_received) == 32768
        assert not ctx.get(metadata.valid) and not ctx.get(d.admitted_epoch)
        assert ctx.get(ctl.execution_reset)
        # START cannot stand in for hashing or metadata validation.
        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.LOADING
        await send(ctx, tr, header(2, 1))
        saw_metadata = False
        for _ in range(210000):
            if ctx.get(metadata.busy):
                saw_metadata = True
                assert ctx.get(ctl.state) == ctl.VERIFYING
                assert ctx.get(ctl.execution_reset)
                assert not ctx.get(d.admitted_epoch)
                assert not ctx.get(metadata.valid)
                assert not ctx.get(d.runtime_allowed)
            if ctx.get(ctl.state) != ctl.VERIFYING:
                break
            await ctx.tick()
        else:
            pytest.fail("Runtime received-image validation exceeded its bounded observation")
        assert saw_metadata
        assert ctx.get(d.sha.digest) == int.from_bytes(digest, "big")
        assert ctx.get(d.staging_ready) and not ctx.get(d.install_error)
        if case == "bad_binding":
            assert ctx.get(ctl.state) == ctl.FAILED
            assert ctx.get(metadata.fault)
            assert ctx.get(metadata.error) == metadata.SEAL
            assert not ctx.get(metadata.valid)
            assert not ctx.get(metadata.bound_namespace)
            assert not ctx.get(metadata.bound_thread)
            assert not ctx.get(d.admitted_epoch) and not ctx.get(d.admitted_digest)
            await send(ctx, tr, header(3, 1))
            assert ctx.get(ctl.execution_reset)
            assert ctx.get(ctl.state) == ctl.FAILED
            return

        assert ctx.get(ctl.state) == ctl.READY
        assert ctx.get(ctl.execution_reset), "READY must not itself release execution"
        assert ctx.get(d.admitted_epoch) == 1
        assert ctx.get(d.admitted_digest) == int.from_bytes(digest, "big")
        assert ctx.get(metadata.valid) and not ctx.get(metadata.fault)
        assert ctx.get(metadata.bound_namespace) == root
        assert ctx.get(metadata.bound_thread) == thread
        assert ctx.get(metadata.bound_thread_words) == thread_words
        assert ctx.get(metadata.bound_epoch) == 1
        expected_words = [
            *words[fixture["root_descriptor"] // 4:
                   fixture["root_descriptor"] // 4 + 4],
            *words[fixture["thread_descriptor"] // 4:
                   fixture["thread_descriptor"] // 4 + 4],
        ]
        expected_words.append(words[thread_base // 4])
        assert [ctx.get(word) for word in metadata.bound_words] == expected_words
        for address in (fixture["root_descriptor"],
                        fixture["thread_descriptor"], thread_base):
            await inspect(ctx, d, address, words[address // 4])
        for _ in range(3):
            await ctx.tick()
            assert ctx.get(ctl.execution_reset) and ctx.get(metadata.valid)
        await send(ctx, tr, header(3, 1))
        assert ctx.get(ctl.state) == ctl.RUNNING
        assert not ctx.get(ctl.execution_reset)
        for _ in range(3):
            await ctx.tick()
            assert ctx.get(metadata.valid)
            assert ctx.get(metadata.bound_epoch) == ctx.get(ctl.epoch)

        # A new BEGIN immediately revokes the running image's old binding.
        # No replacement bytes are supplied: interrupted replacement cannot
        # resurrect the previous admitted epoch, digest, or foundation.
        await send(ctx, tr, header(1, 1, len(data)))
        assert ctx.get(ctl.state) == ctl.LOADING and ctx.get(ctl.epoch) == 2
        assert ctx.get(ctl.execution_reset)
        assert not ctx.get(metadata.valid)
        assert not ctx.get(metadata.bound_namespace)
        assert not ctx.get(metadata.bound_thread)
        assert not ctx.get(d.admitted_epoch) and not ctx.get(d.admitted_digest)
        # Transport error drives the real lifecycle ABORT path mid-transfer.
        ctx.set(tr.error, 1)
        await ctx.tick()
        ctx.set(tr.error, 0)
        await ctx.tick()
        assert ctx.get(ctl.state) == ctl.FAILED
        assert not ctx.get(metadata.valid)
        assert not ctx.get(d.admitted_epoch) and not ctx.get(d.admitted_digest)
        await send(ctx, tr, header(3, 2))
        for _ in range(3):
            await ctx.tick()
            assert ctx.get(ctl.execution_reset)
            assert not ctx.get(metadata.valid)
            assert not ctx.get(d.runtime_allowed)

    run(d, bench)
