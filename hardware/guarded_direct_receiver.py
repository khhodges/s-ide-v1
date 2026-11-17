"""Composition candidate; protected context still needs a real core adapter."""
from amaranth import Elaboratable, Module
from .direct_receive_uart import DirectReceiveUART
from .receiver_access_gate import ReceiverAccessGate
from .receiver_context_binding import ReceiverContextBinding


class GuardedDirectReceiver(Elaboratable):
    def __init__(self, *, pool_base, pool_words, services):
        self.ingress = DirectReceiveUART(pool_base=pool_base, pool_words=pool_words)
        self.access = ReceiverAccessGate(services)

    def elaborate(self, platform):
        m = Module()
        u, a = self.ingress, self.access
        r, w = u.receiver, u.receiver.window
        m.submodules.ingress = u
        m.submodules.access = a
        m.d.comb += [
            a.request_namespace.eq(w.namespace), a.request_owner.eq(w.owner),
            a.frozen_namespace.eq(w.frozen_namespace), a.frozen_owner.eq(w.frozen_owner),
            a.owned.eq(w.owned),
            w.start.eq(a.allow_setup), w.authorized.eq(a.allow_setup),
            u.cancel.eq(a.allow_cancel), r.release.eq(a.allow_release),
            r.begin_inspection.eq(a.allow_begin_inspection),
            r.end_inspection.eq(a.allow_end_inspection),
            r.evidence_index.eq(a.evidence_index), a.evidence_data.eq(r.evidence_word),
        ]
        return m


class ImageBoundDirectReceiver(Elaboratable):
    """Bind the gate structurally to protected views from the supplied core.

The enclosing top must instantiate that core too. CPU-port request provenance
remains disabled until a real address decoder is connected; no MMIO map or
memory-fabric integration is implied by this wrapper.
"""
    def __init__(self, core, *, bindings, pool_base, pool_words):
        self.core = core
        self.origin = ReceiverContextBinding(bindings)
        self.guarded = GuardedDirectReceiver(
            pool_base=pool_base, pool_words=pool_words,
            services=[b.services for b in self.origin.bindings])

    def elaborate(self, platform):
        m = Module()
        o, a = self.origin, self.guarded.access
        m.submodules.origin = o
        m.submodules.guarded = self.guarded
        m.d.comb += [
            o.namespace_view.eq(self.core.receiver_namespace_view),
            o.code_view.eq(self.core.receiver_code_view),
            o.thread_view.eq(self.core.receiver_thread_view),
            a.context_namespace.eq(o.namespace), a.context_thread.eq(o.thread),
            a.context_service.eq(o.service),
        ]
        return m
