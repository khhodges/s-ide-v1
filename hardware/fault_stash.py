"""Direct Boot-home writer for the synchronous local-RAM fault-entry path.

This is a sequencer, not an event capture bank. The caller MUST hold the
issuer, CR12 and CR15 inputs from start through done/catastrophic, and own the
final memory port. FaultEntry supplies that ownership in ChurchCore.

Each write is offered for one edge. write_granted denotes actual final-port
selection at that edge; the following read request has a one-edge response.
No bus retry, timeout counter, address truncation or expected-data latch.

Runtime mode snapshots only the upstream-validated Boot.Thread base and size
at start. It checks local geometry, not image identity, seals or source overlap;
the owner must keep safe asserted and the fault inputs frozen throughout.
"""
from amaranth import Const, Elaboratable, Module, Signal
from .thread_design import THREAD_SUPPORTED_BODY_WORDS


class FaultStash(Elaboratable):
    def __init__(self, *, thread_base=None, thread_words=None,
                 memory_bytes=65536, runtime_binding=False):
        if memory_bytes not in (65536, 131072):
            raise ValueError("Unsupported fault stash memory aperture")
        if runtime_binding:
            if thread_base is not None or thread_words is not None:
                raise ValueError("Runtime fault stash cannot use fixed Thread geometry")
        elif (thread_base is None or thread_words is None or
                thread_base < 0 or thread_base % 4 or
                thread_words not in THREAD_SUPPORTED_BODY_WORDS or
                thread_base + thread_words * 4 > memory_bytes):
            raise ValueError("Boot.Thread must fit aligned local RAM without aliasing")
        self.runtime_binding = runtime_binding
        self.memory_bytes = memory_bytes
        self.base, self.words = thread_base, thread_words
        self.runtime_thread_base = Signal(32)  # bytes, not stored resident words
        self.runtime_thread_words = Signal(32)
        self.start = Signal()
        self.safe = Signal()  # exclusive ownership, validated binding and no overlap
        self.thread_gt = Signal(32)
        self.namespace_gt = Signal(32)
        self.fault_code = Signal(5)
        self.fault_address = Signal(32)
        self.fault_instruction = Signal(32)
        self.busy = Signal()
        self.done = Signal()
        self.catastrophic = Signal()
        self.write_en = Signal()
        self.write_granted = Signal()
        self.read_en = Signal()
        self.read_valid = Signal()
        self.address = Signal(32)
        self.write_data = Signal(32)
        self.read_data = Signal(32)

    def elaborate(self, platform):
        m = Module()
        index = Signal(range(7))
        offset = Signal(13)
        geometry_valid = Const(1)
        if self.runtime_binding:
            base, words = Signal(32), Signal(32)
            end = Signal(35)
            supported = Const(0)
            for count in THREAD_SUPPORTED_BODY_WORDS:
                supported = supported | (self.runtime_thread_words == count)
            m.d.comb += end.eq(
                self.runtime_thread_base + (self.runtime_thread_words << 2))
            geometry_valid = (
                supported & (self.runtime_thread_base[:2] == 0) &
                (self.runtime_thread_base < self.memory_bytes) &
                (end <= self.memory_bytes))
        else:
            base, words = self.base, self.words
        caps = words - 12
        # First stores are the original identities, then original fault facts.
        # Only the fault ABI is replaced. Boot's CR0, other homes, DRs,
        # suspended frame, stack indicator and flags remain its continuation.
        with m.Switch(index):
            with m.Case(0):
                m.d.comb += [offset.eq(caps + 1), self.write_data.eq(self.thread_gt)]
            with m.Case(1):
                m.d.comb += [offset.eq(caps + 2), self.write_data.eq(self.namespace_gt)]
            with m.Case(2):
                m.d.comb += [offset.eq(2), self.write_data.eq(self.fault_code)]
            with m.Case(3):
                m.d.comb += [offset.eq(3), self.write_data.eq(self.fault_address)]
            with m.Case(4):
                m.d.comb += [offset.eq(5), self.write_data.eq(self.fault_instruction)]
            with m.Case(5):
                m.d.comb += offset.eq(4)  # DR3, save not attempted
            with m.Case(6):
                m.d.comb += offset.eq(6)  # DR5
        m.d.comb += self.address.eq(base + (offset << 2))
        with m.FSM() as fsm:
            with m.State("IDLE"):
                with m.If(self.start):
                    m.d.sync += index.eq(0)
                    with m.If(self.safe & geometry_valid):
                        if self.runtime_binding:
                            m.d.sync += [
                                base.eq(self.runtime_thread_base),
                                words.eq(self.runtime_thread_words),
                            ]
                        m.next = "WRITE"
                    with m.Else():
                        m.next = "CATASTROPHIC"
            with m.State("WRITE"):
                m.d.comb += self.write_en.eq(self.safe)
                with m.If(self.safe & self.write_granted):
                    m.next = "READ"
                with m.Else():
                    m.next = "CATASTROPHIC"
            with m.State("READ"):
                m.d.comb += self.read_en.eq(self.safe)
                with m.If(self.safe):
                    m.next = "VERIFY"
                with m.Else():
                    m.next = "CATASTROPHIC"
            with m.State("VERIFY"):
                with m.If(~self.safe | ~self.read_valid |
                          (self.read_data != self.write_data)):
                    m.next = "CATASTROPHIC"
                with m.Elif(index == 6):
                    m.next = "DONE"
                with m.Else():
                    m.d.sync += index.eq(index + 1)
                    m.next = "WRITE"
            with m.State("DONE"):
                m.d.comb += self.done.eq(1)
                # The owning controller releases/reset this unit, not start.
            with m.State("CATASTROPHIC"):
                m.d.comb += self.catastrophic.eq(1)
        m.d.comb += self.busy.eq(~fsm.ongoing("IDLE") & ~fsm.ongoing("DONE"))
        return m
