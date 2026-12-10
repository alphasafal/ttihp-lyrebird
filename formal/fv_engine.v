/*
 * The engine's timing rules, written a second time from docs/isa.md and docs/architecture.md
 * and checked against src/lyre_engine.v for EVERY program: the instruction word, the pins,
 * the FIFOs and the host are free inputs on every clock.
 *
 * The monitor below uses only the engine's ports. It decides for itself when an engine clock
 * happens, when an instruction must execute, what the bit timer holds and what a timing chain
 * is. The properties then say that the engine does exactly that:
 *
 *   - an instruction executes on the first engine clock on which it is ready, never earlier
 *     and never later (so a pinned instruction that is ready when the timer expires runs on
 *     that clock);
 *   - two pinned instructions of a chain are at least PERIOD + 1 engine clocks apart, and
 *     exactly PERIOD + 1 when the second one was ready in time;
 *   - with no prescaler and the engine left running, that is PERIOD + 1 chip clocks;
 *   - LATE rises if and only if a pinned instruction of a chain ran later than that, and
 *     falls only when the host clears it.
 *
 * The properties inside src/lyre_engine.v are stated in terms of the engine's own signals and
 * a wrong engine can satisfy them; these cannot be satisfied that way. formal/run.sh proves
 * them and then requires five wrong engines to fail.
 * SPDX-License-Identifier: Apache-2.0
 */
