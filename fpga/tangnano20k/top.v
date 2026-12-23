/*
 * Lyrebird on a Sipeed Tang Nano 20K (Gowin GW2AR-18): the chip's RTL, unchanged, at the
 * board's 27 MHz, or with LYRE_PLL defined at 40.5 MHz from the on-chip PLL (27 MHz x 3 / 2):
 * close to the 40 MHz the chip is made for, and exactly 27 clocks per low-speed USB bit.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyrebird_tn20k (
    input  wire       clk27,    // 27 MHz crystal
    input  wire [7:0] ui,       // ui[3] = USB serial from the PC (on-board BL616)
    output wire [7:0] uo,       // uo[4] = USB serial to the PC; uo[7] = on-board RGB LED
    inout  wire [7:0] uio,
    output wire       run_n     // LED5: lit once out of reset
);
`ifdef LYRE_PLL
  wire clk, lock;
  rPLL #(
      .FCLKIN("27"), .IDIV_SEL(1), .FBDIV_SEL(2), .ODIV_SEL(16),       // 27 MHz / 2 x 3 = 40.5 MHz; VCO at 648 MHz
      .DYN_IDIV_SEL("false"), .DYN_FBDIV_SEL("false"), .DYN_ODIV_SEL("false"), .DYN_DA_EN("false"),
      .DYN_SDIV_SEL(2), .PSDA_SEL("0000"), .DUTYDA_SEL("1000"),
      .CLKOUT_FT_DIR(1'b1), .CLKOUTP_FT_DIR(1'b1), .CLKOUT_DLY_STEP(0), .CLKOUTP_DLY_STEP(0),
      .CLKFB_SEL("internal"), .CLKOUT_BYPASS("false"), .CLKOUTP_BYPASS("false"), .CLKOUTD_BYPASS("false"),
      .CLKOUTD_SRC("CLKOUT"), .CLKOUTD3_SRC("CLKOUT"), .DEVICE("GW2AR-18C")
  ) pll (
      .CLKIN(clk27), .CLKFB(1'b0), .RESET(1'b0), .RESET_P(1'b0),
      .FBDSEL(6'd0), .IDSEL(6'd0), .ODSEL(6'd0), .PSDA(4'd0), .DUTYDA(4'd0), .FDLY(4'd0),
      .CLKOUT(clk), .LOCK(lock), .CLKOUTP(), .CLKOUTD(), .CLKOUTD3());
`else
  wire clk = clk27, lock = 1'b1;
`endif
  reg [7:0] por = 8'd0;         // power-on reset: about 5 us after the clock is good
  always @(posedge clk) if (!lock) por <= 8'd0; else if (!por[7]) por <= por + 8'd1;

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
