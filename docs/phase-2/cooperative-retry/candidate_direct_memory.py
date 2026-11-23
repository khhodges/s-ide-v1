"""Isolated DRX1 receiver to CandidateMemory; no core or installer integration.

The adapter owns the direct-write seam and the inspection read channel.
Setup/identity/digest inputs remain trusted fixture/controller inputs. CPU reads
and writes are excluded during custody, and setup rejects a still-live read
response from the offered range. Fresh allocation is still assumed: this does
not prove stale-reference safety after release, reset recovery, or authority
over a live application's memory.
"""
from amaranth import Elaboratable, Module, Mux, Signal

from hardware.direct_receive_uart import DirectReceiveUART
from .candidate_memory import ALLOCATION_BYTES


class CandidateDirectMemory(Elaboratable):
    def __init__(self, memory, *, pool_base, pool_words):
        if (type(pool_base) is not int or type(pool_words) is not int or
                pool_base < 0 or pool_base % 4 or pool_words <= 0 or
                pool_base + pool_words * 4 > ALLOCATION_BYTES):
            raise ValueError("Direct pool must fit the allocation RAM aperture")
        self.memory = memory
        self.ingress = DirectReceiveUART(pool_base=pool_base, pool_words=pool_words)
        self.cancel = Signal()
        self.memory_error = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.ingress = u = self.ingress
        r, mem = u.receiver, self.memory
        w, h = r.window, r.hasher
        p = mem.direct
        accepted = p.write & p.ready & ~p.error
        m.d.comb += [
            # Protect the offered range on the setup edge too. Otherwise a
            # simultaneous competing write could precede the owned latch.
            mem.reservation_active.eq(w.owned | w.start),
            mem.reservation_base.eq(Mux(w.owned, w.frozen_base, w.base)),
            mem.reservation_words.eq(Mux(w.owned, w.frozen_allocation,
                                         w.allocation_words)),
            mem.direct_enabled.eq(w.owned & ~self.memory_error),
            p.write.eq(w.mem_valid & ~self.memory_error),
            p.address.eq(w.mem_address), p.wdata.eq(w.mem_data),
            # Accepted CandidateMemory writes commit at this clock edge.
            # There are no posted writes or fabricated extra pending cycles.
            w.mem_ready.eq(p.ready & ~p.error),
            w.mem_done.eq(accepted),
            # All physical CandidateMemory writes pass the exclusion checks.
            # This says nothing about external queues or a live reset domain.
            w.fabric_quiescent.eq(~mem.maintenance & ~self.memory_error &
                                  ~mem.reservation_reads_pending),
            w.other_valid.eq(0),
            u.cancel.eq(self.cancel | self.memory_error),
            mem.inspect.read.eq(h.read_valid & ~self.memory_error),
            mem.inspect.address.eq(h.address),
            h.read_ready.eq(mem.inspect.ready & ~mem.inspect.error &
                            ~self.memory_error),
            h.data_valid.eq(mem.inspect.rvalid & ~mem.inspect.rerror &
                            ~self.memory_error),
            h.data.eq(mem.inspect.rdata),
        ]
        fault = ((p.ready & p.error) |
                 (mem.inspect.ready & mem.inspect.error) |
                 (mem.inspect.rvalid & mem.inspect.rerror))
        with m.If(fault):
            # Never report an errored write as completed or release custody.
            m.d.sync += self.memory_error.eq(1)
        with m.Elif(w.start_accepted):
            m.d.sync += self.memory_error.eq(0)
        return m
