"""Boot metadata reader for the ascending Namespace contract.

Fixed mode consumes the original twelve words at address zero:
metadata, self, Thread. Namespace-only admission consumes just the first eight.
Runtime mode snapshots an admitted root identity/epoch and reads its metadata
at the supplied Namespace base; it does not select or authenticate the image.
Memory bus addresses are bytes; stored resident locations remain word addresses.
This validates metadata geometry and seals, not version-pair admission,
Thread type/frame validity, whole-image validity, or upload authorization.
"""
from amaranth import *
from .integrity32 import integrity32_amaranth


class AscendingNamespaceBootstrap(Elaboratable):
    def __init__(self, capacity_words=16384, *, namespace_only=False,
                 runtime_binding=False):
        if (capacity_words < 8192 or capacity_words > 4194304
                or capacity_words & (capacity_words - 1)):
            raise ValueError("Namespace capacity must be a power of two, 8K–4M words")
        if runtime_binding and not namespace_only:
            raise ValueError("Runtime Namespace binding is a Namespace-only admission mode")
        self.capacity_words = capacity_words
        # Core admission reads only metadata + self, so a bad Thread cannot
        # replace a Namespace-stage failure. Full inspection remains useful
        # for offline geometry tests; it is not Thread admission.
        self.namespace_only = namespace_only
        self.runtime_binding = runtime_binding
        self.start = Signal()
        self.binding_valid = Signal()
        self.binding_namespace = Signal(96)
        self.binding_epoch = Signal(32)
        self.image_epoch = Signal(32)
        self.mem_error = Signal()
        self.busy = Signal()
        self.done = Signal()
        self.fault = Signal()
        # Errors: 1 metadata; 2 self identity; 3 self seal; 4 Thread geometry;
        # 5 Thread seal. Latched until the next explicit start.
        self.error = Signal(3)
        self.mem_addr = Signal(32)
        self.mem_rd_en = Signal()
        self.mem_data = Signal(32)
        self.mem_valid = Signal()
        self.slots = Signal(13)
        self.thread_base_byte = Signal(32)
        self.thread_limit = Signal(21)
        self.namespace_version = Signal(9)
        self.namespace_authority = Signal(32)
        self.thread_version = Signal(9)
        self.namespace_base_byte = Signal(32)
        self.namespace_extent_words = Signal(32)
        self.bound_epoch = Signal(32)
        self.valid = Signal()

    def elaborate(self, platform):
        m = Module()
        words = Array(Signal(32, name=f"metadata_word_{i}") for i in range(12))
        index = Signal(range(12))
        armed = Signal()
        self_seal = Signal(32)
        thread_seal = Signal(32)
        integrity32_amaranth(m, words[4], words[5], self_seal)
        integrity32_amaranth(m, words[8], words[9], thread_seal)
        slots = words[0][10:23]
        table_words = Signal(15)
        extent_words = Signal(32)
        root = Signal(96)
        epoch = Signal(32)
        accepted = Signal()
        root_base = root[32:64]
        live = (self.binding_valid & (self.image_epoch == epoch))
        m.d.comb += table_words.eq(slots << 2)
        expected_n = self.capacity_words.bit_length() - 1 - 13
        m.d.comb += extent_words.eq(Const(1, 32) << (words[0][23:27] + 13))

        def fail(code):
            m.d.sync += [
                self.error.eq(code), accepted.eq(0),
                self.slots.eq(0), self.thread_base_byte.eq(0),
                self.thread_limit.eq(0), self.namespace_version.eq(0),
                self.namespace_authority.eq(0), self.thread_version.eq(0),
                self.namespace_base_byte.eq(0), self.namespace_extent_words.eq(0),
                self.bound_epoch.eq(0),
            ]
            m.next = "FAULT"

        with m.FSM() as fsm:
            with m.State("IDLE"):
                with m.If(self.start):
                    m.d.sync += [
                        index.eq(0), armed.eq(0), self.error.eq(0),
                        accepted.eq(0),
                        self.slots.eq(0), self.thread_base_byte.eq(0),
                        self.thread_limit.eq(0),
                        self.namespace_version.eq(0), self.thread_version.eq(0),
                        self.namespace_authority.eq(0),
                        self.namespace_base_byte.eq(0),
                        self.namespace_extent_words.eq(0), self.bound_epoch.eq(0),
                    ]
                    if self.runtime_binding:
                        with m.If(self.binding_valid &
                                  (self.image_epoch == self.binding_epoch)):
                            m.d.sync += [
                                root.eq(self.binding_namespace),
                                epoch.eq(self.binding_epoch),
                            ]
                            m.next = "PRECHECK"
                        with m.Else():
                            fail(6)
                    else:
                        m.next = "READ"
                if self.runtime_binding:
                    with m.Elif(accepted & ~live):
                        fail(6)
            if self.runtime_binding:
                with m.State("PRECHECK"):
                    with m.If(~live):
                        fail(6)
                    with m.Elif(
                        (root[:16] != 1) | (root[25:27] != 1) |
                        (root[16:25] == 511) | root[95] |
                        (root_base[:2] != 0) |
                        (root_base + 48 > self.capacity_words * 4) |
                        (root[64:85] < 11)
                    ):
                        fail(2)
                    with m.Else():
                        m.next = "READ"
            with m.State("READ"):
                if self.runtime_binding:
                    m.d.comb += [
                        self.mem_rd_en.eq(live),
                        self.mem_addr.eq(root_base + (index << 2)),
                    ]
                else:
                    m.d.comb += [self.mem_rd_en.eq(1), self.mem_addr.eq(index << 2)]
                m.d.sync += armed.eq(1)
                # Ignore a stale shared-bus response on the first request cycle.
                with m.If(self.runtime_binding & ~live):
                    m.d.sync += armed.eq(0)
                    fail(6)
                with m.Elif(self.mem_error):
                    m.d.sync += armed.eq(0)
                    fail(7)
                with m.Elif(armed & self.mem_valid):
                    m.d.sync += [words[index].eq(self.mem_data), armed.eq(0)]
                    with m.If(index == (7 if self.namespace_only else 11)):
                        m.next = "CHECK"
                    with m.Else():
                        m.d.sync += index.eq(index + 1)
            with m.State("CHECK"):
                with m.If(self.runtime_binding & ~live):
                    fail(6)
                with m.Elif(
                    (words[0][27:32] != 31) |
                    ((words[0][23:27] != expected_n) &
                     Const(not self.runtime_binding)) |
                    (words[0][8:10] != 1) | (words[0][:8] != 0) |
                    (slots < 3) | (table_words > self.capacity_words) |
                    (words[1] != 0) | (words[3] != 0) |
                    (words[2] > slots - 2)
                ):
                    fail(1)
                # Geometry is independent of the approved boot-pair versions.
                # Admission compares those versions against retained constants
                # separately; never infer expected versions from live memory.
                with m.Elif(((words[4] != 0) & Const(not self.runtime_binding)) |
                            ((words[5] & 0x801fffff) != table_words - 1) |
                            (words[7] != 0)):
                    fail(2)
                with m.Elif(self.runtime_binding & (
                        (words[4] != root_base[2:32]) |
                        (words[5] != root[64:96]) |
                        (words[5][21:30] != root[16:25]) |
                        (extent_words > self.capacity_words) |
                        ((root_base + (extent_words << 2)) >
                         self.capacity_words * 4) |
                        (table_words > extent_words))):
                    fail(2)
                with m.Elif(words[6] != self_seal):
                    fail(3)
                # The entry Thread starts at slot 2, never a legacy alias.
                # Validate the complete declared allocation before converting
                # the original word location into an internal bus byte address.
                with m.Elif(Const(not self.namespace_only) & (
                    (words[8] < table_words) |
                    (words[8] >= self.capacity_words) |
                    words[9][31] |
                    (words[9][:21] >= self.capacity_words) |
                    (words[8] + words[9][:21] >= self.capacity_words)
                )):
                    fail(4)
                with m.Elif(Const(not self.namespace_only) & (words[10] != thread_seal)):
                    fail(5)
                with m.Else():
                    m.d.sync += [
                        self.slots.eq(slots),
                        self.thread_base_byte.eq(words[8] << 2),
                        self.thread_limit.eq(words[9][:21]),
                        self.namespace_version.eq(words[5][21:30]),
                        self.namespace_authority.eq(words[5]),
                        self.thread_version.eq(words[9][21:30]),
                    ]
                    if self.runtime_binding:
                        m.d.sync += [
                            self.namespace_base_byte.eq(root_base),
                            self.namespace_extent_words.eq(extent_words),
                            self.bound_epoch.eq(epoch), accepted.eq(1),
                        ]
                    m.next = "DONE"
            with m.State("DONE"):
                if self.runtime_binding:
                    with m.If(~live):
                        fail(6)
                    with m.Else():
                        m.d.comb += self.done.eq(1)
                        m.next = "IDLE"
                else:
                    m.d.comb += self.done.eq(1)
                    m.next = "IDLE"
            with m.State("FAULT"):
                m.d.comb += self.fault.eq(1)
                m.next = "IDLE"
            m.d.comb += self.busy.eq(~fsm.ongoing("IDLE"))
            if self.runtime_binding:
                m.d.comb += self.valid.eq(accepted & live)
        return m