`default_nettype none

module fv_engine (
    input wire clk, rst_n, erst, run, step, hold, clr_late,
    input wire [6:0] entry,
    input wire [7:0] presc,
    input wire [3:0] oinit,
    input wire p_we,
    input wire [15:0] p_wd, ir,
    input wire [3:0] in,
    input wire [7:0] tx_data,
    input wire tx_ne, rx_nf
);
  wire [6:0] pc;
  wire [3:0] out, oe;
  wire [15:0] p, t;
  wire [63:0] regs;
  wire c, late, tx_pop, rx_push, halt;
  wire [7:0] rx_data, f_clr, f_set, f_tgl;
  wire [18:0] dbg;                                  // {step_pend, cnt, prev, chain, stale}
  lyre_engine dut (
      .clk(clk), .rst_n(rst_n), .erst(erst), .run(run), .step(step), .hold(hold), .clr_late(clr_late),
      .entry(entry), .presc(presc), .oinit(oinit), .p_we(p_we), .p_wd(p_wd), .ir(ir), .in(in),
      .tx_data(tx_data), .tx_ne(tx_ne), .tx_pop(tx_pop), .rx_nf(rx_nf), .rx_push(rx_push), .rx_data(rx_data),
      .f_clr(f_clr), .f_set(f_set), .f_tgl(f_tgl), .halt(halt), .pc(pc), .out(out), .oe(oe), .p(p), .t(t),
      .regs(regs), .c(c), .late(late), .dbg(dbg));

  // ------------------------------------------------------------ the rules
  reg [7:0]  s_cnt, s_prev;                         // prescaler; the sources one engine clock ago
  reg        s_sp, s_chain, s_clean, s_steady, f_valid = 1'b0;
  reg [15:0] s_t, s_p;                              // bit timer; PERIOD at the last pinned instruction
  reg [16:0] s_g, s_gc;                             // engine clocks, chip clocks since then

  wire        pinned  = ir[15];
  wire [3:0]  op      = ir[14:11];
  wire        is_wait = op == 4'd9;
  wire        is_fifo = op == 4'd13;
  wire        thalf   = op == 4'd0 & ir[10:8] == 3'd2;
  wire        tld     = op == 4'd0 & ir[10:8] == 3'd3;
  wire        breaker = is_wait | (is_fifo & ~ir[0]) | thalf | tld;   // ends a chain
  wire [15:0] rb      = regs[16 * ir[1:0] +: 16];
  wire [7:0]  src     = {c, rx_nf, tx_ne, s_t == 16'd0, in};
  function ev(input [4:0] e, input [7:0] now, input [7:0] old);
    ev = e[1] ? (e[0] ? ~old[e[4:2]] & now[e[4:2]] : old[e[4:2]] & ~now[e[4:2]]) : (e[0] ? now[e[4:2]] : ~now[e[4:2]]);
  endfunction

  wire s_tick  = s_cnt == 8'd0 & (run | s_sp) & ~erst & ~hold;          // an engine clock
  wire s_ready = (~pinned | s_t == 16'd0)                               // "@": the timer has expired
               & (~is_wait | ev(ir[9:5], src, s_prev) | ev(ir[4:0], src, s_prev))
               & (~is_fifo | ir[0] | (ir[10] ? rx_nf : tx_ne));         // blocking pull / push
  wire s_exec  = s_tick & s_ready;                                      // must execute now
  wire s_pin   = s_exec & pinned;
  wire [16:0] due = {1'b0, s_p} + 17'd1;
  wire s_alone = run & ~hold & ~erst & s_cnt == 8'd0 & presc == 8'd0;   // every chip clock is an engine clock

  always @(posedge clk)
    if (!rst_n | erst) begin
      s_cnt <= 8'd0; s_sp <= 1'b0; s_prev <= rst_n ? src : 8'd0; s_t <= 16'd0;
      s_chain <= 1'b0; s_clean <= 1'b0; s_steady <= 1'b0;
    end else begin
      s_cnt <= s_cnt == 8'd0 ? presc : s_cnt - 8'd1;
      s_sp  <= step | (s_sp & ~(s_cnt == 8'd0 & ~hold));
      s_steady <= s_pin ? s_alone : s_steady & s_alone;
      s_gc  <= s_pin ? 17'd1 : s_gc + {16'd0, ~&s_gc};
      if (s_tick) begin
        s_prev <= src;
        s_t <= (s_exec & thalf) ? {1'b0, p[15:1]} : (s_exec & tld) ? rb : s_pin ? p
             : s_t == 16'd0 ? 16'd0 : s_t - 16'd1;
        if (s_exec & (thalf | tld)) s_clean <= 1'b0;                    // re-phased on purpose
        else if (s_pin) begin s_clean <= 1'b1; s_p <= p; s_g <= 17'd1; end
        else s_g <= s_g + {16'd0, ~&s_g};
        if (s_exec) s_chain <= ~breaker & (pinned | s_chain);
      end
    end

  wire s_late = s_pin & s_chain & s_g > due;        // a pinned instruction of a chain, behind its tick

  // ------------------------------------------------------------ the engine obeys them
  always @(posedge clk) begin
    f_valid <= rst_n;
    if ($initstate) assume (!rst_n); else assume (rst_n);   // one reset, then any behaviour at all
    if (rst_n) begin
      // the engine's timer, prescaler, step request, edge history and chain are the monitor's
      assert (t == s_t);
      assert (dbg[17:10] == s_cnt && dbg[18] == s_sp && dbg[9:2] == s_prev && dbg[1] == s_chain);
      if (s_chain) assert (s_clean);
      if (s_clean) begin
        assert (s_t <= s_p);
        if (s_t != 16'd0) assert (s_g + {1'b0, s_t} == due); else assert (s_g >= due);
        assert (dbg[0] == (s_g > due));
        if (s_pin) assert (s_g >= due);                                  // never early
        if (s_steady) assert (s_gc == s_g);                              // chip clocks = engine clocks
        if (s_pin & s_steady & s_g == due) assert (s_gc == {1'b0, s_p} + 17'd1);   // exactly PERIOD + 1 chip clocks
      end
    end
    if (rst_n & f_valid & ~$past(erst)) begin
      // executes exactly when the rules say: not earlier, not later
      if ($past(s_exec)) assert (pc == $past(pc) + 7'd1 || pc == $past(ir[6:0]));
      else assert ({pc, regs, c, out, oe} == $past({pc, regs, c, out, oe}));
      // LATE
      if ($past(s_late)) assert (late);
      if (late & ~$past(late)) assert ($past(s_late));
      if (~late & $past(late)) assert ($past(clr_late));
    end
    // the situations above really occur
    cover (rst_n & s_pin & s_clean & s_steady & s_g == due & s_p == 16'd3);   // on time, PERIOD = 3
    cover (rst_n & s_late);                                                   // a missed tick
    cover (rst_n & s_pin & s_clean & ~s_chain & s_g > due);                   // late but excused by a wait
    cover (rst_n & s_exec & ~run);                                            // a single step
    cover (rst_n & s_exec & presc == 8'd2 & f_valid & ~$past(s_tick));        // a prescaled engine clock
  end
endmodule
