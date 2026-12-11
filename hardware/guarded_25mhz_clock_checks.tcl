# Read-only checks on the synthesized/routed design. Never relax constraints.
proc require_clock_period {clocks expected label} {
    if {[llength $clocks] != 1} { error "$label: expected exactly one clock" }
    set actual [get_property PERIOD $clocks]
    if {![string is double -strict $actual] || $actual != $expected} {
        error "$label: expected $expected ns, got $actual"
    }
}
proc assert_25mhz_clocks {} {
    require_clock_period [get_clocks -quiet -of_objects [get_ports clk]] 20.0 "Board input"
    set mmcm [get_cells -hier -quiet -filter {REF_NAME =~ MMCME2*}]
    if {[llength $mmcm] != 1} {error "Expected exactly one MMCM"}
    foreach {property expected} {
        CLKIN1_PERIOD 20.0 DIVCLK_DIVIDE 1 CLKFBOUT_MULT_F 20.0 CLKOUT0_DIVIDE_F 40.0
    } {
        set value [get_property $property $mmcm]
        if {![string is double -strict $value] || $value != $expected} {
            error "MMCM $property mismatch: $value"
        }
    }
    require_clock_period [get_clocks -quiet -of_objects [get_pins $mmcm/CLKOUT0]] 40.0 "User clock"
    # Vivado's auto-derived feedback timing object follows the 50 MHz master;
    # it does not expose the 1 GHz internal VCO as a 1 ns feedback clock.
    require_clock_period [get_clocks -quiet -of_objects [get_pins $mmcm/CLKFBOUT]] 20.0 "Feedback clock"
    if {[llength [get_clocks -quiet]] != 3} {
        error "Unexpected additional or missing clocks"
    }
    set gate [get_cells -hier -quiet -filter {REF_NAME == BUFGCE || REF_NAME == BUFGCTRL}]
    if {[llength $gate] != 1} {error "Expected exactly one user clock gate"}
    require_clock_period [get_clocks -quiet -of_objects [get_pins $gate/O]] 40.0 "Buffered user clock"
    set mapping {I CLKOUT0 CE LOCKED}
    if {[get_property REF_NAME $gate] eq "BUFGCTRL"} {
        if {[get_property XILINX_LEGACY_PRIM $gate] ne "BUFGCE" ||
            ![get_property PRESELECT_I0 $gate] ||
            [get_property PRESELECT_I1 $gate] ||
            [get_property CE_TYPE_CE0 $gate] ne "SYNC"} {
            error "Unexpected BUFGCTRL configuration"
        }
        # Vivado expands BUFGCE into the clock-0 arm of BUFGCTRL. The other
        # arm must stay disabled, not become a second clock source.
        foreach {pin type} {CE1 GROUND S1 GROUND IGNORE0 GROUND S0 POWER IGNORE1 POWER I1 POWER} {
            set nets [get_nets -quiet -segments -of_objects [get_pins $gate/$pin]]
            if {![llength $nets]} {error "Missing constant on gate $pin"}
            foreach net $nets {
                if {[get_property TYPE $net] ne $type} {
                    error "Gate $pin must remain $type"
                }
            }
        }
        set mapping {I0 CLKOUT0 CE0 LOCKED}
    }
    # Check actual clock-tree connectivity, not just a clock named 25 MHz.
    foreach {pin target} $mapping {
        set incoming [get_nets -quiet -segments -of_objects [get_pins $gate/$pin]]
        set expected [get_nets -quiet -segments -of_objects [get_pins $mmcm/$target]]
        if {![llength $incoming] || [lsort $incoming] ne [lsort $expected]} {
            error "User clock gate $pin is not connected to MMCM $target"
        }
    }
}

