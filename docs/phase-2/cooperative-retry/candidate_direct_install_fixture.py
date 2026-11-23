"""Disposable fixed-profile bytes and test-only native/banked-RAM wiring.

No saved artifacts, live selection, shared RTL changes or production addresses.
The allocation starts private and free. This is not a live allocator/reuse proof.
"""
from dataclasses import dataclass

from amaranth import (Cat, ClockDomain, ClockSignal, Const, DomainRenamer,
                      Elaboratable, Module, Mux, ResetSignal, Signal)

from hardware.boot_rom import BootRom
from hardware.configured_m_control import MControlRecipient
from hardware.core import ChurchCore
from hardware.fault_entry import FaultBootBinding
from hardware.fixed_install_trial import PAYLOAD_SOURCE, name_words, sources
from hardware.hw_types import GT_TYPE_INFORM, M_BIT_PORT, PERM_MASK_E, make_gt
from hardware.integrity32 import integrity32
from hardware.receiver_context_binding import ReceiverContextBinding, ReceiverServiceBinding
from hardware.receiver_register_ports import ReceiverRegisterPorts, validate_receiver_map
from hardware.receiver_setup_port import ReceiverSetupPort
from hardware.runtime_receiver_context import RuntimeReceiverContexts
from hardware.reset_marker import RESET_MARKER_WORD
from hardware.test_phase2_guarded_llr import GUARD, guarded_fixture
from hardware.test_sr_make_inform_core import compile_words
from hardware.wukong_top import _WUKONG_BOOT_WINDOW_BYTES, _WUKONG_ROM
from .candidate_direct_memory import CandidateDirectMemory
from .candidate_memory import ALLOCATION_BYTES, CandidateMemory

EVIDENCE, INSPECTION, SETUP = 0x40010000, 0x40010100, 0x40010200
DESTINATION = 0x8000


@dataclass(frozen=True)
class DirectInstallImage:
    words: tuple
    payload_words: tuple
    payload: bytes
    expected_caps: tuple
    services: ReceiverServiceBinding
    recipients: tuple
    fault_boot: FaultBootBinding


