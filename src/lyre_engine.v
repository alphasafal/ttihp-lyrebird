/*
 * Lyrebird engine: one time-triggered protocol processor.
 *
 * An instruction with bit 15 set ("@") waits for the engine's bit timer T to reach zero,
 * executes on that clock and reloads T with P. Every instruction takes one clock, except a
 * load or store (ldm, stm), which takes two.
 *
 * The engine's memory is synchronous and has one port. On every clock the engine gives it the
 * address of the instruction it will want on the next clock (m_addr), and `ir` is the answer.
 * A load, a store, or an access by the host uses the port for something else; on the clock
 * after that `ir` is not an instruction and the engine sits the clock out ("bub") while the
 * memory reads the instruction again. Time (T) keeps running through such clocks.
 *
 * tools/lyre/sim.py is the executable specification of this module.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module lyre_engine (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        erst,      // engine reset (level, synchronous)
    input  wire        run,
    input  wire        step,      // execute one engine clock while halted
    input  wire        hmem,      // the host is using this engine's memory port on this clock
    input  wire        clr_late,
    input  wire [8:0]  entry,
    input  wire [7:0]  presc,     // engine clock = clk / (presc + 1)
    input  wire [7:0]  frac,      // fractional part of the period, in 1/256 clocks
    input  wire [3:0]  oinit,     // reset level of the four outputs
    input  wire        p_we,      // host write to the period register
    input  wire [15:0] p_wd,
    input  wire [15:0] ir,        // memory output: the instruction at pc, or the word a load asked for
    output wire [8:0]  m_addr,    // memory port: the next instruction, or the address of a load / store
    output wire        m_we,
    output wire [15:0] m_wd,
    input  wire [3:0]  in,        // the four input slots (synchronised)
    input  wire [7:0]  tx_data,   // host -> engine FIFO
    input  wire        tx_ne,
    output wire        tx_pop,
    input  wire [7:0]  up_data,   // the previous engine's output FIFO (take)
    input  wire        up_ne,
    output wire        up_pop,
    input  wire        rx_nf,     // engine -> host FIFO
    output wire        rx_push,
    output wire        rx_drop,   // a non-blocking push found the FIFO full
    output wire [7:0]  rx_data,
    output wire [7:0]  f_clr,     // shared flags
    output wire [7:0]  f_set,
    output wire [7:0]  f_tgl,
    output wire        halt,
    output reg  [8:0]  pc,
    output reg  [8:0]  link,      // return address of the last call
    output reg  [3:0]  out,
    output reg  [3:0]  oe,
    output reg  [15:0] p,
    output reg  [15:0] t,
    output wire [63:0] regs,
    output reg         c,
    output reg         late,
    output wire [30:0] dbg        // {ldd, ldp, bub, acc, step_pend, cnt, prev, chain, stale}
);
  reg [15:0] r0, r1, r2, r3;
  reg [7:0]  cnt, prev, acc;
  reg        stale, chain, step_pend, bub, ldp;
  reg [1:0]  ldd;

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
  wire is_jmp  = op == 4'd1;
  wire is_wait = op == 4'd9;
  wire is_fifo = op == 4'd13;
  wire is_mem  = op == 4'd15;
  wire f_push  = ir[10];
  wire f_up    = ir[1] & ~f_push;                    // take: the byte comes from the previous engine
  wire f_ok    = f_push ? rx_nf : f_up ? up_ne : tx_ne;
  wire ready   = (~sync | tz) & (~is_wait | ev_a | ev_b) & (~is_fifo | ir[0] | f_ok);
  wire hold    = hmem | bub;                         // the memory is not showing an instruction
  wire ce      = cnt == 8'd0;
  // An engine clock: time passes. A single step waits for the memory with time standing
  // still, so that a step is always exactly one engine clock.
  wire eclk    = ce & (run | step_pend & ~hold) & ~erst;
  wire exec    = eclk & ~hold & ready;

  // --------------------------------------------------------------- execute
  reg         wen, c_n, taken, sbit;
  reg  [1:0]  wdst;
  reg  [15:0] wval;
  reg  [3:0]  out_n, oe_n;
  reg  [8:0]  tgt;
  wire [16:0] sum  = {1'b0, a} + {1'b0, b};
  wire [16:0] dif  = {1'b0, a} - {1'b0, b};
  wire [3:0]  m    = ir[7:4];
  wire [1:0]  slot = ir[5:4];
  wire [8:0]  pc1  = pc + 9'd1;

  always @* begin
    wen = 1'b0; wdst = rdi; wval = 16'd0; c_n = c; out_n = out; oe_n = oe; taken = 1'b0; sbit = 1'b0;
    tgt = {pc[8], ir[7:0]};                          // conditional branches stay in their 256-word page
    case (op)
      4'd0: case (sub)
          3'd5: begin wen = 1'b1; wdst = rsi; wval = t; end
          3'd6: begin wen = 1'b1; wdst = rsi; wval = {12'd0, in}; end
          3'd7: c_n = ir[0];
          default: ;
        endcase
      4'd1: begin                                    // jmp, call (ir[8:0]); ret (link); jmpr (register)
        taken = 1'b1;
        tgt   = ir[10] ? (ir[9] ? b[8:0] : link) : ir[8:0];
      end
      4'd2: begin wen = 1'b1; wval = a - 16'd1; taken = a != 16'd1; tgt = {ir[10], ir[7:0]}; end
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
        if (~f_push & f_ok) begin wen = 1'b1; wval = {8'd0, f_up ? up_data : tx_data}; end
      end
      4'd15: if (ir[4]) begin wen = 1'b1; wdst = rsi; wval = b + 16'd1; end   // [r]+: the address moves on
      default: ;
    endcase
  end

  assign tx_pop  = exec & is_fifo & ~f_push & ~f_up & tx_ne;
  assign up_pop  = exec & is_fifo & f_up & up_ne;
  assign rx_push = exec & is_fifo & f_push & rx_nf;
  assign rx_drop = exec & is_fifo & f_push & ~rx_nf;
  assign rx_data = a[7:0];
  assign halt    = exec & is_misc & (sub == 3'd1);

  wire       is_flag = exec & (op == 4'd14);
  wire [7:0] fbit    = 8'd1 << ir[2:0];
  assign f_clr = (is_flag & ir[9:8] == 2'd0) ? fbit : 8'd0;
  assign f_set = (is_flag & ir[9:8] == 2'd1) ? fbit : 8'd0;
  assign f_tgl = (is_flag & ir[9:8] == 2'd2) ? fbit : 8'd0;

  // ---------------------------------------------------------------- memory port
  wire       mem_x = exec & is_mem;                  // a load or store uses the port on this clock
  wire [8:0] pc_n  = erst ? entry : exec ? (taken ? tgt : pc1) : pc;
  assign m_addr = mem_x ? b[8:0] : pc_n;
  assign m_we   = mem_x & ir[10];
  assign m_wd   = a;

  // ------------------------------------------------------- timer and state
  wire t_half = exec & is_misc & (sub == 3'd2);
  wire t_ld   = exec & is_misc & (sub == 3'd3);
  wire p_ld   = exec & is_misc & (sub == 3'd4);
  wire t_p    = exec & sync & ~t_half & ~t_ld;       // a pinned instruction reloads T with the period
  wire reload = t_half | t_ld | (exec & sync);
  wire [8:0] acc_n = {1'b0, acc} + {1'b0, frac};     // the period's fraction: one more clock on carry
  // instructions that re-phase the timer or block on the outside world end a timing chain
  wire brk    = is_wait | (is_fifo & ~ir[0]) | (is_misc & (sub == 3'd2 | sub == 3'd3));

  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      pc <= 9'd0; link <= 9'd0; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0; r3 <= 16'd0;
      c <= 1'b0; t <= 16'd0; p <= 16'd0; out <= 4'd0; oe <= 4'd0; acc <= 8'd0;
      prev <= 8'd0; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= 1'b0;
      bub <= 1'b0; ldp <= 1'b0; ldd <= 2'd0;
    end else begin
      if (p_we) p <= p_wd;
      else if (p_ld) p <= b;
      bub <= hmem | mem_x;
      pc  <= pc_n;
      if (erst) begin
        link <= 9'd0; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0; r3 <= 16'd0;
        c <= 1'b0; t <= 16'd0; out <= oinit; oe <= 4'd0; acc <= 8'd0;
        prev <= src; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= 1'b0;
        ldp <= 1'b0; ldd <= 2'd0;
      end else begin
        cnt       <= ce ? presc : cnt - 8'd1;
        step_pend <= step | (step_pend & ~(ce & ~hold));
        if (clr_late) late <= 1'b0;
        ldp <= mem_x & ~ir[10];
        if (mem_x & ~ir[10]) ldd <= rdi;
        if (ldp) case (ldd)                          // second clock of a load: the word has arrived
          2'd0: r0 <= ir;
          2'd1: r1 <= ir;
          2'd2: r2 <= ir;
          default: r3 <= ir;
        endcase
        if (eclk) begin
          t     <= t_half ? {1'b0, p[15:1]} : t_ld ? b : t_p ? p + {15'd0, acc_n[8] & ~&p} : tz ? 16'd0 : t - 16'd1;
          stale <= ~reload & (stale | tz);
          if (t_p) acc <= acc_n[7:0];
          if (~hold) prev <= src;
          if (exec) begin
            if (sync & stale & chain) late <= 1'b1;   // an "@" instruction missed its tick
            chain <= ~brk & (sync | chain);
            if (is_jmp & ir[10:9] == 2'd1) link <= pc1;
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
  assign dbg  = {ldd, ldp, bub, acc, step_pend, cnt, prev, chain, stale};
endmodule
