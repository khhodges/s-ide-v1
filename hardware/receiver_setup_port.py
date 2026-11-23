"""Protected SYSTEM setup/status aperture; routing is assigned by its caller.

This is not an allocation grant. Genesis reuses it behind its four-word window;
isolated historical trials retain their explicit private test apertures.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Mux, Signal
from .receiver_access_gate import ReceiverAccessGate


class ReceiverSetupPort(Elaboratable):
    """128 bytes. W[1..17]=slot/session/request/ticket/base/sizes/SHA; W[0]=1 arm,2 release.

    R[0]=0 accepted,1 rejected,2 pending,3 no result. Setup is not allocation:
    the enclosing image must already have established exclusive reservation.
    """
    def __init__(self, core, receiver, origin, *, services, base):
        if type(base) is not int or base % 128 or not 0x40000000 <= base <= 0x7fffff80:
            raise ValueError("explicit aligned 128-byte MMIO aperture required")
        self.core, self.receiver, self.origin, self.base = core, receiver, origin, base
        self.access = ReceiverAccessGate(services)
        self.read_fault, self.write_fault, self.selected = Signal(), Signal(), Signal()
        self.read_valid, self.read_data = Signal(), Signal(32)
        # Optional trusted runtime bounds. Defaults preserve the isolated
        # full-aperture fixtures; Genesis derives these from admitted RAM.
        self.minimum_base = Signal(32)
        self.maximum_end = Signal(35, init=131072)

    def elaborate(self, platform):
        m = Module()
        c, r, o, a = self.core, self.receiver, self.origin, self.access
        w = r.window
        m.submodules.access = a
        m.d.comb += a.bind_runtime(o)
        rd = c.device_read_probe & (c.device_read_address >= self.base) & (c.device_read_address < self.base + 128)
        wr = c.device_write_probe & (c.device_write_address >= self.base) & (c.device_write_address < self.base + 128)
        ri, wi = (c.device_read_address-self.base)[2:7], (c.device_write_address-self.base)[2:7]
        fields = Array(Signal(32, name=f"setup_arg_{i}") for i in range(17))
        index = Signal(5)
        m.d.comb += index.eq(wi-1)
        mask, stage_key, result_key = Signal(17), Signal(256), Signal(256)
        key = Cat(o.namespace, o.thread, o.service)
        pending, releasing, rejected = Signal(), Signal(), Signal()
        dispatch = Signal()
        accepted_namespace, accepted_owner = Signal(128), Signal(96)
        accepted_setup_authority = Signal()
        result = Signal(2, init=3)
        command = wr & (wi == 0)
        release = command & (c.device_write_data == 2)
        stage = wr & (wi >= 1) & (wi <= 17)
        m.d.comb += [
            self.selected.eq(rd | wr),
            a.context_namespace.eq(o.namespace), a.context_thread.eq(o.thread), a.context_service.eq(o.service),
            a.request_namespace.eq(o.namespace), a.request_owner.eq(o.thread),
            a.frozen_namespace.eq(w.frozen_namespace), a.frozen_owner.eq(w.frozen_owner),
            a.owned.eq(w.owned), a.core_request.eq(rd | wr),
            a.setup.eq((rd | wr) & ~release), a.release.eq(release),
            self.read_fault.eq(rd & (a.fault | (ri != 0) | (c.device_read_address[:2] != 0))),
            self.write_fault.eq(wr & (a.fault | pending | (c.device_write_address[:2] != 0) |
                ~(stage | (command & ((c.device_write_data == 1) | (c.device_write_data == 2)))) |
                (stage & w.owned))),
        ]
        issue = command & ~self.write_fault & c.device_write_accepted
        allocation_end = Signal(35)
        m.d.comb += allocation_end.eq(fields[6] + (fields[7] << 2))
        prepared = ((mask == (1 << 17)-1) & (stage_key == key) &
                    (fields[0] <= 65535) &
                    (fields[6] >= self.minimum_base) &
                    (allocation_end <= self.maximum_end))
        release_ok = w.owned & w.drained & ~r.inspection_held & ~r.hasher.busy & (
            (w.state == w.SEALED) | (w.state == w.FAILED))
        m.d.comb += [
            # Dispatch one cycle after the real core acceptance. Driving
            # reservation-start combinationally from that acceptance feeds
            # memory rejection back through fault routing into acceptance.
            # Freeze authority/context here, not from a later caller.
            w.start.eq(dispatch & ~releasing & ~rejected),
            w.authorized.eq(accepted_setup_authority),
            w.namespace.eq(accepted_namespace), w.owner.eq(accepted_owner),
            w.slot.eq(fields[0]), w.session.eq(Cat(fields[1], fields[2])),
            w.request.eq(fields[3]), w.ticket.eq(Cat(fields[4], fields[5])),
            w.base.eq(fields[6]), w.allocation_words.eq(fields[7]), w.payload_words.eq(fields[8]),
            w.expected_digest.eq(Cat(*[fields[i] for i in reversed(range(9, 17))])),
            r.release.eq(dispatch & releasing & ~rejected & release_ok),
        ]
        m.d.sync += dispatch.eq(0)
        with m.If(stage & ~self.write_fault & c.device_write_accepted):
            m.d.sync += [fields[index].eq(c.device_write_data),
                         mask.eq(Mux(stage_key == key, mask, 0) | (Const(1, 17) << index)),
                         stage_key.eq(key), result.eq(3), result_key.eq(key)]
        with m.If(issue):
            m.d.sync += [pending.eq(1), releasing.eq(release), mask.eq(0),
                         rejected.eq(Mux(release, ~release_ok, ~prepared)),
                         result.eq(2), result_key.eq(key), dispatch.eq(1),
                         accepted_namespace.eq(o.namespace), accepted_owner.eq(o.thread),
                         accepted_setup_authority.eq(a.allow_setup)]
        with m.Elif(pending & ~dispatch):
            m.d.sync += [pending.eq(0), result.eq(Mux(
                ~rejected & Mux(releasing, ~w.owned, w.start_accepted), 0, 1))]
        accepted = rd & ~self.read_fault & c.device_read_accepted
        m.d.sync += [self.read_valid.eq(accepted), self.read_data.eq(0)]
        with m.If(accepted):
            m.d.sync += self.read_data.eq(Mux(result_key == key, result, 3))
        return m
