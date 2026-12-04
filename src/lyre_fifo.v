/*
 * Lyrebird: 4-entry byte FIFO between the host port and an engine.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_fifo (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clr,
    input  wire       push,
    input  wire       pop,
    input  wire [7:0] din,
    output wire [7:0] dout,
    output wire       ne,     // not empty
    output wire       nf,     // not full
    output wire [2:0] level
);
  reg [7:0] m[0:3];
  reg [1:0] wp, rp;
  reg [2:0] n;
  wire do_push = push & nf;
  wire do_pop  = pop & ne;

  assign ne    = n != 3'd0;
  assign nf    = ~n[2];
  assign level = n;
  assign dout  = m[rp];

  always @(posedge clk) if (do_push & ~clr) m[wp] <= din;

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      wp <= 2'd0; rp <= 2'd0; n <= 3'd0;
    end else if (clr) begin
      wp <= 2'd0; rp <= 2'd0; n <= 3'd0;
    end else begin
      if (do_push) wp <= wp + 2'd1;
      if (do_pop) rp <= rp + 2'd1;
      n <= n + {2'd0, do_push} - {2'd0, do_pop};
    end
endmodule
