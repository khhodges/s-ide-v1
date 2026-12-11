## Genesis Wukong V3 HDMI pin overlay for the engineering candidate build.
## Source: QMTECH XC7A100T_200T Wukong Board V3.0 schematic, sheet 6 (U16 TPD12S016, P3 HDMI_TYPEA).
## Review: docs/phase-2/wukong-v3-hdmi-review.md
##
## All 12 HDMI signals are on Bank 35 (VCCO_35 = 3.3 V) and do not overlap
## base (M21/M6/G21/G20/E3/F3), microSD (L4/J8/M5/J6/N6, reserved M7/H6),
## or GMII/MII Ethernet (28 Bank-34 pins).
##
## The candidate build checks port identity and runs synthesis/implementation.
## This file alone does not establish routed timing or physical qualification.

## TMDS differential outputs (Bank 35, VCCO = 3.3 V -> TMDS_33 via OSERDESE2 + OBUFDS)
set_property -dict { PACKAGE_PIN D4 IOSTANDARD TMDS_33 } [get_ports { hdmi_clk_p }];
set_property -dict { PACKAGE_PIN C4 IOSTANDARD TMDS_33 } [get_ports { hdmi_clk_n }];
set_property -dict { PACKAGE_PIN E1 IOSTANDARD TMDS_33 } [get_ports { hdmi_d0_p }];
set_property -dict { PACKAGE_PIN D1 IOSTANDARD TMDS_33 } [get_ports { hdmi_d0_n }];
set_property -dict { PACKAGE_PIN F2 IOSTANDARD TMDS_33 } [get_ports { hdmi_d1_p }];
set_property -dict { PACKAGE_PIN E2 IOSTANDARD TMDS_33 } [get_ports { hdmi_d1_n }];
set_property -dict { PACKAGE_PIN G2 IOSTANDARD TMDS_33 } [get_ports { hdmi_d2_p }];
set_property -dict { PACKAGE_PIN G1 IOSTANDARD TMDS_33 } [get_ports { hdmi_d2_n }];

## Sideband HDMI control signals (Bank 35, 3.3 V side of U16 TPD12S016 level-shifter)
set_property -dict { PACKAGE_PIN B2 IOSTANDARD LVCMOS33 } [get_ports { hdmi_scl }];
set_property -dict { PACKAGE_PIN A2 IOSTANDARD LVCMOS33 } [get_ports { hdmi_sda }];
set_property -dict { PACKAGE_PIN A3 IOSTANDARD LVCMOS33 } [get_ports { hdmi_hpd }];
set_property -dict { PACKAGE_PIN B1 IOSTANDARD LVCMOS33 } [get_ports { hdmi_cec }];
