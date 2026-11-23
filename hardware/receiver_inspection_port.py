"""Isolated native SR inspection-control aperture; explicit test/build address."""
from amaranth import Array, Cat, Elaboratable, Module, Signal, Mux
from .receiver_access_gate import ReceiverAccessGate


class ReceiverInspectionPort(Elaboratable):
    # Word 0: write Begin=1 / End=2; read result.
    # Words 1..5: write expected session lo/hi, request, ticket lo/hi.
    # Word 6: read held. Words 7/8: write localization offset/data; opcode 3 commits.
    SUCCESS, REJECTED, PENDING, NO_RESULT = range(4)

    def __init__(self, core, receiver, origin, *, services, base):
        if type(base) is not int or base % 64 or not 0x40000000 <= base <= 0x7fffffc0:
            raise ValueError("explicit aligned 64-byte MMIO aperture required")
        self.core, self.receiver, self.origin, self.base = core, receiver, origin, base
        self.access = ReceiverAccessGate(services)
        self.selected, self.read_fault, self.write_fault = Signal(), Signal(), Signal()
        self.read_valid, self.read_data = Signal(), Signal(32)

    def elaborate(self, platform):
        m = Module()
        c, r, o, a = self.core, self.receiver, self.origin, self.access
        w = r.window
        m.submodules.access = a
        m.d.comb += a.bind_runtime(o)
        rd = c.device_read_probe & (c.device_read_address >= self.base) & (c.device_read_address < self.base + 64)
        wr = c.device_write_probe & (c.device_write_address >= self.base) & (c.device_write_address < self.base + 64)
        ri, wi = (c.device_read_address - self.base)[2:6], (c.device_write_address - self.base)[2:6]
        stage_index = Signal(3)
        m.d.comb += stage_index.eq(Mux(wi >= 7, wi - 2, wi - 1))
        fields = Array(Signal(32, name=f"inspection_arg_{i}") for i in range(7))
        mask = Signal(7)
        stage_key, result_key = Signal(160), Signal(160)
        key = Cat(w.frozen_session, w.frozen_request, w.frozen_ticket)
        stage_current = stage_key == key
        result_current = result_key == key
        pending, rejected, result_valid = Signal(), Signal(), Signal()
        writing = Signal()
        result = Signal(2, init=self.NO_RESULT)
        stage_write = wr & (((wi >= 1) & (wi <= 5)) | (wi == 7) | (wi == 8))
        cmd = wr & (wi == 0)
        is_write = c.device_write_data == 3
        valid_opcode = (c.device_write_data == 1) | (c.device_write_data == 2) | is_write
        m.d.comb += [
            self.selected.eq(rd | wr),
            a.context_namespace.eq(o.namespace), a.context_thread.eq(o.thread), a.context_service.eq(o.service),
            a.frozen_namespace.eq(w.frozen_namespace), a.frozen_owner.eq(w.frozen_owner), a.owned.eq(w.owned),
            a.core_request.eq(rd | wr), a.read.eq(rd), a.index.eq(0),
            a.begin_inspection.eq(wr),  # authorization only: SR owner for every write
            self.read_fault.eq(rd & (a.fault | (c.device_read_address[:2] != 0) | ((ri != 0) & (ri != 6)))),
            self.write_fault.eq(wr & (a.fault | (c.device_write_address[:2] != 0) |
                pending | ~(stage_write | (cmd & valid_opcode)))),
            r.inspection_session.eq(Cat(fields[0], fields[1])),
            r.inspection_request.eq(fields[2]), r.inspection_ticket.eq(Cat(fields[3], fields[4])),
            r.localize_offset.eq(fields[5]), r.localize_data.eq(fields[6]),
        ]
        issue = cmd & ~self.write_fault & c.device_write_accepted
        prepared = stage_current & Mux(is_write, mask == 127, mask[:5] == 31)
        m.d.comb += [
            r.begin_inspection.eq(issue & (c.device_write_data == 1) & prepared),
            r.end_inspection.eq(issue & (c.device_write_data == 2) & prepared),
            r.localize.eq(issue & is_write & prepared),
        ]
        with m.If(stage_write & ~self.write_fault & c.device_write_accepted):
            m.d.sync += [
                fields[stage_index].eq(c.device_write_data),
                mask.eq(Mux(stage_current, mask, 0) | (1 << stage_index)),
                stage_key.eq(key), result_valid.eq(0),
            ]
        with m.If(issue):
            m.d.sync += [
                pending.eq(1), result_valid.eq(0), result_key.eq(key),
                rejected.eq(~prepared | Mux(is_write, r.localize_rejected, r.inspection_rejected)),
                writing.eq(is_write), mask.eq(0),
            ]
        with m.Elif(pending & (~writing | rejected | r.localize_done)):
            m.d.sync += [
                pending.eq(0), result_valid.eq(1),
                result.eq(Mux(~rejected & Mux(writing, r.localize_done, r.inspection_accepted),
                              self.SUCCESS, self.REJECTED)),
            ]
        # The result is scoped to the current transfer, not just an old Owned bit.
        response = Mux(result_current & pending, self.PENDING,
                       Mux(result_current & result_valid, result, self.NO_RESULT))
        accepted = rd & ~self.read_fault & c.device_read_accepted
        m.d.sync += [self.read_valid.eq(accepted), self.read_data.eq(0)]
        with m.If(accepted):
            m.d.sync += self.read_data.eq(Mux(ri == 6, r.inspection_held, response))
        return m
