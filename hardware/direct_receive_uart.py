"""Byte-stream ingress candidate, after UART decoding; not a pin-level UART."""
from amaranth import Cat, Elaboratable, Module, Signal
from .direct_lump_receiver import DirectLumpReceiver


class DirectReceiveUART(Elaboratable):
    IDLE, HEADER, CHECK, PAYLOAD, DONE, FAILED = range(6)

    def __init__(self, *, pool_base, pool_words):
        self.receiver = DirectLumpReceiver(pool_base=pool_base, pool_words=pool_words)
        self.byte_valid, self.byte_ready, self.byte_error = Signal(), Signal(), Signal()
        self.byte = Signal(8)
        self.cancel = Signal()
        self.state = Signal(range(6))
        self.protocol_error, self.byte_rejected = Signal(), Signal()

    def elaborate(self, platform):
        m = Module()
        r = self.receiver
        w = r.window
        m.submodules.receiver = r
        header = Signal(384)
        header_index, byte_index, word_index = Signal(6), Signal(2), Signal(32)
        pending, abort = Signal(), Signal()
        word = Signal(32)
        namespace, slot = header[32:160], header[160:192]
        session, request, ticket, count = header[192:256], header[256:288], header[288:352], header[352:384]
        active_ingress = ((self.state == self.HEADER) | (self.state == self.CHECK) |
                          (self.state == self.PAYLOAD))
        m.d.comb += [
            self.byte_ready.eq((self.state == self.HEADER) |
                               ((self.state == self.PAYLOAD) & ~pending)),
            w.packet_namespace.eq(namespace), w.packet_slot.eq(slot[:16]),
            w.packet_session.eq(session), w.packet_request.eq(request), w.packet_ticket.eq(ticket),
            w.word_valid.eq(pending & ~abort & ~self.cancel),
            w.word_offset.eq(word_index), w.word_data.eq(word), w.word_mask.eq(15),
            w.cancel.eq(self.cancel | abort | (self.byte_error & w.owned & active_ingress)),
        ]
        m.d.sync += [abort.eq(0), self.byte_rejected.eq(0)]
        with m.If(w.start_accepted):
            m.d.sync += [self.state.eq(self.HEADER), header.eq(0), header_index.eq(0),
                         byte_index.eq(0), word_index.eq(0), pending.eq(0),
                         self.protocol_error.eq(0)]
        with m.Elif((self.cancel & ~r.inspection_held) |
                    (self.byte_error & w.owned & active_ingress)):
            m.d.sync += [pending.eq(0), self.state.eq(self.FAILED),
                         self.protocol_error.eq(1), abort.eq(1)]
        with m.Elif(self.state == self.CHECK):
            valid = ((header[:32] == 0x31585244) & (namespace == w.frozen_namespace) &
                     (slot == w.frozen_slot) & (session == w.frozen_session) &
                     (request == w.frozen_request) & (ticket == w.frozen_ticket) &
                     (count == w.frozen_words) & (count >= 64) & (count <= 32768) &
                     ((count & (count - 1)) == 0))
            with m.If(valid):
                m.d.sync += self.state.eq(self.PAYLOAD)
            with m.Else():
                m.d.sync += [self.protocol_error.eq(1), abort.eq(1), self.state.eq(self.FAILED)]
        with m.Elif(self.byte_valid & self.byte_ready):
            with m.If(self.state == self.HEADER):
                m.d.sync += header.eq(Cat(header[8:], self.byte))
                with m.If(header_index == 47):
                    m.d.sync += self.state.eq(self.CHECK)
                with m.Else():
                    m.d.sync += header_index.eq(header_index + 1)
            with m.Else():
                m.d.sync += word.word_select(byte_index, 8).eq(self.byte)
                with m.If(byte_index == 3):
                    m.d.sync += [pending.eq(1), byte_index.eq(0)]
                with m.Else():
                    m.d.sync += byte_index.eq(byte_index + 1)
        with m.If(pending & w.word_ready & ~abort & ~self.cancel):
            m.d.sync += [pending.eq(0), word_index.eq(word_index + 1)]
            with m.If(word_index + 1 == w.frozen_words):
                m.d.sync += self.state.eq(self.DONE)
        with m.If(self.byte_valid & ((self.state == self.DONE) |
                                    (self.state == self.FAILED) | (self.state == self.IDLE))):
            m.d.sync += self.byte_rejected.eq(1)
        with m.If(self.byte_error & ~active_ingress):
            m.d.sync += self.byte_rejected.eq(1)
        return m
