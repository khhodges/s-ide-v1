"""Negative boundaries after actual reception and hashing, without forced state."""


async def check_localization(ctx, r):
    w = r.window
    ctx.set(w.word_valid, 0)
    ctx.set(w.other_valid, 0)
    ctx.set(r.inspection_session, 1)
    ctx.set(r.inspection_request, 1)
    ctx.set(r.inspection_ticket, 1)
    ctx.set(r.localize_offset, 63)
    ctx.set(r.localize_data, 123)
    ctx.set(r.localize, 1)
    assert ctx.get(r.localize_rejected)  # verified, but not held
    await ctx.tick()
    assert not ctx.get(w.mem_valid)
    ctx.set(r.localize, 0)
    ctx.set(r.begin_inspection, 1)
    await ctx.tick()
    ctx.set(r.begin_inspection, 0)
    assert ctx.get(r.inspection_held)
    for field, value in [(r.inspection_session, 2), (r.inspection_request, 2),
                         (r.inspection_ticket, 2), (r.localize_offset, 64),
                         (r.localize_offset, 0xffffffff)]:
        old = ctx.get(field)
        ctx.set(field, value)
        ctx.set(r.localize, 1)
        assert ctx.get(r.localize_rejected)
        await ctx.tick()
        assert not ctx.get(w.mem_valid)
        ctx.set(r.localize, 0)
        ctx.set(field, old)
    # Full payload boundary, not the larger reservation's padding.
    assert ctx.get(w.frozen_allocation) == 128
    ctx.set(w.mem_ready, 0)
    ctx.set(w.mem_done, 0)
    ctx.set(r.localize, 1)
    assert not ctx.get(r.localize_rejected)
    await ctx.tick()
    ctx.set(r.localize, 0)
    ctx.set(r.localize_offset, 0)  # accepted write must not retarget
    ctx.set(r.localize_data, 999)
    assert ctx.get(w.mem_address) == 0x1000 + 63*4
    assert ctx.get(w.mem_data) == 123
    ctx.set(r.end_inspection, 1)
    ctx.set(r.release, 1)
    await ctx.tick()
    assert ctx.get(r.inspection_held) and ctx.get(w.owned)
    assert not ctx.get(r.localize_done)
    ctx.set(r.end_inspection, 0)
    ctx.set(r.release, 0)
    ctx.set(w.mem_ready, 1)
    await ctx.tick()  # accepted, NOT completed
    assert not ctx.get(w.drained) and not ctx.get(r.localize_done)
    ctx.set(r.end_inspection, 1)
    assert ctx.get(r.inspection_rejected)
    await ctx.tick().repeat(3)
    assert ctx.get(r.inspection_held)
    ctx.set(r.end_inspection, 0)
    ctx.set(w.mem_done, 1)
    await ctx.tick()
    assert ctx.get(r.localize_done) and ctx.get(w.drained)
    assert ctx.get(w.completed_words) == 64  # not a received-payload increment
    assert ctx.get(r.verified)  # receipt evidence, not a new RAM hash
