"""Isolated service/owner gate for future native receiver integration.

Context inputs MUST be protected core execution context, not bus payload.
This is a combinational authorization boundary, not a command-success ack.
Any queued bus adapter must
latch its decision/data at acceptance, never reauthorize using later context.
"""
from amaranth import Const, Elaboratable, Module, Signal


class ReceiverAccessGate(Elaboratable):
    def __init__(self, services):
        # Exact admitted (Namespace identity, SYSTEM E-GT, SR E-GT) triples.
        # None explicitly selects protected runtime-matcher role inputs.
        self.runtime = services is None
        self.services = () if self.runtime else tuple(services)
        if not self.runtime and (not self.services or
                len({n for n, _, _ in self.services}) != len(self.services)):
            raise ValueError("unique nonempty Namespace service configuration required")
        for namespace, system, sr in self.services:
            if not 0 < namespace < 2**128:
                raise ValueError("invalid Namespace identity")
            for token in (system, sr):
                if not 0 <= token < 2**32 or (token >> 25) & 3 != 1 or token & 0x78000000 != 0x48000000:
                    raise ValueError("service must be an Inform E-only GT")
        self.context_namespace, self.context_thread, self.context_service = Signal(128), Signal(96), Signal(32)
        self.context_valid, self.context_is_system, self.context_is_sr = Signal(), Signal(), Signal()
        self.request_namespace, self.request_owner = Signal(128), Signal(96)
        self.frozen_namespace, self.frozen_owner, self.owned = Signal(128), Signal(96), Signal()
        self.setup, self.cancel, self.release = Signal(), Signal(), Signal()
        self.begin_inspection, self.end_inspection = Signal(), Signal()
        self.allow_begin_inspection, self.allow_end_inspection = Signal(), Signal()
        # Asserted by the CPU-port decoder for THIS request, never by payload.
        self.core_request = Signal()
        self.allow_setup, self.allow_cancel, self.allow_release = Signal(), Signal(), Signal()
        self.read, self.write = Signal(), Signal()
        self.index = Signal(7)  # retain high bits to reject an oversized view
        self.evidence_index, self.evidence_data = Signal(6), Signal(32)
        self.read_valid, self.read_data, self.fault = Signal(), Signal(32), Signal()

    def bind_runtime(self, origin):
        """Wire qualified roles from a protected origin, not MMIO arguments."""
        if not self.runtime:
            return []
        return [
            self.context_valid.eq(origin.valid),
            self.context_is_system.eq(origin.is_system),
            self.context_is_sr.eq(origin.is_sr),
        ]

    def elaborate(self, platform):
        m = Module()
        system, sr = Const(0), Const(0)
        if self.runtime:
            qualified = self.context_valid & (self.context_is_system ^ self.context_is_sr)
            system = qualified & self.context_is_system
            sr = qualified & self.context_is_sr
        for namespace, system_gt, sr_gt in self.services:
            ns_match = self.context_namespace == namespace
            system = system | (ns_match & ((self.context_service & 0x7fffffff) == (system_gt & 0x7fffffff)))
            sr = sr | (ns_match & ((self.context_service & 0x7fffffff) == (sr_gt & 0x7fffffff)))
        owner = (self.owned & (self.context_namespace == self.frozen_namespace) &
                 (self.context_thread == self.frozen_owner))
        actions = (self.setup + self.cancel + self.release + self.read + self.write +
                   self.begin_inspection + self.end_inspection)
        single = actions == 1
        setup_ok = (single & self.core_request & system & (self.context_namespace == self.request_namespace) &
                    (self.context_thread == self.request_owner))
        read_ok = single & self.core_request & owner & (system | sr) & (self.index < 34) & ~self.write
        inspection_ok = single & self.core_request & owner & sr
        m.d.comb += [
            self.allow_begin_inspection.eq(self.begin_inspection & inspection_ok),
            self.allow_end_inspection.eq(self.end_inspection & inspection_ok),
            self.allow_setup.eq(self.setup & setup_ok & ~self.write),
            self.allow_cancel.eq(single & self.cancel & self.core_request & owner & system & ~self.write),
            self.allow_release.eq(single & self.release & self.core_request & owner & system & ~self.write),
            self.evidence_index.eq(self.index[:6]),
            self.read_valid.eq(self.read & read_ok),
            self.read_data.eq(0),
            self.fault.eq((actions > 1) | self.write | (self.read & ~read_ok) |
                          ((self.begin_inspection | self.end_inspection) & ~inspection_ok) |
                          (self.setup & ~setup_ok) |
                          ((self.cancel | self.release) & ~(self.core_request & owner & system))),
        ]
        with m.If(self.read & read_ok):
            m.d.comb += self.read_data.eq(self.evidence_data)
        return m
