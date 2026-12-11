## Genesis-only Wukong V3 candidate GMII/MII Ethernet pin overlay.
## Add alongside hardware/wukong_xc7a100t.xdc and genesis_wukong_v3_sd_candidate.xdc.
##
## Pin assignments plus internal clock and clock-domain-crossing constraints.
## External PHY I/O delays (set_input_delay/set_output_delay) are not yet
## defined; this file is not timing, DRC or physical qualification.
## Source: QMTECH XC7A100T_200T Wukong Board V3.0 schematic, sheet 5 (U14 RTL8211EG).
## Review: docs/phase-2/wukong-v3-sd-ethernet-plan.md
## All 28 Ethernet signals are on Bank 34 (VCCO = 3.3 V, LVCMOS33) and do not
## overlap UART (E3/F3) or microSD (L4/J8/M5/J6/N6, reserved M7/H6).

## GMII/MII TX data (output; Bank 34)
set_property -dict { PACKAGE_PIN R2 IOSTANDARD LVCMOS33 } [get_ports { eth_txd0 }];
set_property -dict { PACKAGE_PIN P1 IOSTANDARD LVCMOS33 } [get_ports { eth_txd1 }];
set_property -dict { PACKAGE_PIN N2 IOSTANDARD LVCMOS33 } [get_ports { eth_txd2 }];
set_property -dict { PACKAGE_PIN N1 IOSTANDARD LVCMOS33 } [get_ports { eth_txd3 }];
set_property -dict { PACKAGE_PIN M1 IOSTANDARD LVCMOS33 } [get_ports { eth_txd4 }];
set_property -dict { PACKAGE_PIN L2 IOSTANDARD LVCMOS33 } [get_ports { eth_txd5 }];
set_property -dict { PACKAGE_PIN K2 IOSTANDARD LVCMOS33 } [get_ports { eth_txd6 }];
set_property -dict { PACKAGE_PIN K1 IOSTANDARD LVCMOS33 } [get_ports { eth_txd7 }];
set_property -dict { PACKAGE_PIN T2 IOSTANDARD LVCMOS33 } [get_ports { eth_tx_en }];
set_property -dict { PACKAGE_PIN J1 IOSTANDARD LVCMOS33 } [get_ports { eth_tx_er }];
set_property -dict { PACKAGE_PIN U1 IOSTANDARD LVCMOS33 } [get_ports { eth_gtx_clk }];

## MII 10/100 PHY TX clock (input; Bank 34)
set_property -dict { PACKAGE_PIN M2 IOSTANDARD LVCMOS33 } [get_ports { eth_txclk }];

## GMII/MII RX data & control (input; Bank 34)
set_property -dict { PACKAGE_PIN M4 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd0 }];
set_property -dict { PACKAGE_PIN N3 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd1 }];
set_property -dict { PACKAGE_PIN N4 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd2 }];
set_property -dict { PACKAGE_PIN P3 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd3 }];
set_property -dict { PACKAGE_PIN R3 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd4 }];
set_property -dict { PACKAGE_PIN T3 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd5 }];
set_property -dict { PACKAGE_PIN T4 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd6 }];
set_property -dict { PACKAGE_PIN T5 IOSTANDARD LVCMOS33 } [get_ports { eth_rxd7 }];
set_property -dict { PACKAGE_PIN L3 IOSTANDARD LVCMOS33 } [get_ports { eth_rx_dv }];
set_property -dict { PACKAGE_PIN U5 IOSTANDARD LVCMOS33 } [get_ports { eth_rx_er }];
set_property -dict { PACKAGE_PIN P4 IOSTANDARD LVCMOS33 } [get_ports { eth_rxclk }];

## PHY collision & carrier sense (input; Bank 34)
set_property -dict { PACKAGE_PIN U4 IOSTANDARD LVCMOS33 } [get_ports { eth_col }];
set_property -dict { PACKAGE_PIN U2 IOSTANDARD LVCMOS33 } [get_ports { eth_crs }];

## Clause 22 MDIO & active-low PHY reset (Bank 34)
set_property -dict { PACKAGE_PIN H2 IOSTANDARD LVCMOS33 } [get_ports { eth_mdc }];
set_property -dict { PACKAGE_PIN H1 IOSTANDARD LVCMOS33 } [get_ports { eth_mdio }];
set_property -dict { PACKAGE_PIN R1 IOSTANDARD LVCMOS33 } [get_ports { eth_rst_n }];

