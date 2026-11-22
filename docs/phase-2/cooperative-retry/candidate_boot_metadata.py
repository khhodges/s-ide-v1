"""Isolated runtime Boot binding validator, not core admission or activation.

The trusted controller supplies a 96-bit Namespace (GT, byte base, authority),
a permissionless slot-2 Thread GT, and an image epoch. Resident descriptor W0
values are word addresses, as in the ascending image format. Only machine
geometry is constant; no constructor accepts an application identity or layout.

held/image_verified are integration preconditions, NOT authentication, image
hashing, write exclusion or write-drain mechanisms. The owner must keep RAM
immutable during validation and throughout use of the resulting binding.
This checks the two descriptors and Thread header, not Namespace-header
geometry, a retained Thread frame, capability homes or executable contents.
There is deliberately no START output and no connection to ChurchCore yet.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Signal

from hardware.integrity32 import integrity32_amaranth
from hardware.thread_design import THREAD_SUPPORTED_BODY_WORDS
from .candidate_memory import ALLOCATION_BYTES, Port


class CandidateBootMetadata(Elaboratable):
    STATE = 1
    IDENTITY = 2
    BOUNDS = 3
    SEAL = 4
    GEOMETRY = 5
    CANCELLED = 6
    MEMORY = 7

    def __init__(self):
        self.start = Signal()
        self.held = Signal()
        self.image_verified = Signal()
        self.image_epoch = Signal(32)
        self.namespace = Signal(96)
        self.thread_gt = Signal(32)
        self.mem = Port("boot_metadata")
        self.busy, self.done, self.valid, self.fault = (
            Signal(name=n) for n in ("busy", "done", "valid", "fault"))
        self.error = Signal(3)
        self.bound_namespace = Signal(96)
        self.bound_thread = Signal(96)
        self.bound_thread_words = Signal(14)
        self.bound_epoch = Signal(32)
        # Root descriptor, Thread descriptor, Thread header: all publish at once.
        self.bound_words = Array(Signal(32, name=f"bound_boot_word_{i}")
                                 for i in range(9))

    def elaborate(self, platform):
        m = Module()
        IDLE, PRECHECK, REQUEST, RESPONSE, DESCRIPTORS, HEADER = range(6)
        state = Signal(range(6), init=IDLE)
        accepted = Signal()
        root = Signal(96)
        entry, epoch = Signal(32), Signal(32)
        index = Signal(range(9))
        words = Array(Signal(32, name=f"pending_boot_word_{i}")
                      for i in range(9))
        root_seal, thread_seal = Signal(32), Signal(32)
        integrity32_amaranth(m, words[0], words[1], root_seal)
        integrity32_amaranth(m, words[4], words[5], thread_seal)
        root_end, thread_base, thread_end = (
            Signal(35, name=n) for n in ("root_end", "thread_base", "thread_end"))
        size = Signal(22)
        p = self.mem
        live = self.held & self.image_verified & (self.image_epoch == epoch)
        m.d.comb += [
            self.busy.eq(state != IDLE),
            self.valid.eq(accepted & self.image_verified &
                          (self.image_epoch == self.bound_epoch) & ~self.start),
            self.fault.eq(self.error != 0),
            root_end.eq(root[32:64] + ((root[64:85] + 1) << 2)),
            thread_base.eq(words[4] << 2),
            thread_end.eq(thread_base + ((words[5][:21] + 1) << 2)),
            size.eq(Const(1, 22) << (words[8][23:27] + 6)),
            p.read.eq((state == REQUEST) & live & ~self.start),
            p.write.eq(0), p.wdata.eq(0),
        ]
        with m.If(index < 8):
            m.d.comb += p.address.eq(root[32:64] + 16 + (index << 2))
        with m.Else():
            m.d.comb += p.address.eq(thread_base)

        def clear_binding():
            m.d.sync += [
                accepted.eq(0), self.bound_namespace.eq(0),
                self.bound_thread.eq(0), self.bound_thread_words.eq(0),
                self.bound_epoch.eq(0),
                *[word.eq(0) for word in self.bound_words],
            ]

        def fail(code):
            clear_binding()
            m.d.sync += [state.eq(IDLE), self.done.eq(1), self.error.eq(code)]

        # A new request always discards the previous binding, including a
        # malformed request or a request made while another is in progress.
        m.d.sync += self.done.eq(0)
        with m.If(self.start):
            clear_binding()
            m.d.sync += self.error.eq(0)
            with m.If(self.busy | ~self.held | ~self.image_verified):
                fail(self.STATE)
            with m.Else():
                m.d.sync += [
                    root.eq(self.namespace), entry.eq(self.thread_gt),
                    epoch.eq(self.image_epoch), index.eq(0),
                    state.eq(PRECHECK),
                ]
        # Invalidation wins over the last RAM response or publication edge.
        # Holding execution is needed while checking, not after separate START.
        with m.Elif((self.busy & ~live) |
                    (accepted & (~self.image_verified |
                                 (self.image_epoch != self.bound_epoch)))):
            fail(self.CANCELLED)
        with m.Else():
            with m.Switch(state):
                with m.Case(PRECHECK):
                    with m.If(
                        (root[:16] != 1) | (root[25:27] != 1) |
                        (entry & 0xfe00ffff != 0x02000002) |
                        (root[16:25] == 511) | (entry[16:25] == 511)
                    ):
                        fail(self.IDENTITY)
                    with m.Elif(
                        (root[32:34] != 0) | root[95] |
                        (root[64:85] < 11) | (root_end > ALLOCATION_BYTES)
                    ):
                        fail(self.BOUNDS)
                    with m.Else():
                        m.d.sync += state.eq(REQUEST)
                with m.Case(REQUEST):
                    with m.If(p.ready):
                        with m.If(p.error):
                            fail(self.MEMORY)
                        with m.Else():
                            m.d.sync += state.eq(RESPONSE)
                with m.Case(RESPONSE):
                    with m.If(p.rvalid):
                        with m.If(p.rerror):
                            fail(self.MEMORY)
                        with m.Else():
                            m.d.sync += words[index].eq(p.rdata)
                            with m.If(index == 7):
                                m.d.sync += state.eq(DESCRIPTORS)
                            with m.Elif(index == 8):
                                m.d.sync += state.eq(HEADER)
                            with m.Else():
                                m.d.sync += [index.eq(index + 1), state.eq(REQUEST)]
                with m.Case(DESCRIPTORS):
                    with m.If((root_seal != words[2]) |
                              (thread_seal != words[6])):
                        fail(self.SEAL)
                    with m.Elif(
                        ((words[0] << 2) != root[32:64]) |
                        (words[1] != root[64:96]) |
                        (words[1][21:30] != root[16:25]) |
                        (words[5][21:30] != entry[16:25])
                    ):
                        fail(self.IDENTITY)
                    with m.Elif(
                        words[5][31] | (thread_end > ALLOCATION_BYTES) |
                        ((thread_base < root[32:64] + 48) &
                         (thread_end > root[32:64] + 16))
                    ):
                        fail(self.BOUNDS)
                    with m.Else():
                        m.d.sync += [index.eq(8), state.eq(REQUEST)]
                with m.Case(HEADER):
                    supported = Const(0)
                    for count in THREAD_SUPPORTED_BODY_WORDS:
                        supported = supported | (size == count)
                    with m.If(
                        ~supported | (words[8][27:32] != 31) |
                        (words[8][8:10] != 2) | (words[8][:8] != 12) |
                        (words[8][10:23] == 0) |
                        (words[8][10:23] >= size - 30) |
                        (words[5][:21] != size - 1)
                    ):
                        fail(self.GEOMETRY)
                    with m.Else():
                        m.d.sync += [
                            self.bound_namespace.eq(root),
                            self.bound_thread.eq(Cat(entry, thread_base[:32], words[5])),
                            self.bound_thread_words.eq(size),
                            self.bound_epoch.eq(epoch),
                            *[self.bound_words[i].eq(words[i]) for i in range(9)],
                            accepted.eq(1), self.done.eq(1), state.eq(IDLE),
                        ]
        return m
