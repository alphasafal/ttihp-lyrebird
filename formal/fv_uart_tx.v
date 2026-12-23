/*
 * Firmware-level proof: the engine RTL running fw/uart_tx.s sends ANY two bytes as two
 * cycle-exact 8N1 frames, whenever the host delivers them (together, apart, or the second one
 * in the middle of the first frame), each within a fixed time of the moment it could start,
 * and goes back to an idle line. PERIOD is fixed per run (-DF_PERIOD=n).
 * Bounded model check (see formal/run.sh for the periods and depths).
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
`ifndef F_FRAMES
`define F_FRAMES 2'd2
`endif
`ifndef F_SLACK
`define F_SLACK 16'd3
`endif

module fv_uart_tx (
    input wire clk
);
  wire [7:0]  f_b0 = $anyconst, f_b1 = $anyconst;   // the two bytes to send
  wire [15:0] f_period = `F_PERIOD;      // PERIOD register (bit = PERIOD + 1 clocks)
  wire        f_arrive = $anyseq;        // the host pushes the next byte at an arbitrary time

  reg [2:0] boot = 3'd0;                 // 0: chip reset, 1-2: engine reset, then run
  always @(posedge clk) if (boot != 3'd3) boot <= boot + 3'd1;
  wire rst_n = boot != 3'd0;
  wire erst  = boot != 3'd3;

  `include "uart_tx_rom.vh"
  wire [8:0] pc, m_addr;
  wire [3:0] out, oe;
  wire       tx_pop, late, m_we;
  reg [15:0] ir = 16'd0;                 // the engine's memory: synchronous, holding the program
  always @(posedge clk) ir <= rom(m_addr);
  reg [1:0]  given = 2'd0, taken = 2'd0; // bytes delivered by the host, bytes pulled by the engine
  wire       have = given != taken;      // the host FIFO
  always @(posedge clk) begin
    if (f_arrive & given != 2'd2 & ~erst) given <= given + 2'd1;
    if (tx_pop) taken <= taken + 2'd1;
  end

  /* verilator lint_off PINCONNECTEMPTY */
  lyre_engine dut (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(1'b1), .step(1'b0), .hmem(1'b0), .clr_late(1'b0),
      .entry(9'd0), .presc(8'd0), .frac(8'd0), .oinit(4'b0001), .p_we(1'b1), .p_wd(f_period),
      .ir(ir), .m_addr(m_addr), .m_we(m_we), .m_wd(), .in(4'd0),
      .tx_data(taken[0] ? f_b1 : f_b0), .tx_ne(have), .tx_pop(tx_pop),
      .up_data(8'd0), .up_ne(1'b0), .up_pop(),
      .rx_nf(1'b1), .rx_push(), .rx_drop(), .rx_data(), .f_clr(), .f_set(), .f_tgl(), .halt(),
      .pc(pc), .link(), .out(out), .oe(oe), .p(), .t(), .regs(), .c(), .late(late), .dbg());
  /* verilator lint_on PINCONNECTEMPTY */

  // ---- an independent description of what a UART frame is
  wire       tx    = out[0];
  reg  [1:0] f_n = 2'd0;                            // frames completed
  wire [9:0] frame = {1'b1, f_n[0] ? f_b1 : f_b0, 1'b0};   // start, 8 data bits LSB first, stop
  wire       f_done = f_n == 2'd2;
  reg        f_ptx = 1'b1, f_active = 1'b0;
  reg [3:0]  f_bit = 4'd0;
  reg [15:0] f_cyc = 16'd0, f_since = 16'd0;
  wire       f_start = ~erst & ~f_active & ~f_done & f_ptx & ~tx;   // first clock of the start bit

  always @(posedge clk) begin
    f_ptx <= erst | tx;
    if (given > f_n) f_since <= f_since + 16'd1;       // clocks since this frame's byte could be sent
    if (f_start) begin
      f_active <= 1'b1; f_bit <= 4'd0; f_cyc <= 16'd1;
    end else if (f_active) begin
      if (f_cyc == f_period) begin
        f_cyc <= 16'd0; f_bit <= f_bit + 4'd1;
        if (f_bit == 4'd9) begin f_active <= 1'b0; f_n <= f_n + 2'd1; f_since <= 16'd0; end
      end else f_cyc <= f_cyc + 16'd1;
    end
  end

  always @(posedge clk) if (~erst) begin
    if (f_active) assert (tx == frame[f_bit]);       // every bit, for every clock of the bit
    else assert (tx | f_start);                      // the line idles high
    if (f_start) assert (taken == f_n + 2'd1);       // a frame starts only after its byte was pulled
    assert (f_since <= 16'd10 * (f_period + 16'd1) + `F_SLACK);  // consumed and sent on time
    assert (~late);                                  // no deadline is ever missed
    assert (oe[0] | pc == 9'd0);                     // the pin is driven from the first instruction on
    assert (~m_we);                                  // the program never writes to its memory
    cover (f_n == `F_FRAMES);                        // whole frames are reachable
  end
endmodule
