"""Runtime receiver roles from trusted admitted-image control, never bus data.

The enclosing controller must supply exact Namespace identity and protected
execution views from its admitted image. This component does not authenticate
or parse that control operation. No packet/MMIO field can provision roles.
"""
from amaranth import Cat, Elaboratable, Module, Signal

from .configured_m_control import recipient_matches


class _RuntimeRecipient:
    """The same view fields consumed by the existing protected origin matcher."""
    def __init__(self, namespace, code, *, returned=False):
        self.namespace_base = namespace[32:64]
        self.namespace_limit = namespace[64:85]
        self.namespace_sequence = namespace[85:94]
        # CALL installs X; RETURN's existing cLoad reconstructs RX. These are
        # two exact structural views of the same admitted executable, not a
        # wildcard over rights, slot, version, bounds or Namespace identity.
        self.execution_gt = code[:32] | ((1 << 28) if returned else 0)
        self.execution_base = code[32:64]
        self.execution_limit = code[64:85]


class RuntimeReceiverContext(Elaboratable):
    def __init__(self, *, memory_bytes=131072):
        if memory_bytes not in (65536, 131072):
            raise ValueError("Unsupported receiver memory aperture")
        self.memory_bytes = memory_bytes
        for name in ("load", "held", "custody_active", "image_valid",
                     "accepted", "rejected", "configured", "valid",
                     "is_system", "is_sr"):
            setattr(self, name, Signal())
        self.image_epoch = Signal(32)
        self.binding_identity = Signal(128)
        self.binding_namespace = Signal(96)
        self.binding_system = Signal(96)
        self.binding_sr = Signal(96)
        self.namespace_view, self.code_view, self.thread_view = (
            Signal(96, name=f"runtime_receiver_{name}")
            for name in ("namespace_view", "code_view", "thread_view"))
        self.namespace, self.thread, self.service = Signal(128), Signal(96), Signal(32)

    def elaborate(self, platform):
        m = Module()
        identity, namespace = Signal(128), Signal(96)
        system, sr, epoch = Signal(96), Signal(96), Signal(32)
        ns = self.binding_namespace
        # Structural checks only: these do not turn an untrusted record into
        # admitted authority. Provisioning provenance belongs to the controller.
        geometry = ((self.binding_identity != 0) &
                    (ns[25:27] == 1) & ~ns[31] & ~ns[95] &
                    (ns[16:25] != 511) & (ns[16:25] == ns[85:94]) &
                    (ns[32:34] == 0) & (ns[32:64] < self.memory_bytes) &
                    (ns[64:85] >= 15) & (ns[64:66] == 3))
        for code in (self.binding_system, self.binding_sr):
            end = Signal(35)
            m.d.comb += end.eq(code[32:64] + ((code[64:85] + 1) << 2))
            geometry = (geometry & ((code[:32] & 0xfe000000) == 0x42000000) &
                        (code[:16] >= 3) &
                        (code[:16] < ((ns[64:85] + 1) >> 2)) &
                        (code[16:25] != 511) &
                        (code[16:25] == code[85:94]) & ~code[95] &
                        (code[32:34] == 0) & (code[32:64] >= 4) &
                        (end <= self.memory_bytes))
        geometry = geometry & (self.binding_system[:16] != self.binding_sr[:16])
        m.d.sync += [self.accepted.eq(0), self.rejected.eq(0)]
        with m.If(self.load):
            with m.If(self.held & ~self.custody_active & self.image_valid & geometry):
                m.d.sync += [
                    self.configured.eq(1), self.accepted.eq(1),
                    identity.eq(self.binding_identity),
                    namespace.eq(ns), system.eq(self.binding_system),
                    sr.eq(self.binding_sr), epoch.eq(self.image_epoch),
                ]
            with m.Else():
                m.d.sync += self.rejected.eq(1)
                with m.If(~self.image_valid | (self.image_epoch != epoch)):
                    m.d.sync += self.configured.eq(0)
        with m.Elif(~self.image_valid | (self.image_epoch != epoch)):
            m.d.sync += self.configured.eq(0)
        live = (self.configured & self.image_valid &
                (self.image_epoch == epoch) & ~self.held)
        thread_valid = (self.thread_view[25:27] == 1) & ~self.thread_view[31] & ~self.thread_view[95]
        system_match = recipient_matches(
            self.namespace_view, self.code_view, [
                _RuntimeRecipient(namespace, system),
                _RuntimeRecipient(namespace, system, returned=True)])
        sr_match = recipient_matches(
            self.namespace_view, self.code_view, [
                _RuntimeRecipient(namespace, sr),
                _RuntimeRecipient(namespace, sr, returned=True)])
        namespace_consistent = (
            (self.namespace_view[:16] == namespace[:16]) &
            (self.namespace_view[16:25] == self.namespace_view[85:94]))
        qualified = live & thread_valid & namespace_consistent & (system_match ^ sr_match)
        m.d.comb += [
            self.valid.eq(qualified),
            self.is_system.eq(qualified & system_match),
            self.is_sr.eq(qualified & sr_match),
        ]
        with m.If(qualified):
            m.d.comb += [
                self.namespace.eq(identity), self.thread.eq(self.thread_view),
                self.service.eq(self.code_view[:32] | (1 << 27)),
            ]
        return m


