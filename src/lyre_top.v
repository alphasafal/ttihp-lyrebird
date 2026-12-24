/*
 * Lyrebird: a time-triggered protocol emulator.
 * Four engines, each with its own 512-word memory for code and data; any engine output slot
 * can drive any output pin and any engine input slot can listen to any pin, output or flag.
 * The engines form a ring: each can take the bytes the engine before it pushes.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_top (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] ui_in,
    input  wire [7:0] uio_in,
    output wire [7:0] uo_out,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe
);
  localparam [15:0] ID = 16'h4C32;  // "L2"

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
  wire        h_wr, h_pop, h_claim, h_space, h_bcast, h_mrd, miso;
  /* verilator lint_off UNUSEDSIGNAL */
  wire [43:0] h_dbg;             // unused here: the proof of the FIFO read looks at it
  /* verilator lint_on UNUSEDSIGNAL */
  wire [10:0] h_addr;
  wire [15:0] h_wdata;
  reg  [15:0] h_rdata;
  lyre_host host (
      .clk(clk), .rst_n(rst_ni), .csn(ui_s[0]), .sck(ui_s[1]), .mosi(ui_s[2]), .miso(miso),
      .wr(h_wr), .pop(h_pop), .claim(h_claim), .space(h_space), .bcast(h_bcast), .mrd(h_mrd),
      .addr(h_addr), .wdata(h_wdata), .rdata(h_rdata), .dbg(h_dbg));

  // ------------------------------------------------------- engines and memories
  reg  [7:0]      flags;
  wire [31:0]     insrc = {flags, uo_out, uio_s, ui_s};
  wire [15:0]     out_all, oe_all, od_all;     // [4*engine + slot]
  wire [16*4-1:0] rd_all, ir_all, mwd_all;
  wire [9*4-1:0]  ma_all;
  wire [3:0]      mwe_all;
  wire [8*4-1:0]  fclr_all, fset_all, ftgl_all;
  wire [8*4-1:0]  dn_data;                     // each engine's output FIFO, as the next engine sees it
  wire [3:0]      dn_ne, dn_pop;
  /* verilator lint_off UNUSEDSIGNAL */
  wire [176*4-1:0] dbg;
  /* verilator lint_on UNUSEDSIGNAL */

  // The host reaches an engine's memory through the engine's own port: a write (to one engine,
  // or to all four at once) or a read takes the port for one clock.
  wire       h_mwr = h_wr & ~h_space;
  wire [3:0] hm_wr = {4{h_mwr}} & ({4{h_bcast}} | (4'd1 << h_addr[10:9]));
  wire [3:0] hm_rd = {4{h_mrd}} & (4'd1 << h_addr[10:9]);
  wire [3:0] hmem  = hm_wr | hm_rd;

  genvar g;
  generate
    for (g = 0; g < 4; g = g + 1) begin : u
      wire sel = h_space & (h_addr[7:4] == g);
      lyre_unit unit (
          .clk(clk), .rst_n(rst_ni), .wr(h_wr & sel), .pop(h_pop & sel), .hclaim(h_claim & sel),
          .ra(h_addr[3:0]),
          .wd(h_wdata), .rd(rd_all[16*g+:16]),
          .hmem(hmem[g]), .ir(ir_all[16*g+:16]), .m_addr(ma_all[9*g+:9]), .m_we(mwe_all[g]),
          .m_wd(mwd_all[16*g+:16]), .insrc(insrc),
          .out(out_all[4*g+:4]), .oe(oe_all[4*g+:4]), .od(od_all[4*g+:4]),
          .f_clr(fclr_all[8*g+:8]), .f_set(fset_all[8*g+:8]), .f_tgl(ftgl_all[8*g+:8]),
          // a ring: engine g takes from engine g - 1, engine 0 from engine 3
          .up_data(dn_data[8*((g+3)%4)+:8]), .up_ne(dn_ne[(g+3)%4]), .up_pop(dn_pop[(g+3)%4]),
          .dn_data(dn_data[8*g+:8]), .dn_ne(dn_ne[g]), .dn_pop(dn_pop[g]),
          .dbg(dbg[176*g+:176]));
    end
  endgenerate

  // The memories are instantiated one by one so that the macros have plain names
  // (core.mem0.sram ...) for MACROS and PDN_MACRO_CONNECTIONS in src/config.json.
  lyre_mem mem0 (.clk(clk), .addr(hmem[0] ? h_addr[8:0] : ma_all[8:0]),   .we(hm_wr[0] | mwe_all[0]),
                 .din(hm_wr[0] ? h_wdata : mwd_all[15:0]),  .dout(ir_all[15:0]));
  lyre_mem mem1 (.clk(clk), .addr(hmem[1] ? h_addr[8:0] : ma_all[17:9]),  .we(hm_wr[1] | mwe_all[1]),
                 .din(hm_wr[1] ? h_wdata : mwd_all[31:16]), .dout(ir_all[31:16]));
  lyre_mem mem2 (.clk(clk), .addr(hmem[2] ? h_addr[8:0] : ma_all[26:18]), .we(hm_wr[2] | mwe_all[2]),
                 .din(hm_wr[2] ? h_wdata : mwd_all[47:32]), .dout(ir_all[47:32]));
  lyre_mem mem3 (.clk(clk), .addr(hmem[3] ? h_addr[8:0] : ma_all[35:27]), .we(hm_wr[3] | mwe_all[3]),
                 .din(hm_wr[3] ? h_wdata : mwd_all[63:48]), .dout(ir_all[63:48]));

  // A word the host reads is on the memory's output one clock after the read; it is kept
  // here because the memory goes straight back to fetching instructions.
  reg        mcap;
  reg [1:0]  mcap_e;
  reg [15:0] mdata;
  always @(posedge clk or negedge rst_ni)
    if (!rst_ni) begin
      mcap <= 1'b0; mcap_e <= 2'd0; mdata <= 16'd0;
    end else begin
      mcap <= h_mrd;
      if (h_mrd) mcap_e <= h_addr[10:9];
      if (mcap) mdata <= ir_all[16*mcap_e+:16];
    end

  wire [7:0] fclr = fclr_all[7:0] | fclr_all[15:8] | fclr_all[23:16] | fclr_all[31:24];
  wire [7:0] fset = fset_all[7:0] | fset_all[15:8] | fset_all[23:16] | fset_all[31:24];
  wire [7:0] ftgl = ftgl_all[7:0] | ftgl_all[15:8] | ftgl_all[23:16] | ftgl_all[31:24];
  wire       h_reg = h_wr & h_space;

  always @(posedge clk or negedge rst_ni)
    if (!rst_ni) flags <= 8'd0;
    else if (h_reg & (h_addr[7:0] == 8'h50)) flags <= h_wdata[7:0];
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
    if (!h_space) h_rdata = mdata;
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
