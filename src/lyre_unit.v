/*
 * Lyrebird unit: one engine, its configuration registers and its two host FIFOs.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_unit #(
    parameter AW = 7
) (
    input  wire          clk,
    input  wire          rst_n,
    // host register bus, already decoded for this unit
    input  wire          wr,
    input  wire          pop,      // a read of a valid word was committed
    input  wire [3:0]    ra,
    input  wire [15:0]   wd,
    output reg  [15:0]   rd,
    // program memory: two read ports and the host's write port
    output wire [AW-1:0] a_seq,    // pc + 1
    output wire [AW-1:0] a_tgt,    // jump target, or ENTRY while in reset
    input  wire [15:0]   d_seq,
    input  wire [15:0]   d_tgt,
    input  wire          pw,
    input  wire [AW-1:0] pwa,
    input  wire [15:0]   pwd,
    // pins and flags
    input  wire [31:0]   insrc,
    output wire [3:0]    out,
    output wire [3:0]    oe,
    output reg  [3:0]    od,
    output wire [7:0]    f_clr,
    output wire [7:0]    f_set,
    output wire [7:0]    f_tgl,
    output reg           run,
    output wire [143:0]  dbg
);
  reg          erst;
  reg [AW-1:0] entry;
  reg [7:0]    presc;
  reg [19:0]   insel;
  reg [3:0]    oinit;

  wire        w_ctrl = wr & (ra == 4'd0);
  wire        w_fifo = wr & (ra == 4'd6);
  wire [AW-1:0] pc;
  wire        adv, jmp;
  wire        halt, c, late, tx_ne, tx_nf, rx_ne, rx_nf, tx_pop, rx_push;
  wire [7:0]  tx_data, rx_data, rx_head;
  wire [2:0]  tx_n, rx_n;
  wire [15:0] p, t;
  wire [63:0] regs;
  wire [18:0] edbg;
  wire [3:0]  in = {insrc[insel[19:15]], insrc[insel[14:10]], insrc[insel[9:5]], insrc[insel[4:0]]};

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      run <= 1'b0; erst <= 1'b1; entry <= {AW{1'b0}}; presc <= 8'd0;
      insel <= 20'd0; od <= 4'd0; oinit <= 4'd0;
    end else begin
      if (halt) run <= 1'b0;
      if (wr) case (ra)
        4'd0: begin run <= wd[0]; erst <= wd[1]; end
        4'd1: entry <= wd[AW-1:0];
        4'd3: presc <= wd[7:0];
        4'd4: insel[14:0] <= wd[14:0];
        4'd5: begin insel[19:15] <= wd[4:0]; od <= wd[11:8]; oinit <= wd[15:12]; end
        default: ;
      endcase
    end

  // Fetch. The instruction for the next clock is read one clock early from both possible
  // successors (pc + 1 and the jump target), so the memory read runs in parallel with
  // execution instead of before it. A host write to an address being fetched is forwarded.
  // Architecturally nothing changes: the engine still sees mem[pc] on every clock.
  reg  [15:0] ir;
  assign a_seq = pc + 1'b1;
  assign a_tgt = erst ? entry : ir[AW-1:0];
  wire [15:0] f_cur = (pw & (pwa == pc))    ? pwd : ir;
  wire [15:0] f_seq = (pw & (pwa == a_seq)) ? pwd : d_seq;
  wire [15:0] f_tgt = (pw & (pwa == a_tgt)) ? pwd : d_tgt;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) ir <= 16'd0;
    else ir <= (erst | (adv & jmp)) ? f_tgt : adv ? f_seq : f_cur;

  lyre_fifo tx (.clk(clk), .rst_n(rst_n), .clr(erst), .push(w_fifo), .pop(tx_pop),
                .din(wd[7:0]), .dout(tx_data), .ne(tx_ne), .nf(tx_nf), .level(tx_n));
  lyre_fifo rx (.clk(clk), .rst_n(rst_n), .clr(erst), .push(rx_push), .pop(pop & (ra == 4'd6)),
                .din(rx_data), .dout(rx_head), .ne(rx_ne), .nf(rx_nf), .level(rx_n));

  lyre_engine #(.AW(AW)) eng (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(w_ctrl & wd[2]),
      .clr_late(w_ctrl & wd[3]), .entry(entry), .presc(presc), .oinit(oinit),
      .p_we(wr & (ra == 4'd2)), .p_wd(wd), .ir(ir), .in(in),
      .tx_data(tx_data), .tx_ne(tx_ne), .tx_pop(tx_pop),
      .rx_nf(rx_nf), .rx_push(rx_push), .rx_data(rx_data),
      .f_clr(f_clr), .f_set(f_set), .f_tgl(f_tgl), .halt(halt), .adv(adv), .jmp(jmp),
      .pc(pc), .out(out), .oe(oe), .p(p), .t(t), .regs(regs), .c(c), .late(late), .dbg(edbg));

  wire [7:0] pc8 = {{(8 - AW) {1'b0}}, pc};
  always @*
    case (ra)
      4'd0: rd = {pc8, 2'd0, c, late, 2'd0, erst, run};
      4'd1: rd = {{(16 - AW) {1'b0}}, entry};
      4'd2: rd = p;
      4'd3: rd = {8'd0, presc};
      4'd4: rd = {1'b0, insel[14:0]};
      4'd5: rd = {oinit, od, 3'd0, insel[19:15]};
      4'd6: rd = {rx_ne, 7'd0, rx_ne ? rx_head : 8'd0};
      4'd7: rd = {9'd0, rx_n, 1'b0, tx_n};
      4'd8: rd = regs[15:0];
      4'd9: rd = regs[31:16];
      4'd10: rd = regs[47:32];
      4'd11: rd = regs[63:48];
      4'd12: rd = t;
      4'd13: rd = {4'd0, in, oe, out};
      default: rd = 16'd0;
    endcase

  // everything the lock-step testbench compares, in one vector (unused in the layout)
  assign dbg = {3'd0, erst, run, rx_n, tx_n, edbg, late, c, oe, out, p, t, regs, pc8};
  wire _unused = tx_nf;
endmodule
