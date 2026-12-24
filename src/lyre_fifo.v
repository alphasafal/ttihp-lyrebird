/*
 * Lyrebird: 16-entry byte FIFO between the host port and an engine.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_fifo #(
    parameter LG = 4          // depth = 2**LG
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clr,
    input  wire        push,
    input  wire        pop,
    input  wire [7:0]  din,
    output wire [7:0]  dout,
    output wire        ne,     // not empty
    output wire        nf,     // not full
    output wire [LG:0] level
);
  reg [7:0]    m[0:(1<<LG)-1];
  reg [LG-1:0] wp, rp;
  reg [LG:0]   n;
  wire do_push = push & nf;
  wire do_pop  = pop & ne;

  assign ne    = n != {(LG + 1) {1'b0}};
  assign nf    = ~n[LG];
  assign level = n;
  assign dout  = m[rp];

  always @(posedge clk) if (do_push & ~clr) m[wp] <= din;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      wp <= {LG{1'b0}}; rp <= {LG{1'b0}}; n <= {(LG + 1) {1'b0}};
    end else if (clr) begin
      wp <= {LG{1'b0}}; rp <= {LG{1'b0}}; n <= {(LG + 1) {1'b0}};
    end else begin
      if (do_push) wp <= wp + 1'b1;
      if (do_pop) rp <= rp + 1'b1;
      n <= n + {{LG{1'b0}}, do_push} - {{LG{1'b0}}, do_pop};
    end

`ifdef FORMAL
  // the level is the distance between the pointers and never more than the depth; with
  // that, a push cannot land on the head (used by formal/fv_fifo_read.v)
  always @(posedge clk) if (rst_n) assert (n <= (1 << LG) && n[LG-1:0] == wp - rp);
`endif
endmodule
