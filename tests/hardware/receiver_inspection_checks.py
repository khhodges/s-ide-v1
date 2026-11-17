"""Exercise the hold after a real byte-stream receive/hash, without forcing state."""


async def check_inspection(ctx, d):
    r, w = d.receiver, d.receiver.window
    ctx.set(d.byte_valid, 0)
    ctx.set(r.inspection_session, 9)
    ctx.set(r.inspection_request, 4)
    ctx.set(r.inspection_ticket, 1)

    async def snapshot():
        values = []
        for index in range(34):
            ctx.set(r.evidence_index, index)
            values.append(ctx.get(r.evidence_word))
        return values

    before = await snapshot()
    for field, good in [(r.inspection_session, 9), (r.inspection_request, 4),
                        (r.inspection_ticket, 1)]:
        ctx.set(field, good + 1)
        ctx.set(r.begin_inspection, 1)
        assert ctx.get(r.inspection_rejected)
        await ctx.tick()
        assert not ctx.get(r.inspection_held)
        assert not ctx.get(r.inspection_accepted)
        ctx.set(field, good)
        ctx.set(r.begin_inspection, 0)

    ctx.set(r.begin_inspection, 1)
    assert not ctx.get(r.inspection_rejected)
    await ctx.tick()
    ctx.set(r.begin_inspection, 0)
    assert ctx.get(r.inspection_accepted)
    assert ctx.get(r.inspection_held)
    assert await snapshot() == before
    ctx.set(r.begin_inspection, 1)
    assert ctx.get(r.inspection_rejected)
    await ctx.tick()
    assert ctx.get(r.inspection_held)
    assert not ctx.get(r.inspection_accepted)
    ctx.set(r.begin_inspection, 0)

    # No timeout or normal clock progression silently ends custody.
    await ctx.tick().repeat(12)
    assert ctx.get(r.inspection_held)
    ctx.set(d.cancel, 1)
    ctx.set(r.release, 1)
    ctx.set(w.start, 1)
    ctx.set(w.ticket, 2)
    ctx.set(w.base, 0x1800)
    ctx.set(w.namespace, 999)
    await ctx.tick().repeat(3)
    assert ctx.get(r.control_rejected)
    assert ctx.get(r.inspection_held)
    assert ctx.get(w.owned)
    assert ctx.get(w.frozen_ticket) == 1
    assert await snapshot() == before
    ctx.set(d.cancel, 0)
    ctx.set(r.release, 0)
    ctx.set(w.start, 0)

    # Post-receipt transport noise cannot cancel an inspected receipt.
    ctx.set(d.byte_error, 1)
    ctx.set(d.byte_valid, 1)
    await ctx.tick().repeat(3)
    assert ctx.get(d.byte_rejected)
    assert ctx.get(r.verified)
    assert ctx.get(r.inspection_held)
    assert await snapshot() == before
    ctx.set(d.byte_error, 0)
    ctx.set(d.byte_valid, 0)

    ctx.set(w.other_valid, 1)
    ctx.set(w.other_address, 0x1000)
    assert ctx.get(w.other_rejected)
    assert not ctx.get(w.other_ready)
    await ctx.tick()
    assert not ctx.get(w.mem_valid)
    ctx.set(w.other_valid, 0)

    ctx.set(r.inspection_ticket, 2)
    ctx.set(r.end_inspection, 1)
    assert ctx.get(r.inspection_rejected)
    await ctx.tick()
    assert ctx.get(r.inspection_held)
    ctx.set(r.inspection_ticket, 1)
    ctx.set(r.begin_inspection, 1)
    assert ctx.get(r.inspection_rejected)
    await ctx.tick()
    assert ctx.get(r.inspection_held)
    ctx.set(r.end_inspection, 0)
    ctx.set(r.begin_inspection, 0)

    # An outside write is allowed, but End must wait for its accepted drain.
    ctx.set(w.mem_ready, 0)
    ctx.set(w.other_address, 0x1800)
    ctx.set(w.other_valid, 1)
    await ctx.tick()
    ctx.set(w.other_valid, 0)
    ctx.set(r.end_inspection, 1)
    assert not ctx.get(w.drained)
    assert ctx.get(r.inspection_rejected)
    await ctx.tick()
    assert ctx.get(r.inspection_held)
    ctx.set(r.end_inspection, 0)
    ctx.set(w.mem_ready, 1)
    ctx.set(w.mem_done, 1)
    await ctx.tick()
    assert ctx.get(w.drained)
    ctx.set(r.end_inspection, 1)
    await ctx.tick()
    ctx.set(r.end_inspection, 0)
    assert ctx.get(r.inspection_accepted)
    assert not ctx.get(r.inspection_held)
    assert ctx.get(w.owned)  # End is not release, and release is not PM free.
    ctx.set(r.release, 1)
    await ctx.tick()
    assert not ctx.get(w.owned)