## ---------------------------------------------------------------------------
## Ethernet clocks and clock-domain crossings
## ---------------------------------------------------------------------------
## PHY-sourced clocks. RX_CLK runs at 125 MHz (GMII), 25 MHz or 2.5 MHz (MII);
## constrain for the fastest rate. MII TX_CLK is 25 MHz at 100 Mb/s.
create_clock -name eth_rxclk -period 8.000 [get_ports eth_rxclk]
create_clock -name eth_txclk -period 40.000 [get_ports eth_txclk]

## The eth_tx domain is driven by a BUFGMUX_CTRL: I0 = PHY TX_CLK (MII), I1 =
## the MMCM 125 MHz clock (GMII). Only one input drives the domain at a time.
create_generated_clock -name eth_tx_mii -divide_by 1 -add \
    -source [get_pins eth_txclk_mux/I0] -master_clock [get_clocks eth_txclk] \
    [get_pins eth_txclk_mux/O]
create_generated_clock -name eth_tx_gmii -divide_by 1 -add \
    -source [get_pins eth_txclk_mux/I1] \
    -master_clock [get_clocks -of_objects [get_pins -of_objects [get_cells -hier -filter {REF_NAME =~ MMCME2*}] -filter {REF_PIN_NAME == CLKOUT1}]] \
    [get_pins eth_txclk_mux/O]
set_clock_groups -physically_exclusive -group [get_clocks eth_tx_mii] -group [get_clocks eth_tx_gmii]

## The select comes from the 25 MHz MMIO domain. BUFGMUX_CTRL switches with S,
## which UG472 specifies as glitch-free at any time: a setup/hold miss only
## decides whether one extra pulse of the old clock passes. The S timing arc is
## therefore not a correctness requirement. The CE pins stay timed; the build
## guard rejects a CE-switched BUFGMUX.
set_false_path -to [get_pins -filter {REF_PIN_NAME =~ S*} -of_objects [get_cells eth_txclk_mux]]

## The MAC treats eth_tx and eth_rx as asynchronous to the 25 MHz core clock:
## every crossing passes through a two-stage synchronizer or a Gray-coded
## AsyncFIFO pointer. Bound each crossing's datapath to the fastest Ethernet
## clock period instead of timing it as a synchronous MMCM path (which gives
## meaningless hold checks), and keep Gray-pointer bits within one period of
## each other at the first synchronizer stage.
## XDC accepts only a Tcl subset, so the clock lists are written out in full.
set_max_delay -datapath_only 8.000 \
    -from [get_clocks -of_objects [get_pins -of_objects [get_cells -hier -filter {REF_NAME =~ MMCME2*}] -filter {REF_PIN_NAME == CLKOUT0 || REF_PIN_NAME == CLKOUT1}]] \
    -to [get_clocks {eth_tx_mii eth_tx_gmii eth_rxclk}]
set_max_delay -datapath_only 8.000 \
    -from [get_clocks {eth_tx_mii eth_tx_gmii eth_rxclk}] \
    -to [get_clocks -of_objects [get_pins -of_objects [get_cells -hier -filter {REF_NAME =~ MMCME2*}] -filter {REF_PIN_NAME == CLKOUT0 || REF_PIN_NAME == CLKOUT1}]]
set_max_delay -datapath_only 8.000 -from [get_clocks eth_rxclk] -to [get_clocks {eth_tx_mii eth_tx_gmii}]
set_max_delay -datapath_only 8.000 -from [get_clocks {eth_tx_mii eth_tx_gmii}] -to [get_clocks eth_rxclk]

## Two-stage synchronizers: keep each pair together and out of shift registers.
set_property ASYNC_REG TRUE [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.(tx|rx)\..*\.stage[01]_reg.*}]

## Gray-coded AsyncFIFO pointers (source register -> first synchronizer stage).
set_bus_skew 8.000 \
    -from [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.tx\.fifo\.produce_w_gry_reg.*}] \
    -to [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.tx\.fifo\.produce_cdc\.stage0_reg.*}]
set_bus_skew 8.000 \
    -from [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.tx\.fifo\.consume_r_gry_reg.*}] \
    -to [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.tx\.fifo\.consume_cdc\.stage0_reg.*}]
set_bus_skew 8.000 \
    -from [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.rx\.fifo\.produce_w_gry_reg.*}] \
    -to [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.rx\.fifo\.produce_cdc\.stage0_reg.*}]
set_bus_skew 8.000 \
    -from [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.rx\.fifo\.consume_r_gry_reg.*}] \
    -to [get_cells -quiet -hier -regexp {runtime\.bridge\.peripherals\.eth\.rx\.fifo\.consume_cdc\.stage0_reg.*}]
