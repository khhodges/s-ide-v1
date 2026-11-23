"""Read-only runtime root admission for Namespace Header V2.

The upstream controller already owns image approval and received-RAM hashing.
This reader uses the selected root binding and physical header, not a catalog
or fixed application layout. Addresses on the RAM interface are bytes.
"""
from amaranth import Array, Const, Elaboratable, Module, Signal

from shared.namespace_header import NAMESPACE_HEADER_V2_TAG
from .integrity32 import integrity32_amaranth


class NamespaceV2Bootstrap(Elaboratable):
    def __init__(self, capacity_words):
        self.capacity_words = capacity_words
        for name in ("start", "binding_valid", "mem_error", "busy", "done",
                     "fault", "mem_rd_en", "mem_valid", "valid"):
            setattr(self, name, Signal())
        self.binding_namespace = Signal(96)
        for name in ("binding_epoch", "image_epoch", "mem_addr", "mem_data",
                     "namespace_authority", "namespace_base_byte",
                     "namespace_extent_words", "bound_epoch"):
            setattr(self, name, Signal(32))
        self.slots = Signal(13)
        self.namespace_version = Signal(9)
        # Error numbers match the core's existing namespace-stage reporting.
        self.error = Signal(3)

    def elaborate(self, platform):
        m = Module()
        root, epoch = Signal(96), Signal(32)
        words = Array(Signal(32, name=f"v2_boot_word_{i}") for i in range(20))
        index = Signal(range(20))
        armed, accepted = Signal(), Signal()
        extent = Signal(32)
        extent_end = Signal(35)
        table_words = Signal(16)
        table_offset = Signal(32)
        seal = Signal(32)
        integrity32_amaranth(m, words[16], words[17], seal)
        live = (self.binding_valid & (self.image_epoch == epoch) &
                (self.binding_epoch == epoch))
        m.d.comb += [
            extent.eq(Const(1, 32) << (words[0][23:27] + 13)),
            extent_end.eq(root[32:64] + (extent << 2)),
            table_words.eq(words[0][10:23] << 2),
            table_offset.eq(extent - table_words),
            self.valid.eq(accepted & live),
        ]

        def fail(code):
            m.d.sync += [
                self.error.eq(code), accepted.eq(0), self.slots.eq(0),
                self.namespace_authority.eq(0), self.namespace_version.eq(0),
                self.namespace_base_byte.eq(0), self.namespace_extent_words.eq(0),
                self.bound_epoch.eq(0),
            ]
            m.next = "FAULT"

        with m.FSM() as fsm:
            with m.State("IDLE"):
                with m.If(self.start):
                    m.d.sync += [
                        root.eq(self.binding_namespace), epoch.eq(self.binding_epoch),
                        index.eq(0), armed.eq(0), accepted.eq(0), self.error.eq(0),
                    ]
                    m.next = "PRECHECK"
                with m.Elif(accepted & ~live):
                    fail(6)
            with m.State("PRECHECK"):
                with m.If(~live):
                    fail(6)
                with m.Elif((root[:16] != 0) | (root[25:27] != 1) |
                            (root[16:25] == 511) | root[95] |
                            (root[32:34] != 0) |
                            (root[32:64] > self.capacity_words * 4 - 64)):
                    fail(2)
                with m.Else():
                    m.next = "READ"
            with m.State("READ"):
                m.d.comb += self.mem_rd_en.eq(live)
                with m.If(index < 16):
                    m.d.comb += self.mem_addr.eq(root[32:64] + (index << 2))
                with m.Else():
                    m.d.comb += self.mem_addr.eq(
                        extent_end - 16 + ((index - 16) << 2))
                m.d.sync += armed.eq(1)
                with m.If(~live):
                    fail(6)
                with m.Elif(self.mem_error):
                    fail(7)
                with m.Elif(armed & self.mem_valid):
                    m.d.sync += [words[index].eq(self.mem_data), armed.eq(0)]
                    with m.If(index == 15):
                        m.next = "HEADER"
                    with m.Elif(index == 19):
                        m.next = "ROOT"
                    with m.Else():
                        m.d.sync += index.eq(index + 1)
            with m.State("HEADER"):
                reserved = Const(0)
                for i in range(6, 16):
                    reserved = reserved | (words[i] != 0)
                with m.If(~live):
                    fail(6)
                with m.Elif(
                    (words[0][27:32] != 31) | (words[0][8:10] != 1) |
                    (words[0][:8] != 0) | (words[0][23:27] > 9) |
                    (extent > self.capacity_words) |
                    (extent_end > self.capacity_words * 4) |
                    (words[0][10:23] < 2) | (table_words + 16 > extent) |
                    (words[1] != NAMESPACE_HEADER_V2_TAG) |
                    (words[2] != root[32:64]) |
                    (words[3] != table_offset) | (words[5] != 6) | reserved |
                    (words[4][:2] != 0) | (words[4] < root[32:64] + 64) |
                    (words[4] >= root[32:64] + (table_offset << 2))
                ):
                    fail(1)
                with m.Else():
                    m.d.sync += index.eq(16)
                    m.next = "READ"
            with m.State("ROOT"):
                with m.If(~live):
                    fail(6)
                with m.Elif(
                    (words[16] != root[32:64] >> 2) | (words[17] != root[64:96]) |
                    (words[17][21:30] != root[16:25]) |
                    (words[17][:21] != table_words - 1) | words[17][31]
                ):
                    fail(2)
                with m.Elif(words[18] != seal):
                    fail(3)
                with m.Else():
                    m.d.sync += [
                        self.slots.eq(words[0][10:23]),
                        self.namespace_version.eq(words[17][21:30]),
                        self.namespace_authority.eq(words[17]),
                        self.namespace_base_byte.eq(root[32:64]),
                        self.namespace_extent_words.eq(extent),
                        self.bound_epoch.eq(epoch), accepted.eq(1),
                    ]
                    m.next = "DONE"
            with m.State("DONE"):
                with m.If(~live):
                    fail(6)
                with m.Else():
                    m.d.comb += self.done.eq(1)
                    m.next = "IDLE"
            with m.State("FAULT"):
                m.d.comb += self.fault.eq(1)
                m.next = "IDLE"
            m.d.comb += self.busy.eq(~fsm.ongoing("IDLE"))
        return m
