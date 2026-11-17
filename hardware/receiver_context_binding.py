"""Bind receiver context to exact admitted Namespace and executable views.

Reuse the image-bound M-control origin matcher: never infer execution identity
from a caller-selectable CR6 token or from equal slot numbers alone.
"""
from dataclasses import dataclass
from amaranth import Elaboratable, Module, Signal
from .configured_m_control import MControlRecipient, recipient_matches


@dataclass(frozen=True)
class ReceiverServiceBinding:
    namespace_identity: int
    system: MControlRecipient
    sr: MControlRecipient

    @classmethod
    def from_image(cls, words, *, namespace_base, system_slot, sr_slot):
        if system_slot == sr_slot:
            raise ValueError("SYSTEM and SR must be distinct service entries")
        system = MControlRecipient.from_image(words, namespace_base=namespace_base, slot=system_slot)
        sr = MControlRecipient.from_image(words, namespace_base=namespace_base, slot=sr_slot)
        root = namespace_base // 4
        identity = sum(words[root + i] << (32 * i) for i in range(4))
        return cls(identity, system, sr)

    @property
    def services(self):
        # Static admitted service labels, emitted ONLY after the full X-view
        # matches. This is not an Outform conversion or runtime binding edit.
        return (self.namespace_identity, self.system.execution_gt | (1 << 27),
                self.sr.execution_gt | (1 << 27))


class ReceiverContextBinding(Elaboratable):
    def __init__(self, bindings):
        self.bindings = tuple(bindings)
        if (not self.bindings or
                len({b.namespace_identity for b in self.bindings}) != len(self.bindings) or
                len({b.system.image_sha256 for b in self.bindings}) != 1 or
                any(b.system.image_sha256 != b.sr.image_sha256 for b in self.bindings)):
            raise ValueError("unique Namespaces from one exact admitted image required")
        self.namespace_view, self.code_view, self.thread_view = Signal(96), Signal(96), Signal(96)
        self.valid, self.namespace, self.thread, self.service = Signal(), Signal(128), Signal(96), Signal(32)

    def elaborate(self, platform):
        m = Module()
        m.d.comb += [self.valid.eq(0), self.namespace.eq(0), self.thread.eq(0), self.service.eq(0)]
        for binding in self.bindings:
            for record in (binding.system, binding.sr):
                with m.If(recipient_matches(self.namespace_view, self.code_view, [record]) &
                          (self.thread_view[25:27] == 1)):
                    m.d.comb += [self.valid.eq(1), self.namespace.eq(binding.namespace_identity),
                                 self.thread.eq(self.thread_view),
                                 self.service.eq(record.execution_gt | (1 << 27))]
        return m
