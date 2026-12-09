## Genesis-only Wukong V3 candidate GMII/MII Ethernet pin overlay.
## Add alongside hardware/wukong_xc7a100t.xdc and genesis_wukong_v3_sd_candidate.xdc.
##
## Pin assignments only: not synthesis, timing, DRC or physical qualification.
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
