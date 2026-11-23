"""Isolated maintained-core connection; no vendor/board or live-image operations.

This stage exercises RAM and trusted Boot with exact disposable fixtures.
MMIO/peripheral and watchdog/service integration are not silently stubbed.
Attached peripherals reject unsupported operations through architectural
memory faults. Missing MMIO owners or unexpected bus collisions remain explicit
assertions and exported stop conditions, never successful zero-result operations.
"""
from amaranth import (Assert, Cat, ClockDomain, ClockSignal, Const, DomainRenamer,
                      Elaboratable, Module, Mux, ResetInserter, ResetSignal, Signal)
from hardware.core import ChurchCore
from hardware.runtime_receiver_context import RuntimeReceiverContext
from hardware.boot_rom import BootRom
from hardware.wukong_top import _WUKONG_ROM, _WUKONG_BOOT_WINDOW_BYTES
from hardware.reset_marker import RESET_MARKER_WORD
from hardware.fault_entry import FaultBootBinding
from .candidate_admission import CandidateAdmission
from .candidate_memory import ALLOCATION_BYTES
from .candidate_qualified_delivery import QualifiedDelivery
from .candidate_service import CandidateService


class CandidateCoreBridge(Elaboratable):
    """Connect checked RAM to fixed Boot or an opt-in runtime metadata binding.

    Runtime metadata is owned/admitted upstream while held. Releasing held
    only releases reset; start is the separate authorized START operation.
    This bridge does not authenticate, receive or certify an installed image.
    """
    def __init__(self, memory, binding=None, service=None, *,
                 m_control_recipients=None, runtime_metadata=None,
                 execution_clock_enabled=True, runtime_namespace_v2=False,
                 peripherals=None):
        if service is not None and peripherals is not None:
            raise ValueError("Select one MMIO owner, not service and peripherals together")
        runtime = runtime_metadata is not None
        if runtime and (binding is not None or service is not None or
                        m_control_recipients is not None):
            raise ValueError("Runtime bridge excludes fixed image/service configuration")
        if not runtime and (binding is None or binding.memory_bytes != ALLOCATION_BYTES):
            raise ValueError("Candidate requires explicit 128 KiB Boot binding")
        self.memory, self.binding = memory, binding
        self.runtime_metadata = runtime_metadata
        self.service = service
        self.peripherals = peripherals
        self.receiver = None  # Optional protected Genesis four-register owner.
        if runtime:
            self.core = ChurchCore(
                runtime_boot=True, runtime_fault_recovery=True,
                runtime_namespace_v2=runtime_namespace_v2,
                checked_memory=True, memory_bytes=ALLOCATION_BYTES,
                runtime_m_control=True)
        else:
            self.core = ChurchCore(expected_boot_guard=binding.boot_guard,
                              fault_boot_binding=binding,
                              checked_memory=True, memory_bytes=ALLOCATION_BYTES,
                              m_control_recipients=m_control_recipients)
        self.held = Signal(init=1)
        # Candidate test harnesses may pause the held execution core during
        # slow image receipt; normal runs keep the clock enabled.
        self.execution_clock_enabled = Signal(init=execution_clock_enabled)
        self.start = Signal()
        self.protocol_error = Signal()
        self.unsupported_mmio = Signal()
        self.runtime_m_control_authorized = Signal()

    def elaborate(self, platform):
        m = Module()
        m.domains += ClockDomain("candidate_execution")
        m.d.comb += [ClockSignal("candidate_execution").eq(
                         ClockSignal("sync") & self.execution_clock_enabled),
                     ResetSignal("candidate_execution").eq(self.held)]
        core, mem = self.core, self.memory
        m.submodules.core = DomainRenamer("candidate_execution")(core)
        rom_words = list(_WUKONG_ROM)
        rom_words[1] = RESET_MARKER_WORD
        m.submodules.rom = rom = BootRom(rom_words)
        boot_sent = Signal()
        previous = Signal(32, init=0xffffffff)
        rom_selected = Signal()
        active = ~self.held & ~core.fault_catastrophic
        if self.runtime_metadata is not None:
            metadata = self.runtime_metadata
            m.d.comb += [
                core.runtime_boot_start.eq(active & self.start),
                core.runtime_boot_binding_valid.eq(metadata.valid),
                core.runtime_boot_namespace.eq(metadata.bound_namespace),
                core.runtime_boot_thread.eq(metadata.bound_thread),
                core.runtime_boot_binding_epoch.eq(metadata.bound_epoch),
                core.runtime_boot_image_epoch.eq(metadata.image_epoch),
                *[core.runtime_boot_binding_words[i].eq(metadata.bound_words[i])
                  for i in range(9)],
            ]
        rom_address = core.imem_addr < _WUKONG_BOOT_WINDOW_BYTES
        m.d.candidate_execution += [
            boot_sent.eq(1), previous.eq(core.imem_addr), rom_selected.eq(rom_address)]
        m.d.comb += [
            core.boot_start.eq(
                active & ~boot_sent if self.runtime_metadata is None else 0),
            core.halt_req.eq(self.held),
            core.defer_fault_reset.eq(1),
            core.runtime_m_control_authorized.eq(
                self.runtime_m_control_authorized),
            rom.addr.eq(core.imem_addr[2:12]),
            mem.fetch.address.eq(core.imem_addr),
            mem.fetch.read.eq(active & ~rom_address),
            core.imem_data.eq(Mux(rom_selected, rom.data, mem.fetch.rdata)),
            core.imem_from_reset_rom.eq(rom_selected),
            core.imem_fetch_address.eq(previous),
            core.imem_valid.eq(active & ~core.fault_entry_active & (previous == core.imem_addr) &
                (core.imem_addr[:2] == 0) &
                (rom_selected | (mem.fetch.rvalid & ~mem.fetch.rerror))),
        ]
        requests, rejected = [], []
        mmio_address = core.dmem_addr[30:32] == 1
        for p, address, read, write, data in (
                (mem.ns, core.ns_addr, core.ns_rd_en, core.ns_wr_en, core.ns_wr_data[:32]),
                (mem.clist, core.clist_addr, core.clist_rd_en, core.clist_wr_en, core.clist_wr_data),
                (mem.data, core.dmem_addr, core.dmem_rd_en, core.dmem_wr_en, core.dmem_wr_data)):
            ram = ~mmio_address if p is mem.data else Const(1)
            m.d.comb += [p.address.eq(address), p.read.eq(active & read & ram),
                          p.write.eq(active & write & ram), p.wdata.eq(data)]
            requests.append((read | write) & active)
            rejected.append(p.ready & p.error)
        mmio = mmio_address & requests[2]
        service_read, service_valid, service_grant, service_error = (
            Signal(32), Signal(), Signal(), Signal())
        receiver = self.receiver
        receiver_address = Const(0)
        if receiver is not None:
            from hardware.genesis_receiver import DATA, TRANSACTION
            m.submodules.receiver = ResetInserter(self.held)(receiver)
            receiver_address = ((core.dmem_addr >= DATA) &
                                (core.dmem_addr <= TRANSACTION))
            m.d.comb += [
                receiver.enabled.eq(active & ~core.fault_entry_active &
                                    mem.cpu_enabled & ~mem.maintenance),
                core.device_read_fault.eq(receiver.read_fault),
                core.device_write_fault.eq(receiver.write_fault),
            ]
        if self.service is not None:
            m.submodules.service = svc = self.service
            p = svc.bus
            m.d.comb += [
                svc.enabled.eq(active & ~core.fault_entry_active &
                               self.memory.cpu_enabled & ~self.memory.maintenance),
                svc.namespace.eq(Cat(*core.debug_cr_words[15][:3])),
                svc.thread.eq(core.debug_cr_words[12][0]),
                svc.execution.eq(core.debug_cr_words[14][0]),
                svc.report_start.eq(core.retire_valid & ~core.retire_fault_valid &
                                    (core.retire_instr[27:32] == 5)),
                p.address.eq(core.dmem_addr), p.wdata.eq(core.device_write_data),
                p.read.eq(mmio & core.dmem_rd_en & ~receiver_address),
                p.write.eq(mmio & core.dmem_wr_en & core.device_write_request &
                           ~receiver_address),
                service_read.eq(p.rdata), service_valid.eq(p.rvalid & ~p.rerror),
                service_grant.eq(p.ready & p.write & ~p.error),
                service_error.eq((p.ready & p.error) |
                    (mmio & core.dmem_wr_en & ~core.device_write_request)),
            ]
            m.d.sync += svc.delivery.fault.eq(
                active & core.fault_valid & ~core.fault_entry_active)
            with m.If(active & core.fault_valid & ~core.fault_entry_active):
                m.d.sync += [
                    svc.delivery.fault_namespace.eq(Cat(*core.debug_cr_words[15][:3])),
                    svc.delivery.fault_thread.eq(core.debug_cr_words[12][0]),
                ]
        elif self.peripherals is not None:
            m.submodules.peripherals = devices = self.peripherals
            p = devices.bus
            m.d.comb += [
                devices.enabled.eq(active & ~core.fault_entry_active &
                                   mem.cpu_enabled & ~mem.maintenance),
                devices.reset.eq(self.held),
                p.address.eq(core.dmem_addr), p.wdata.eq(core.device_write_data),
                p.read.eq(mmio & core.dmem_rd_en & ~receiver_address),
                p.write.eq(mmio & core.dmem_wr_en & core.device_write_request &
                           ~receiver_address),
                service_read.eq(Mux(receiver.read_valid, receiver.read_data, p.rdata)
                                if receiver is not None else p.rdata),
                service_valid.eq((p.rvalid & ~p.rerror) |
                                 (receiver.read_valid if receiver is not None else 0)),
                service_grant.eq((p.ready & p.write & ~p.error) |
                    ((active & core.device_write_accepted & receiver.selected &
                      ~receiver.write_fault) if receiver is not None else 0)),
                service_error.eq((p.ready & p.error) | (p.rvalid & p.rerror) |
                    (mmio & ~receiver_address & ~p.ready) |
                    (mmio & core.dmem_wr_en & ~core.device_write_request)),
            ]
        m.d.comb += [
            self.unsupported_mmio.eq(
                mmio if self.service is None and self.peripherals is None else 0),
            self.protocol_error.eq(
                (requests[0] & ~mem.ns.ready) |
                (requests[1] & ~mem.clist.ready) |
                 (requests[2] & ~mmio & ~mem.data.ready)),
            core.memory_reject.eq(active & ~core.fault_entry_active &
                (service_error | self.unsupported_mmio | (~mmio &
                (rejected[0] | rejected[1] | rejected[2] |
                  mem.fetch.error | (rom_address & (core.imem_addr[:2] != 0)))))),
            core.ns_rd_data.eq(Cat(mem.ns.rdata, Const(0, 96))),
            core.clist_rd_data.eq(mem.clist.rdata),
            core.dmem_rd_data.eq(Mux(service_valid, service_read, mem.data.rdata)),
            core.dmem_rd_valid.eq(service_valid | (mem.data.rvalid & ~mem.data.rerror)),
            core.dmem_write_granted.eq(service_grant | (mem.data.write & mem.data.ready & ~mem.data.error &
                                       mem.commit & (mem.commit_source == 2))),
            # Evidence is already directly stashed by the core. No external
            # diagnostic receiver is allowed to keep the local recovery held.
            core.fault_evidence_captured.eq(core.fault_evidence_ready),
        ]
        # Acceptance is sampled at the commit edge, not during combinational
        # delta settling after reset/owner changes.
        m.d.sync += [Assert(~self.unsupported_mmio), Assert(~self.protocol_error)]
        # This fabric has no posted writes: accepted writes commit at the
        # edge, before the next recovery phase. Do not invent a pending-write
        # cycle after that edge: it would falsely revoke ownership while
        # FaultStash verifies its own just-completed store.
        # Ownership is independent of the requests that FaultEntry gates with
        # this signal. In this fabric maintenance excludes CPU service, CPU
        # stores precede the staging receiver, and no writes are posted.
        # FaultEntry's core mux owns the CPU lanes during stashing. Individual
        # denied operations still fail via the real grant/response interface.
        # Runtime cancellation can raise catastrophic combinationally when
        # safe drops. Do not feed that output back into its custody input.
        m.d.comb += core.fault_memory_safe.eq(
            (active if self.runtime_metadata is None else ~self.held) &
            mem.cpu_enabled & ~mem.maintenance)
        return m


