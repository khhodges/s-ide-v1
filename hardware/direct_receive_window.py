"""Isolated final-range write arbiter, not a complete receiver or installer.

Setup/cancel/release and fabric_quiescent are trusted control/fabric inputs,
never packet-controlled registers. ALL memory writers must use this boundary
for its exclusion guarantee to apply. Gate R, reset/session freshness, UART
framing, RAM hashing and SR admission are separate integration obligations.
"""
from amaranth import Elaboratable, Module, Signal


class DirectReceiveWindow(Elaboratable):
    IDLE, RECEIVING, DRAINING, SEALED, FAILED = range(5)

    def __init__(self, *, pool_base, pool_words, max_words=32768):
        if pool_base < 0 or pool_base % 4 or pool_words <= 0 or max_words <= 0:
            raise ValueError("invalid physical pool geometry")
        if pool_base + pool_words * 4 > 2**32:
            raise ValueError("physical pool exceeds the address space")
        self.pool_base, self.pool_end, self.max_words = pool_base, pool_base + pool_words * 4, max_words
        self.start, self.authorized, self.fabric_quiescent = Signal(), Signal(), Signal()
        self.cancel, self.release, self.finish = Signal(), Signal(), Signal()
        self.base, self.allocation_words, self.payload_words = Signal(32), Signal(32), Signal(32)
        self.namespace, self.owner = Signal(128), Signal(96)
        self.slot, self.frozen_slot, self.packet_slot = Signal(16), Signal(16), Signal(16)
        self.session, self.request, self.ticket = Signal(64), Signal(32), Signal(64)
        self.expected_digest, self.frozen_expected_digest = Signal(256), Signal(256)
        self.word_valid, self.word_ready = Signal(), Signal()
        self.word_data, self.word_offset = Signal(32), Signal(32)
        self.word_mask = Signal(4, init=15)
        self.packet_namespace, self.packet_session = Signal(128), Signal(64)
        self.packet_request, self.packet_ticket = Signal(32), Signal(64)
        # Aggregated competing writer port. Excluded addresses are rejected,
        # not acknowledged as completed. The upstream master must handle this.
        self.other_valid, self.other_ready, self.other_rejected = Signal(), Signal(), Signal()
        self.other_address, self.other_data = Signal(32), Signal(32)
        self.mem_valid, self.mem_ready, self.mem_done = Signal(), Signal(), Signal()
        self.mem_address, self.mem_data = Signal(32), Signal(32)
        self.state = Signal(range(5))
        self.rejected, self.start_accepted = Signal(), Signal()
        self.owned, self.drained, self.ready_for_verification = Signal(), Signal(), Signal()
        # Read-only completion/ownership snapshot; no "installed" bit exists.
        self.frozen_namespace, self.frozen_owner = Signal(128), Signal(96)
        self.frozen_session, self.frozen_request, self.frozen_ticket = Signal(64), Signal(32), Signal(64)
        self.frozen_base, self.frozen_allocation, self.frozen_words = Signal(32), Signal(32), Signal(32)
        self.completed_words = Signal(32)
        # Set only by the receiver's accepted SR inspection controller.
        self.inspection_hold = Signal()
        # Trusted receiver-controller input, never a competing-writer flag.
        self.localize_valid, self.localize_ready, self.localize_done = Signal(), Signal(), Signal()
        self.localize_offset, self.localize_data = Signal(32), Signal(32)

    def elaborate(self, platform):
        m = Module()
        pending, inflight, receiver_write, failed = Signal(), Signal(), Signal(), Signal()
        localization_write = Signal()
        last_ticket = Signal(64)
        end, offered_end, payload_end, next_address = Signal(35), Signal(35), Signal(35), Signal(35)
        m.d.comb += [
            end.eq(self.frozen_base + (self.frozen_allocation << 2)),
            offered_end.eq(self.base + (self.allocation_words << 2)),
            payload_end.eq(self.base + (self.payload_words << 2)),
            next_address.eq(self.frozen_base + (self.completed_words << 2)),
            self.owned.eq(self.state != self.IDLE),
            self.drained.eq(~pending & ~inflight),
            self.ready_for_verification.eq((self.state == self.SEALED) & self.drained),
        ]
        identity = ((self.packet_namespace == self.frozen_namespace) &
                    (self.packet_slot == self.frozen_slot) &
                    (self.packet_session == self.frozen_session) &
                    (self.packet_request == self.frozen_request) &
                    (self.packet_ticket == self.frozen_ticket))
        valid_word = (identity & (self.word_mask == 15) &
                      (self.word_offset == self.completed_words) &
                      (self.completed_words < self.frozen_words) &
                      (next_address + 4 <= end))
        abort = ((self.cancel & ~self.inspection_hold) |
                 (self.finish & (self.state == self.RECEIVING) &
                  (self.completed_words != self.frozen_words)) |
                 (self.word_valid & ~pending & ~inflight &
                  (self.state == self.RECEIVING) & ~valid_word))
        quiet = ~pending & ~inflight
        overlap = ((self.other_address < end) &
                   (self.other_address + 4 > self.frozen_base))
        other_bad = (self.other_address[:2] != 0) | (self.other_address > 0xfffffffc)
        m.d.comb += [
            self.word_ready.eq((self.state == self.RECEIVING) & quiet &
                               valid_word & ~self.cancel & ~self.finish & ~self.start),
            self.other_rejected.eq(self.other_valid & (other_bad | (self.owned & overlap))),
            self.other_ready.eq(quiet & ~self.other_rejected & ~self.start &
                                ~self.word_valid & ~self.cancel & ~self.finish & ~self.localize_valid),
            self.localize_ready.eq(quiet & (self.state == self.SEALED) & self.inspection_hold &
                                   (self.localize_offset < self.frozen_words) &
                                   ~self.start & ~self.cancel & ~self.release & ~self.finish),
            self.mem_valid.eq(pending & ~(receiver_write & abort)),
        ]
        m.d.sync += [self.rejected.eq(0), self.start_accepted.eq(0), self.localize_done.eq(0)]
        with m.If(self.cancel & self.inspection_hold):
            m.d.sync += self.rejected.eq(1)
        with m.If(self.start):
            good = (self.authorized & self.fabric_quiescent & quiet &
                    (self.state == self.IDLE) & (self.base[:2] == 0) &
                    (self.base >= self.pool_base) & (offered_end <= self.pool_end) &
                    (self.allocation_words > 0) & (self.payload_words > 0) &
                    (self.payload_words <= self.max_words) &
                    (self.payload_words <= self.allocation_words) &
                    (payload_end <= offered_end) & (self.ticket > last_ticket) &
                    (self.namespace != 0) & (self.owner[25:27] == 1) &
                    (self.slot >= 3) &
                    (self.session != 0) & (self.request != 0))
            with m.If(good):
                m.d.sync += [
                    self.state.eq(self.RECEIVING), self.start_accepted.eq(1),
                    self.frozen_namespace.eq(self.namespace), self.frozen_owner.eq(self.owner),
                    self.frozen_slot.eq(self.slot),
                    self.frozen_session.eq(self.session), self.frozen_request.eq(self.request),
                    self.frozen_ticket.eq(self.ticket), last_ticket.eq(self.ticket),
                    self.frozen_expected_digest.eq(self.expected_digest),
                    self.frozen_base.eq(self.base), self.frozen_allocation.eq(self.allocation_words),
                    self.frozen_words.eq(self.payload_words), self.completed_words.eq(0), failed.eq(0),
                ]
            with m.Else():
                m.d.sync += self.rejected.eq(1)
        with m.If(self.word_valid & ~self.word_ready):
            # Backpressure alone is not a protocol failure.
            with m.If((self.state != self.RECEIVING) | (quiet & ~valid_word)):
                m.d.sync += self.rejected.eq(1)
        with m.If(self.word_valid & self.word_ready):
            m.d.sync += [pending.eq(1), receiver_write.eq(1), localization_write.eq(0),
                         self.mem_address.eq(next_address), self.mem_data.eq(self.word_data)]
        with m.Elif(self.localize_valid & self.localize_ready):
            m.d.sync += [pending.eq(1), receiver_write.eq(0), localization_write.eq(1),
                         self.mem_address.eq(self.frozen_base + (self.localize_offset << 2)),
                         self.mem_data.eq(self.localize_data)]
        with m.Elif(self.other_valid & self.other_ready):
            m.d.sync += [pending.eq(1), receiver_write.eq(0), localization_write.eq(0),
                         self.mem_address.eq(self.other_address), self.mem_data.eq(self.other_data)]
        with m.If(self.mem_valid & self.mem_ready):
            m.d.sync += [pending.eq(0), inflight.eq(~self.mem_done)]
        with m.If(self.mem_done & (inflight | (self.mem_valid & self.mem_ready))):
            m.d.sync += inflight.eq(0)
            with m.If(receiver_write):
                m.d.sync += self.completed_words.eq(self.completed_words + 1)
            with m.If(localization_write):
                m.d.sync += self.localize_done.eq(1)
        with m.If(self.owned & abort):
            m.d.sync += [failed.eq(1), self.state.eq(self.DRAINING)]
            with m.If(pending & receiver_write):
                m.d.sync += pending.eq(0)  # not yet accepted by memory
        with m.Elif(self.state == self.RECEIVING):
            with m.If(self.finish | (self.completed_words == self.frozen_words)):
                m.d.sync += self.state.eq(self.DRAINING)
                with m.If(self.completed_words != self.frozen_words):
                    m.d.sync += [failed.eq(1), self.rejected.eq(1)]
        with m.Elif((self.state == self.DRAINING) & quiet):
            m.d.sync += self.state.eq(self.FAILED)
            with m.If(~failed):
                m.d.sync += self.state.eq(self.SEALED)
        with m.If(self.release):
            with m.If(((self.state == self.SEALED) | (self.state == self.FAILED)) &
                      quiet & ~self.inspection_hold):
                m.d.sync += self.state.eq(self.IDLE)
            with m.Else():
                m.d.sync += self.rejected.eq(1)
        return m
