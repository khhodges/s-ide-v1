"""Isolated receive → surrender/drain → actual-RAM SHA evidence.

No wire parser, MMIO addresses, allocator, SR publication or live integration.
The protected setup's expected digest must come from the admitted assignment.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Signal
from .direct_receive_window import DirectReceiveWindow
from .direct_receive_sha256 import DirectReceiveSHA256


class DirectLumpReceiver(Elaboratable):
    def __init__(self, *, pool_base, pool_words):
        self.window = DirectReceiveWindow(pool_base=pool_base, pool_words=pool_words)
        self.hasher = DirectReceiveSHA256()
        self.release = Signal()
        self.begin_inspection, self.end_inspection = Signal(), Signal()
        self.inspection_session, self.inspection_request, self.inspection_ticket = Signal(64), Signal(32), Signal(64)
        self.inspection_held = Signal()
        self.inspection_accepted, self.inspection_rejected = Signal(), Signal()
        self.verified, self.digest_error, self.control_rejected = Signal(), Signal(), Signal()
        self.measured_digest = Signal(256)
        # Raw DRX1 callers retain their existing behavior. Framed production
        # ingress withholds this until exact outer-frame closure.
        self.transport_complete = Signal(init=1)
        # Read-only word-indexed evidence ABI; no physical MMIO address assigned.
        self.evidence_index, self.evidence_word = Signal(6), Signal(32)
        self.localize, self.localize_rejected, self.localize_done = Signal(), Signal(), Signal()
        self.localize_offset, self.localize_data = Signal(32), Signal(32)

    def elaborate(self, platform):
        m = Module()
        w, h = self.window, self.hasher
        m.submodules.window = w
        m.submodules.hasher = h
        started = Signal()
        ticket = Signal(64)
        same_transfer = ((self.inspection_session == w.frozen_session) &
                         (self.inspection_request == w.frozen_request) &
                         (self.inspection_ticket == w.frozen_ticket))
        eligible = (w.owned & w.drained & ~h.busy & same_transfer &
                    ~w.cancel & ~self.release & ~w.start)
        begin_ok = (eligible & self.verified & w.ready_for_verification &
                    ~self.inspection_held & ~self.end_inspection)
        end_ok = eligible & self.inspection_held & ~self.begin_inspection & ~self.localize
        localize_ok = (eligible & self.inspection_held & self.verified &
                       ~self.begin_inspection & ~self.end_inspection & w.localize_ready)
        m.d.comb += [
            w.localize_offset.eq(self.localize_offset), w.localize_data.eq(self.localize_data),
            w.localize_valid.eq(self.localize & localize_ok),
            self.localize_rejected.eq(self.localize & ~localize_ok),
            self.localize_done.eq(w.localize_done),
            w.inspection_hold.eq(self.inspection_held),
            w.release.eq(self.release & ~h.busy & ~self.inspection_held),
            self.inspection_rejected.eq((self.begin_inspection & ~begin_ok) |
                                        (self.end_inspection & ~end_ok)),
            self.control_rejected.eq(w.rejected | self.inspection_rejected | self.localize_rejected |
                                     (self.release & (h.busy | self.inspection_held))),
            h.start.eq(w.ready_for_verification & ~started & ~w.cancel &
                       ~self.release & self.transport_complete),
            h.base.eq(w.frozen_base), h.words.eq(w.frozen_words),
        ]
        m.d.sync += self.inspection_accepted.eq(0)
        with m.If(self.begin_inspection & begin_ok):
            m.d.sync += [self.inspection_held.eq(1), self.inspection_accepted.eq(1)]
        with m.Elif(self.end_inspection & end_ok):
            m.d.sync += [self.inspection_held.eq(0), self.inspection_accepted.eq(1)]
        status = Cat(w.owned, w.drained, w.ready_for_verification,
                     self.verified, self.digest_error, h.busy, Const(0, 26))
        fields = [status] + [w.frozen_namespace.word_select(i, 32) for i in range(4)]
        fields += [w.frozen_slot, w.frozen_owner[:32], w.frozen_base,
                   w.frozen_allocation, w.frozen_words, w.completed_words,
                   w.frozen_session[:32], w.frozen_session[32:],
                   w.frozen_request, w.frozen_ticket[:32], w.frozen_ticket[32:]]
        fields += [w.frozen_expected_digest.word_select(i, 32) for i in reversed(range(8))]
        fields += [self.measured_digest.word_select(i, 32) for i in reversed(range(8))]
        fields += [w.frozen_owner[32:64], w.frozen_owner[64:96]]
        m.d.comb += self.evidence_word.eq(0)
        with m.If(self.evidence_index < len(fields)):
            m.d.comb += self.evidence_word.eq(Array(fields)[self.evidence_index])
        with m.If(w.start_accepted):
            m.d.sync += [started.eq(0), self.verified.eq(0), self.digest_error.eq(0),
                         self.measured_digest.eq(0)]
        with m.If(h.start):
            m.d.sync += [started.eq(1), ticket.eq(w.frozen_ticket)]
        with m.If(h.done & w.owned & (w.state == w.SEALED) &
                  (ticket == w.frozen_ticket) & ~w.cancel):
            matches = ~h.error & (h.digest == w.frozen_expected_digest)
            m.d.sync += [self.measured_digest.eq(h.digest),
                         self.verified.eq(matches), self.digest_error.eq(~matches)]
        with m.If((w.cancel & ~self.inspection_held) | ~w.owned):
            m.d.sync += self.verified.eq(0)
        return m
