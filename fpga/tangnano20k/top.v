/*
 * Lyrebird on a Sipeed Tang Nano 20K (Gowin GW2AR-18): the chip's RTL, unchanged, at 27 MHz.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyrebird_tn20k (
    input  wire       clk,      // 27 MHz crystal
    input  wire [7:0] ui,       // ui[3] = USB serial from the PC (on-board BL616)
    output wire [7:0] uo,       // uo[4] = USB serial to the PC; uo[7] = on-board RGB LED
    inout  wire [7:0] uio,
    output wire       run_n     // LED5: lit once out of reset
);
  reg [7:0] por = 8'd0;         // power-on reset, about 5 us
  always @(posedge clk) if (!por[7]) por <= por + 8'd1;

  wire [7:0] uio_in, uio_out, uio_oe;
  tt_um_alphasafal_lyrebird chip (
      .ui_in(ui), .uo_out(uo), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe),
      .ena(1'b1), .clk(clk), .rst_n(por[7]));

  genvar k;   // Gowin's bidirectional pad buffer (OEN is active low)
  generate for (k = 0; k < 8; k = k + 1) begin : pad
    IOBUF b (.IO(uio[k]), .O(uio_in[k]), .I(uio_out[k]), .OEN(~uio_oe[k]));
  end endgenerate
  assign run_n = ~por[7];
endmodule
