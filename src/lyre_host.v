/*
 * Lyrebird host port: SPI target (mode 0, MSB first) used to load programs, configure the
 * chip, exchange FIFO data and debug.
 *   frame = command byte, address byte, then 16-bit words
 *   command: bit 7 = write, bit 0 = space (0 program memory, 1 registers)
 *   program-memory addresses auto-increment; register addresses do not (FIFO bursts)
 * All inputs are already synchronised to clk; SCK must be slower than clk / 8.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_host (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        csn,
    input  wire        sck,
    input  wire        mosi,
    output wire        miso,
    output wire        wr,      // one clock: write wdata to {space, addr}
    output wire        pop,     // one clock: a register read with bit 15 set was read to its last bit
    output reg         space,
    output wire        progrd,  // program-memory read in its data phase
    output reg  [7:0]  addr,
    output wire [15:0] wdata,
    input  wire [15:0] rdata
);
  reg        sck_d, wmode, ld, vld;
  reg [1:0]  ph;                // 0 command, 1 address, 2 data
  reg [3:0]  bc;
  reg [14:0] sin;
  reg [15:0] sout;

  wire rise   = ~csn & sck & ~sck_d;
  wire fall   = ~csn & ~sck & sck_d;
  wire last8  = bc[2:0] == 3'd7;
  wire last16 = bc == 4'd15;
  wire data   = ph == 2'd2;
  // A read loads the next word speculatively on the falling edge before its first bit; vld
  // remembers its bit 15. The FIFO is popped only when the host clocks the word's last bit, so
  // a transfer abandoned part-way through a word loses nothing.
  wire commit = rise & data & ~wmode & last16;

  assign wdata  = {sin[14:0], mosi};
  assign wr     = rise & data & wmode & last16;
  assign pop    = commit & vld & space;
  assign progrd = ~csn & data & ~wmode & ~space;
  assign miso   = ~csn & sout[15];

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      sck_d <= 1'b0; wmode <= 1'b0; ld <= 1'b0; vld <= 1'b0; ph <= 2'd0; bc <= 4'd0;
      sin <= 15'd0; sout <= 16'd0; space <= 1'b0; addr <= 8'd0;
    end else begin
      sck_d <= sck;
      if (csn) begin
        ph <= 2'd0; bc <= 4'd0; ld <= 1'b0;
      end else begin
        if (rise) begin
          sin <= wdata[14:0];
          bc  <= bc + 4'd1;
          case (ph)
            2'd0: if (last8) begin wmode <= sin[6]; space <= mosi; ph <= 2'd1; bc <= 4'd0; end
            2'd1: if (last8) begin addr <= wdata[7:0]; ph <= 2'd2; bc <= 4'd0; ld <= ~wmode; end
            default: if (last16) begin
              if (~space) addr <= addr + 8'd1;
              ld <= ~wmode;
            end
          endcase
        end
        if (fall) begin
          if (ld) begin sout <= rdata; vld <= rdata[15]; ld <= 1'b0; end
          else sout <= {sout[14:0], 1'b0};
        end
      end
    end
endmodule