class RuntimeReceiverContexts(Elaboratable):
    """Two image-provisioned Namespace records; ambiguous origins fail closed.

    The record count is a machine capacity, not a software recipient table.
    Provisioning and image lifecycle inputs remain trusted controller wires.
    """
    def __init__(self, *, memory_bytes=131072):
        self.banks = tuple(RuntimeReceiverContext(memory_bytes=memory_bytes)
                           for _ in range(2))
        for name in ("load", "held", "custody_active", "image_valid",
                     "accepted", "rejected", "configured", "valid",
                     "is_system", "is_sr"):
            setattr(self, name, Signal())
        self.binding_index = Signal(2)  # High bit is retained and rejected.
        self.image_epoch = Signal(32)
        self.binding_identity = Signal(128)
        self.binding_namespace = Signal(96)
        self.binding_system, self.binding_sr = Signal(96), Signal(96)
        self.namespace_view, self.code_view, self.thread_view = (
            Signal(96, name=f"runtime_receiver_{name}")
            for name in ("namespace_view", "code_view", "thread_view"))
        self.namespace, self.thread, self.service = Signal(128), Signal(96), Signal(32)

    def elaborate(self, platform):
        m = Module()
        bad_index = Signal()
        m.d.sync += bad_index.eq(self.load & self.binding_index[1])
        for i, bank in enumerate(self.banks):
            m.submodules[f"namespace_{i}"] = bank
            m.d.comb += bank.load.eq(self.load & (self.binding_index == i))
            for name in ("held", "custody_active", "image_valid", "image_epoch",
                         "binding_identity", "binding_namespace", "binding_system",
                         "binding_sr", "namespace_view", "code_view", "thread_view"):
                m.d.comb += getattr(bank, name).eq(getattr(self, name))
        a, b = self.banks
        unique = a.valid ^ b.valid
        m.d.comb += [
            self.configured.eq(Cat(a.configured, b.configured).any()),
            self.accepted.eq(a.accepted | b.accepted),
            self.rejected.eq(a.rejected | b.rejected | bad_index),
            self.valid.eq(unique),
            self.is_system.eq(unique & (a.is_system | b.is_system)),
            self.is_sr.eq(unique & (a.is_sr | b.is_sr)),
        ]
        for bank in self.banks:
            with m.If(unique & bank.valid):
                m.d.comb += [
                    self.namespace.eq(bank.namespace), self.thread.eq(bank.thread),
                    self.service.eq(bank.service),
                ]
        return m
