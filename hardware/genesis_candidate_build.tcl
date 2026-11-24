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
# Both are required. Never silently fall back to the historical port set.
foreach constraint {wukong_xc7a100t.xdc genesis_wukong_v3_sd_candidate.xdc} {
    add_files -fileset constrs_1 -norecurse $constraint
    set_property is_enabled true [get_files $constraint]
}
set_property top church_wukong_xc7a100t [current_fileset]
update_compile_order -fileset sources_1

proc assert_genesis_io {} {
    set pins [dict create clk M21 rst_n M6 led0 G21 led1 G20 uart_tx_pin E3 uart_rx_pin F3 \
        sd_clk L4 sd_mosi J8 sd_miso M5 sd_cs_n J6 sd_card_detect_n N6]
    if {[lsort [get_property NAME [get_ports -quiet *]]] ne [lsort [dict keys $pins]]} {
        error "Unexpected Genesis physical ports"
    }
    dict for {name pin} $pins {
        set port [get_ports $name]
        if {[get_property PACKAGE_PIN $port] ne $pin ||
            [get_property IOSTANDARD $port] ne "LVCMOS33"} {
            error "Incorrect Genesis pin/standard for $name"
        }
        set expected OUT
        if {$name in {clk rst_n uart_rx_pin sd_miso sd_card_detect_n}} {set expected IN}
        if {[get_property DIRECTION $port] ne $expected} {error "Wrong direction for $name"}
    }
    foreach rule {NSTD-1 UCIO-1} {
        set_property SEVERITY Error [get_drc_checks $rule]
        if {![get_property IS_ENABLED [get_drc_checks $rule]] ||
            [get_property SEVERITY [get_drc_checks $rule]] ne "Error"} {
            error "Genesis requires enabled Error-severity $rule"
        }
    }
    assert_25mhz_clocks
}
proc completed {name} {
    if {[get_property PROGRESS [get_runs $name]] ne "100%"} {
        error "Genesis $name did not complete"
    }
}
puts "ENGINEERING CANDIDATE: SD I/O timing and insertion polarity remain unqualified."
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
puts "Candidate only; timing reports do not qualify the unresolved external SD interface."
