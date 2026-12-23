/*
 * The Hardcaml engine (hardcaml/) and src/lyre_engine.v get the same inputs; every output must
 * be equal on every clock. The outputs include every register of the engine, so equality is an
 * inductive invariant: k-induction proves it for all input sequences, forever.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none
module equiv (
    input wire clk, rst_n, erst, run, step, hmem, clr_late, p_we, tx_ne, up_ne, rx_nf,
    input wire [8:0] entry, input wire [7:0] presc, input wire [7:0] frac, input wire [3:0] oinit,
    input wire [3:0] in, input wire [15:0] p_wd, input wire [15:0] ir,
    input wire [7:0] tx_data, input wire [7:0] up_data
);
  wire [217:0] ov, oh;   // all outputs, concatenated
  lyre_engine v (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hmem(hmem),
      .clr_late(clr_late), .entry(entry), .presc(presc), .frac(frac), .oinit(oinit), .p_we(p_we),
      .p_wd(p_wd), .ir(ir), .in(in), .tx_data(tx_data), .tx_ne(tx_ne), .up_data(up_data),
      .up_ne(up_ne), .rx_nf(rx_nf),
      .m_addr(ov[8:0]), .m_we(ov[9]), .m_wd(ov[25:10]), .tx_pop(ov[26]), .up_pop(ov[27]),
      .rx_push(ov[28]), .rx_drop(ov[29]), .rx_data(ov[37:30]), .f_clr(ov[45:38]),
      .f_set(ov[53:46]), .f_tgl(ov[61:54]), .halt(ov[62]), .pc(ov[71:63]), .link(ov[80:72]),
      .out(ov[84:81]), .oe(ov[88:85]), .p(ov[104:89]), .t(ov[120:105]), .regs(ov[184:121]),
      .c(ov[185]), .late(ov[186]), .dbg(ov[217:187]));
  lyre_engine_hc h (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hmem(hmem),
      .clr_late(clr_late), .entry(entry), .presc(presc), .frac(frac), .oinit(oinit), .p_we(p_we),
      .p_wd(p_wd), .ir(ir), .in(in), .tx_data(tx_data), .tx_ne(tx_ne), .up_data(up_data),
      .up_ne(up_ne), .rx_nf(rx_nf),
      .m_addr(oh[8:0]), .m_we(oh[9]), .m_wd(oh[25:10]), .tx_pop(oh[26]), .up_pop(oh[27]),
      .rx_push(oh[28]), .rx_drop(oh[29]), .rx_data(oh[37:30]), .f_clr(oh[45:38]),
      .f_set(oh[53:46]), .f_tgl(oh[61:54]), .halt(oh[62]), .pc(oh[71:63]), .link(oh[80:72]),
      .out(oh[84:81]), .oe(oh[88:85]), .p(oh[104:89]), .t(oh[120:105]), .regs(oh[184:121]),
      .c(oh[185]), .late(oh[186]), .dbg(oh[217:187]));

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @* if (init) assume (!rst_n);       // both start from reset
  always @* assert (ov == oh);
  always @* cover (!init && ov[62]);          // ... and the proof sees real execution (a halt)
endmodule
