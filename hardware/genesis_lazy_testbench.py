"""Disposable native software for the production Genesis Lazy Load test.

Application values are compiled into the received image only. No production
module imports this fixture; no saved Namespace or application is modified.
"""
import re
import struct

from amaranth import Elaboratable, Module, Mux, ResetInserter, Signal
from types import SimpleNamespace

from hardware.fixed_install_trial import PAYLOAD_SOURCE, constant, name_words, sources
from hardware.hw_types import GT_TYPE_INFORM, M_BIT_PORT, PERM_MASK_E, make_gt
from hardware.integrity32 import integrity32
from hardware.test_genesis_runtime_image import image
from hardware.test_sr_make_inform_core import compile_words
from shared.genesis_image import image_metadata


def receiver_operations(source, registers):
    """Compile ordinary source-level indexed-register operations, not ISA rewrites."""
    def rewrite(match):
        op, data, cr, index = match.groups()
        bank = registers[cr]
        selector = constant("DR15", (bank << 8) | int(index))
        selector += f"DWRITE DR15, {cr}, #9\n"
        port = 8 if op == "DREAD" and int(index) == 0 else 7
        if op == "DWRITE" and int(index) == 0:
            port = 10
        return selector + f"{op} {data}, {cr}, #{port}"
    names = "|".join(registers)
    return re.sub(
        rf"\b(DREAD|DWRITE) (DR\d+), ({names}), #(\d+)(?!\d)",
        rewrite, source)


