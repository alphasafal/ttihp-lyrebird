/*
 * The Hardcaml engine (hardcaml/) and src/lyre_engine.v get the same inputs; every output must
 * be equal on every clock. The outputs include every register of the engine, so equality is an
 * inductive invariant: k-induction proves it for all input sequences, forever.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
module equiv (
    input wire clk, rst_n, erst, run, step, hold, clr_late, p_we, tx_ne, rx_nf,
    input wire [6:0] entry, input wire [7:0] presc, input wire [3:0] oinit, input wire [3:0] in,
    input wire [15:0] p_wd, input wire [15:0] ir, input wire [7:0] tx_data
);
  wire [192:0] ov, oh;   // all outputs, concatenated
  lyre_engine v (.clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hold(hold),
      .clr_late(clr_late), .entry(entry), .presc(presc), .oinit(oinit), .p_we(p_we), .p_wd(p_wd),
      .ir(ir), .in(in), .tx_data(tx_data), .tx_ne(tx_ne), .rx_nf(rx_nf),
      .tx_pop(ov[0]), .rx_push(ov[1]), .rx_data(ov[9:2]), .f_clr(ov[17:10]), .f_set(ov[25:18]),
      .f_tgl(ov[33:26]), .halt(ov[34]), .pc(ov[41:35]), .out(ov[45:42]), .oe(ov[49:46]),
      .p(ov[65:50]), .t(ov[81:66]), .regs(ov[145:82]), .c(ov[146]), .late(ov[147]), .dbg(ov[166:148]));
  lyre_engine_hc h (.clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hold(hold),
      .clr_late(clr_late), .entry(entry), .presc(presc), .oinit(oinit), .p_we(p_we), .p_wd(p_wd),
      .ir(ir), .in(in), .tx_data(tx_data), .tx_ne(tx_ne), .rx_nf(rx_nf),
      .tx_pop(oh[0]), .rx_push(oh[1]), .rx_data(oh[9:2]), .f_clr(oh[17:10]), .f_set(oh[25:18]),
      .f_tgl(oh[33:26]), .halt(oh[34]), .pc(oh[41:35]), .out(oh[45:42]), .oe(oh[49:46]),
      .p(oh[65:50]), .t(oh[81:66]), .regs(oh[145:82]), .c(oh[146]), .late(oh[147]), .dbg(oh[166:148]));
  assign ov[192:167] = 26'd0;
  assign oh[192:167] = 26'd0;

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @* if (init) assume (!rst_n);       // both start from reset
  always @* assert (ov == oh);
  always @* cover (!init && ov[34]);          // ... and the proof sees real execution (a halt)
endmodule
