/*
 * Lyrebird: the memory of one engine, 512 words of 16 bits, one synchronous port.
 * On the chip it is an IHP SRAM macro. With LYRE_GENERIC_MEM (FPGA builds and proofs) it is an
 * array that an FPGA maps to block RAM; it behaves the same on every clock.
 *   read  (we = 0): dout shows the addressed word from the next clock on
 *   write (we = 1): the word is written; dout keeps its value
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_mem (
    input  wire        clk,
    input  wire [8:0]  addr,
    input  wire        we,
    input  wire [15:0] din,
    output wire [15:0] dout
);
`ifdef LYRE_GENERIC_MEM
  reg [15:0] m[0:511];
  reg [15:0] q;
  always @(posedge clk)
    if (we) m[addr] <= din;
    else q <= m[addr];
  assign dout = q;
`else
  // The instance name ("sram") is referenced by MACROS and PDN_MACRO_CONNECTIONS in src/config.json
  RM_IHPSG13_1P_512x16_c2_bm_bist sram (
      .A_CLK      (clk),
      .A_MEN      (1'b1),
      .A_WEN      (we),
      .A_REN      (~we),
      .A_ADDR     (addr),
      .A_DIN      (din),
      .A_DLY      (1'b1),               // must be tied high (see the macro's datasheet)
      .A_DOUT     (dout),
      .A_BM       (16'hFFFF),
      .A_BIST_CLK (1'b0),
      .A_BIST_EN  (1'b0),
      .A_BIST_MEN (1'b0),
      .A_BIST_WEN (1'b0),
      .A_BIST_REN (1'b0),
      .A_BIST_ADDR(9'd0),
      .A_BIST_DIN (16'd0),
      .A_BIST_BM  (16'd0)
  );
`endif
endmodule
