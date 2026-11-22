from amaranth import *
from amaranth.lib.data import View

from .hw_types import *
from .layouts import GT_LAYOUT, CAP_REG_LAYOUT, WORD2_LAYOUT, LUMP_HEADER_LAYOUT
from .integrity32 import integrity32_amaranth
from .ns_gate import ChurchNSGate


class ChurchMSave(Elaboratable):
    def __init__(self, enable_seal_check=None, *, resident_word_locations=False,
                 capacity_words=16384, namespace_v2=False):
        self.enable_seal_check = enable_seal_check if enable_seal_check is not None else ENABLE_SEAL_CHECK
        self.resident_word_locations = resident_word_locations
        self.capacity_words = capacity_words
        if namespace_v2 and not resident_word_locations:
            raise ValueError("V2 SAVE requires resident word locations")
        self.namespace_v2 = namespace_v2
        if resident_word_locations and not self.enable_seal_check:
            raise ValueError("guarded SAVE requires descriptor seal validation")

        self.sub_start = Signal()
        self.sub_dst_cap = Signal(CAP_REG_LAYOUT)
        self.sub_src_gt = Signal(32)
        self.sub_index = Signal(32)
        # Compatibility input: isolated-register access is authorized by the
        # wrapper. Source GT bits are values, never Namespace admission inputs.
        self.sub_src_m_elevated = Signal()
        self.sub_dst_m_elevated = Signal()
        self.sub_tuple = Signal()
        self.sub_thread = Signal(CAP_REG_LAYOUT)
        # The generic mSave primitive does not know which CR supplied the
        # destination capability. ChurchSave asserts this only for CR6.
        self.sub_immutable_row0 = Signal()
        self.sub_busy = Signal()
        self.sub_done = Signal()
        self.sub_fault = Signal()
        self.sub_fault_type = Signal(5)

        self.mem_wr_addr = Signal(32)
        self.mem_wr_data = Signal(32)
        self.mem_wr_en = Signal()
        self.mem_wr_done = Signal()

        self.mem_rd_addr = Signal(32)
        self.mem_rd_en = Signal()
        self.mem_rd_data = Signal(32)
        self.mem_rd_valid = Signal()

        self.cr15_namespace = Signal(CAP_REG_LAYOUT)

    def elaborate(self, platform):
        m = Module()

        dst_cap_reg = Signal(CAP_REG_LAYOUT)
        src_gt_reg = Signal(32)
        index_reg = Signal(32)
        immutable_row0_reg = Signal()
        dst_m_elevated_reg = Signal()
        tuple_reg = Signal()
        thread_reg = Signal(CAP_REG_LAYOUT)
        thread_view = View(CAP_REG_LAYOUT, thread_reg)
        thread_w2 = View(WORD2_LAYOUT, thread_view.word2_w2)
        namespace_reg = Signal(CAP_REG_LAYOUT)
        header_reg = Signal(32)
        home_address = Signal(32)
        header = View(LUMP_HEADER_LAYOUT, header_reg)
        fault_type_reg = Signal(5)

        dst_view = View(CAP_REG_LAYOUT, dst_cap_reg)
        dst_gt = View(GT_LAYOUT, dst_view.word0_gt)
        dst_w2 = View(WORD2_LAYOUT, dst_view.word2_w2)

        ns_view = View(CAP_REG_LAYOUT, namespace_reg)

        dst_has_s_perm = dst_gt.dom & dst_gt.perm[1]   # Church dom=1, perm[1]=S

        ns_ns_w2 = View(WORD2_LAYOUT, ns_view.word2_w2)
        ns_entry_addr = Signal(32)
        m.d.comb += ns_entry_addr.eq(ns_view.word1_location + (dst_gt.slot_id << 4))
        ns_entry_end = Signal(33)
        m.d.comb += ns_entry_end.eq(
            ns_view.word1_location + (dst_gt.slot_id << 4) + 15)

        ns_location_reg = Signal(32)
        object_base = Signal(32)
        m.d.comb += object_base.eq(
            (ns_location_reg << 2) if self.resident_word_locations else ns_location_reg)
        ns_w1_reg = Signal(32)
        ns_w1_view = View(WORD2_LAYOUT, ns_w1_reg)

        if self.namespace_v2:
            m.submodules.ns_gate = ns_gate = ChurchNSGate(
                enable_seal_check=self.enable_seal_check, namespace_v2=True,
                capacity_words=self.capacity_words)
            m.d.comb += [
                ns_gate.gt_word0.eq(dst_view.word0_gt),
                ns_gate.cr15_namespace.eq(namespace_reg),
                ns_gate.mem_rd_data.eq(self.mem_rd_data),
                ns_gate.mem_rd_valid.eq(self.mem_rd_valid),
            ]

        if self.enable_seal_check:
            ns_integrity_reg = Signal(32)

            gt_seq_match = Signal()
            m.d.comb += gt_seq_match.eq(dst_gt.gt_seq == ns_w1_view.gt_seq)

            computed_integrity = Signal(32)
            integrity32_amaranth(m, ns_location_reg, ns_w1_reg, computed_integrity)

            seal_ok = Signal()
            m.d.comb += seal_ok.eq(computed_integrity == ns_integrity_reg)

        with m.FSM(name="msave") as fsm:
            with m.State("IDLE"):
                with m.If(self.sub_start):
                    m.d.sync += [
                        dst_cap_reg.eq(self.sub_dst_cap),
                        src_gt_reg.eq(self.sub_src_gt),
                        index_reg.eq(self.sub_index),
                        immutable_row0_reg.eq(self.sub_immutable_row0),
                        dst_m_elevated_reg.eq(self.sub_dst_m_elevated),
                        tuple_reg.eq(self.sub_tuple & self.sub_dst_m_elevated),
                        thread_reg.eq(self.sub_thread),
                        namespace_reg.eq(self.cr15_namespace),
                        fault_type_reg.eq(FaultType.NONE),
                    ]
                    m.next = "CHECK_IMMUTABLE_ROW"

            # Row 0 of every c-list is the resident identity credential. This
            # guard must
            # run before permissions, Namespace reads, or write-address
            # generation: no valid SAVE operand may replace identity and no
            # invalid operand may turn the violation into a BIND/PERM fault.
            with m.State("CHECK_IMMUTABLE_ROW"):
                with m.If((index_reg == 0) & ~tuple_reg):
                    m.d.sync += fault_type_reg.eq(FaultType.IMMUTABLE_SELF_CAP)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "CHECK_BIND"

            with m.State("CHECK_BIND"):
                with m.If(dst_gt.gt_type != GT_TYPE_INFORM):
                    m.d.sync += fault_type_reg.eq(
                        Mux(dst_gt.gt_type == 0, FaultType.NULL_CAP, FaultType.OUTFORM_UNAUTH))
                    m.next = "FAULT"
                with m.Elif(dst_gt.dom & dst_gt.perm[2] & (dst_gt.perm[0] | dst_gt.perm[1])):
                    m.d.sync += fault_type_reg.eq(FaultType.DOMAIN_PURITY)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "CHECK_S"

            with m.State("CHECK_S"):
                with m.If(~dst_has_s_perm & ~dst_m_elevated_reg):
                    m.d.sync += fault_type_reg.eq(FaultType.PERM_S)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "CHECK_F"

            with m.State("CHECK_F"):
                # Source M never grants a Far-destination override.
                with m.If(dst_w2.f_flag):
                    m.d.sync += fault_type_reg.eq(FaultType.F_BIT)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "CHECK_BOUNDS"

            with m.State("CHECK_BOUNDS"):
                    m.next = "CHECK_DEST_BOUND"

            with m.State("CHECK_DEST_BOUND"):
                with m.If((((dst_gt.slot_id << 2) + 3) > ns_ns_w2.limit_offset) |
                          ns_entry_end[32]):
                    m.d.sync += fault_type_reg.eq(FaultType.BOUNDS)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "START_V2_GATE" if self.namespace_v2 else "FETCH_NS_LOC"

            if self.namespace_v2:
                with m.State("START_V2_GATE"):
                    m.d.comb += ns_gate.ns_gate_start.eq(1)
                    m.next = "WAIT_V2_GATE"
                with m.State("WAIT_V2_GATE"):
                    with m.If(ns_gate.ns_gate_fault):
                        m.d.sync += fault_type_reg.eq(ns_gate.ns_gate_fault_type)
                        m.next = "FAULT"
                    with m.Elif(ns_gate.ns_gate_done):
                        m.d.sync += [
                            ns_location_reg.eq(ns_gate.raw_base),
                            ns_w1_reg.eq(ns_gate.raw_w2),
                        ]
                        m.next = "CHECK_DESTINATION"

            with m.State("FETCH_NS_LOC"):
                m.d.comb += [
                    self.mem_rd_addr.eq(ns_entry_addr),
                    self.mem_rd_en.eq(1),
                ]
                with m.If(self.mem_rd_valid):
                    m.d.sync += ns_location_reg.eq(self.mem_rd_data)
                    m.next = "DRAIN_NS_LOC"

            with m.State("DRAIN_NS_LOC"):
                with m.If(~self.mem_rd_valid):
                    m.next = "FETCH_NS_W1"

            with m.State("FETCH_NS_W1"):
                m.d.comb += [
                    self.mem_rd_addr.eq(ns_entry_addr + 4),
                    self.mem_rd_en.eq(1),
                ]
                with m.If(self.mem_rd_valid):
                    m.d.sync += ns_w1_reg.eq(self.mem_rd_data)
                    m.next = "DRAIN_NS_W1"

            with m.State("DRAIN_NS_W1"):
                with m.If(~self.mem_rd_valid):
                    if self.enable_seal_check:
                        m.next = "FETCH_NS_INTEGRITY"
                    else:
                        m.next = "CHECK_DESTINATION"

            if self.enable_seal_check:
                with m.State("FETCH_NS_INTEGRITY"):
                    m.d.comb += [
                        self.mem_rd_addr.eq(ns_entry_addr + 8),
                        self.mem_rd_en.eq(1),
                    ]
                    with m.If(self.mem_rd_valid):
                        m.d.sync += ns_integrity_reg.eq(self.mem_rd_data)
                        m.next = "CHECK_VERSION"

                with m.State("CHECK_VERSION"):
                    with m.If(~gt_seq_match):
                        m.d.sync += fault_type_reg.eq(FaultType.VERSION)
                        m.next = "FAULT"
                    with m.Elif(~seal_ok):
                        m.d.sync += fault_type_reg.eq(FaultType.SEAL)
                        m.next = "FAULT"
                    with m.Else():
                        m.next = "CHECK_DESTINATION"

            with m.State("CHECK_DESTINATION"):
                with m.If((dst_gt.gt_seq != ns_w1_view.gt_seq) |
                          (dst_w2.gt_seq != dst_gt.gt_seq)):
                    m.d.sync += fault_type_reg.eq(FaultType.VERSION)
                    m.next = "FAULT"
                with m.Elif(ns_w1_view.f_flag):
                    m.d.sync += fault_type_reg.eq(FaultType.F_BIT)
                    m.next = "FAULT"
                with m.Elif(
                    ((ns_location_reg + ns_w1_view.limit_offset >= self.capacity_words)
                     if self.resident_word_locations else (ns_location_reg[:2] != 0))):
                    m.d.sync += fault_type_reg.eq(FaultType.BOUNDS)
                    m.next = "FAULT"
                with m.Else():
                    m.next = "FETCH_HEADER"

            with m.State("FETCH_HEADER"):
                m.d.comb += [self.mem_rd_addr.eq(object_base), self.mem_rd_en.eq(1)]
                with m.If(self.mem_rd_valid):
                    m.d.sync += header_reg.eq(self.mem_rd_data)
                    m.next = "CHECK_HOME"

            with m.State("CHECK_HOME"):
                words = Signal(32)
                home_base = Signal(33)
                end = Signal(33)
                address = Signal(33)
                m.d.comb += [
                    words.eq(Const(64, 32) << header.n_minus_6),
                    home_base.eq(object_base + ((words - header.cc) << 2)),
                    end.eq(object_base + (words << 2) - 1),
                    address.eq(home_base + (index_reg << 2)),
                ]
                allocation_invalid = words - 1 != ns_w1_view.limit_offset
                if self.namespace_v2:
                    allocation_invalid = (
                        (allocation_invalid &
                         (words - header.cc - 1 != ns_w1_view.limit_offset)) |
                        (end >= self.capacity_words * 4))
                with m.If(tuple_reg):
                    # Only SR.GTWork, the first reserved heap word. Verify the
                    # canonical Thread view; this is not general row-0 bypass.
                    heap_words = Signal(32)
                    heap_base = Signal(33)
                    m.d.comb += [
                        heap_words.eq(words - header.cw - 12 - 18),
                        heap_base.eq(object_base + 18 * 4),
                    ]
                    with m.If(
                        (index_reg != 0) | (header.magic != 31) |
                        (header.typ != 2) | (header.cc != 12) |
                        (header.n_minus_6 > 8) |
                        (header.cw + 12 + 18 >= words) |
                        (words - 1 != ns_w1_view.limit_offset) |
                        (thread_view.word0_gt.gt_type != GT_TYPE_INFORM) |
                        (thread_view.word0_gt.slot_id != dst_gt.slot_id) |
                        (thread_view.word0_gt.gt_seq != dst_gt.gt_seq) |
                        (thread_w2.gt_seq != dst_gt.gt_seq) |
                        (thread_w2.limit_offset != ns_w1_view.limit_offset) |
                        thread_w2.f_flag |
                        (thread_view.word1_location != object_base) |
                        (dst_view.word1_location != heap_base) |
                        (dst_w2.limit_offset != heap_words - 1) |
                        heap_base[32] | end[32]
                    ):
                        m.d.sync += fault_type_reg.eq(FaultType.BOUNDS)
                        m.next = "FAULT"
                    with m.Else():
                        m.d.sync += home_address.eq(heap_base)
                        m.next = "WRITE_GT"
                with m.Elif((header.magic != 31) | (header.typ == 3) | (header.n_minus_6 > 8) |
                          (header.cc == 0) | (header.cw + header.cc + 1 > words) |
                          allocation_invalid |
                          (index_reg >= header.cc) | end[32] | address[32]):
                    m.d.sync += fault_type_reg.eq(FaultType.BOUNDS)
                    m.next = "FAULT"
                with m.Elif(Mux(immutable_row0_reg,
                        (dst_view.word1_location != home_base) | (dst_w2.limit_offset != header.cc - 1),
                        (dst_view.word1_location != object_base) |
                        (dst_w2.limit_offset != ns_w1_view.limit_offset))):
                    m.d.sync += fault_type_reg.eq(FaultType.BOUNDS)
                    m.next = "FAULT"
                with m.Else():
                    m.d.sync += home_address.eq(address)
                    m.next = "WRITE_GT"

            with m.State("WRITE_GT"):
                m.d.comb += [
                    self.mem_wr_en.eq(1),
                    self.mem_wr_addr.eq(home_address),
                    self.mem_wr_data.eq(src_gt_reg & 0x7fffffff),
                ]
                with m.If(self.mem_wr_done):
                    m.next = "COMPLETE"

            with m.State("COMPLETE"):
                m.next = "IDLE"

            with m.State("FAULT"):
                m.next = "IDLE"

        if self.namespace_v2:
            with m.If(ns_gate.ns_gate_busy):
                m.d.comb += [
                    self.mem_rd_addr.eq(ns_gate.mem_addr),
                    self.mem_rd_en.eq(ns_gate.mem_rd_en),
                ]

        m.d.comb += [
            self.sub_busy.eq(~fsm.ongoing("IDLE")),
            self.sub_done.eq(fsm.ongoing("COMPLETE")),
            self.sub_fault.eq(fsm.ongoing("FAULT")),
            self.sub_fault_type.eq(fault_type_reg),
        ]

        return m
