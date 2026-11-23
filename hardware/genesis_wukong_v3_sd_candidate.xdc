## Genesis-only Wukong V3 candidate SD pin overlay.
## Owner approved these five pin bindings on 2026-11-23.
## Add alongside hardware/wukong_xc7a100t.xdc, not instead of it.
## Genesis export bundles select this alongside the baseline XDC through
## genesis_candidate_build.tcl. Historical build scripts remain unchanged.
##
## Pin assignments only: not synthesis, timing, DRC or physical qualification.
## The sd_card_detect_n RTL convention assumes insertion LOW; fitted-socket
## insertion polarity remains unverified. This assignment does not verify it.
## DAT1 (M7/J9.8) and DAT2 (H6/J9.1) have no exported output drivers.
## No guessed I/O delays, timing exceptions or DRC severity overrides.
##
## Source: manufacturer V3.0 schematic, sheet 6, J9.
## Review: docs/reviews/artix7-sd-pin-review.md

set_property -dict { PACKAGE_PIN L4 IOSTANDARD LVCMOS33 } [get_ports { sd_clk }];
set_property -dict { PACKAGE_PIN J8 IOSTANDARD LVCMOS33 } [get_ports { sd_mosi }];
set_property -dict { PACKAGE_PIN M5 IOSTANDARD LVCMOS33 } [get_ports { sd_miso }];
set_property -dict { PACKAGE_PIN J6 IOSTANDARD LVCMOS33 } [get_ports { sd_cs_n }];
set_property -dict { PACKAGE_PIN N6 IOSTANDARD LVCMOS33 } [get_ports { sd_card_detect_n }];
