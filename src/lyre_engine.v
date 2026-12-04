/*
 * Lyrebird engine: one time-triggered protocol processor.
 * Every instruction takes exactly one clock. An instruction with bit 15 set ("@") waits for
 * the engine's bit timer T to reach zero, executes on that clock and reloads T with P.
 * tools/lyre/sim.py is the executable specification of this module.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_engine #(
    parameter AW = 7
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire          erst,      // engine reset (level, synchronous)
    input  wire          run,
    input  wire          step,      // execute one engine clock while halted
    input  wire          clr_late,
    input  wire [AW-1:0] entry,
    input  wire [7:0]    presc,     // engine clock = clk / (presc + 1)
    input  wire [3:0]    oinit,     // reset level of the four outputs
    input  wire          p_we,      // host write to the period register
    input  wire [15:0]   p_wd,
    input  wire [15:0]   ir,        // instruction at pc
    input  wire [3:0]    in,        // the four input slots (synchronised)
    input  wire [7:0]    tx_data,   // host -> engine FIFO
    input  wire          tx_ne,
    output wire          tx_pop,
    input  wire          rx_nf,     // engine -> host FIFO
    output wire          rx_push,
    output wire [7:0]    rx_data,
    output wire [7:0]    f_clr,     // shared flags
    output wire [7:0]    f_set,
    output wire [7:0]    f_tgl,
    output wire          halt,
    output wire          adv,       // an instruction executes on this clock
    output wire          jmp,       // ... and it jumps to ir[AW-1:0]
    output reg  [AW-1:0] pc,
    output reg  [3:0]    out,
    output reg  [3:0]    oe,
    output reg  [15:0]   p,
    output reg  [15:0]   t,
    output wire [63:0]   regs,
    output reg           c,
    output reg           late,
    output wire [18:0]   dbg        // {step_pend, cnt, prev, chain, stale}
);
  reg [15:0] r0, r1, r2, r3;
  reg [7:0]  cnt, prev;
  reg        stale, chain, step_pend;

  // ---------------------------------------------------------------- decode
  wire        sync = ir[15];
  wire [3:0]  op   = ir[14:11];
  wire [2:0]  sub  = ir[10:8];
  wire [1:0]  rdi  = ir[9:8];
  wire [1:0]  rsi  = ir[1:0];
  wire [15:0] a    = rdi == 2'd0 ? r0 : rdi == 2'd1 ? r1 : rdi == 2'd2 ? r2 : r3;
  wire [15:0] b    = rsi == 2'd0 ? r0 : rsi == 2'd1 ? r1 : rsi == 2'd2 ? r2 : r3;
  wire        tz   = t == 16'd0;
  wire [7:0]  src  = {c, rx_nf, tx_ne, tz, in};      // condition / event sources

  function ev(input [4:0] e, input [7:0] now, input [7:0] old);
    case (e[1:0])
      2'd0: ev = ~now[e[4:2]];
      2'd1: ev = now[e[4:2]];
      2'd2: ev = old[e[4:2]] & ~now[e[4:2]];
      default: ev = ~old[e[4:2]] & now[e[4:2]];
    endcase
  endfunction
  wire ev_a = ev(ir[9:5], src, prev);
  wire ev_b = ev(ir[4:0], src, prev);

  wire is_misc = op == 4'd0;
  wire is_wait = op == 4'd9;
  wire is_fifo = op == 4'd13;
  wire f_push  = ir[10];
  wire f_ok    = f_push ? rx_nf : tx_ne;
  wire ready   = (~sync | tz) & (~is_wait | ev_a | ev_b) & (~is_fifo | ir[0] | f_ok);
  wire ce      = cnt == 8'd0;
  wire tick    = ce & (run | step_pend) & ~erst;
  wire exec    = tick & ready;

  // --------------------------------------------------------------- execute
  reg         wen, c_n, taken, sbit;
  reg  [1:0]  wdst;
  reg  [15:0] wval;
  reg  [3:0]  out_n, oe_n;
  wire [16:0] sum  = {1'b0, a} + {1'b0, b};
  wire [16:0] dif  = {1'b0, a} - {1'b0, b};
  wire [3:0]  m    = ir[7:4];
  wire [1:0]  slot = ir[5:4];

  always @* begin
    wen = 1'b0; wdst = rdi; wval = 16'd0; c_n = c; out_n = out; oe_n = oe; taken = 1'b0; sbit = 1'b0;
    case (op)
      4'd0: case (sub)
          3'd5: begin wen = 1'b1; wdst = rsi; wval = t; end
          3'd6: begin wen = 1'b1; wdst = rsi; wval = {12'd0, in}; end
          3'd7: c_n = ir[0];
          default: ;
        endcase
      4'd1: taken = 1'b1;
      4'd2: begin wen = 1'b1; wval = a - 16'd1; taken = a != 16'd1; end
      4'd3: taken = (a == 16'd0) ^ ir[10];
      4'd4: taken = src[sub];
      4'd5: taken = ~src[sub];
      4'd6: begin wen = 1'b1; wval = ir[10] ? {ir[7:0], a[7:0]} : {8'd0, ir[7:0]}; end
      4'd7: if (ir[10]) c_n = a == {8'd0, ir[7:0]};
            else begin wen = 1'b1; wval = a + {{8{ir[7]}}, ir[7:0]}; end
      4'd8: case (ir[7:4])
          4'd0:  begin wen = 1'b1; wval = b; end
          4'd1:  begin wen = 1'b1; wval = sum[15:0]; c_n = sum[16]; end
          4'd2:  begin wen = 1'b1; wval = dif[15:0]; c_n = dif[16]; end
          4'd3:  begin wen = 1'b1; wval = a & b; end
          4'd4:  begin wen = 1'b1; wval = a | b; end
          4'd5:  begin wen = 1'b1; wval = a ^ b; end
          4'd6:  begin wen = 1'b1; wval = {b[14:0], 1'b0}; c_n = b[15]; end
          4'd7:  begin wen = 1'b1; wval = {1'b0, b[15:1]}; c_n = b[0]; end
          4'd8:  begin wen = 1'b1; wval = {1'b0, a[15:1]} ^ (b & {16{a[0] ^ c}}); end
          4'd9:  begin wen = 1'b1; wval = {b[7:0], b[15:8]}; end
          4'd10: begin wen = 1'b1; wval = ~b; end
          4'd11: c_n = a == b;
          4'd12: c_n = a < b;
          default: ;
        endcase
      4'd9: c_n = ev_b & ~ev_a;
      4'd10: case (ir[9:8])
          2'd0: out_n = (out & ~m) | (ir[3:0] & m);
          2'd1: oe_n  = (oe & ~m) | (ir[3:0] & m);
          2'd2: out_n = out ^ m;
          default: out_n = (out & ~m) | (b[3:0] & m);
        endcase
      4'd11, 4'd12: begin
        if (op == 4'd11) begin
          sbit = ir[10] ? (ir[7] ? a[15] : a[7]) : a[0];
          wval = ir[10] ? {a[14:0], 1'b0} : {1'b0, a[15:1]};
          out_n[slot] = sbit;
        end else begin
          sbit = in[slot];
          wval = ir[10] ? {a[14:0], sbit} : ir[7] ? {sbit, a[15:1]} : {a[15:8], sbit, a[7:1]};
        end
        wen = ~ir[6];
        c_n = sbit;
        case (ir[3:2])
          2'd1: out_n[rsi] = 1'b0;
          2'd2: out_n[rsi] = 1'b1;
          2'd3: out_n[rsi] = ~out[rsi];
          default: ;
        endcase
      end
      4'd13: begin
        c_n = f_ok;
        if (~f_push & tx_ne) begin wen = 1'b1; wval = {8'd0, tx_data}; end
      end
      default: ;
    endcase
  end

  assign adv     = exec;
  assign jmp     = taken;
  assign tx_pop  = exec & is_fifo & ~f_push & tx_ne;
  assign rx_push = exec & is_fifo & f_push & rx_nf;
  assign rx_data = a[7:0];
  assign halt    = exec & is_misc & (sub == 3'd1);

  wire       is_flag = exec & (op == 4'd14);
  wire [7:0] fbit    = 8'd1 << ir[2:0];
  assign f_clr = (is_flag & ir[9:8] == 2'd0) ? fbit : 8'd0;
  assign f_set = (is_flag & ir[9:8] == 2'd1) ? fbit : 8'd0;
  assign f_tgl = (is_flag & ir[9:8] == 2'd2) ? fbit : 8'd0;

  // ------------------------------------------------------- timer and state
  wire t_half = exec & is_misc & (sub == 3'd2);
  wire t_ld   = exec & is_misc & (sub == 3'd3);
  wire p_ld   = exec & is_misc & (sub == 3'd4);
  wire reload = t_half | t_ld | (exec & sync);
  // instructions that re-phase the timer or block on the outside world end a timing chain
  wire brk    = is_wait | (is_fifo & ~ir[0]) | (is_misc & (sub == 3'd2 | sub == 3'd3));

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      pc <= {AW{1'b0}}; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0; r3 <= 16'd0;
      c <= 1'b0; t <= 16'd0; p <= 16'd0; out <= 4'd0; oe <= 4'd0;
      prev <= 8'd0; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= 1'b0;
    end else begin
      if (p_we) p <= p_wd;
      else if (p_ld) p <= b;
      if (erst) begin
        pc <= entry; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0; r3 <= 16'd0;
        c <= 1'b0; t <= 16'd0; out <= oinit; oe <= 4'd0;
        prev <= src; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= 1'b0;
      end else begin
        cnt       <= ce ? presc : cnt - 8'd1;
        step_pend <= step | (step_pend & ~ce);
        if (clr_late) late <= 1'b0;
        if (tick) begin
          prev  <= src;
          t     <= t_half ? {1'b0, p[15:1]} : t_ld ? b : (exec & sync) ? p : tz ? 16'd0 : t - 16'd1;
          stale <= ~reload & (stale | tz);
          if (exec) begin
            if (sync & stale & chain) late <= 1'b1;   // an "@" instruction missed its tick
            chain <= ~brk & (sync | chain);
            pc    <= taken ? ir[AW-1:0] : pc + 1'b1;
            c     <= c_n;
            out   <= out_n;
            oe    <= oe_n;
            if (wen) case (wdst)
              2'd0: r0 <= wval;
              2'd1: r1 <= wval;
              2'd2: r2 <= wval;
              default: r3 <= wval;
            endcase
          end
        end
      end
    end

  assign regs = {r3, r2, r1, r0};
  assign dbg  = {step_pend, cnt, prev, chain, stale};

`ifdef FORMAL
  // Timing guarantees, proved by induction for EVERY program: the instruction stream, the
  // pins, the FIFOs and the host are all left unconstrained (see docs/verification.md).
  reg        f_valid = 1'b0, f_clean = 1'b0;
  reg [16:0] f_gap;                                   // engine clocks since the last "@"
  reg [15:0] f_p;                                     // period loaded by the last "@"
  wire       f_pin = exec & sync;                     // an "@" instruction executes now
  wire [16:0] f_due = {1'b0, f_p} + 17'd1;

  always @(posedge clk) begin
    f_valid <= rst_n;
    if (!rst_n | erst) f_clean <= 1'b0;
    else if (tick) begin
      if (t_half | t_ld) f_clean <= 1'b0;             // timer re-phased on purpose
      else if (f_pin) begin f_clean <= 1'b1; f_p <= p; f_gap <= 17'd1; end
      else if (~&f_gap) f_gap <= f_gap + 17'd1;
    end
  end

  always @(posedge clk) begin
    if ($initstate) assume (!rst_n);
    if (rst_n) begin
      if (f_pin) assert (tz);                         // "@" never runs early
      if (stale) assert (t == 16'd0);
      if (f_clean) begin                              // inductive invariant
        if (stale) assert (f_gap > f_due);
        else begin
          assert (t <= f_p);
          assert (f_gap == f_due - {1'b0, t});
        end
        // an "@" that was already waiting runs exactly P + 1 engine clocks after the last one
        if (f_pin & ~stale) assert (f_gap == f_due);
        // an "@" that arrives too late runs later than that, never earlier
        if (f_pin & stale) assert (f_gap > f_due);
      end
    end
    if (rst_n & f_valid & ~$past(erst)) begin
      // LATE is raised if and only if a chained "@" instruction ran behind its tick
      if ($past(f_pin & stale & chain)) assert (late);
      if (late & ~$past(late)) assert ($past(f_pin & stale & chain));
      // nothing an instruction can see changes unless an instruction executes
      if (~$past(exec))
        assert ({pc, r0, r1, r2, r3, c, out, oe} == $past({pc, r0, r1, r2, r3, c, out, oe}));
    end
  end
`endif
endmodule