class CandidateCoreTop(Elaboratable):
    """CSI3 admission + checked RAM + core, with fixed trusted foundational words.

The prepared image derives the binding; compatible later images may change
other contents. Actual received Boot descriptors/header must still match.
This does not authenticate the image sender or bypass normal guarded boot.
"""
    def __init__(self, words, binding, *, clock_hz=25_000_000,
                 delivery_records=None, execution_clock_enabled=True):
        checked = FaultBootBinding.from_image(
            words, namespace=binding.namespace, thread_gt=binding.thread & 0xffffffff,
            image_sha256=binding.image_sha256, resident_words=binding.resident_words,
            boot_guard=binding.boot_guard, memory_bytes=ALLOCATION_BYTES)
        if checked != binding:
            raise ValueError("Unverified trusted Boot binding")
        self.admission = CandidateAdmission(clock_hz=clock_hz, trusted_words=binding.checks)
        self.delivery = (QualifiedDelivery(self.admission.runtime_memory,
                         delivery_records, clock_hz=clock_hz)
                         if delivery_records is not None else None)
        self.service = CandidateService(self.delivery) if self.delivery is not None else None
        self.bridge = CandidateCoreBridge(
            self.admission.memory, binding, self.service,
            execution_clock_enabled=execution_clock_enabled)
        self.core = self.bridge.core

    def elaborate(self, platform):
        m = Module()
        m.submodules.admission = self.admission
        m.submodules.bridge = self.bridge
        m.d.comb += self.bridge.held.eq(self.admission.control.execution_reset)
        if self.delivery is not None:
            m.submodules.delivery = d = self.delivery
            m.d.comb += [d.enabled.eq(self.admission.runtime_allowed),
                         d.epoch.eq(self.admission.admitted_epoch)]
        return m


