/*
 * The engine's timing rules, written a second time from docs/isa.md and docs/architecture.md
 * and checked against src/lyre_engine.v for EVERY program and every memory content: the word
 * the memory returns, the pins, the FIFOs and the host are free inputs on every clock.
 *
 * The monitor below uses only the engine's ports. It decides for itself when an engine clock
 * happens, when an instruction must execute, what the bit timer and the period's fraction
 * hold, what a timing chain is, and when the memory is showing something other than an
 * instruction. The properties then say that the engine does exactly that:
 *
 *   - an instruction executes on the first engine clock on which it is ready and the memory
 *     shows it, never earlier and never later (so a pinned instruction that is ready when
 *     the timer expires runs on that clock);
 *   - the clock after a load, a store or a host access to the memory executes nothing, and
 *     a load puts the word that arrives then, and nothing else, into its register;
 *   - time does not stop for any of that: the bit timer counts every engine clock;
 *   - two pinned instructions of a chain are at least PERIOD + 1 engine clocks apart, and
 *     exactly PERIOD + 1 when the second one was ready in time; one more whenever the
 *     fraction of the period carries, which it does FRAC times in 256;
 *   - with no prescaler and the engine left running, those are chip clocks;
 *   - LATE rises if and only if a pinned instruction of a chain ran later than that, and
 *     falls only when the host clears it;
 *   - the memory port asks for the next instruction on every clock, except that a load or
 *     store addresses its data; a store writes on the clock it executes and on no other.
 *
 * formal/run.sh proves them and then requires a list of wrong engines to fail.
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

  // ------------------------------------------------------------ the rules
  reg [7:0]  s_cnt, s_prev, s_acc;                  // prescaler; the sources one engine clock ago; the fraction
  reg        s_sp, s_chain, s_clean, s_steady, s_bub, s_ldp, f_valid = 1'b0;
  reg [1:0]  s_ldd;
  reg [8:0]  s_link;                                // where ret goes: the instruction after the last call
  reg [15:0] s_t, s_p;                              // bit timer; what it was reloaded with at the last pinned instruction
  reg [16:0] s_g, s_gc;                             // engine clocks, chip clocks since then

  wire        pinned  = ir[15];
  wire [3:0]  op      = ir[14:11];
  wire        is_wait = op == 4'd9;
  wire        is_fifo = op == 4'd13;
  wire        is_mem  = op == 4'd15;
  wire        thalf   = op == 4'd0 & ir[10:8] == 3'd2;
  wire        tld     = op == 4'd0 & ir[10:8] == 3'd3;
  wire        breaker = is_wait | (is_fifo & ~ir[0]) | thalf | tld;   // ends a chain
  wire [15:0] ra      = regs[16 * ir[9:8] +: 16];
  wire [15:0] rb      = regs[16 * ir[1:0] +: 16];
  wire [7:0]  src     = {c, rx_nf, tx_ne, s_t == 16'd0, in};
  function ev(input [4:0] e, input [7:0] now, input [7:0] old);
    ev = e[1] ? (e[0] ? ~old[e[4:2]] & now[e[4:2]] : old[e[4:2]] & ~now[e[4:2]]) : (e[0] ? now[e[4:2]] : ~now[e[4:2]]);
  endfunction

  wire s_hold  = hmem | s_bub;                                          // the memory is not showing an instruction
  wire s_eclk  = s_cnt == 8'd0 & (run | s_sp) & ~erst;                  // an engine clock: time passes
  wire s_ready = (~pinned | s_t == 16'd0)                               // "@": the timer has expired
               & (~is_wait | ev(ir[9:5], src, s_prev) | ev(ir[4:0], src, s_prev))
               & (~is_fifo | ir[0] | (ir[10] ? rx_nf : ir[1] ? up_ne : tx_ne));   // blocking push / take / pull
  wire s_exec  = s_eclk & ~s_hold & s_ready;                            // must execute now
  wire s_pin   = s_exec & pinned;
  wire s_rel   = s_pin & ~thalf & ~tld;                                 // reloads the timer with the period
  wire [8:0]  s_accn = {1'b0, s_acc} + {1'b0, frac};
  wire [15:0] s_load = p + {15'd0, s_accn[8]};                          // one clock more when the fraction carries
  wire [16:0] due = {1'b0, s_p} + 17'd1;
  wire s_alone = run & ~erst & s_cnt == 8'd0 & presc == 8'd0;           // every chip clock is an engine clock

  always @(posedge clk) begin
    s_bub <= rst_n & (hmem | (s_exec & is_mem));
    if (!rst_n | erst) begin
      s_cnt <= 8'd0; s_sp <= 1'b0; s_prev <= rst_n ? src : 8'd0; s_t <= 16'd0; s_acc <= 8'd0;
      s_chain <= 1'b0; s_clean <= 1'b0; s_steady <= 1'b0; s_ldp <= 1'b0; s_ldd <= 2'd0; s_link <= 9'd0;
    end else begin
      if (s_exec & op == 4'd1 & ir[10:9] == 2'd1) s_link <= pc + 9'd1;
      s_cnt <= s_cnt == 8'd0 ? presc : s_cnt - 8'd1;
      s_sp  <= step | (s_sp & ~(s_cnt == 8'd0 & ~s_hold));
      s_ldp <= s_exec & is_mem & ~ir[10];
      if (s_exec & is_mem & ~ir[10]) s_ldd <= ir[9:8];
      s_steady <= s_pin ? s_alone : s_steady & s_alone;
      s_gc  <= s_pin ? 17'd1 : s_gc + {16'd0, ~&s_gc};
      if (s_eclk) begin
        if (~s_hold) s_prev <= src;
        s_t <= (s_exec & thalf) ? {1'b0, p[15:1]} : (s_exec & tld) ? rb : s_rel ? s_load
             : s_t == 16'd0 ? 16'd0 : s_t - 16'd1;
        if (s_rel) s_acc <= s_accn[7:0];
        if (s_exec & (thalf | tld)) s_clean <= 1'b0;                    // re-phased on purpose
        else if (s_pin) begin s_clean <= 1'b1; s_p <= s_load; s_g <= 17'd1; end
        else s_g <= s_g + {16'd0, ~&s_g};
        if (s_exec) s_chain <= ~breaker & (pinned | s_chain);
      end
    end
  end

  wire s_late = s_pin & s_chain & s_g > due;        // a pinned instruction of a chain, behind its tick

  // where an executed instruction may leave the program counter
  wire [8:0] pc1    = pc + 9'd1;
  wire [8:0] t_jmp  = ir[10] ? (ir[9] ? rb[8:0] : s_link) : ir[8:0];    // jmp, call; ret; jmpr
  wire [8:0] t_djnz = {ir[10], ir[7:0]};
  wire [8:0] t_page = {pc[8], ir[7:0]};                                 // conditional branches stay in their page
  wire       branch = op == 4'd3 | op == 4'd4 | op == 4'd5;

  integer k;
  reg f_hm1 = 1'b0, f_hm2 = 1'b0;                   // the host used the memory one, two clocks ago
  always @(posedge clk) begin f_hm1 <= hmem; f_hm2 <= f_hm1; end
  // ------------------------------------------------------------ the engine obeys them
  always @(posedge clk) begin
    f_valid <= rst_n;
    if ($initstate) assume (!rst_n); else assume (rst_n);   // one reset, then any behaviour at all
    if (rst_n) begin
      // the engine's timer, prescaler, step request, edge history, fraction and chain are the monitor's
      assert (t == s_t);
      assert (dbg[17:10] == s_cnt && dbg[18] == s_sp && dbg[9:2] == s_prev && dbg[1] == s_chain);
      assert (dbg[26:19] == s_acc && dbg[27] == s_bub && dbg[28] == s_ldp && link == s_link);
      if (s_ldp) assert (dbg[30:29] == s_ldd && s_bub);
      if (s_chain) assert (s_clean);
      if (s_clean) begin
        assert (s_t <= s_p);
        if (s_t != 16'd0) assert (s_g + {1'b0, s_t} == due); else assert (s_g >= due);
        assert (dbg[0] == (s_g > due));
        if (s_pin) assert (s_g >= due);                                  // never early
        if (s_steady) assert (s_gc == s_g);                              // chip clocks = engine clocks
        if (s_pin & s_steady & s_g == due) assert (s_gc == {1'b0, s_p} + 17'd1);   // exactly that many chip clocks
      end
      // the memory port: a store writes when it executes and never else; a load or store
      // addresses its data and sends the register it names
      assert (m_we == (s_exec & is_mem & ir[10]));
      if (s_exec & is_mem) assert (m_addr == rb[8:0]);
      if (m_we) assert (m_wd == ra);
    end
    if (rst_n & f_valid) begin
      // on every clock without a load or store, the port asks for the instruction the engine is at next
      if (~$past(s_exec & is_mem)) assert ($past(m_addr) == pc);
    end
    if (rst_n & f_valid & ~$past(erst)) begin
      // executes exactly when the rules say: not earlier, not later
      if ($past(s_exec)) begin
        if ($past(op) == 4'd1) assert (pc == $past(t_jmp));
        else if ($past(op) == 4'd2) assert (pc == $past(pc1) || pc == $past(t_djnz));
        else if ($past(branch)) assert (pc == $past(pc1) || pc == $past(t_page));
        else assert (pc == $past(pc1));
      end else begin
        assert ({pc, link, c, out, oe} == $past({pc, link, c, out, oe}));
        // ... and the only register that may change is the one a load is waiting to fill
        for (k = 0; k < 4; k = k + 1)
          if ($past(s_ldp) && $past(s_ldd) == k) assert (regs[16 * k +: 16] == $past(ir));
          else assert (regs[16 * k +: 16] == $past(regs[16 * k +: 16]));
      end
      // LATE
      if ($past(s_late)) assert (late);
      if (late & ~$past(late)) assert ($past(s_late));
      if (~late & $past(late)) assert ($past(clr_late));
    end
    // the situations above really occur
    cover (rst_n & s_pin & s_clean & s_steady & s_g == due & s_p == 16'd3);   // on time, PERIOD = 3
    cover (rst_n & s_pin & s_clean & s_steady & s_g == due & s_p == 16'd4 & p == 16'd3);   // the fraction carried: PERIOD 3 took 5 clocks
    cover (rst_n & s_late);                                                   // a missed tick
    cover (rst_n & s_late & f_hm2 & s_g == due + 17'd2);                      // ... missed by two clocks: the host was in the memory
    cover (rst_n & s_pin & s_clean & ~s_chain & s_g > due);                   // late but excused by a wait
    cover (rst_n & s_exec & ~run);                                            // a single step
    cover (rst_n & s_exec & presc == 8'd2 & f_valid & ~$past(s_eclk));        // a prescaled engine clock
    cover (rst_n & s_ldp & f_valid & $past(pinned));                          // a pinned load, its word arriving
    cover (rst_n & m_we & s_t == 16'd0 & s_chain);                            // a store inside a chain
  end
endmodule