def prepare(*, m_control_probe=False):
    """Reproduce the existing success profile; bind only disposable C-lists."""
    mem = guarded_fixture()
    mem[0x1000 + 245*4] = mem[0x1000 + 246*4] = 0
    mem[0] = (mem[0] & ~(15 << 23)) | (2 << 23)
    namespace = sum(mem.get(i*4, 0) << (32*i) for i in range(4))
    payload_words = compile_words(PAYLOAD_SOURCE)
    sr_source, system_source, payload, expected_caps = sources(payload_words, namespace)
    if m_control_probe:
        # Disposable native software only. Exercise the read authorization that
        # consumes the recipient table; ordinary M-object writes do not.
        for marker, source in (
                ("method Run() {", system_source),
                ("method InstallFixedProfile() {", sr_source)):
            if source.count(marker) != 1:
                raise ValueError("Requalify the disposable M-control probe entry")
        system_source = system_source.replace("ide.MControl W", "ide.MControl RW")
        sr_source = sr_source.replace("ide.MControl W", "ide.MControl RW")
        system_source = system_source.replace("method Run() {", """method Run() {
 LOAD CR11, CR6, #2
 DREAD DR14, CR11, #0
""", 1)
        sr_source = sr_source.replace("method InstallFixedProfile() {", """method InstallFixedProfile() {
 LOAD CR11, CR6, #1
 DREAD DR14, CR11, #0
""", 1)
    sr, system = compile_words(sr_source), compile_words(system_source)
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
    assert len(sr) <= 2048 and len(system) <= 2048 and len(boot) <= 1024

    def descriptor(slot, base, limit, version):
        authority = limit | (version << 21)
        for i, word in enumerate((base, authority, integrity32(base, authority), 0)):
            mem[slot*16 + i*4] = word

    for slot, base, code, seq in (
            (3, 0x2000, boot, 73), (7, 0x4000, system, 3), (4, 0x6000, sr, 7)):
        mem.update({base + i*4: word for i, word in enumerate(code)})
        descriptor(slot, base // 4, len(code)-1, seq)
    for slot, name in ((5, "test.Installed"), (6, "test.LazyPeer")):
        mem.update({slot*16 + i*4: word for i, word in enumerate(name_words(name))})
    for slot, base, limit in (
            (13, M_BIT_PORT, 0), (14, EVIDENCE, 33),
            (15, INSPECTION, 15), (16, SETUP, 31)):
        descriptor(slot, base, limit, 0)

    def gt(slot, rights, version=0):
        return make_gt(GT_TYPE_INFORM, rights, slot, version)

    sr_gt, system_gt = gt(4, PERM_MASK_E, 7), gt(7, PERM_MASK_E, 3)
    for base, code, caps in (
            (0x2000, boot, (gt(3, PERM_MASK_E, 73), system_gt)),
            (0x4000, system, (system_gt, sr_gt, gt(13, 3 if m_control_probe else 2), gt(14, 1), gt(16, 3))),
            (0x6000, sr, (sr_gt, gt(13, 3 if m_control_probe else 2), gt(1, 3, 46), gt(14, 1), gt(15, 3)))):
        for i, value in enumerate(caps):
            mem[base + (len(code)-len(caps)+i)*4] = value
    image = tuple(mem.get(i*4, 0) for i in range(ALLOCATION_BYTES // 4))
    assert not any(image[DESTINATION//4:DESTINATION//4 + len(payload_words)])
    services = ReceiverServiceBinding.from_image(
        image, namespace_base=0, system_slot=7, sr_slot=4)
    recipients = tuple(MControlRecipient.from_image(image, namespace_base=0, slot=n)
                       for n in (7, 4))
    fault_boot = FaultBootBinding.from_image(
        image, namespace=0x022e0001 | ((255 | (46 << 21)) << 64),
        thread_gt=0x03a30002, image_sha256=services.system.image_sha256,
        resident_words=True, boot_guard=GUARD, memory_bytes=ALLOCATION_BYTES)
    return DirectInstallImage(image, tuple(payload_words), payload,
                              tuple(expected_caps), services, recipients, fault_boot)


class NativeDirectInstall(Elaboratable):
    """Real core and synchronous memory, with explicit protected receiver MMIO."""
    def __init__(self, image, *, runtime_receiver=False):
        self.image = image
        self.memory = CandidateMemory(init=image.words)
        self.adapter = CandidateDirectMemory(
            self.memory, pool_base=DESTINATION, pool_words=4096)
        self.core = ChurchCore(
            expected_boot_guard=GUARD, fault_boot_binding=image.fault_boot,
            m_control_recipients=None if runtime_receiver else image.recipients,
            runtime_m_control=runtime_receiver, checked_memory=True,
            memory_bytes=ALLOCATION_BYTES)
        self.held = Signal(init=1)
        self.bus_error = Signal()
        self.runtime_receiver = runtime_receiver
        self.origin = (RuntimeReceiverContexts() if runtime_receiver
                       else ReceiverContextBinding([image.services]))
        services = None if runtime_receiver else [image.services.services]
        receiver = self.adapter.ingress.receiver
        validate_receiver_map(EVIDENCE, INSPECTION, SETUP)
        self.ports = ReceiverRegisterPorts(
            self.core, receiver, self.origin, services=services,
            evidence_base=EVIDENCE, inspection_base=INSPECTION)
        self.setup = ReceiverSetupPort(
            self.core, receiver, self.origin, services=services, base=SETUP)

    def elaborate(self, platform):
        m = Module()
        m.domains += ClockDomain("direct_execution")
        m.d.comb += [
            ClockSignal("direct_execution").eq(ClockSignal("sync")),
            ResetSignal("direct_execution").eq(self.held)]
        core, mem, ports, setup = self.core, self.memory, self.ports, self.setup
        m.submodules.core = DomainRenamer("direct_execution")(core)
        m.submodules.memory, m.submodules.adapter = mem, self.adapter
        m.submodules.origin, m.submodules.ports = self.origin, ports
        m.submodules.setup = setup
        if self.runtime_receiver:
            m.d.comb += [
                self.origin.held.eq(self.held),
                self.origin.custody_active.eq(self.adapter.ingress.receiver.window.owned),
                core.runtime_m_control_authorized.eq(
                    self.origin.valid & (self.origin.is_system | self.origin.is_sr)),
            ]
        rom_words = list(_WUKONG_ROM)
        rom_words[1] = RESET_MARKER_WORD
        m.submodules.rom = rom = BootRom(rom_words)
        active = ~self.held & ~core.fault_catastrophic
        boot_sent, rom_selected = Signal(), Signal()
        previous = Signal(32, init=0xffffffff)
        rom_address = core.imem_addr < _WUKONG_BOOT_WINDOW_BYTES
        m.d.direct_execution += [
            boot_sent.eq(1), previous.eq(core.imem_addr), rom_selected.eq(rom_address)]
        m.d.comb += [
            mem.cpu_enabled.eq(active), mem.maintenance.eq(self.held),
            core.boot_start.eq(active & ~boot_sent), core.halt_req.eq(self.held),
            core.defer_fault_reset.eq(1),
            rom.addr.eq(core.imem_addr[2:12]),
            mem.fetch.address.eq(core.imem_addr), mem.fetch.read.eq(active & ~rom_address),
            core.imem_data.eq(Mux(rom_selected, rom.data, mem.fetch.rdata)),
            core.imem_from_reset_rom.eq(rom_selected),
            core.imem_fetch_address.eq(previous),
            core.imem_valid.eq(active & ~core.fault_entry_active &
                (previous == core.imem_addr) & (core.imem_addr[:2] == 0) &
                (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
            self.origin.namespace_view.eq(core.receiver_namespace_view),
            self.origin.code_view.eq(core.receiver_code_view),
            self.origin.thread_view.eq(core.receiver_thread_view),
        ]
        mmio = core.dmem_addr[30:32] == 1
        rejected, unready = [], []
        for p, address, read, write, data in (
                (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
                (mem.clist, core.clist_addr, core.clist_rd_en, core.clist_wr_en, core.clist_wr_data),
                (mem.data, core.dmem_addr, core.dmem_rd_en, core.dmem_wr_en, core.dmem_wr_data)):
            ram = ~mmio if p is mem.data else Const(1)
            m.d.comb += [
                p.address.eq(address), p.read.eq(active & read & ram),
                p.write.eq(active & write & ram), p.wdata.eq(data)]
            rejected.append(p.ready & p.error)
            unready.append((p.read | p.write) & ~p.ready)
        selected = ports.selected | setup.selected
        unknown_read = (core.device_read_probe &
                        (core.device_read_address[30:32] == 1) & ~selected)
        unknown_write = (core.device_write_probe &
                         (core.device_write_address[30:32] == 1) & ~selected)
        m.d.comb += [
            core.device_read_fault.eq(ports.read_fault | setup.read_fault | unknown_read),
            core.device_write_fault.eq(ports.write_fault | setup.write_fault | unknown_write),
            self.bus_error.eq(unready[0] | unready[1] | unready[2]),
            core.memory_reject.eq(active & ~core.fault_entry_active &
                (rejected[0] | rejected[1] | rejected[2] | mem.fetch.error)),
            core.ns_rd_data.eq(Cat(mem.ns.rdata, Const(0, 96))),
            core.clist_rd_data.eq(mem.clist.rdata),
            core.dmem_rd_data.eq(Mux(ports.read_valid, ports.read_data,
                                    Mux(setup.read_valid, setup.read_data, mem.data.rdata))),
            core.dmem_rd_valid.eq(ports.read_valid | setup.read_valid |
                                  (mem.data.rvalid & ~mem.data.rerror)),
            core.dmem_write_granted.eq(
                (mem.data.write & mem.data.ready & ~mem.data.error &
                 mem.commit & (mem.commit_source == 2)) |
                (active & core.device_write_accepted & selected &
                 ~ports.write_fault & ~setup.write_fault)),
            core.fault_evidence_captured.eq(core.fault_evidence_ready),
            core.fault_memory_safe.eq(active & mem.cpu_enabled & ~mem.maintenance),
        ]
        return m
