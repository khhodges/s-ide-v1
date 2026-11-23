"""Isolated CPU-only read-only evidence aperture; no production address default."""
from amaranth import Elaboratable, Module, Signal
from .receiver_access_gate import ReceiverAccessGate


class ReceiverEvidencePort(Elaboratable):
    def __init__(self, core, receiver, origin, *, services, base):
        if type(base) is not int or base % 256 or not 0x40000000 <= base <= 0x7fffff00:
            raise ValueError("explicit aligned 256-byte MMIO aperture required")
        self.core, self.receiver, self.origin, self.base = core, receiver, origin, base
        self.access = ReceiverAccessGate(services)
        self.selected, self.read_fault, self.write_fault = Signal(), Signal(), Signal()
        self.read_valid, self.read_data = Signal(), Signal(32)

    def elaborate(self, platform):
        m = Module()
        c, r, o, a = self.core, self.receiver, self.origin, self.access
        m.submodules.access = a
        m.d.comb += a.bind_runtime(o)
        rd = c.device_read_probe & (c.device_read_address >= self.base) & (c.device_read_address < self.base + 256)
        wr = c.device_write_probe & (c.device_write_address >= self.base) & (c.device_write_address < self.base + 256)
        m.d.comb += [
            self.selected.eq(rd | wr),
            a.context_namespace.eq(o.namespace), a.context_thread.eq(o.thread),
            a.context_service.eq(o.service),
            a.frozen_namespace.eq(r.window.frozen_namespace),
            a.frozen_owner.eq(r.window.frozen_owner), a.owned.eq(r.window.owned),
            a.core_request.eq(rd | wr), a.read.eq(rd), a.write.eq(wr),
            a.index.eq((c.device_read_address - self.base) >> 2),
            r.evidence_index.eq(a.evidence_index), a.evidence_data.eq(r.evidence_word),
            self.read_fault.eq(rd & (a.fault | (c.device_read_address[:2] != 0))),
            self.write_fault.eq(wr),  # all writes fault, even with a broad W grant
        ]
        # Accepted data is frozen for DREAD's existing next-cycle response.
        # Never reauthorize a deferred reply from later live core context.
        accepted = rd & a.read_valid & ~self.read_fault & c.device_read_accepted
        m.d.sync += [self.read_valid.eq(accepted),
                     self.read_data.eq(0)]
        with m.If(accepted):
            m.d.sync += self.read_data.eq(a.read_data)
        return m
