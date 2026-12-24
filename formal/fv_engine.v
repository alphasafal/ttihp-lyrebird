/*
 * The engine, written a second time from the documents and checked against
 * src/lyre_engine.v for EVERY program and every memory content: the word the memory returns,
 * the pins, the FIFOs and the host are free inputs on every clock.
 *
 * This file is a reference engine: the table of docs/isa.md, one line per mnemonic, and the
 * timing rules of docs/architecture.md ("Memory", "Time", "Deadlines"). It uses only the
 * engine's ports. The properties say that on every clock the engine has the reference's
 *
 *   - program counter, LINK, four registers, C, pins and directions, PERIOD, timer, LATE;
 *   - FIFO strobes and data, flag strobes, halt, memory address, write enable and data;
 *
 * which makes them hold for whatever is derived from those: which way every branch goes,
 * what every instruction computes, and when it runs.
 *
 * A reference that only repeated the engine's expressions would prove nothing (the review
 * of December 24 found the first version of this file doing that in one place: it had the
 * engine's 16-bit timer reload, wrap and all, so a period of 65,536 clocks that "became" 2
 * was proved correct). So the rules about time are stated a second time here, as counts,
 * in arithmetic wide enough that nothing can wrap:
 *
 *   A. Two pinned instructions of a chain are at least PERIOD + 1 engine clocks apart, and
 *      exactly that when the second was ready in time; one more when the fraction carries
 *      (never at PERIOD 0xFFFF). Counted in 18 bits against a 17-bit sum.
 *   B. The timer shows the engine clocks left to the tick, and stops at zero.
 *   C. LATE rises if and only if a pinned instruction of a chain ran later than (A), and
 *      falls only when the host clears it.
 *   D. A stopped engine does nothing; one step request buys one engine clock, never two.
 *   E. With no prescaler and the engine left running, engine clocks are chip clocks.
 *   F. The clock after a load, a store or a host access to the memory executes nothing,
 *      and time passes in it.
 *
 * formal/run.sh proves all of it and then requires a list of wrong engines to fail.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module fv_engine (
    input wire clk, rst_n, erst, run, step, hmem, clr_late,
    input wire [8:0] entry,
    input wire [7:0] presc, frac,
    input wire [3:0] oinit,
    input wire p_we,
    input wire [15:0] p_wd, ir,
    input wire [3:0] in,
    input wire [7:0] tx_data, up_data,
    input wire tx_ne, up_ne, rx_nf
);
  wire [8:0] pc, link, m_addr;
  wire [3:0] out, oe;
  wire [15:0] p, t, m_wd;
  wire [63:0] regs;
  wire c, late, tx_pop, up_pop, rx_push, rx_drop, halt, m_we;
  wire [7:0] rx_data, f_clr, f_set, f_tgl;
  wire [30:0] dbg;                                  // {ldd, ldp, bub, acc, step_pend, cnt, prev, chain, stale}
  lyre_engine dut (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hmem(hmem), .clr_late(clr_late),
      .entry(entry), .presc(presc), .frac(frac), .oinit(oinit), .p_we(p_we), .p_wd(p_wd), .ir(ir),
      .m_addr(m_addr), .m_we(m_we), .m_wd(m_wd), .in(in),
      .tx_data(tx_data), .tx_ne(tx_ne), .tx_pop(tx_pop), .up_data(up_data), .up_ne(up_ne), .up_pop(up_pop),
      .rx_nf(rx_nf), .rx_push(rx_push), .rx_drop(rx_drop), .rx_data(rx_data),
      .f_clr(f_clr), .f_set(f_set), .f_tgl(f_tgl), .halt(halt), .pc(pc), .link(link), .out(out), .oe(oe),
      .p(p), .t(t), .regs(regs), .c(c), .late(late), .dbg(dbg));

  // ================================================================ the reference engine
  // what the ISA names
  reg [8:0]  r_pc, r_link;
  reg [63:0] r_reg;                                 // r0..r3
  reg        r_c, r_late;
  reg [3:0]  r_out, r_oe;
  reg [15:0] r_per;                                 // PERIOD
  reg [16:0] r_t;                                   // the timer, one bit wider than the engine's
  reg [7:0]  r_acc;                                 // the fraction of the period
  // what the timing rules need
  reg [7:0]  r_cnt, r_prev;                         // prescaler; the sources one engine clock ago
  reg        r_sp, r_bub, r_ldp, r_chain;           // step requested; memory busy; a load's word is arriving; in a chain
  reg [1:0]  r_ldd;                                 // ... for this register

  // ---------------------------------------------------------------- the instruction word
  wire        at  = ir[15];                         // "@"
  wire [3:0]  opc = ir[14:11];
  wire [1:0]  nd  = ir[9:8], ns = ir[1:0];
  wire [15:0] vd  = r_reg[16 * nd +: 16];
  wire [15:0] vs  = r_reg[16 * ns +: 16];
  wire [7:0]  imm = ir[7:0];
  wire [8:0]  near = {r_pc[8], imm};                // a conditional branch stays in its page
  wire [8:0]  next = r_pc + 9'd1;

  wire i_halt  = opc == 4'd0 & ir[10:8] == 3'd1;
  wire i_thalf = opc == 4'd0 & ir[10:8] == 3'd2;
  wire i_tld   = opc == 4'd0 & ir[10:8] == 3'd3;
  wire i_pld   = opc == 4'd0 & ir[10:8] == 3'd4;
  wire i_wait  = opc == 4'd9;
  wire i_fifo  = opc == 4'd13;
  wire i_push  = i_fifo & ir[10];
  wire i_take  = i_fifo & ~ir[10] & ir[1];
  wire i_pull  = i_fifo & ~ir[10] & ~ir[1];
  wire i_flag  = opc == 4'd14;
  wire i_mem   = opc == 4'd15;

  // src: in0 in1 in2 in3 tick txne rxnf c
  wire [7:0] src = {r_c, rx_nf, tx_ne, r_t == 17'd0, in};
  function fires(input [4:0] e, input [7:0] now, input [7:0] before);   // {src, type}: lo, hi, fall, rise
    case (e[1:0])
      2'd0: fires = !now[e[4:2]];
      2'd1: fires = now[e[4:2]];
      2'd2: fires = before[e[4:2]] && !now[e[4:2]];
      2'd3: fires = !before[e[4:2]] && now[e[4:2]];
    endcase
  endfunction
  wire ev_a = fires(ir[9:5], src, r_prev);
  wire ev_b = fires(ir[4:0], src, r_prev);
  wire fifo_ok = i_push ? rx_nf : i_take ? up_ne : tx_ne;

  // ---------------------------------------------------------------- when
  wire r_hold  = hmem | r_bub;                               // the memory is not showing an instruction (F)
  wire r_slot  = r_cnt == 8'd0 & ~erst;                      // the prescaler lets an engine clock happen
  wire r_eclk  = r_slot & (run | (r_sp & ~r_hold));          // an engine clock; a step waits for its instruction (D)
  wire r_ready = (~at | r_t == 17'd0)                        // "@": the timer has run out
               & (~i_wait | ev_a | ev_b)                     // wait: one of its events
               & (~i_fifo | ir[0] | fifo_ok);                // pull, take, push without nb
  wire r_exec  = r_eclk & ~r_hold & r_ready;
  wire r_pin   = r_exec & at;
  wire r_rel   = r_pin & ~i_thalf & ~i_tld;                  // reloads the timer with the period
  wire [8:0]  acc_sum = {1'b0, r_acc} + {1'b0, frac};
  wire        longer  = acc_sum[8] & r_per != 16'hFFFF;      // the fraction carries: one clock more
  wire [16:0] t_load  = {1'b0, r_per} + {16'd0, longer};
  wire [17:0] gap     = {2'd0, p} + 18'd1 + {17'd0, longer};   // the engine clocks this period lasts, from the engine's own PERIOD
  wire        breaker = i_wait | (i_fifo & ~ir[0]) | i_thalf | i_tld;   // ends a chain

  // ---------------------------------------------------------------- what (docs/isa.md, row by row)
  reg [8:0]  n_pc, n_link;
  reg        n_c, w_en, bit;
  reg [1:0]  w_to;
  reg [15:0] w_val;
  reg [3:0]  n_out, n_oe;
  reg [16:0] wide;
  always @* begin
    n_pc = next; n_link = r_link; n_c = r_c; n_out = r_out; n_oe = r_oe;
    w_en = 1'b0; w_to = nd; w_val = 16'd0; bit = 1'b0; wide = 17'd0;
    case (opc)
      4'd0: case (ir[10:8])
          3'd5: begin w_en = 1'b1; w_to = ns; w_val = r_t[15:0]; end              // trd
          3'd6: begin w_en = 1'b1; w_to = ns; w_val = {12'd0, in}; end            // inp
          3'd7: n_c = ir[0];                                                      // clc, sec
          default: ;                                                              // nop, halt, thalf, tld, pld
        endcase
      4'd1: case (ir[10:9])
          2'd0: n_pc = ir[8:0];                                                   // jmp
          2'd1: begin n_pc = ir[8:0]; n_link = next; end                          // call
          2'd2: n_pc = r_link;                                                    // ret
          2'd3: n_pc = vs[8:0];                                                   // jmpr
        endcase
      4'd2: begin                                                                 // djnz
        w_en = 1'b1; w_val = vd - 16'd1;
        if (w_val != 16'd0) n_pc = {ir[10], imm};
      end
      4'd3: if (ir[10] ? vd != 16'd0 : vd == 16'd0) n_pc = near;                  // jnz, jz
      4'd4: if (src[ir[10:8]]) n_pc = near;                                       // jhi, jc
      4'd5: if (!src[ir[10:8]]) n_pc = near;                                      // jlo, jnc
      4'd6: begin w_en = 1'b1; w_val = ir[10] ? {imm, vd[7:0]} : {8'd0, imm}; end // ldih, ldi
      4'd7: if (ir[10]) n_c = vd == {8'd0, imm};                                  // cmpi
            else begin w_en = 1'b1; w_val = vd + {{8{imm[7]}}, imm}; end          // addi
      4'd8: case (ir[7:4])
          4'd0:  begin w_en = 1'b1; w_val = vs; end                               // mov
          4'd1:  begin wide = vd + vs; w_en = 1'b1; w_val = wide[15:0]; n_c = wide[16]; end   // add
          4'd2:  begin w_en = 1'b1; w_val = vd - vs; n_c = vd < vs; end           // sub: C = borrow
          4'd3:  begin w_en = 1'b1; w_val = vd & vs; end
          4'd4:  begin w_en = 1'b1; w_val = vd | vs; end
          4'd5:  begin w_en = 1'b1; w_val = vd ^ vs; end
          4'd6:  begin w_en = 1'b1; w_val = vs << 1; n_c = vs[15]; end            // shl
          4'd7:  begin w_en = 1'b1; w_val = vs >> 1; n_c = vs[0]; end             // shr
          4'd8:  begin w_en = 1'b1; w_val = (vd >> 1) ^ ((vd[0] ^ r_c) ? vs : 16'd0); end   // lfsr
          4'd9:  begin w_en = 1'b1; w_val = {vs[7:0], vs[15:8]}; end              // swap
          4'd10: begin w_en = 1'b1; w_val = ~vs; end                              // not
          4'd11: n_c = vd == vs;                                                  // cmp
          4'd12: n_c = vd < vs;                                                   // cmplt
          default: ;
        endcase
      4'd9: n_c = ev_b & ~ev_a;                                                   // wait: C = only B fired
      4'd10: case (ir[9:8])
          2'd0: n_out = (r_out & ~ir[7:4]) | (ir[3:0] & ir[7:4]);                 // outm (set, clr)
          2'd1: n_oe  = (r_oe & ~ir[7:4]) | (ir[3:0] & ir[7:4]);                  // dirm (drv, rel)
          2'd2: n_out = r_out ^ ir[7:4];                                          // tglm
          2'd3: n_out = (r_out & ~ir[7:4]) | (vs[3:0] & ir[7:4]);                 // outr
        endcase
      4'd11, 4'd12: begin                                                         // sho, shi
        if (opc == 4'd11) begin
          bit = !ir[10] ? vd[0] : ir[7] ? vd[15] : vd[7];
          w_val = ir[10] ? vd << 1 : vd >> 1;
          n_out[ir[5:4]] = bit;
        end else begin
          bit = in[ir[5:4]];
          if (ir[10]) w_val = {vd[14:0], bit};                                    // msb first: in at bit 0
          else if (ir[7]) w_val = {bit, vd[15:1]};                                // lsb first, 16 bits: in at bit 15
          else w_val = {vd[15:8], bit, vd[7:1]};                                  // lsb first: in at bit 7
        end
        w_en = !ir[6];                                                            // ns: no shift
        n_c  = bit;
        case (ir[3:2])                                                            // the side action wins
          2'd1: n_out[ns] = 1'b0;
          2'd2: n_out[ns] = 1'b1;
          2'd3: n_out[ns] = !r_out[ns];
          default: ;
        endcase
      end
      4'd13: begin                                                                // pull, take, push
        n_c = fifo_ok;
        if (!i_push & fifo_ok) begin w_en = 1'b1; w_val = {8'd0, i_take ? up_data : tx_data}; end
      end
      4'd15: if (ir[4]) begin w_en = 1'b1; w_to = ns; w_val = vs + 16'd1; end     // [r]+
      default: ;                                                                  // flags: no state of the engine's own
    endcase
  end

  // ---------------------------------------------------------------- the clock
  // bookkeeping for the rules about time
  reg [17:0] s_g, s_gc;                             // engine clocks, chip clocks since the last pinned instruction
  reg [16:0] s_due;                                 // the engine clocks that period lasts
  reg        s_clean, s_steady;                     // not re-phased since; no prescaler, not stopped since
  reg        s_one;                                 // stopped, and the last step request has had its engine clock
  reg        f_valid = 1'b0;
  wire s_alone = run & ~erst & r_cnt == 8'd0 & presc == 8'd0;           // every chip clock is an engine clock
  wire s_late  = r_pin & r_chain & s_g > {1'b0, s_due};                 // a pinned instruction of a chain, behind its tick

  always @(posedge clk) begin
    r_bub <= rst_n & (hmem | (r_exec & i_mem));
    r_pc  <= !rst_n ? 9'd0 : erst ? entry : r_exec ? n_pc : r_pc;
    if (!rst_n) r_per <= 16'd0;
    else if (p_we) r_per <= p_wd;                   // a host write wins
    else if (r_exec & i_pld) r_per <= vs;
    if (!rst_n | erst) begin
      r_link <= 9'd0; r_reg <= 64'd0; r_c <= 1'b0; r_late <= 1'b0; r_t <= 17'd0; r_acc <= 8'd0;
      r_out <= rst_n ? oinit : 4'd0; r_oe <= 4'd0;
      r_cnt <= 8'd0; r_prev <= rst_n ? src : 8'd0; r_sp <= 1'b0; r_ldp <= 1'b0; r_ldd <= 2'd0; r_chain <= 1'b0;
      s_clean <= 1'b0; s_steady <= 1'b0; s_one <= 1'b0;
    end else begin
      r_cnt <= r_cnt == 8'd0 ? presc : r_cnt - 8'd1;
      r_sp  <= step | (r_sp & ~(r_cnt == 8'd0 & ~r_hold));
      r_ldp <= r_exec & i_mem & ~ir[10];
      if (r_exec & i_mem & ~ir[10]) r_ldd <= nd;
      if (r_ldp) r_reg[16 * r_ldd +: 16] <= ir;     // the second clock of a load: its word has arrived
      r_late <= s_late | (r_late & ~clr_late);
      s_steady <= r_pin ? s_alone : s_steady & s_alone;
      s_gc  <= r_pin ? 18'd1 : s_gc + {17'd0, ~&s_gc};
      s_one <= ~run & ~step & (s_one | r_eclk);
      if (r_eclk) begin
        if (~r_hold) r_prev <= src;
        r_t <= (r_exec & i_thalf) ? {2'd0, r_per[15:1]} : (r_exec & i_tld) ? {1'b0, vs} : r_rel ? t_load
             : r_t == 17'd0 ? 17'd0 : r_t - 17'd1;
        if (r_rel) r_acc <= acc_sum[7:0];
        if (r_exec & (i_thalf | i_tld)) s_clean <= 1'b0;                // re-phased on purpose
        else if (r_pin) begin s_clean <= 1'b1; s_due <= t_load + 17'd1; s_g <= 18'd1; end
        else s_g <= s_g + {17'd0, ~&s_g};
        if (r_exec) begin
          r_chain <= ~breaker & (at | r_chain);
          r_link <= n_link; r_c <= n_c; r_out <= n_out; r_oe <= n_oe;
          if (w_en) r_reg[16 * w_to +: 16] <= w_val;
        end
      end
    end
  end

  // ================================================================ the engine is the reference
  wire [8:0] pc_after = erst ? entry : r_exec ? n_pc : r_pc;
  always @(posedge clk) begin
    f_valid <= rst_n;
    if ($initstate) assume (!rst_n); else assume (rst_n);   // one reset, then any behaviour at all
    if (rst_n) begin
      // state
      assert (pc == r_pc && link == r_link && regs == r_reg && c == r_c && out == r_out && oe == r_oe);
      assert (p == r_per && {1'b0, t} == r_t && late == r_late);
      assert (dbg[17:10] == r_cnt && dbg[18] == r_sp && dbg[9:2] == r_prev && dbg[1] == r_chain);
      assert (dbg[26:19] == r_acc && dbg[27] == r_bub && dbg[28] == r_ldp);
      if (r_ldp) assert (dbg[30:29] == r_ldd && r_bub);
      // outputs
      assert (tx_pop  == (r_exec & i_pull & tx_ne));
      assert (up_pop  == (r_exec & i_take & up_ne));
      assert (rx_push == (r_exec & i_push & rx_nf));
      assert (rx_drop == (r_exec & i_push & ~rx_nf));
      if (rx_push) assert (rx_data == vd[7:0]);
      assert (halt == (r_exec & i_halt));
      assert (f_clr == ((r_exec & i_flag & ir[9:8] == 2'd0) ? 8'd1 << ir[2:0] : 8'd0));
      assert (f_set == ((r_exec & i_flag & ir[9:8] == 2'd1) ? 8'd1 << ir[2:0] : 8'd0));
      assert (f_tgl == ((r_exec & i_flag & ir[9:8] == 2'd2) ? 8'd1 << ir[2:0] : 8'd0));
      // the memory port: the next instruction on every clock, except that a load or store
      // addresses its data; a store writes on the clock it executes and on no other
      assert (m_addr == ((r_exec & i_mem) ? vs[8:0] : pc_after));
      assert (m_we == (r_exec & i_mem & ir[10]));
      if (m_we) assert (m_wd == vd);

      // (A), (B), (C): the rules about time, as counts
      if (r_chain) assert (s_clean);
      if (s_clean) begin
        assert (s_due <= 17'h10000 && r_t < s_due);                      // the timer never shows more than the period
        if (r_t != 17'd0) assert ({1'b0, s_g} + {2'd0, r_t} == {2'd0, s_due});   // (B): clocks gone + clocks left = the period
        else assert (s_g >= {1'b0, s_due});
        assert (dbg[0] == (s_g > {1'b0, s_due}));
        if (r_pin) assert (s_g >= {1'b0, s_due});                        // never early
        if (s_steady) assert (s_gc == s_g);                              // (E) chip clocks = engine clocks
      end
      // (D): stopped, an engine clock needs a step request of its own
      if (r_eclk & ~run) assert (!s_one);
      if (s_one) assert (!r_sp);                                        // its request is used up
      if (~run & ~r_sp) assert (!r_eclk);
      // (F): nothing executes while the memory is not showing an instruction
      if (r_hold) assert (!r_exec);
    end
    if (rst_n & f_valid & ~$past(erst)) begin
      // (A) and (B) from outside: after a pinned instruction that reloaded it, the engine's
      // own timer shows the next tick PERIOD + 1 (+ 1) engine clocks away, in arithmetic
      // that cannot wrap: a 16-bit timer that turned 65,536 into 0 fails here
      if ($past(r_rel)) assert ({2'd0, t} + 18'd1 == $past(gap) && {1'b0, s_due} == $past(gap));
      // (C)
      if (late & ~$past(late)) assert ($past(s_late));
      if (~late & $past(late)) assert ($past(clr_late));
    end
    // the situations above really occur
    cover (rst_n & r_pin & s_clean & s_steady & s_g == {1'b0, s_due} & s_due == 17'd4 & p == 16'd3 & frac == 8'd0);   // on time, PERIOD = 3
    cover (rst_n & r_pin & s_clean & s_steady & s_g == {1'b0, s_due} & s_due == 17'd5 & p == 16'd3);   // the fraction carried: PERIOD 3 took 5 clocks
    cover (rst_n & f_valid & $past(r_rel) & $past(acc_sum[8]) & $past(p) == 16'hFFFF & t == 16'hFFFF);   // the longest period is not lengthened
    cover (rst_n & s_late);                                                   // a missed tick
    cover (rst_n & s_late & f_valid & $past(hmem, 2) & s_g == {1'b0, s_due} + 18'd2);   // ... missed by two clocks: the host was in the memory
    cover (rst_n & r_pin & s_clean & ~r_chain & s_g > {1'b0, s_due});         // late but excused by a wait
    cover (rst_n & r_exec & ~run);                                            // a single step
    cover (rst_n & r_eclk & ~run & f_valid & $past(r_sp & r_hold));           // a step that had to wait for the memory
    cover (rst_n & r_exec & presc == 8'd2 & f_valid & ~$past(r_eclk));        // a prescaled engine clock
    cover (rst_n & r_ldp & f_valid & $past(at));                              // a pinned load, its word arriving
    cover (rst_n & m_we & r_t == 17'd0 & r_chain);                            // a store inside a chain
    cover (rst_n & f_valid & $past(r_exec) & $past(opc) == 4'd2 & pc != $past(next));   // djnz taken
    cover (rst_n & f_valid & $past(r_exec) & $past(opc) == 4'd2 & pc == $past(next) & $past({ir[10], ir[7:0]}) != $past(next));   // djnz falls through
    cover (rst_n & up_pop);                                                   // a byte taken from the engine before
    cover (rst_n & rx_drop);                                                  // a byte that did not fit
  end
endmodule
