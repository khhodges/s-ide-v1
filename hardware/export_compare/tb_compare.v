// Lock-step comparison of the reference export (gold_top, from reference.il
// after `proc` only) and the optimized export Vivado synthesized (gate_top).
// Both receive identical stimulus. Every output and bidirectional pin is
// compared every 2 ns, offset from all clock edges.
`timescale 1ps/1ps
module tb;
  localparam integer PCLK_PS = 40000;            // 25 MHz system/pixel clock
  localparam integer BIT_PS  = 434 * PCLK_PS;    // UartRx divisor 25e6 // 57600

  reg clk = 0;  always #10000 clk = ~clk;        // 50 MHz board oscillator
  reg txc = 0, rxc = 0;
  initial begin #333; forever #20000 txc = ~txc; end   // MII 25 MHz, own phase
  initial begin #777; forever #20000 rxc = ~rxc; end
  reg rst_n = 1'b0, rx = 1'b1, hpd = 1'b1;

  wire [33:0] g_out, k_out;
  tri1 g_mdio, g_scl, g_sda, g_cec, k_mdio, k_scl, k_sda, k_cec;

`define PORTS(o, mdio, scl, sda, cec) \
    .clk(clk), .rst_n(rst_n), .uart_rx_pin(rx), .sd_miso(1'b1), .sd_card_detect_n(1'b1), \
    .eth_txclk(txc), .eth_rxclk(rxc), \
    .eth_rxd0(1'b0), .eth_rxd1(1'b0), .eth_rxd2(1'b0), .eth_rxd3(1'b0), \
    .eth_rxd4(1'b0), .eth_rxd5(1'b0), .eth_rxd6(1'b0), .eth_rxd7(1'b0), \
    .eth_rx_dv(1'b0), .eth_rx_er(1'b0), .eth_col(1'b0), .eth_crs(1'b0), .hdmi_hpd(hpd), \
    .led0(o[0]), .led1(o[1]), .uart_tx_pin(o[2]), .sd_cs_n(o[3]), .sd_clk(o[4]), .sd_mosi(o[5]), \
    .eth_txd0(o[6]), .eth_txd1(o[7]), .eth_txd2(o[8]), .eth_txd3(o[9]), \
    .eth_txd4(o[10]), .eth_txd5(o[11]), .eth_txd6(o[12]), .eth_txd7(o[13]), \
    .eth_tx_en(o[14]), .eth_tx_er(o[15]), .eth_gtx_clk(o[16]), .eth_mdc(o[17]), .eth_rst_n(o[18]), \
    .hdmi_clk_p(o[19]), .hdmi_clk_n(o[20]), .hdmi_d0_p(o[21]), .hdmi_d1_p(o[22]), .hdmi_d2_p(o[23]), \
    .hdmi_d0_n(o[24]), .hdmi_d1_n(o[25]), .hdmi_d2_n(o[26]), \
    .eth_mdio(mdio), .hdmi_scl(scl), .hdmi_sda(sda), .hdmi_cec(cec)

  gold_top g(`PORTS(g_out, g_mdio, g_scl, g_sda, g_cec));
  gate_top k(`PORTS(k_out, k_mdio, k_scl, k_sda, k_cec));
  assign g_out[33:27] = {3'b0, g_mdio, g_scl, g_sda, g_cec};
  assign k_out[33:27] = {3'b0, k_mdio, k_scl, k_sda, k_cec};

  // ---------------------------------------------------------------- compare
  integer mismatches = 0;
  longint samples = 0;
  longint toggles = 0;
  reg [33:0] last = 34'bx;
  initial begin
    #500;
    forever begin
      samples = samples + 1;
      if (g_out !== k_out) begin
        mismatches = mismatches + 1;
        if (mismatches <= 20)
          $display("MISMATCH t=%0t gold=%b gate=%b diff=%b", $time, g_out, k_out, g_out ^ k_out);
        if (mismatches == 20) begin
          $display("RESULT FAIL mismatches>=20 samples=%0d", samples);
          $finish;
        end
      end
      if (g_out !== last) toggles = toggles + 1;
      last = g_out;
      #2000;
    end
  end

  // Internal TMDS words (identical behavioral OSERDES model in both designs).
  wire pclk = g.clock25.mmcm.CLKOUT0;
  wire [9:0] gw0 = g.hdmi_phy.oserdes_d0_master.word;
  wire [9:0] gw1 = g.hdmi_phy.oserdes_d1_master.word;
  wire [9:0] gw2 = g.hdmi_phy.oserdes_d2_master.word;
  wire [9:0] kw0 = k.\hdmi_phy.oserdes_d0_master .word;
  wire [9:0] kw1 = k.\hdmi_phy.oserdes_d1_master .word;
  wire [9:0] kw2 = k.\hdmi_phy.oserdes_d2_master .word;
  integer word_mismatches = 0;
  always @(negedge pclk)
    if ({gw0, gw1, gw2} !== {kw0, kw1, kw2}) begin
      word_mismatches = word_mismatches + 1;
      if (word_mismatches <= 5)
        $display("TMDS_WORD_MISMATCH t=%0t gold=%h/%h/%h gate=%h/%h/%h", $time, gw0, gw1, gw2, kw0, kw1, kw2);
    end

  // ------------------------------------------------------- TMDS frame decoder
  function automatic [8:0] tmds_decode(input [9:0] q); // {is_data, byte}
    reg [7:0] d, o; integer i;
    begin
      case (q)
        10'h354, 10'h0ab, 10'h154, 10'h2ab: tmds_decode = 9'h000;
        default: begin
          d = q[9] ? ~q[7:0] : q[7:0];
          o[0] = d[0];
          for (i = 1; i < 8; i = i + 1)
            o[i] = q[8] ? (d[i] ^ d[i-1]) : ~(d[i] ^ d[i-1]);
          tmds_decode = {1'b1, o};
        end
      endcase
    end
  endfunction
  function automatic [1:0] tmds_ctrl(input [9:0] q);
    case (q)
      10'h354: tmds_ctrl = 2'b00; 10'h0ab: tmds_ctrl = 2'b01;
      10'h154: tmds_ctrl = 2'b10; 10'h2ab: tmds_ctrl = 2'b11;
      default: tmds_ctrl = 2'bxx;
    endcase
  endfunction

  reg [23:0] fb [0:307199];
  integer pix = 0, frames = 0, dumped = 0, fd, i, line_pixels = 0, lines = 0;
  reg vs_last = 1'bx;
  reg [8:0] b, gr, r;
  reg [1:0] c;
  reg [31:0] crc;
  string name;
  always @(negedge pclk) begin
    b = tmds_decode(gw0); gr = tmds_decode(gw1); r = tmds_decode(gw2);
    if (b[8] && gr[8] && r[8]) begin
      if (pix < 307200) fb[pix] = {r[7:0], gr[7:0], b[7:0]};
      pix = pix + 1;
    end else begin
      c = tmds_ctrl(gw0);
      if (c !== 2'bxx) begin
        if (vs_last !== 1'bx && c[1] !== vs_last) begin
          if (pix > 0) begin
            frames = frames + 1;
            crc = 0;
            for (i = 0; i < 307200 && i < pix; i = i + 1)
              crc = {crc[30:0], crc[31]} ^ fb[i];
            $display("FRAME n=%0d t=%0t active_pixels=%0d checksum=%h px(40,100)=%h px(600,100)=%h px(18,9)=%h px(20,12)=%h",
                     frames, $time, pix, crc, fb[100*640+40], fb[100*640+600], fb[9*640+18], fb[12*640+20]);
            if (pix == 307200 && dumped < 8) begin
              name = $sformatf("frame_%0d.ppm", frames);
              fd = $fopen(name, "wb");
              $fwrite(fd, "P6\n640 480\n255\n");
              for (i = 0; i < 307200; i = i + 1)
                $fwrite(fd, "%c%c%c", fb[i][23:16], fb[i][15:8], fb[i][7:0]);
              $fclose(fd);
              dumped = dumped + 1;
            end
          end
          pix = 0;
        end
        vs_last = c[1];
      end
    end
  end

  // --------------------------------------------------- UART TX reply decoders
  task automatic uart_monitor(input integer which);
    reg [7:0] v; integer n;
    forever begin
      if (which == 0) @(negedge g_out[2]); else @(negedge k_out[2]);
      #(BIT_PS / 2);
      for (n = 0; n < 8; n = n + 1) begin
        #(BIT_PS);
        v[n] = (which == 0) ? g_out[2] : k_out[2];
      end
      #(BIT_PS);
      $display("UART_TX %s t=%0t byte=%h", which == 0 ? "gold" : "gate", $time, v);
    end
  endtask
  initial uart_monitor(0);
  initial uart_monitor(1);
  time last_tx_edge = 0;
  always @(g_out[2]) last_tx_edge = $time;
  always @(g_out[1:0]) $display("LEDS t=%0t gold=%b gate=%b", $time, g_out[1:0], k_out[1:0]);

  // --------------------------------------------------------- stimulus player
  task automatic uart_send(input [7:0] v);
    integer n;
    begin
      rx = 1'b0; #(BIT_PS);
      for (n = 0; n < 8; n = n + 1) begin rx = v[n]; #(BIT_PS); end
      rx = 1'b1; #(BIT_PS);
    end
  endtask

  reg injecting = 1'b0;
  reg [7:0] inject_byte = 8'h00;
  task inject(input [7:0] v);
    begin
      @(negedge pclk);
      inject_byte = v;
      if (!injecting) begin
        force g.uart_rx.uart_rx_state = 3'd0;
        force k.\uart_rx.uart_rx_state  = 3'd0;
        injecting = 1'b1;
      end
      force g.uart_rx.data = inject_byte;
      force k.\uart_rx.data  = inject_byte;
      force g.uart_rx.uart_rx_state = 3'd4;
      force k.\uart_rx.uart_rx_state  = 3'd4;
      @(negedge pclk);
      force g.uart_rx.uart_rx_state = 3'd0;
      force k.\uart_rx.uart_rx_state  = 3'd0;
    end
  endtask
  task automatic stop_inject;
    begin
      if (injecting) begin
        @(negedge pclk);
        release g.uart_rx.uart_rx_state; release k.\uart_rx.uart_rx_state ;
        release g.uart_rx.data;          release k.\uart_rx.data ;
        injecting = 1'b0;
      end
    end
  endtask

  integer sf, code, n_arg;
  reg [8*16-1:0] kind;
  reg [8*64-1:0] tag;
  time t0;
  initial begin
    sf = $fopen("stimulus.txt", "r");
    if (sf == 0) begin $display("RESULT ERROR no stimulus.txt"); $finish; end
    #1000000 rst_n = 1'b1;
    forever begin
      code = $fscanf(sf, "%s", kind);
      if (code != 1) begin $display("RESULT ERROR stimulus parse"); $finish; end
      case (kind)
        "B": begin stop_inject; code = $fscanf(sf, "%h", n_arg); uart_send(n_arg[7:0]); end
        "I": begin code = $fscanf(sf, "%h", n_arg); inject(n_arg[7:0]); end
        "P": begin code = $fscanf(sf, "%d", n_arg); repeat (n_arg) @(negedge pclk); end
        "M": begin stop_inject; code = $fscanf(sf, "%s", tag); $display("PHASE %0s t=%0t mismatches=%0d", tag, $time, mismatches); end
        "R": begin
          stop_inject;
          t0 = $time;
          // Wait for TX activity, then two idle byte times.
          while (last_tx_edge <= t0 && $time - t0 < 64'd400000000000)
            #(BIT_PS);
          while ($time - last_tx_edge < 20 * BIT_PS && $time - t0 < 64'd400000000000)
            #(BIT_PS);
          $display("REPLY_DONE t=%0t waited_ps=%0t", $time, $time - t0);
        end
        "H": begin code = $fscanf(sf, "%d", n_arg); hpd = n_arg[0]; $display("HPD t=%0t value=%0d", $time, n_arg); end
        "E": begin
          $display("RESULT %s mismatches=%0d tmds_word_mismatches=%0d samples=%0d output_changes=%0d frames=%0d t=%0t",
                   (mismatches == 0 && word_mismatches == 0) ? "PASS" : "FAIL",
                   mismatches, word_mismatches, samples, toggles, frames, $time);
          $finish;
        end
        default: begin $display("RESULT ERROR unknown event %0s", kind); $finish; end
      endcase
    end
  end
endmodule
