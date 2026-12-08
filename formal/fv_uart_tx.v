/*
 * Firmware-level proof: the engine RTL running fw/uart_tx.s sends ANY byte as a cycle-exact
 * 8N1 frame, whenever the host delivers the byte, and finishes it within a fixed time of the
 * delivery. PERIOD is fixed per run (-DF_PERIOD=n).
 * Bounded model check (see formal/run.sh for the periods and depths).
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
`ifndef F_SLACK
`define F_SLACK 16'd3
`endif

module fv_uart_tx (
    input wire clk
);
  wire [7:0]  f_byte   = $anyconst;      // the byte to send
  wire [15:0] f_period = `F_PERIOD;      // PERIOD register (bit = PERIOD + 1 clocks)
  wire        f_arrive = $anyseq;        // the host pushes the byte at an arbitrary time

  reg [2:0] boot = 3'd0;                 // 0: chip reset, 1-2: engine reset, then run
  always @(posedge clk) if (boot != 3'd3) boot <= boot + 3'd1;
  wire rst_n = boot != 3'd0;
  wire erst  = boot != 3'd3;

  `include "uart_tx_rom.vh"
  wire [6:0] pc;
  wire [3:0] out, oe;
  wire       tx_pop, late;
  reg        have = 1'b0, given = 1'b0;  // a one-byte host FIFO
  always @(posedge clk) begin
    if (f_arrive & ~given & ~erst) begin have <= 1'b1; given <= 1'b1; end
    if (tx_pop) have <= 1'b0;
  end

  /* verilator lint_off PINCONNECTEMPTY */
  lyre_engine #(.AW(7)) dut (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(1'b1), .step(1'b0), .hold(1'b0), .clr_late(1'b0),
      .entry(7'd0), .presc(8'd0), .oinit(4'b0001), .p_we(1'b1), .p_wd(f_period),
      .ir(rom(pc)), .in(4'd0), .tx_data(f_byte), .tx_ne(have), .tx_pop(tx_pop),
      .rx_nf(1'b1), .rx_push(), .rx_data(), .f_clr(), .f_set(), .f_tgl(), .halt(),
      .pc(pc), .out(out), .oe(oe), .p(), .t(), .regs(), .c(), .late(late), .dbg());
  /* verilator lint_on PINCONNECTEMPTY */

  // ---- an independent description of what a UART frame is
  wire       tx    = out[0];
  wire [9:0] frame = {1'b1, f_byte, 1'b0};          // start, 8 data bits LSB first, stop
  reg        f_ptx = 1'b1, f_active = 1'b0, f_done = 1'b0;
  reg [3:0]  f_bit = 4'd0;
  reg [15:0] f_cyc = 16'd0, f_since = 16'd0;
  wire       f_start = ~erst & ~f_active & ~f_done & f_ptx & ~tx;   // first clock of the start bit

  always @(posedge clk) begin
    f_ptx <= erst | tx;
    if (given & ~f_done) f_since <= f_since + 16'd1;   // clocks since the host delivered the byte
    if (f_start) begin
      f_active <= 1'b1; f_bit <= 4'd0; f_cyc <= 16'd1;
    end else if (f_active) begin
      if (f_cyc == f_period) begin
        f_cyc <= 16'd0; f_bit <= f_bit + 4'd1;
        if (f_bit == 4'd9) begin f_active <= 1'b0; f_done <= 1'b1; end
      end else f_cyc <= f_cyc + 16'd1;
    end
  end

  always @(posedge clk) if (~erst) begin
    if (f_active) assert (tx == frame[f_bit]);       // every bit, for every clock of the bit
    else assert (tx | f_start);                      // the line idles high
    if (f_start) assert (given & ~have);             // a frame starts only after the pull
    assert (f_since <= 16'd10 * (f_period + 16'd1) + `F_SLACK);  // consumed and sent on time
    assert (~late);                                  // no deadline is ever missed
    assert (oe[0] | pc == 7'd0);                     // the pin is driven from the first instruction on
    cover (f_done);
  end
endmodule
