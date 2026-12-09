"""Validate a CSI3-bound Boot pair against the received Namespace V2 image.

The IDE derives the root Namespace GT and Boot.Thread entry GT from the exact
selected image. This block checks those values against the image's 16-word
Namespace Header V2 and tail-anchored slot-0/slot-1 descriptors. It does not
authorize transfer or START; image hashing, execution hold and epoch ownership
are supplied by the surrounding admission controller.
"""
from amaranth import Array, Cat, Const, Elaboratable, Module, Signal

from hardware.integrity32 import integrity32_amaranth
from hardware.thread_design import THREAD_SUPPORTED_BODY_WORDS
from shared.namespace_header import NAMESPACE_HEADER_V2_TAG, NAMESPACE_HEADER_V2_WORDS
from .candidate_memory import ALLOCATION_BYTES, Port


class CandidateBootMetadata(Elaboratable):
    STATE = 1
    IDENTITY = 2
    BOUNDS = 3
    SEAL = 4
    GEOMETRY = 5
    CANCELLED = 6
    MEMORY = 7
    FORMAT = 8

    HEADER_START, REQUEST, RESPONSE, HEADER_CHECK, DESCRIPTOR_CHECK, THREAD_CHECK = range(6)
    HEADER_WORDS = NAMESPACE_HEADER_V2_WORDS
    IMAGE_WORDS = ALLOCATION_BYTES // 4
    ROOT_DESCRIPTOR_BYTE = ALLOCATION_BYTES - 16
    THREAD_DESCRIPTOR_BYTE = ALLOCATION_BYTES - 32

    def __init__(self, *, require_roles=False):
        # Historical Boot-only fixtures can omit roles. The framed Genesis
        # production composition always requires both selectors.
        self.require_roles = require_roles
        self.start = Signal()
        self.held = Signal()
        self.image_verified = Signal()
        self.image_epoch = Signal(32)
        self.namespace = Signal(96)
        self.thread_gt = Signal(32)
        self.system_slot = Signal(13)
        self.sr_slot = Signal(13)
        self.mem = Port("boot_metadata")
        self.busy, self.done, self.valid, self.fault = (
            Signal(name=n) for n in ("busy", "done", "valid", "fault"))
        self.error = Signal(4)
        self.bound_namespace = Signal(96)
        self.bound_namespace_identity = Signal(128)
        self.bound_thread = Signal(96)
        self.bound_system = Signal(96)
        self.bound_sr = Signal(96)
        self.bound_thread_words = Signal(14)
        self.bound_namespace_slots = Signal(13)
        self.bound_table_offset = Signal(16)
        self.bound_epoch = Signal(32)
        # Latched verified NSH2 header words for read-only live UART inspection.
        self.bound_header_word0 = Signal(32)
        self.bound_header_word1 = Signal(32)
        self.bound_header_word3 = Signal(32)
        self.bound_header_word4 = Signal(32)
        # Root descriptor, Boot.Thread descriptor, and its LUMP header.
        self.bound_words = Array(Signal(32, name=f"bound_boot_word_{i}")
                                 for i in range(9))

    def elaborate(self, platform):
        m = Module()
        ROLE_CHECK, ROLE_HEADERS = 6, 7
        state = Signal(range(8), init=self.HEADER_START)
        accepted = Signal()
        root, entry, epoch = Signal(96), Signal(32), Signal(32)
        system_slot, sr_slot = Signal(13), Signal(13)
        index = Signal(range(35))
        words = Array(Signal(32, name=f"pending_boot_word_{i}")
                      for i in range(35))
        root_seal, thread_seal = Signal(32), Signal(32)
        slots = words[0][10:23]
        table_words = Signal(16)
        expected_table_offset = Signal(32)
        extent_words = Signal(32)
        extent_end = Signal(35)
        table_start = Signal(35)
        thread_base = Signal(32)
        thread_end = Signal(35)
        root_end = Signal(35)
        size = Signal(22)
        p = self.mem
        live = self.held & self.image_verified & (self.image_epoch == epoch)
        integrity32_amaranth(m, words[16], words[17], root_seal)
        integrity32_amaranth(m, words[20], words[21], thread_seal)

        m.d.comb += [
            self.busy.eq(state != self.HEADER_START),
            self.valid.eq(accepted & self.image_verified &
                          (self.image_epoch == self.bound_epoch) & ~self.start),
            self.fault.eq(self.error != 0),
            table_words.eq(slots << 2),
            extent_words.eq(Const(1, 32) << (words[0][23:27] + 13)),
            extent_end.eq(root[32:64] + (extent_words << 2)),
            expected_table_offset.eq(extent_words - table_words),
            table_start.eq(root[32:64] + (expected_table_offset << 2)),
            root_end.eq(root[32:64] + ((root[64:85] + 1) << 2)),
            thread_base.eq(words[20] << 2),
            thread_end.eq(thread_base + ((words[21][:21] + 1) << 2)),
            size.eq(Const(1, 22) << (words[24][23:27] + 6)),
            p.read.eq((state == self.REQUEST) & live & ~self.start),
            p.write.eq(0),
            p.wdata.eq(0),
        ]
        with m.If(index < self.HEADER_WORDS):
            m.d.comb += p.address.eq(root[32:64] + (index << 2))
        with m.Elif(index < 20):
            m.d.comb += p.address.eq(
                extent_end - 16 + ((index - 16) << 2))
        with m.Elif(index < 24):
            m.d.comb += p.address.eq(
                extent_end - 32 + ((index - 20) << 2))
        with m.Elif(index == 24):
            m.d.comb += p.address.eq(thread_base)
        with m.Elif(index < 29):
            m.d.comb += p.address.eq(
                extent_end - ((system_slot + 1) << 4) +
                ((index - 25) << 2))
        with m.Elif(index < 33):
            m.d.comb += p.address.eq(
                extent_end - ((sr_slot + 1) << 4) +
                ((index - 29) << 2))
        with m.Elif(index == 33):
            m.d.comb += p.address.eq(words[25] << 2)
        with m.Else():
            m.d.comb += p.address.eq(words[29] << 2)

        def clear_binding():
            m.d.sync += [
                accepted.eq(0), self.bound_namespace.eq(0),
                self.bound_namespace_identity.eq(0),
                self.bound_thread.eq(0), self.bound_thread_words.eq(0),
                self.bound_system.eq(0), self.bound_sr.eq(0),
                self.bound_namespace_slots.eq(0), self.bound_table_offset.eq(0),
                self.bound_epoch.eq(0),
                self.bound_header_word0.eq(0), self.bound_header_word1.eq(0),
                self.bound_header_word3.eq(0), self.bound_header_word4.eq(0),
                *[word.eq(0) for word in self.bound_words],
            ]

        def fail(code):
            clear_binding()
            m.d.sync += [state.eq(self.HEADER_START), self.done.eq(1),
                         self.error.eq(code)]

        m.d.sync += self.done.eq(0)
        with m.If(self.start):
            clear_binding()
            m.d.sync += self.error.eq(0)
            with m.If(self.busy | ~self.held | ~self.image_verified):
                fail(self.STATE)
            with m.Elif(
                (self.namespace[:16] != 0) |
                (self.namespace[25:27] != 1) |
                (self.namespace[16:25] == 511) |
                (self.namespace[32:34] != 0) |
                (self.namespace[32:64] > ALLOCATION_BYTES - self.HEADER_WORDS * 4) |
                ((self.require_roles | (self.system_slot != 0) |
                  (self.sr_slot != 0)) &
                 ((self.system_slot < 3) | (self.sr_slot < 3) |
                  (self.system_slot == self.sr_slot))) |
                ((self.thread_gt & 0xfe00ffff) != 0x02000001) |
                (self.thread_gt[16:25] == 511)
            ):
                # Reject impossible V2 Boot identities before issuing any RAM
                # request. Descriptor-dependent checks remain after the reads.
                fail(self.IDENTITY)
            with m.Else():
                m.d.sync += [
                    root.eq(self.namespace), entry.eq(self.thread_gt),
                    system_slot.eq(self.system_slot), sr_slot.eq(self.sr_slot),
                    epoch.eq(self.image_epoch), index.eq(0),
                    state.eq(self.HEADER_START + 1),
                ]
        with m.Elif((self.busy & ~live) |
                    (accepted & (~self.image_verified |
                                 (self.image_epoch != self.bound_epoch)))):
            fail(self.CANCELLED)
        with m.Else():
            with m.Switch(state):
                with m.Case(self.REQUEST):
                    with m.If(p.ready):
                        with m.If(p.error):
                            fail(self.MEMORY)
                        with m.Else():
                            m.d.sync += state.eq(self.RESPONSE)
                with m.Case(self.RESPONSE):
                    with m.If(p.rvalid):
                        with m.If(p.rerror):
                            fail(self.MEMORY)
                        with m.Else():
                            m.d.sync += words[index].eq(p.rdata)
                            with m.If(index == 15):
                                m.d.sync += state.eq(self.HEADER_CHECK)
                            with m.Elif(index == 23):
                                m.d.sync += state.eq(self.DESCRIPTOR_CHECK)
                            with m.Elif(index == 24):
                                m.d.sync += state.eq(self.THREAD_CHECK)
                            with m.Elif(index == 32):
                                m.d.sync += state.eq(ROLE_CHECK)
                            with m.Elif(index == 34):
                                m.d.sync += state.eq(ROLE_HEADERS)
                            with m.Else():
                                m.d.sync += [index.eq(index + 1),
                                             state.eq(self.REQUEST)]
                with m.Case(self.HEADER_CHECK):
                    header = words[0]
                    reserved_nonzero = Const(0)
                    for header_index in range(6, self.HEADER_WORDS):
                        reserved_nonzero = reserved_nonzero | (words[header_index] != 0)
                    with m.If(
                        (header[27:32] != 31) |
                        (header[23:27] > 9) |
                        (extent_end > ALLOCATION_BYTES) |
                        (header[8:10] != 1) |
                        (header[:8] != 0) |
                        (words[1] != NAMESPACE_HEADER_V2_TAG) |
                        (words[2] != root[32:64]) |
                        (words[3] != expected_table_offset) |
                        (slots < 2) |
                        (table_words + self.HEADER_WORDS > extent_words) |
                        (expected_table_offset < self.HEADER_WORDS) |
                        (words[4][:2] != 0) |
                        (words[4] < root[32:64] + self.HEADER_WORDS * 4) |
                        (words[4] >= table_start) |
                        (words[5] != 6) |
                        reserved_nonzero
                    ):
                        fail(self.FORMAT)
                    with m.Else():
                        m.d.sync += [index.eq(16), state.eq(self.REQUEST)]
                with m.Case(self.DESCRIPTOR_CHECK):
                    with m.If((root_seal != words[18]) |
                              (thread_seal != words[22])):
                        fail(self.SEAL)
                    with m.Elif(
                        (root[:16] != 0) | (root[25:27] != 1) |
                        (root[16:25] == 511) |
                        (root[64:96] != words[17]) |
                        (words[16] != root[32:64] >> 2) |
                        (words[17][21:30] != root[16:25]) |
                        (words[17][:21] != table_words - 1) |
                        words[17][31] |
                        ((entry & 0xfe00ffff) != 0x02000001) |
                        (entry[16:25] == 511) |
                        (words[21][21:30] != entry[16:25])
                    ):
                        fail(self.IDENTITY)
                    with m.Elif(
                        root[95] |
                        (root_end > ALLOCATION_BYTES) |
                        words[21][31] |
                        (words[20] < (root[32:64] >> 2) + self.HEADER_WORDS) |
                        (words[20] >= (table_start >> 2)) |
                        (thread_end > table_start)
                    ):
                        fail(self.BOUNDS)
                    with m.Else():
                        m.d.sync += [index.eq(24), state.eq(self.REQUEST)]
                with m.Case(self.THREAD_CHECK):
                    supported = Const(0)
                    for count in THREAD_SUPPORTED_BODY_WORDS:
                        supported = supported | (size == count)
                    with m.If(
                        ~supported | (words[24][27:32] != 31) |
                        (words[24][8:10] != 2) | (words[24][:8] != 12) |
                        (words[24][10:23] == 0) |
                        (words[24][10:23] >= size - 30) |
                        (words[21][:21] != size - 1)
                    ):
                        fail(self.GEOMETRY)
                    with m.Else():
                        with m.If((system_slot == 0) & (sr_slot == 0)):
                            # Boot-only historical mode, never the production
                            # framed Genesis composition.
                            m.d.sync += [index.eq(0), state.eq(ROLE_HEADERS)]
                        with m.Else():
                            m.d.sync += [index.eq(25), state.eq(self.REQUEST)]
                with m.Case(ROLE_CHECK):
                    system_end = words[25] + words[26][:21] + 1
                    sr_end = words[29] + words[30][:21] + 1
                    system_seal, sr_seal = Signal(32), Signal(32)
                    integrity32_amaranth(m, words[25], words[26], system_seal)
                    integrity32_amaranth(m, words[29], words[30], sr_seal)
                    table_start_word = table_start >> 2
                    with m.If(
                        (system_slot >= slots) | (sr_slot >= slots) |
                        (system_seal != words[27]) | (sr_seal != words[31]) |
                        (words[26][30:32] != 0) | (words[30][30:32] != 0) |
                        (words[26][21:30] == 511) |
                        (words[30][21:30] == 511) |
                        (words[25] < (root[32:64] >> 2) + self.HEADER_WORDS) |
                        (words[29] < (root[32:64] >> 2) + self.HEADER_WORDS) |
                        (system_end > table_start_word) |
                        (sr_end > table_start_word)
                    ):
                        fail(self.BOUNDS)
                    with m.Else():
                        m.d.sync += [index.eq(33), state.eq(self.REQUEST)]
                with m.Case(ROLE_HEADERS):
                    sys_cw, sr_cw = words[33][10:23], words[34][10:23]
                    sys_seq, sr_seq = words[26][21:30], words[30][21:30]
                    sys_gt = Signal(32)
                    sr_gt = Signal(32)
                    sys_base, sr_base = Signal(32), Signal(32)
                    sys_auth, sr_auth = Signal(32), Signal(32)
                    m.d.comb += [
                        sys_gt.eq(0x42000000 | (sys_seq << 16) | system_slot),
                        sr_gt.eq(0x42000000 | (sr_seq << 16) | sr_slot),
                        sys_base.eq((words[25] + 1) << 2),
                        sr_base.eq((words[29] + 1) << 2),
                        sys_auth.eq((sys_cw - 1) | (sys_seq << 21)),
                        sr_auth.eq((sr_cw - 1) | (sr_seq << 21)),
                    ]
                    with m.If(((system_slot != 0) | (sr_slot != 0)) & (
                        (words[33][27:32] != 31) |
                        (words[34][27:32] != 31) |
                        (words[33][8:10] != 0) |
                        (words[34][8:10] != 0) |
                        (sys_cw == 0) | (sr_cw == 0) |
                        (sys_cw > words[26][:21]) |
                        (sr_cw > words[30][:21])
                    )):
                        fail(self.FORMAT)
                    with m.Else():
                        m.d.sync += [
                            self.bound_namespace.eq(root),
                            self.bound_namespace_identity.eq(Cat(root, Const(0, 32))),
                            self.bound_thread.eq(Cat(entry, thread_base, words[21])),
                            self.bound_thread_words.eq(size),
                            self.bound_namespace_slots.eq(slots),
                            self.bound_table_offset.eq(words[3]),
                            self.bound_epoch.eq(epoch),
                            self.bound_header_word0.eq(words[0]),
                            self.bound_header_word1.eq(words[1]),
                            self.bound_header_word3.eq(words[3]),
                            self.bound_header_word4.eq(words[4]),
                            *[self.bound_words[i].eq(words[16 + i])
                              for i in range(4)],
                            *[self.bound_words[i + 4].eq(words[20 + i])
                              for i in range(4)],
                            self.bound_words[8].eq(words[24]),
                            accepted.eq(1), self.done.eq(1),
                            state.eq(self.HEADER_START),
                        ]
                        with m.If(system_slot != 0):
                            m.d.sync += [
                                self.bound_system.eq(Cat(sys_gt, sys_base, sys_auth)),
                                self.bound_sr.eq(Cat(sr_gt, sr_base, sr_auth)),
                            ]
        return m
