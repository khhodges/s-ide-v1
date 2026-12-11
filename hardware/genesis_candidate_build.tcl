# Explicit Genesis engineering candidate. Run only after synthesis approval.
# No device connection, programming, flash image or physical operation.
if {[llength $argv]} {error "Genesis build accepts no overrides"}
cd [file dirname [file normalize [info script]]]
puts [exec python3 verify.py]
source guarded_25mhz_clock_checks.tcl
if {[file exists work] || [file exists candidate-EXPERIMENTAL.bit]} {
    error "Refusing to overwrite candidate output; use a fresh verified bundle"
}
set_param general.maxThreads 2
create_project genesis_candidate work -part xc7a100tfgg676-2
add_files -norecurse church_wukong_xc7a100t.v
# Amaranth/Yosys retains immediate assertions. Parse their real language;
# never remove assertions or change the frozen RTL to bypass elaboration.
set_property file_type SystemVerilog [get_files church_wukong_xc7a100t.v]
# All four are required. Never silently fall back to the historical port set.
foreach constraint {wukong_xc7a100t.xdc genesis_wukong_v3_sd_candidate.xdc genesis_wukong_v3_eth_candidate.xdc genesis_wukong_v3_hdmi_proposal.xdc} {
    add_files -fileset constrs_1 -norecurse $constraint
    set_property is_enabled true [get_files $constraint]
}
set_property top church_wukong_xc7a100t [current_fileset]
update_compile_order -fileset sources_1

proc assert_genesis_io {} {
    set pins [dict create clk M21 rst_n M6 led0 G21 led1 G20 uart_tx_pin E3 uart_rx_pin F3 \
        sd_clk L4 sd_mosi J8 sd_miso M5 sd_cs_n J6 sd_card_detect_n N6 \
        eth_txd0 R2 eth_txd1 P1 eth_txd2 N2 eth_txd3 N1 eth_txd4 M1 eth_txd5 L2 eth_txd6 K2 eth_txd7 K1 \
        eth_tx_en T2 eth_tx_er J1 eth_gtx_clk U1 eth_txclk M2 \
        eth_rxd0 M4 eth_rxd1 N3 eth_rxd2 N4 eth_rxd3 P3 eth_rxd4 R3 eth_rxd5 T3 eth_rxd6 T4 eth_rxd7 T5 \
        eth_rx_dv L3 eth_rx_er U5 eth_rxclk P4 eth_col U4 eth_crs U2 \
        eth_mdc H2 eth_mdio H1 eth_rst_n R1 \
        hdmi_clk_p D4 hdmi_clk_n C4 hdmi_d0_p E1 hdmi_d0_n D1 \
        hdmi_d1_p F2 hdmi_d1_n E2 hdmi_d2_p G2 hdmi_d2_n G1 \
        hdmi_scl B2 hdmi_sda A2 hdmi_hpd A3 hdmi_cec B1]
    if {[lsort [get_property NAME [get_ports -quiet *]]] ne [lsort [dict keys $pins]]} {
        error "Unexpected Genesis physical ports"
    }
    dict for {name pin} $pins {
        set port [get_ports $name]
        set standard LVCMOS33
        if {$name in {hdmi_clk_p hdmi_clk_n hdmi_d0_p hdmi_d0_n \
                      hdmi_d1_p hdmi_d1_n hdmi_d2_p hdmi_d2_n}} {
            set standard TMDS_33
        }
        if {[get_property PACKAGE_PIN $port] ne $pin ||
            [get_property IOSTANDARD $port] ne $standard} {
            error "Incorrect Genesis pin/standard for $name"
        }
        set expected OUT
        if {$name in {clk rst_n uart_rx_pin sd_miso sd_card_detect_n eth_txclk \
            eth_rxd0 eth_rxd1 eth_rxd2 eth_rxd3 eth_rxd4 eth_rxd5 eth_rxd6 eth_rxd7 \
            eth_rx_dv eth_rx_er eth_rxclk eth_col eth_crs hdmi_hpd}} {set expected IN}
        if {$name in {eth_mdio hdmi_scl hdmi_sda hdmi_cec}} {set expected INOUT}
        if {[get_property DIRECTION $port] ne $expected} {error "Wrong direction for $name"}
    }
    foreach rule {NSTD-1 UCIO-1} {
        set_property SEVERITY Error [get_drc_checks $rule]
        if {![get_property IS_ENABLED [get_drc_checks $rule]] ||
            [get_property SEVERITY [get_drc_checks $rule]] ne "Error"} {
            error "Genesis requires enabled Error-severity $rule"
        }
    }
    assert_genesis_25mhz_and_eth_clocks
    assert_genesis_hdmi_resources
}
proc assert_genesis_hdmi_resources {} {
    set bram36 [get_cells -hier -quiet -filter {REF_NAME == RAMB36E1}]
    if {[llength $bram36] > 135} {
        error "Genesis HDMI candidate exceeds the 135 BRAM36 tile device limit"
    }
    set serializers [get_cells -hier -quiet -filter {REF_NAME == OSERDESE2}]
    if {[llength $serializers] != 8} {
        error "Genesis HDMI requires four OSERDESE2 master/slave channel pairs"
    }
    set differential_buffers [get_cells -hier -quiet -filter {REF_NAME == OBUFDS}]
    if {[llength $differential_buffers] != 4} {
        error "Genesis HDMI requires four TMDS OBUFDS output pairs"
    }
    foreach serializer $serializers {
        foreach {pin expected} {CLK 8.0 CLKDIV 40.0} {
            set clocks [get_clocks -quiet -of_objects [get_pins $serializer/$pin]]
            if {[llength $clocks] != 1} {
                error "HDMI OSERDESE2 $serializer/$pin has no unique clock"
            }
            set period [get_property PERIOD [lindex $clocks 0]]
            if {![string is double -strict $period] || $period != $expected} {
                error "HDMI OSERDESE2 $serializer/$pin expected $expected ns, got $period"
            }
        }
    }
}
proc completed {name} {
    if {[get_property PROGRESS [get_runs $name]] ne "100%"} {
        error "Genesis $name did not complete"
    }
}
puts "ENGINEERING CANDIDATE: SD I/O, HDMI physical monitor output and Ethernet link remain unqualified."
launch_runs synth_1 -jobs 2
wait_on_run synth_1
completed synth_1
open_run synth_1
assert_genesis_io
report_utilization -file synth-utilization.txt
close_design
launch_runs impl_1 -jobs 2
wait_on_run impl_1
completed impl_1
open_run impl_1
assert_genesis_io
report_utilization -file routed-utilization.txt
report_timing_summary -check_timing_verbose -report_unconstrained -file timing.txt
report_drc -file drc.txt
if {[llength [get_drc_violations -quiet -filter {SEVERITY == Error}]]} {
    error "Routed DRC errors; no bitstream written"
}
foreach metric {WNS WHS TPWS} {
    set value [get_property STATS.$metric [get_runs impl_1]]
    if {![regexp {^[+-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?$} $value]} {
        error "Missing/invalid timing metric $metric"
    }
    if {$value < 0} {error "Timing failed: $metric=$value; no bitstream written"}
}
write_checkpoint candidate-routed.dcp
write_bitstream candidate-EXPERIMENTAL.bit
puts "Candidate only; HDMI physical monitor output, SD I/O and Ethernet link remain unqualified."