proc assert_genesis_25mhz_and_eth_clocks {} {
    require_clock_period [get_clocks -quiet -of_objects [get_ports clk]] 20.0 "Board input"
    set mmcm [get_cells -hier -quiet -filter {REF_NAME =~ MMCME2*}]
    if {[llength $mmcm] != 1} {error "Expected exactly one MMCM"}
    foreach {property expected} {
        CLKIN1_PERIOD 20.0 DIVCLK_DIVIDE 1 CLKFBOUT_MULT_F 20.0 CLKOUT0_DIVIDE_F 40.0 CLKOUT1_DIVIDE 8
    } {
        set value [get_property $property $mmcm]
        if {![string is double -strict $value] || $value != $expected} {
            error "MMCM $property mismatch: $value"
        }
    }
    require_clock_period [get_clocks -quiet -of_objects [get_pins $mmcm/CLKOUT0]] 40.0 "User clock"
    require_clock_period [get_clocks -quiet -of_objects [get_pins $mmcm/CLKOUT1]] 8.0 "GMII 125 MHz clock"
    require_clock_period [get_clocks -quiet -of_objects [get_pins $mmcm/CLKFBOUT]] 20.0 "Feedback clock"
    # Separate BUFGCE clock gates from the BUFGMUX_CTRL Ethernet TX clock
    # selector (Vivado expands both to BUFGCTRL).
    set ce_gates [get_cells -hier -quiet -filter {REF_NAME == BUFGCE || (REF_NAME == BUFGCTRL && XILINX_LEGACY_PRIM == BUFGCE)}]
    if {[llength $ce_gates] != 2} {error "Expected exactly two BUFGCE MMCM clock gates (25 MHz + 125 MHz)"}
    # Plain BUFGMUX selects through CE, which glitches on a setup/hold
    # violation; the asynchronous MII/GMII select must use the S pins.
    set legacy_mux [get_cells -hier -quiet -filter {REF_NAME == BUFGMUX || (REF_NAME == BUFGCTRL && XILINX_LEGACY_PRIM == BUFGMUX)}]
    if {[llength $legacy_mux]} {error "Ethernet TX clock select must use BUFGMUX_CTRL, not CE-switched BUFGMUX"}
    set mux_gates [get_cells -hier -quiet -filter {REF_NAME == BUFGMUX_CTRL || (REF_NAME == BUFGCTRL && XILINX_LEGACY_PRIM == BUFGMUX_CTRL)}]
    if {[llength $mux_gates] != 1} {error "Expected exactly one BUFGMUX_CTRL for Ethernet TX clock selection"}
    set found25 0
    set found125 0
    foreach gate $ce_gates {
        set clk [get_clocks -quiet -of_objects [get_pins $gate/O]]
        if {[llength $clk] != 1} {error "Expected single clock on gate $gate"}
        set period [get_property PERIOD $clk]
        if {$period == 40.0} {
            incr found25
            set expected_src CLKOUT0
        } elseif {$period == 8.0} {
            incr found125
            set expected_src CLKOUT1
        } else {
            error "Unexpected clock period $period on gate $gate"
        }
        set mapping [list I $expected_src CE LOCKED]
        if {[get_property REF_NAME $gate] eq "BUFGCTRL"} {
            if {![get_property PRESELECT_I0 $gate] ||
                [get_property PRESELECT_I1 $gate] ||
                [get_property CE_TYPE_CE0 $gate] ne "SYNC"} {
                error "Unexpected BUFGCTRL configuration"
            }
            foreach {pin type} {CE1 GROUND S1 GROUND IGNORE0 GROUND S0 POWER IGNORE1 POWER I1 POWER} {
                set nets [get_nets -quiet -segments -of_objects [get_pins $gate/$pin]]
                if {![llength $nets]} {error "Missing constant on gate $pin"}
                foreach net $nets {
                    if {[get_property TYPE $net] ne $type} {
                        error "Gate $pin must remain $type"
                    }
                }
            }
            set mapping [list I0 $expected_src CE0 LOCKED]
        }
        foreach {pin target} $mapping {
            set incoming [get_nets -quiet -segments -of_objects [get_pins $gate/$pin]]
            set expected [get_nets -quiet -segments -of_objects [get_pins $mmcm/$target]]
            if {![llength $incoming] || [lsort $incoming] ne [lsort $expected]} {
                error "Clock gate $gate pin $pin is not connected to MMCM $target"
            }
        }
    }
    if {$found25 != 1 || $found125 != 1} {
        error "Expected one 25 MHz and one 125 MHz gated clock"
    }
}
