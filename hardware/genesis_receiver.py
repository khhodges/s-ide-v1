"""Genesis four-word native receiver adapter; no application-bound RTL tables.

DATA accesses a SELECTOR-indexed setup/evidence/inspection register. STATE
reads that bank's result/status word; TRANSACTION writes its command word.
All private register addresses below are decoder coordinates, never exported
MMIO apertures. The existing protected adapters remain the operation owners.
"""
from types import SimpleNamespace

from amaranth import Cat, Elaboratable, Module, Mux, Signal

from .receiver_register_ports import ReceiverRegisterPorts
from .receiver_setup_port import ReceiverSetupPort

DATA, STATE, SELECTOR, TRANSACTION = range(0x4000001c, 0x4000002c, 4)
EVIDENCE, INSPECTION, SETUP = 0x40000000, 0x40000100, 0x40000200


class GenesisReceiver(Elaboratable):
    def __init__(self, core, receiver, origin):
        self.core, self.receiver, self.origin = core, receiver, origin
        self.enabled = Signal()
        self.selected, self.read_fault, self.write_fault = Signal(), Signal(), Signal()
        self.read_valid, self.read_data = Signal(), Signal(32)
        self.proxy = SimpleNamespace(**{
            name: Signal(width, name=f"genesis_receiver_{name}")
            for name, width in (
                ("device_read_probe", 1), ("device_write_probe", 1),
                ("device_read_accepted", 1), ("device_write_accepted", 1),
                ("device_read_address", 32), ("device_write_address", 32),
                ("device_write_data", 32))
        })
        self.ports = ReceiverRegisterPorts(
            self.proxy, receiver, origin, services=None,
            evidence_base=EVIDENCE, inspection_base=INSPECTION)
        self.setup = ReceiverSetupPort(
            self.proxy, receiver, origin, services=None, base=SETUP)

    def elaborate(self, platform):
        m = Module()
        m.submodules.ports, m.submodules.setup = self.ports, self.setup
        c, p, o = self.core, self.proxy, self.origin
        selector, selector_valid = Signal(10), Signal()
        selector_key = Signal(256)
        key = Cat(o.namespace, o.thread, o.service)
        current = selector_valid & (selector_key == key) & o.valid & self.enabled
        bank, index = selector[8:10], selector[:8]
        private_base = Mux(bank == 0, EVIDENCE, Mux(bank == 1, INSPECTION, SETUP))
        ra, wa = c.device_read_address, c.device_write_address
        rd = c.device_read_probe & (ra >= DATA) & (ra <= TRANSACTION)
        wr = c.device_write_probe & (wa >= DATA) & (wa <= TRANSACTION)
        select_write = wr & (wa == SELECTOR)
        select_read = rd & (ra == SELECTOR)
        offered = c.device_write_data
        offered_bank, offered_index = offered[8:10], offered[:8]
        valid_selector = ((offered[10:] == 0) & (
            ((offered_bank == 0) & (offered_index < 34)) |
            ((offered_bank == 1) & (offered_index < 16)) |
            ((offered_bank == 2) & (offered_index < 32))))
        qualified = self.enabled & o.valid & (o.is_system ^ o.is_sr)
        forwarded_read = rd & ((ra == DATA) | (ra == STATE)) & current
        forwarded_write = wr & ((wa == DATA) | (wa == TRANSACTION)) & current
        m.d.comb += [
            self.selected.eq(rd | wr),
            p.device_read_probe.eq(forwarded_read),
            p.device_write_probe.eq(forwarded_write),
            p.device_read_address.eq(private_base + Mux(ra == STATE, 0, index << 2)),
            p.device_write_address.eq(private_base + Mux(wa == TRANSACTION, 0, index << 2)),
            p.device_write_data.eq(c.device_write_data),
            p.device_read_accepted.eq(c.device_read_accepted & forwarded_read),
            p.device_write_accepted.eq(c.device_write_accepted & forwarded_write),
            self.read_fault.eq(rd & (
                (ra[:2] != 0) | ~current |
                ~((ra == DATA) | (ra == STATE) | (ra == SELECTOR)) |
                self.ports.read_fault | self.setup.read_fault)),
            self.write_fault.eq(wr & (
                (wa[:2] != 0) | ~qualified |
                (select_write & ~valid_selector) |
                ((wa == DATA) & (index == 0)) |
                (~select_write & (~current |
                 ~((wa == DATA) | (wa == TRANSACTION)))) |
                self.ports.write_fault | self.setup.write_fault)),
        ]
        with m.If(select_write & c.device_write_accepted & ~self.write_fault):
            m.d.sync += [
                selector.eq(offered[:10]), selector_key.eq(key), selector_valid.eq(1)]
        with m.If(~self.enabled):
            m.d.sync += selector_valid.eq(0)
        selector_reply = Signal()
        selector_data = Signal(32)
        status_error = Signal(32)
        m.d.sync += [
            selector_reply.eq(select_read & c.device_read_accepted & ~self.read_fault),
            selector_data.eq(selector),
            # Genesis status bit 4 is a terminal receive error, including a
            # rejected/cancelled wire packet, not only a digest mismatch.
            # Freeze it with the accepted read, never with a later context.
            status_error.eq(Mux(
                forwarded_read & c.device_read_accepted & ~self.read_fault &
                (bank == 0) & ((ra == STATE) | (index == 0)) &
                (self.receiver.window.state == self.receiver.window.FAILED),
                1 << 4, 0)),
        ]
        m.d.comb += [
            self.read_valid.eq(selector_reply | self.ports.read_valid | self.setup.read_valid),
            self.read_data.eq(Mux(selector_reply, selector_data,
                Mux(self.ports.read_valid, self.ports.read_data | status_error,
                    self.setup.read_data))),
        ]
        return m
