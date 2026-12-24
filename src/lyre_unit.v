/*
 * Lyrebird unit: one engine, its configuration registers and its two FIFOs: bytes from the
 * host, and bytes for the host or for the next engine (whichever takes them).
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_unit (
    input  wire         clk,
    input  wire         rst_n,
    // host register bus, already decoded for this unit
    input  wire         wr,
    input  wire         pop,      // a read of a valid word was committed
    input  wire         hclaim,   // the host is in the middle of reading a word of this unit
    input  wire [3:0]   ra,
    input  wire [15:0]  wd,
    output reg  [15:0]  rd,
    // this engine's memory
    input  wire         hmem,     // the host is using the memory port on this clock
    input  wire [15:0]  ir,
    output wire [8:0]   m_addr,
    output wire         m_we,
    output wire [15:0]  m_wd,
    // pins and flags
    input  wire [31:0]  insrc,
    output wire [3:0]   out,
    output wire [3:0]   oe,
    output reg  [3:0]   od,
    output wire [7:0]   f_clr,
    output wire [7:0]   f_set,
    output wire [7:0]   f_tgl,
    // engine to engine: this engine takes bytes from the one before it (up) and offers the
    // bytes it pushes to the one after it (dn)
    input  wire [7:0]   up_data,
    input  wire         up_ne,
    output wire         up_pop,
    output wire [7:0]   dn_data,
    output wire         dn_ne,
    input  wire         dn_pop,
    output wire [175:0] dbg
);
  reg         run, erst, tx_ovf, rx_ovf;
  reg [8:0]   entry;
  reg [7:0]   presc, frac;
  reg [19:0]  insel;
  reg [3:0]   oinit;

  wire        w_ctrl = wr & (ra == 4'd0);
  wire        w_fifo = wr & (ra == 4'd6);
  wire        w_stat = wr & (ra == 4'd7);
  wire        halt, c, late, tx_ne, tx_nf, rx_ne, rx_nf, tx_pop, rx_push, rx_drop;
  wire [7:0]  tx_data, rx_data, rx_head;
  wire [4:0]  tx_n, rx_n;
  wire [8:0]  pc, link;
  wire [15:0] p, t;
  wire [63:0] regs;
  wire [30:0] edbg;
  wire [3:0]  in = {insrc[insel[19:15]], insrc[insel[14:10]], insrc[insel[9:5]], insrc[insel[4:0]]};

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      run <= 1'b0; erst <= 1'b1; entry <= 9'd0; presc <= 8'd0; frac <= 8'd0;
      insel <= 20'd0; od <= 4'd0; oinit <= 4'd0; tx_ovf <= 1'b0; rx_ovf <= 1'b0;
    end else begin
      if (halt) run <= 1'b0;
      // a byte that did not fit is remembered until the host writes a 1 to the bit
      if (erst) begin tx_ovf <= 1'b0; rx_ovf <= 1'b0; end
      else begin
        if (w_fifo & ~tx_nf) tx_ovf <= 1'b1;
        else if (w_stat & wd[14]) tx_ovf <= 1'b0;
        if (rx_drop) rx_ovf <= 1'b1;
        else if (w_stat & wd[15]) rx_ovf <= 1'b0;
      end
      if (wr) case (ra)
        4'd0: begin run <= wd[0]; erst <= wd[1]; end
        4'd1: entry <= wd[8:0];
        4'd3: begin presc <= wd[7:0]; frac <= wd[15:8]; end
        4'd4: insel[14:0] <= wd[14:0];
        4'd5: begin insel[19:15] <= wd[4:0]; od <= wd[11:8]; oinit <= wd[15:12]; end
        default: ;
      endcase
    end

  lyre_fifo tx (.clk(clk), .rst_n(rst_n), .clr(erst), .push(w_fifo), .pop(tx_pop),
                .din(wd[7:0]), .dout(tx_data), .ne(tx_ne), .nf(tx_nf), .level(tx_n));
  lyre_fifo rx (.clk(clk), .rst_n(rst_n), .clr(erst), .push(rx_push), .pop((pop & (ra == 4'd6)) | dn_pop),
                .din(rx_data), .dout(rx_head), .ne(rx_ne), .nf(rx_nf), .level(rx_n));

  lyre_engine eng (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(w_ctrl & wd[2]), .hmem(hmem),
      .clr_late(w_ctrl & wd[3]), .entry(entry), .presc(presc), .frac(frac), .oinit(oinit),
      .p_we(wr & (ra == 4'd2)), .p_wd(wd), .ir(ir), .m_addr(m_addr), .m_we(m_we), .m_wd(m_wd), .in(in),
      .tx_data(tx_data), .tx_ne(tx_ne), .tx_pop(tx_pop), .up_data(up_data), .up_ne(up_ne), .up_pop(up_pop),
      .rx_nf(rx_nf), .rx_push(rx_push), .rx_drop(rx_drop), .rx_data(rx_data),
      .f_clr(f_clr), .f_set(f_set), .f_tgl(f_tgl), .halt(halt),
      .pc(pc), .link(link), .out(out), .oe(oe), .p(p), .t(t), .regs(regs), .c(c), .late(late), .dbg(edbg));

  // A byte goes to whoever takes it first, and the host takes it when its read of the FIFO
  // shows it the byte, not sixteen clock edges later when the read ends: for that long the
  // next engine sees the FIFO as empty.
  assign dn_data = rx_head;
  assign dn_ne   = rx_ne & ~(hclaim & (ra == 4'd6));

  always @*
    case (ra)
      4'd0: rd = {pc, 1'b0, c, late, 2'd0, erst, run};
      4'd1: rd = {7'd0, entry};
      4'd2: rd = p;
      4'd3: rd = {frac, presc};
      4'd4: rd = {1'b0, insel[14:0]};
      4'd5: rd = {oinit, od, 3'd0, insel[19:15]};
      4'd6: rd = {rx_ne, 7'd0, rx_ne ? rx_head : 8'd0};
      4'd7: rd = {rx_ovf, tx_ovf, 1'b0, rx_n, 3'd0, tx_n};
      4'd8: rd = regs[15:0];
      4'd9: rd = regs[31:16];
      4'd10: rd = regs[47:32];
      4'd11: rd = regs[63:48];
      4'd12: rd = t;
      4'd13: rd = {4'd0, in, oe, out};
      4'd14: rd = {7'd0, link};
      default: rd = 16'd0;
    endcase

  // everything the lock-step testbench compares, in one vector (unused in the layout)
  assign dbg = {7'd0, rx_ovf, tx_ovf, erst, run, rx_n, tx_n, edbg[30:19], link, edbg[18:0],
                late, c, oe, out, p, t, regs, pc};
endmodule