class CandidateRuntimeCoreTop(Elaboratable):
    """Received-image admission and core with no constructor-bound application.

    Trusted controller metadata enters admission before BEGIN. The existing
    transport supplies its maintenance precondition; sender authentication and
    Optional Genesis direct reception uses admitted native SYSTEM/SR context;
    historical staged/static-table services remain outside this composition.
    """
    def __init__(self, *, clock_hz=25_000_000, boot_metadata_frame=False,
                 peripherals=None, direct_receiver=False):
        self.admission = CandidateAdmission(
            clock_hz=clock_hz, runtime_binding=True,
            boot_metadata_frame=boot_metadata_frame,
            runtime_when_running=direct_receiver)
        self.bridge = CandidateCoreBridge(
            self.admission.memory, runtime_metadata=self.admission.metadata,
            runtime_namespace_v2=boot_metadata_frame, peripherals=peripherals)
        self.core = self.bridge.core
        self.receiver_origin = RuntimeReceiverContext(memory_bytes=ALLOCATION_BYTES)
        self.direct = None
        if direct_receiver:
            if not boot_metadata_frame or peripherals is None:
                raise ValueError("Genesis direct receiver requires admitted roles and peripheral routing")
            from hardware.genesis_receiver import GenesisReceiver
            from .candidate_direct_memory import CandidateDirectMemory
            self.direct = CandidateDirectMemory(
                self.admission.memory, pool_base=0, pool_words=ALLOCATION_BYTES // 4,
                inspection_port=self.admission.runtime_memory.inspect)
            self.bridge.receiver = GenesisReceiver(
                self.core, self.direct.ingress.receiver, self.receiver_origin)
        self.start_pending = Signal()
        self.start_epoch = Signal(32)

    def elaborate(self, platform):
        m = Module()
        m.submodules.admission = admission = self.admission
        m.submodules.bridge = bridge = self.bridge
        m.submodules.receiver_origin = origin = self.receiver_origin
        ctl, metadata = admission.control, admission.metadata
        if self.direct is not None:
            m.submodules.direct = ResetInserter(ctl.execution_reset)(self.direct)
            window = self.direct.ingress.receiver.window
            m.d.comb += [
                admission.runtime_memory.receiver_enabled.eq(window.owned | window.start),
                # The admitted Namespace identifies the trusted SYSTEM, not
                # the allocator's physical pool. Independent LUMPs may occupy
                # RAM outside either Namespace. Software must establish the
                # reservation before setup; hardware retains RAM/custody bounds.
                self.bridge.receiver.setup.minimum_base.eq(0),
                self.bridge.receiver.setup.maximum_end.eq(ALLOCATION_BYTES),
            ]
        binding_live = (
            metadata.valid & (metadata.bound_epoch == ctl.epoch) &
            (admission.admitted_epoch == ctl.epoch) &
            ~ctl.begin_accepted & ~ctl.abort)
        m.d.comb += [
            bridge.held.eq(ctl.execution_reset | ~binding_live),
            bridge.start.eq(
                self.start_pending & ~bridge.held & binding_live &
                (self.start_epoch == ctl.epoch)),
            origin.load.eq((ctl.state == ctl.READY) & metadata.valid &
                           ~metadata.fault & ~origin.configured),
            origin.held.eq(bridge.held),
            origin.custody_active.eq(
                self.direct.ingress.receiver.window.owned if self.direct is not None else 0),
            origin.image_valid.eq(
                (ctl.state == ctl.READY) | (ctl.state == ctl.RUNNING)),
            origin.image_epoch.eq(ctl.epoch),
            origin.binding_identity.eq(metadata.bound_namespace_identity),
            origin.binding_namespace.eq(metadata.bound_namespace),
            origin.binding_system.eq(metadata.bound_system),
            origin.binding_sr.eq(metadata.bound_sr),
            origin.namespace_view.eq(self.core.receiver_namespace_view),
            origin.code_view.eq(self.core.receiver_code_view),
            origin.thread_view.eq(self.core.receiver_thread_view),
            bridge.runtime_m_control_authorized.eq(
                origin.valid & (origin.is_system | origin.is_sr)),
        ]
        # START is accepted before the execution-domain reset is released.
        # Keep precisely that accepted epoch for the following core edge.
        # This register lives outside the core domain that held resets.
        with m.If(~binding_live):
            m.d.sync += [self.start_pending.eq(0), self.start_epoch.eq(0)]
        with m.Elif(ctl.start_accepted):
            m.d.sync += [self.start_pending.eq(1), self.start_epoch.eq(ctl.epoch)]
        with m.Else():
            m.d.sync += self.start_pending.eq(0)
        return m
