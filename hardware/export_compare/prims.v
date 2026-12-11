// Shared behavioral Xilinx primitive models for the gold/gate comparison.
// Both exports instantiate the same primitives, so these models only need to
// be deterministic and faithful enough to exercise the surrounding logic.
// They are not a substitute for Vivado's unisim models.
`timescale 1ps/1ps

module IBUF(input I, output O); assign O = I; endmodule
module BUFG(input I, output O); assign O = I; endmodule
module BUFGCE(input I, input CE, output O);
  // Glitch-free enable: CE is sampled while I is low.
  reg en = 1'b0;
  always @(negedge I) en <= CE;
  assign O = I & en;
endmodule
module BUFGMUX(input I0, input I1, input S, output O); assign O = S ? I1 : I0; endmodule
module BUFGMUX_CTRL(input I0, input I1, input S, output O); assign O = S ? I1 : I0; endmodule
module OBUFDS #(parameter IOSTANDARD = "DEFAULT") (input I, output O, output OB);
  assign O = I; assign OB = ~I;
endmodule
module IOBUF(input I, input T, output O, inout IO);
  assign IO = T ? 1'bz : I;
  assign O = IO;
endmodule
module ODDR #(parameter DDR_CLK_EDGE = "SAME_EDGE", parameter INIT = 1'b0,
              parameter SRTYPE = "SYNC")
  (input C, input CE, input D1, input D2, input R, input S, output reg Q = 1'b0);
  reg d2 = 1'b0;
  always @(posedge C) if (CE) begin Q <= D1; d2 <= D2; end
  always @(negedge C) if (CE) Q <= d2;
endmodule

// 50 MHz in, CLKOUT0 = 25 MHz, CLKOUT1 = 125 MHz. CLKOUT1 is offset by
// 1 ns so no 125 MHz edge coincides with a 25 MHz edge: with coincident
// edges, cross-domain sampling order would depend on simulator scheduling
// and could differ between two structurally different netlists.
module MMCME2_BASE #(
  parameter BANDWIDTH = "OPTIMIZED", parameter real CLKIN1_PERIOD = 20.0,
  parameter DIVCLK_DIVIDE = 1, parameter real CLKFBOUT_MULT_F = 20.0,
  parameter real CLKOUT0_DIVIDE_F = 40.0, parameter real CLKOUT0_DUTY_CYCLE = 0.5,
  parameter real CLKOUT0_PHASE = 0.0, parameter CLKOUT1_DIVIDE = 8,
  parameter real CLKOUT1_DUTY_CYCLE = 0.5, parameter real CLKOUT1_PHASE = 0.0,
  parameter STARTUP_WAIT = "FALSE")
  (input CLKIN1, input CLKFBIN, input PWRDWN, input RST,
   output CLKFBOUT, output reg CLKOUT0 = 1'b0, output reg CLKOUT1 = 1'b0,
   output reg LOCKED = 1'b0);
  assign CLKFBOUT = CLKIN1;
  initial begin
    #1000;
    forever begin
      #19000 CLKOUT0 = ~CLKOUT0;
      #1000;
    end
  end
  initial begin
    #2000;
    forever #4000 CLKOUT1 = ~CLKOUT1;
  end
  // Lock after 64 output clocks, asserted while CLKOUT0 is low.
  integer n = 0;
  always @(negedge CLKOUT0) begin
    n = n + 1;
    if (n == 64) LOCKED <= 1'b1;
  end
endmodule

// 10:1 DDR master/slave pair. The master captures D1..D8 and the slave's
// D3/D4 (passed through SHIFT) on CLKDIV rising, then shifts LSB-first on
// both CLK edges.
module OSERDESE2 #(
  parameter DATA_RATE_OQ = "DDR", parameter DATA_RATE_TQ = "SDR",
  parameter DATA_WIDTH = 10, parameter SERDES_MODE = "MASTER",
  parameter TRISTATE_WIDTH = 1)
  (input CLK, input CLKDIV, input D1, input D2, input D3, input D4, input D5,
   input D6, input D7, input D8, input OCE, input RST, input SHIFTIN1,
   input SHIFTIN2, output OQ, output SHIFTOUT1, output SHIFTOUT2);
  // Slave: expose its D3/D4 to the master as data.
  assign SHIFTOUT1 = D3;
  assign SHIFTOUT2 = D4;
  reg [9:0] word = 10'd0;
  reg [9:0] shift = 10'd0;
  reg load = 1'b0;
  reg q = 1'b0;
  always @(posedge CLKDIV) begin
    word <= {SHIFTIN2, SHIFTIN1, D8, D7, D6, D5, D4, D3, D2, D1};
    load <= 1'b1;
  end
  always @(CLK) begin
    if (CLK === 1'b1 && load) begin
      shift = word; load = 1'b0;
    end
    q = shift[0];
    shift = {1'b0, shift[9:1]};
  end
  assign OQ = (SERDES_MODE == "MASTER") ? q : 1'b0;
endmodule
