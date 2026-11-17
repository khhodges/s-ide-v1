"""One validated receiver register map, with no production address defaults."""
from amaranth import Elaboratable, Module, Mux, Signal
from .receiver_evidence_port import ReceiverEvidencePort
from .receiver_inspection_port import ReceiverInspectionPort


def validate_receiver_map(evidence_base, inspection_base, setup_base=None):
    ranges = [(evidence_base, 256, 256), (inspection_base, 64, 64)]
    if setup_base is not None:
        ranges.append((setup_base, 128, 128))
    for base, alignment, span in ranges:
        if (type(base) is not int or base % alignment or
                not 0x40000000 <= base <= 0x80000000 - span):
            raise ValueError("receiver apertures must be aligned within MMIO")
    for i, (base, _, span) in enumerate(ranges):
        for other, _, other_span in ranges[i+1:]:
            if base < other + other_span and other < base + span:
                raise ValueError("receiver apertures overlap")


class ReceiverRegisterPorts(Elaboratable):
    def __init__(self, core, receiver, origin, *, services, evidence_base, inspection_base):
        validate_receiver_map(evidence_base, inspection_base)
        self.evidence = ReceiverEvidencePort(core, receiver, origin, services=services, base=evidence_base)
        self.inspection = ReceiverInspectionPort(core, receiver, origin, services=services, base=inspection_base)
        self.selected, self.read_fault, self.write_fault = Signal(), Signal(), Signal()
        self.read_valid, self.read_data = Signal(), Signal(32)

    def elaborate(self, platform):
        m = Module()
        e, i = self.evidence, self.inspection
        m.submodules.evidence, m.submodules.inspection = e, i
        m.d.comb += [
            self.selected.eq(e.selected | i.selected),
            self.read_fault.eq(e.read_fault | i.read_fault),
            self.write_fault.eq(e.write_fault | i.write_fault),
            self.read_valid.eq(e.read_valid | i.read_valid),
            self.read_data.eq(Mux(e.read_valid, e.read_data, i.read_data)),
        ]
        return m