def prepare(*, retention_probe=False, capacity_words=None):
    words = list(struct.unpack("<32768I", image(thread_words=1024)))
    root = int(image_metadata(struct.pack("<32768I", *words))["boot_namespace"], 16)
    payload_words = compile_words(PAYLOAD_SOURCE)
    sr, system, payload, caps = sources(payload_words, root)
    # Namespace V2 stores the table tail-first. This change is in disposable
    # native SR software, never a hardware-side translation or publication.
    for slot in (5, 6):
        for i in range(4):
            sr = sr.replace(
                f"DREAD DR2, CR11, #{slot*4+i}\n",
                constant("DR15", 32768-(slot+1)*4+i) +
                "DREAD DR2, CR11, #0, DR15\n")
    sr = sr.replace("IADD DR9, DR0, #20\n", constant("DR9", 32768 - 24))
    sr = receiver_operations(sr, {"CR2": 1, "CR3": 0})
    system = receiver_operations(system, {"CR2": 0, "CR3": 2})
    # The historical SR conversion method assumes a forward V1 table. This
    # test invokes only its checked publication helper; SYSTEM materializes
    # the target Inform through its ordinary, authorized M/scratch path.
    old = """ IADD DR1, DR0, #1
 LOAD CR11, CR6, #1
 CALL CR11, #8
 MCMP DR1, #0
 BRANCHNE system_bad
"""
    assert system.count(old) == 1
    system = system.replace(old, """
 LOAD CR11, CR6, #2
 // Only scratch CR5 and C-list CR6 need M here, not execution CR14.
 IADD DR6, DR0, #96
 DWRITE DR6, CR11, #0
""" + constant("DR2", caps[0]) + """
 DWRITE DR2, CR5, #0
 LOAD CR1, CR5, #0
 DWRITE DR0, CR5, #0
""")
    boot = compile_words("""abstraction test.Boot {
capabilities { SELF E, test.System E }
method Run() {
 LOAD CR11, CR6, #1
 CALL CR11, #0
 IADD DR15, DR0, #99
done:
 BRANCH done
}
}""")
    if retention_probe:
        from hardware.genesis_reuse_testbench import inspection_sources
        sr, system = inspection_sources(
            sr, system, len(payload_words) if capacity_words is None else capacity_words)
    elif capacity_words is not None:
        raise ValueError("capacity override is only for the disposable retention probe")
    sr, system = compile_words(sr), compile_words(system)
    assert len(boot) <= 1024 and len(system) <= 2048 and len(sr) <= 8192

    def descriptor(slot, base, limit, version):
        auth = limit | version << 21
        at = 32768 - (slot + 1) * 4
        words[at:at+4] = [base, auth, integrity32(base, auth), 0]

    def gt(slot, rights, version=0):
        return make_gt(GT_TYPE_INFORM, rights, slot, version)

    boot_gt, system_gt, sr_gt = gt(3, PERM_MASK_E, 73), gt(7, PERM_MASK_E, 3), gt(4, PERM_MASK_E, 7)
    descriptor(12, 0, 32767, 46)  # Native SR's whole-NS data capability.
    descriptor(13, M_BIT_PORT, 0, 0)
    descriptor(14, 0x40000000, 0x3ff, 0)  # Existing Artix7 GT window.
    if retention_probe:
        # Private local read-only alias, not another Thread allocation or a
        # caller-selected root. The broader namespace view remains SR-private.
        descriptor(15, 16, 1023, 11)
    for slot, name in ((5, "test.Installed"), (6, "test.LazyPeer")):
        at = 32768 - (slot + 1) * 4
        words[at:at+4] = name_words(name)
    for slot, base, code, seq, clist in (
        (3, 0x2000, boot, 73, (boot_gt, system_gt)),
        (7, 0x4000, system, 3,
         (system_gt, sr_gt, gt(13, 2), gt(14, 3), gt(14, 3))),
        (4, 0x10000, sr, 7,
          (sr_gt, gt(13, 2), gt(12, 3, 46), gt(14, 3), gt(14, 3)) +
          ((gt(15, 1, 11),) if retention_probe else ())),
    ):
        descriptor(slot, base // 4, len(code)-1, seq)
        start = base // 4
        words[start:start+len(code)] = code
        words[start+len(code)-len(clist):start+len(code)] = clist
    thread_at, caps_at = 16, 1024 - 12
    words[4] = 0x2000  # Selected boot E-GT is resolved from this entry address.
    words[thread_at + caps_at - 2] = boot_gt
    words[thread_at + caps_at] = boot_gt
    assert not any(words[0x8000//4:0x8000//4 + len(payload_words)])
    raw = struct.pack("<32768I", *words)
    metadata = image_metadata(raw, system_slot=7, sr_slot=4)
    return raw, payload, metadata


class PreloadedNative(Elaboratable):
    """Fast diagnostic fixture: preloaded bytes, real RAM admission of roles.

    Not a CSI3 upload proof. Reuses the production bridge, register adapters,
    role matcher, RAM and serial parser; no harness-provided core read data.
    """
    def __init__(self, raw):
        from hardware.genesis_runtime import runtime_module
        from hardware.genesis_peripherals import GenesisPeripherals
        from hardware.genesis_receiver import GenesisReceiver
        from hardware.genesis_serial import GenesisSerial
        from hardware.runtime_receiver_context import RuntimeReceiverContext
        memory = runtime_module("candidate_memory")
        self.mem = memory.CandidateMemory(init=struct.unpack("<32768I", raw))
        self.metadata = runtime_module("candidate_boot_metadata").CandidateBootMetadata(require_roles=True)
        self.devices = GenesisPeripherals(memory.Port("devices"), port_factory=memory.Port)
        self.bridge = runtime_module("candidate_core").CandidateCoreBridge(
            self.mem, runtime_metadata=self.metadata, runtime_namespace_v2=True,
            peripherals=self.devices)
        self.core = self.bridge.core
        self.inspect = memory.Port("direct_inspect")
        self.direct = runtime_module("candidate_direct_memory").CandidateDirectMemory(
            self.mem, pool_base=0, pool_words=32768, inspection_port=self.inspect)
        self.origin = RuntimeReceiverContext()
        self.bridge.receiver = GenesisReceiver(self.core, self.direct.ingress.receiver, self.origin)
        self.ctl = SimpleNamespace(
            state=Signal(3, init=4), epoch=Signal(32, init=1),
            READY=3, RUNNING=4, FAILED=5, LOADING=1, VERIFYING=2)
        self.transport = SimpleNamespace(control=self.ctl, **{
            name: Signal(width) for name, width in (
                ("response_valid", 1), ("response_operation", 8),
                ("response_accepted", 1), ("maintenance", 1), ("valid", 1),
                ("byte", 8), ("error", 1), ("tx_req", 1), ("tx_ack", 1))})
        self.serial = GenesisSerial(self.transport, self.devices.uart, lazy=self.direct)
        self.sim_genesis_rx = SimpleNamespace(data=Signal(8), valid=Signal())
        self.model_runtime = SimpleNamespace(
            admission=SimpleNamespace(control=self.ctl, metadata=self.metadata, memory=self.mem),
            bridge=self.bridge, core=self.core, direct=self.direct, receiver_origin=self.origin)

    def elaborate(self, platform):
        m = Module()
        m.submodules.memory, m.submodules.metadata = self.mem, self.metadata
        m.submodules.bridge, m.submodules.origin = self.bridge, self.origin
        m.submodules.direct = ResetInserter(self.bridge.held)(self.direct)
        m.submodules.serial = self.serial
        mem, md, o, bridge = self.mem, self.metadata, self.origin, self.bridge
        p, q, rt = md.mem, mem.inspect, self.inspect
        selected = md.valid
        owner = Signal()
        m.d.sync += owner.eq(selected)
        m.d.comb += [
            mem.cpu_enabled.eq(~bridge.held), mem.maintenance.eq(bridge.held),
            q.read.eq(Mux(selected, rt.read, p.read)),
            q.address.eq(Mux(selected, rt.address, p.address)),
            p.ready.eq(q.ready & ~selected), p.error.eq(q.error & ~selected),
            p.rvalid.eq(q.rvalid & ~owner), p.rerror.eq(q.rerror), p.rdata.eq(q.rdata),
            rt.ready.eq(q.ready & selected), rt.error.eq(q.error & selected),
            rt.rvalid.eq(q.rvalid & owner), rt.rerror.eq(q.rerror), rt.rdata.eq(q.rdata),
            o.held.eq(bridge.held), o.image_valid.eq(md.valid),
            o.image_epoch.eq(md.bound_epoch),
            o.custody_active.eq(self.direct.ingress.receiver.window.owned),
            o.load.eq(bridge.held & md.valid & ~o.configured),
            o.binding_identity.eq(md.bound_namespace_identity),
            o.binding_namespace.eq(md.bound_namespace),
            o.binding_system.eq(md.bound_system), o.binding_sr.eq(md.bound_sr),
            o.namespace_view.eq(self.core.receiver_namespace_view),
            o.code_view.eq(self.core.receiver_code_view),
            o.thread_view.eq(self.core.receiver_thread_view),
            bridge.runtime_m_control_authorized.eq(o.valid & (o.is_system | o.is_sr)),
            bridge.receiver.setup.minimum_base.eq(md.bound_namespace[32:64] + 64),
            bridge.receiver.setup.maximum_end.eq(
                md.bound_namespace[32:64] + (md.bound_table_offset << 2)),
            self.serial.valid.eq(self.sim_genesis_rx.valid),
            self.serial.byte.eq(self.sim_genesis_rx.data), self.serial.ready.eq(1),
        ]
        return m
