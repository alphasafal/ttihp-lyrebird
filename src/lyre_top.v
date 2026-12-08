/*
 * Lyrebird: a time-triggered protocol emulator.
 * N engines share one program memory; any engine output slot can drive any output pin and
 * any engine input slot can listen to any pin, output or flag.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_top #(
    parameter N  = 4,  // engines (1..4)
    parameter AW = 7   // program memory = 2**AW words
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] ui_in,
    input  wire [7:0] uio_in,
    output wire [7:0] uo_out,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe
);
  localparam [15:0] ID = 16'h4C59;  // "LY"

  // ----------------------------------------------------------- reset
  // Reset is applied at once (asynchronously) but released in step with the clock, so no
  // flip-flop leaves reset a clock earlier or later than the others.
  reg [1:0] rst_s;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) rst_s <= 2'b00;
    else rst_s <= {rst_s[0], 1'b1};
  wire rst_ni = rst_s[1];

  // ------------------------------------------------------ input synchronisers
  reg [7:0] ui_s1, ui_s, uio_s1, uio_s;
  always @(posedge clk or negedge rst_ni)
    if (!rst_ni) begin
      ui_s1 <= 8'd0; ui_s <= 8'd0; uio_s1 <= 8'd0; uio_s <= 8'd0;
    end else begin
      ui_s1 <= ui_in; ui_s <= ui_s1; uio_s1 <= uio_in; uio_s <= uio_s1;
    end

  // ---------------------------------------------------------------- host port
  wire        h_wr, h_pop, h_space, h_progrd, miso;
  wire [7:0]  h_addr;
  wire [15:0] h_wdata;
  reg  [15:0] h_rdata;
  lyre_host host (
      .clk(clk), .rst_n(rst_ni), .csn(ui_s[0]), .sck(ui_s[1]), .mosi(ui_s[2]), .miso(miso),
      .wr(h_wr), .pop(h_pop), .space(h_space), .progrd(h_progrd),
      .addr(h_addr), .wdata(h_wdata), .rdata(h_rdata));

  // ----------------------------------------------------------- program memory
  reg [15:0] mem[0:(1<<AW)-1];
  always @(posedge clk) if (h_wr & ~h_space) mem[h_addr[AW-1:0]] <= h_wdata;

  // ------------------------------------------------------------------ engines
  reg  [7:0]      flags;
  wire [31:0]     insrc = {flags, uo_out, uio_s, ui_s};
  wire [15:0]     out_all, oe_all, od_all;     // [4*engine + slot]
  wire [16*4-1:0] rd_all;
  wire [8*4-1:0]  fclr_all, fset_all, ftgl_all;
  wire [15:0]     ir0;
  /* verilator lint_off UNUSEDSIGNAL */
  wire [144*4-1:0] dbg;
  /* verilator lint_on UNUSEDSIGNAL */

  genvar g;
  generate
    for (g = 0; g < 4; g = g + 1) begin : u
      if (g < N) begin : on
        wire          sel = h_space & (h_addr[7:4] == g);
        wire          run;
        wire [AW-1:0] pc;
        // engine 0 lends its fetch port to the host for program read-back while it is stopped,
        // and is frozen meanwhile so that a pending single step cannot run the borrowed word
        wire          lend = (g == 0) & h_progrd & ~run;
        wire [AW-1:0] fa = lend ? h_addr[AW-1:0] : pc;
        wire [15:0]   ir = mem[fa];
        lyre_unit #(.AW(AW)) unit (
            .clk(clk), .rst_n(rst_ni), .wr(h_wr & sel), .pop(h_pop & sel), .hold(lend), .ra(h_addr[3:0]),
            .wd(h_wdata), .rd(rd_all[16*g+:16]), .pc(pc), .ir(ir), .insrc(insrc),
            .out(out_all[4*g+:4]), .oe(oe_all[4*g+:4]), .od(od_all[4*g+:4]),
            .f_clr(fclr_all[8*g+:8]), .f_set(fset_all[8*g+:8]), .f_tgl(ftgl_all[8*g+:8]),
            .run(run), .dbg(dbg[144*g+:144]));
        if (g == 0) begin : port0
          assign ir0 = ir;
        end
      end else begin : off
        assign rd_all[16*g+:16]  = 16'd0;
        assign out_all[4*g+:4]   = 4'd0;
        assign oe_all[4*g+:4]    = 4'd0;
        assign od_all[4*g+:4]    = 4'd0;
        assign fclr_all[8*g+:8]  = 8'd0;
        assign fset_all[8*g+:8]  = 8'd0;
        assign ftgl_all[8*g+:8]  = 8'd0;
        assign dbg[144*g+:144]   = 144'd0;
      end
    end
  endgenerate

  wire [7:0] fclr = fclr_all[7:0] | fclr_all[15:8] | fclr_all[23:16] | fclr_all[31:24];
  wire [7:0] fset = fset_all[7:0] | fset_all[15:8] | fset_all[23:16] | fset_all[31:24];
  wire [7:0] ftgl = ftgl_all[7:0] | ftgl_all[15:8] | ftgl_all[23:16] | ftgl_all[31:24];
  wire       h_reg = h_wr & h_space;

  always @(posedge clk or negedge rst_ni)
    if (!rst_ni) flags <= 8'd0;
    else if (h_reg & (h_addr == 8'h50)) flags <= h_wdata[7:0];
    else flags <= ((flags & ~fclr) | fset) ^ ftgl;

  // ------------------------------------------------------------------ pin mux
  // pinmap[k] = {invert, idle level, slot[1:0], engine[1:0], enable}; k = 0..7 uo_out, 8..15 uio
  reg [6:0] pinmap[0:15];
  integer i;
  always @(posedge clk or negedge rst_ni)
    if (!rst_ni) for (i = 0; i < 16; i = i + 1) pinmap[i] <= 7'd0;
    else if (h_reg & (h_addr[7:4] == 4'h4)) pinmap[h_addr[3:0]] <= h_wdata[6:0];

  genvar k;
  generate
    for (k = 0; k < 8; k = k + 1) begin : pin
      wire [6:0] mo = pinmap[k];
      wire [6:0] mb = pinmap[k+8];
      wire [3:0] io = {mo[2:1], mo[4:3]};
      wire [3:0] ib = {mb[2:1], mb[4:3]};
      wire       vo = out_all[io] ^ mo[6];
      wire       vb = out_all[ib] ^ mb[6];
      wire       _unused = &{mb[5], 1'b0};  // uio pins idle released; there is no idle level
      if (k == 3) begin : hostpin
        assign uo_out[k] = miso;
        wire _unused_host = &{mo, vo, 1'b0};
      end else begin : userpin
        assign uo_out[k] = mo[0] ? vo : mo[5];
      end
      // open-drain slots never drive high: 1 releases the pin, 0 pulls it low
      assign uio_out[k] = mb[0] & ~od_all[ib] & vb;
      assign uio_oe[k]  = mb[0] & (od_all[ib] ? ~vb : oe_all[ib]);
    end
  endgenerate

  // ---------------------------------------------------------------- read mux
  always @*
    if (!h_space) h_rdata = ir0;
    else
      case (h_addr[7:4])
        4'd0: h_rdata = rd_all[15:0];
        4'd1: h_rdata = rd_all[31:16];
        4'd2: h_rdata = rd_all[47:32];
        4'd3: h_rdata = rd_all[63:48];
        4'd4: h_rdata = {9'd0, pinmap[h_addr[3:0]]};
        4'd5:
          case (h_addr[3:0])
            4'd0: h_rdata = {8'd0, flags};
            4'd1: h_rdata = ID;
            4'd2: h_rdata = {uio_s, ui_s};
            default: h_rdata = 16'd0;
          endcase
        default: h_rdata = 16'd0;
      endcase
endmodule
