"""Read-only Boot.Thread checks; no register restoration or activation.

The explicitly selected runtime mode consumes a validated Namespace/Thread
binding, not versions discovered from mutable descriptors. Namespace metadata
admission and keeping the binding valid for its image epoch belong upstream.
The existing fixed-guard mode remains the default used by ChurchCore.
namespace_v2 opts into slot 1 in the tail table; other modes retain slot 2.
"""
from amaranth import *
from .boot_pair_guard import BootPairGuard, validate_boot_guard
from .integrity32 import integrity32_amaranth
from .hw_types import FaultType
from .thread_design import THREAD_MIN_N_MINUS_6, THREAD_MAX_N_MINUS_6


class BootThreadValidation(Elaboratable):
    def __init__(self, *, expected_guard, capacity_words=16384, runtime_binding=False,
                 namespace_v2=False):
        if capacity_words not in (16384, 32768):
            raise ValueError("Unsupported Thread admission memory capacity")
        self.capacity_words = capacity_words
        if namespace_v2 and not runtime_binding:
            raise ValueError("Namespace V2 Thread bootstrap requires runtime binding")
        self.namespace_v2 = namespace_v2
        if runtime_binding:
            if expected_guard is not None:
                raise ValueError("Runtime Thread admission cannot use a fixed boot guard")
        else:
            validate_boot_guard(expected_guard)
        self.runtime_binding = runtime_binding
        self.expected_guard = expected_guard
        self.binding_valid = Signal()
        self.binding_namespace = Signal(96)
        self.binding_thread = Signal(96)
        self.binding_epoch = Signal(32)
        self.start = Signal()
        self.namespace_slots = Signal(13)
        self.namespace_extent_words = Signal(32)
        self.mem_addr = Signal(32)
        self.mem_en = Signal()
        self.mem_data = Signal(32)
        self.mem_valid = Signal()
        self.mem_error = Signal()  # request/response rejection; never successful data
        self.done = Signal()
        self.fault = Signal()
        self.fault_type = Signal(5)
        self.base_word = Signal(32)
        self.authority = Signal(32)
        self.header = Signal(32)
        self.indicator = Signal(32)
        self.entry_gt = Signal(32)
        self.resume = Signal()

    def elaborate(self, platform):
        m = Module()
        if not self.runtime_binding:
            m.submodules.guard = guard = BootPairGuard(expected_guard=self.expected_guard)
        d = Array(Signal(32) for _ in range(4))
        index = Signal(range(9))
        armed = Signal()
        slots = Signal(13)
        namespace, thread, epoch = Signal(96), Signal(96), Signal(32)
        namespace_base = namespace[32:64] if self.runtime_binding else Const(0, 32)
        cancelled = Signal()
        table_end = Signal(35)
        namespace_end = Signal(35)
        expected_thread_end = Signal(35)
        extent = Signal(32)
        if self.namespace_v2:
            m.d.comb += [
                table_end.eq(namespace_base + (extent << 2)),
                namespace_end.eq(namespace_base + (extent << 2)),
            ]
        else:
            m.d.comb += [
                table_end.eq(namespace_base + (slots << 4)),
                namespace_end.eq(namespace[32:64] + ((namespace[64:85] + 1) << 2)),
            ]
        m.d.comb += [
            expected_thread_end.eq(thread[32:64] + ((thread[64:85] + 1) << 2)),
        ]
        if self.runtime_binding:
            m.d.comb += cancelled.eq(~self.binding_valid | (self.binding_epoch != epoch))
        computed = Signal(32)
        integrity32_amaranth(m, d[0], d[1], computed)
        size = Signal(15)
        caps = Signal(15)
        stack_start = Signal(15)
        m.d.comb += [
            size.eq(Const(1, 15) << (self.header[23:27] + 6)),
            caps.eq(size - 12),
            stack_start.eq(caps - self.header[10:23]),
        ]
        if not self.runtime_binding:
            m.d.comb += [
                guard.thread_stage.eq(1), guard.observed_version.eq(d[1][21:30]),
            ]

        def fail(code):
            m.d.sync += self.fault_type.eq(code)
            if self.runtime_binding:
                m.d.sync += [
                    self.base_word.eq(0), self.authority.eq(0), self.header.eq(0),
                    self.indicator.eq(0), self.entry_gt.eq(0), self.resume.eq(0),
                ]
            m.next = "FAULT"

        with m.FSM():
            with m.State("IDLE"):
                with m.If(self.start):
                    m.d.sync += [
                        index.eq(0), armed.eq(0), slots.eq(self.namespace_slots),
                        self.fault_type.eq(0), self.base_word.eq(0),
                        self.authority.eq(0), self.header.eq(0),
                        self.indicator.eq(0), self.entry_gt.eq(0),
                        self.resume.eq(0),
                    ]
                    if self.runtime_binding:
                        m.d.sync += [
                            namespace.eq(self.binding_namespace),
                            thread.eq(self.binding_thread), epoch.eq(self.binding_epoch),
                            extent.eq(self.namespace_extent_words),
                        ]
                        m.next = "RUNTIME_BINDING"
                    else:
                        m.next = "READ"
            with m.State("RUNTIME_BINDING"):
                with m.If(cancelled):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(
                    (namespace[:16] != (0 if self.namespace_v2 else 1)) |
                    (namespace[25:27] != 1) |
                    (thread[:32] & 0xfe00ffff !=
                     (0x02000001 if self.namespace_v2 else 0x02000002)) |
                    (namespace[16:25] == 511) | (thread[16:25] == 511) |
                    (namespace[16:25] != namespace[85:94]) |
                    (thread[16:25] != thread[85:94])
                ):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(
                    (slots < (2 if self.namespace_v2 else 3)) |
                    (namespace[32:34] != 0) |
                    namespace[95] | (namespace_end > self.capacity_words * 4) |
                    (table_end > namespace_end) | (thread[32:34] != 0) |
                    thread[95] | (expected_thread_end > self.capacity_words * 4)
                ):
                    fail(FaultType.BOUNDS)
                with m.Else():
                    m.next = "READ"
            with m.State("READ"):
                m.d.comb += self.mem_en.eq(~cancelled)
                with m.Switch(index):
                    with m.Case(0, 1, 2, 3):
                        m.d.comb += self.mem_addr.eq(
                            (table_end - 32 if self.namespace_v2 else namespace_base + 32)
                            + (index << 2))
                    with m.Case(4):
                        m.d.comb += self.mem_addr.eq(d[0] << 2)
                    with m.Case(5):
                        m.d.comb += self.mem_addr.eq((d[0] + 17) << 2)
                    with m.Case(6):
                        m.d.comb += self.mem_addr.eq((d[0] + self.indicator[:12] + 1) << 2)
                    with m.Case(7):
                        m.d.comb += self.mem_addr.eq((d[0] + self.indicator[:12] + 2) << 2)
                    with m.Case(8):
                        m.d.comb += self.mem_addr.eq((d[0] + caps) << 2)
                m.d.sync += armed.eq(1)
                with m.If(cancelled | self.mem_error):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(armed & self.mem_valid):
                    m.d.sync += armed.eq(0)
                    with m.Switch(index):
                        with m.Case(0, 1, 2):
                            m.d.sync += [d[index].eq(self.mem_data), index.eq(index + 1)]
                        with m.Case(3):
                            m.d.sync += d[3].eq(self.mem_data)
                            m.next = "VERSION_START"
                        with m.Case(4):
                            m.d.sync += self.header.eq(self.mem_data)
                            m.next = "HEADER_CHECK"
                        with m.Case(5):
                            m.d.sync += self.indicator.eq(self.mem_data)
                            m.next = "INDICATOR_CHECK"
                        with m.Case(6):
                            m.d.sync += self.entry_gt.eq(self.mem_data)
                            with m.If((self.mem_data[25:27] != 1) |
                                      ~self.mem_data[27] | (self.mem_data[28:31] != 4)):
                                fail(FaultType.STACK_CORRUPT)
                            with m.Else():
                                m.d.sync += index.eq(7)
                        with m.Case(7):
                            with m.If(self.mem_data[13:28] != 0x7fff):
                                with m.If(self.mem_data[:12] != self.indicator[:12] + 2):
                                    fail(FaultType.STACK_CORRUPT)
                                with m.Else():
                                    m.d.sync += [self.base_word.eq(d[0]), self.authority.eq(d[1]),
                                                 self.resume.eq(1)]
                                    m.next = "DONE"
                            with m.Elif((self.indicator[:12] != caps - 3) |
                                        (self.mem_data != ((caps - 1) | (0x7fff << 13) | 0x1000))):
                                fail(FaultType.STACK_CORRUPT)
                            with m.Else():
                                m.d.sync += [index.eq(8), self.resume.eq(0)]
                        with m.Case(8):
                            with m.If(self.mem_data != self.entry_gt):
                                fail(FaultType.STACK_CORRUPT)
                            with m.Else():
                                m.d.sync += [self.base_word.eq(d[0]), self.authority.eq(d[1])]
                                m.next = "DONE"
            with m.State("VERSION_START"):
                if self.runtime_binding:
                    with m.If(cancelled):
                        fail(FaultType.THREAD_CONTEXT)
                    with m.Elif(d[1][21:30] != thread[16:25]):
                        fail(FaultType.VERSION)
                    with m.Elif(((d[0] << 2) != thread[32:64]) |
                                (d[1] != thread[64:96])):
                        fail(FaultType.THREAD_CONTEXT)
                    with m.Else():
                        m.next = "DESCRIPTOR_CHECK"
                else:
                    m.d.comb += guard.start.eq(1)
                    m.next = "VERSION_WAIT"
            with m.State("VERSION_WAIT"):
                if not self.runtime_binding:
                    with m.If(guard.fault):
                        fail(guard.fault_type)
                    with m.Elif(guard.accepted):
                        m.next = "DESCRIPTOR_CHECK"
            with m.State("DESCRIPTOR_CHECK"):
                if self.namespace_v2:
                    # Descriptor locations are absolute physical word
                    # addresses; extent is relative to the selected Namespace.
                    body_outside = ((d[0] < (namespace_base >> 2) + 16) |
                        ((d[0] + d[1][:21] + 1) >
                         (namespace_base >> 2) + extent - (slots << 2)))
                else:
                    body_outside = ((d[0] << 2) < table_end)
                with m.If(cancelled):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(computed != d[2]):
                    fail(FaultType.SEAL)
                with m.Elif(d[1][31] | body_outside |
                            (d[0] >= self.capacity_words) | (d[1][:21] >= self.capacity_words) |
                            ((d[0] + d[1][:21]) >= self.capacity_words)):
                    fail(FaultType.BOUNDS)
                with m.Else():
                    m.d.sync += index.eq(4)
                    m.next = "READ"
            with m.State("HEADER_CHECK"):
                with m.If(cancelled):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(
                    (self.header[27:32] != 31) | (self.header[8:10] != 2) |
                    (self.header[:8] != 12) |
                    (self.header[23:27] < THREAD_MIN_N_MINUS_6) |
                    (self.header[23:27] > THREAD_MAX_N_MINUS_6) |
                    (self.header[10:23] == 0) | (self.header[10:23] >= size - 30) |
                    (d[1][:21] != size - 1)
                ):
                    fail(FaultType.BOUNDS)
                with m.Else():
                    m.d.sync += index.eq(5)
                    m.next = "READ"
            with m.State("INDICATOR_CHECK"):
                with m.If(cancelled):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Elif(
                    ~self.indicator[12] | (self.indicator[13:28] != 0) |
                    (self.indicator[:12] < stack_start + 2) |
                    (self.indicator[:12] > caps - 3) | (caps - 1 > 0xfff)
                ):
                    fail(FaultType.STACK_CORRUPT)
                with m.Else():
                    m.d.sync += [index.eq(6), self.resume.eq(self.indicator[:12] != caps - 3)]
                    m.next = "READ"
            with m.State("DONE"):
                with m.If(cancelled):
                    fail(FaultType.THREAD_CONTEXT)
                with m.Else():
                    m.d.comb += self.done.eq(1)
                    m.next = "IDLE"
            with m.State("FAULT"):
                m.d.comb += self.fault.eq(1)
                m.next = "IDLE"
        return m
