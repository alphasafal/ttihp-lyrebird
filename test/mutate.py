#!/usr/bin/env python3
"""Mutation testing: does the test suite notice when the RTL is wrong?

Each mutant is one deliberately planted bug. The suite must fail on every one of them; a
mutant that survives points at something the tests never look at.

    python3 test/mutate.py            # run all mutants (about two hours on one core)
    python3 test/mutate.py 3 7        # run only mutants 3 and 7
    python3 test/mutate.py --shard 1/4   # every fourth mutant, starting with the second (CI runs four of these)

A mutant is first tried against two rounds of the random test, then against the directed test
named with it, if any (a name starting with test_), and only then against the whole suite, so
that a mutant counts as surviving only when all 27 tests pass on it.
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E, F, U, T, H, P = "lyre_engine.v", "lyre_fifo.v", "lyre_unit.v", "lyre_top.v", "lyre_host.v", "project.v"
MUTANTS = [
    (E, "taken = a != 16'd1;", "taken = a != 16'd0;", "djnz loops once too often"),
    (E, "a + {{8{ir[7]}}, ir[7:0]}", "a + {8'd0, ir[7:0]}", "addi does not sign-extend"),
    (E, "c_n = dif[16];", "c_n = ~dif[16];", "sub borrow inverted"),
    (E, "{16{a[0] ^ c}}", "{16{a[0]}}", "lfsr ignores the data bit"),
    (E, "(ir[7] ? a[15] : a[7])", "a[15]", "8-bit msb-first shift-out taps bit 15"),
    (E, "{a[15:8], sbit, a[7:1]}", "{sbit, a[15:1]}", "8-bit lsb-first shift-in inserts at bit 15"),
    (E, "2'd3: out_n[rsi] = ~out[rsi];", "2'd3: out_n[rsi] = ~out_n[rsi];", "side toggle uses the new data bit"),
    (E, "t_p ? p + {15'd0, acc_n[8] & ~&p}", "t_p ? p - 16'd1 + {15'd0, acc_n[8] & ~&p}", "bit period one clock short"),
    (E, "t_half ? {1'b0, p[15:1]}", "t_half ? p", "thalf loads a full period"),
    (E, "stale <= ~reload & (stale | tz);", "stale <= stale | tz;", "stale never cleared"),
    (E, "if (sync & stale & chain) late", "if (sync & stale) late", "late flag ignores the chain"),
    (E, "chain <= ~brk & (sync | chain);", "chain <= sync | chain;", "wait does not end a chain"),
    (E, "& (~is_fifo | ir[0] | f_ok);", ";", "pull/push never block"),
    (E, "c_n = ev_b & ~ev_a;", "c_n = ev_b;", "wait: event B reported even when A fired"),
    (E, "2'd2: ev = old[e[4:2]] & ~now[e[4:2]];", "2'd2: ev = ~now[e[4:2]];", "falling edge = low level"),
    (E, "cnt       <= ce ? presc : cnt - 8'd1;", "cnt       <= 8'd0;", "prescaler ignored"),
    (E, "2'd1: oe_n  = (oe & ~m) | (ir[3:0] & m);", "2'd1: oe_n  = oe | (ir[3:0] & m);", "dir cannot release a pin"),
    (E, "taken = (a == 16'd0) ^ ir[10];", "taken = (a == 16'd0);", "jnz behaves like jz"),
    (E, "4'd12: c_n = a < b;", "4'd12: c_n = a <= b;", "cmplt is less-or-equal"),
    (E, "wval = {8'd0, f_up ? up_data : tx_data};", "wval = {a[15:8], f_up ? up_data : tx_data};", "pull keeps the high byte"),
    (E, "if (~hold) prev <= src;", "if (~hold) prev <= src & 8'hEF;", "edge history loses the tick source"),
    (E, "if (p_we) p <= p_wd;\n      else if (p_ld) p <= b;", "if (p_ld) p <= b;\n      else if (p_we) p <= p_wd;", "pld beats a host write to PERIOD"),
    (F, "assign nf    = ~n[LG];", "assign nf    = 1'b1;", "fifo never full"),
    (F, "if (do_pop) rp <= rp + 1'b1;", "if (pop) rp <= rp + 1'b1;", "pop moves the pointer when empty", "test_engine_to_engine_bytes",
     "no longer observable: since the FIFO read was repaired on December 24 nothing in the chip pops an empty FIFO. An engine removes a"
     " byte only when it sees one, and the host only a byte it was shown and that was kept for it; both are proved (formal/fv_engine.v,"
     " formal/fv_fifo_read.v, where this same change is rejected because the engine there is cut out and free to pop)"),
    (U, "if (halt) run <= 1'b0;", "", "halt does not stop the engine"),
    (U, ".pop((pop & (ra == 4'd6)) | dn_pop)", ".pop(pop | dn_pop)", "any register read pops the fifo"),
    (U, ".clr_late(w_ctrl & wd[3])", ".clr_late(w_ctrl)", "every control write clears late"),
    (T, "(od_all[ib] ? ~vb : oe_all[ib])", "oe_all[ib]", "open-drain mode ignored"),
    (T, "((flags & ~fclr) | fset) ^ ftgl", "((flags | fset) & ~fclr) ^ ftgl", "flag clear beats set"),
    (T, "ui_s <= ui_s1;", "ui_s <= ui_in;", "one synchroniser stage missing"),
    (T, "wire rst_ni = rst_s[1];", "wire rst_ni = rst_n;", "reset synchroniser bypassed"),
    (T, "wire       vo = out_all[io] ^ mo[6];", "wire       vo = out_all[io];", "pin invert ignored on uo"),
    (E, "wire hold    = hmem | bub;", "wire hold    = hmem;", "the clock after a memory access executes what the memory shows", "test_memory_calls_and_pages"),
    (E, "(step_pend & ~(ce & ~hold))", "(step_pend & ~ce)", "a step that meets a read-back is lost", "test_host_port_corner_cases"),
    (H, "assign pop   = commit & vld & space;", "assign pop   = commit & space;", "pop of an empty fifo"),
    (H, "if (~space) addr <= addr + 11'd1;", "addr <= addr + 11'd1;", "register address auto-increments"),
    (H, "wire commit = rise & data & ~wmode & last16;", "wire commit = rise & data & ~wmode & (bc == 4'd0);", "fifo popped before the word is read"),
    # planted by a reviewer (review round 3); all of them passed the suite as it was then
    (E, "c_n = a == {8'd0, ir[7:0]};", "c_n = a[7:0] == ir[7:0];", "cmpi compares the low byte only"),
    (E, "4'd12: c_n = a < b;", "4'd12: c_n = $signed(a) < $signed(b);", "cmplt is signed"),
    (E, "if (sync & stale & chain) late <= 1'b1;", "if (sync & stale & chain & ~clr_late) late <= 1'b1;", "clearing LATE beats setting it"),
    (U, "run <= wd[0];", "run <= wd[0] & ~halt;", "halt beats a control write on the same clock"),
    (F, "wire do_push = push & nf;", "wire do_push = push & (nf | pop);", "a full fifo that is popped also takes a push", "test_host_races"),
    (E, "prev <= src; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= 1'b0;",
        "prev <= src; stale <= 1'b0; chain <= 1'b0; late <= 1'b0; cnt <= 8'd0; step_pend <= step;", "a step requested in reset is kept"),
    (T, "always @(posedge clk or negedge rst_n)\n    if (!rst_n) rst_s", "always @(posedge clk)\n    if (!rst_n) rst_s", "reset needs a clock"),
    (U, "rd = {pc, 1'b0, c, late, 2'd0, erst, run};", "rd = {pc, 1'b0, 1'b0, late, 2'd0, erst, run};", "CTRL read-back loses C"),
    (U, "rd = {rx_ovf, tx_ovf, 1'b0, rx_n, 3'd0, tx_n};", "rd = {rx_ovf, tx_ovf, 1'b0, rx_n, 4'd0, tx_n[3:0]};", "FSTAT: a full TX fifo reads as empty"),
    (U, "4'd12: rd = t;", "4'd12: rd = p;", "T reads back PERIOD"),
    (U, "rd = {4'd0, in, oe, out};", "rd = {4'd0, in, out, oe};", "IO read-back: outputs and directions swapped"),
    (T, "h_rdata = {uio_s, ui_s};", "h_rdata = {8'hFF, ui_s};", "PINS does not read uio"),
    (T, "assign uo_out[k] = miso;", "assign uo_out[k] = mo[0] ? vo : miso;", "the pin map can take MISO"),
    (H, "              ld <= ~wmode;", "              ld <= ~wmode & ~space;", "a register read burst repeats the first word"),
    (P, "lyre_top core (", "lyre_top core0 (", "instance renamed: lock-step would be off"),
    (T, ".csn(ui_s[0]), .sck(ui_s[1]), .mosi(ui_s[2])", ".csn(ui_s1[0]), .sck(ui_s1[1]), .mosi(ui_s1[2])", "host port taps the first synchroniser stage",
     "not observable: the simulation has no metastability; checked by reading the source"),
    # v2: the memory, calls, the period's fraction, deeper FIFOs, bytes between engines, the host port
    (E, "        if (eclk) begin", "        if (eclk & ~hold) begin", "time stops while the memory is busy", "test_memory_calls_and_pages"),
    (E, "t_p ? p + {15'd0, acc_n[8] & ~&p}", "t_p ? p", "the fraction of the period is ignored", "test_fractional_period"),
    (E, "if (t_p) acc <= acc_n[7:0];", "if (exec) acc <= acc_n[7:0];", "the fraction advances on every instruction", "test_fractional_period"),
    (E, "if (mem_x & ~ir[10]) ldd <= rdi;", "if (mem_x & ~ir[10]) ldd <= rsi;", "a loaded word lands in the address register", "test_memory_calls_and_pages"),
    (E, "wdst = rsi; wval = b + 16'd1; end   //", "wdst = rsi; wval = b; end   //", "[r]+ does not move the address", "test_memory_calls_and_pages"),
    (E, "assign m_wd   = a;", "assign m_wd   = b;", "stm stores the address instead of the data", "test_memory_calls_and_pages"),
    (E, "assign m_we   = mem_x & ir[10];", "assign m_we   = mem_x;", "a load also writes", "test_memory_calls_and_pages"),
    (E, "assign m_addr = mem_x ? b[8:0] : pc_n;", "assign m_addr = mem_x ? a[8:0] : pc_n;", "a load or store uses the data register as its address", "test_memory_calls_and_pages"),
    (E, "link <= pc1;", "link <= pc;", "ret returns to the call itself", "test_memory_calls_and_pages"),
    (E, "tgt   = ir[10] ? (ir[9] ? b[8:0] : link) : ir[8:0];", "tgt   = ir[10] ? b[8:0] : ir[8:0];", "ret jumps like jmpr", "test_memory_calls_and_pages"),
    (E, "    tgt = {pc[8], ir[7:0]};", "    tgt = {1'b0, ir[7:0]};", "conditional branches always land in page 0", "test_memory_calls_and_pages"),
    (E, "tgt = {ir[10], ir[7:0]}; end", "tgt = {pc[8], ir[7:0]}; end", "djnz cannot leave its page", "test_memory_calls_and_pages"),
    (E, "assign up_pop  = exec & is_fifo & f_up & up_ne;", "assign up_pop  = 1'b0;", "a byte that was taken stays in the FIFO", "test_engine_to_engine_bytes"),
    (E, "f_push ? rx_nf : f_up ? up_ne : tx_ne;", "f_push ? rx_nf : tx_ne;", "take waits for the host's FIFO", "test_engine_to_engine_bytes"),
    (E, "assign rx_drop = exec & is_fifo & f_push & ~rx_nf;", "assign rx_drop = 1'b0;", "a dropped byte is not reported", "test_fifo_depth_and_overflow"),
    (E, "if (ldp) case (ldd)", "if (ldp & run) case (ldd)", "a load that is single-stepped loses its word", "test_deadline_monitor_and_debug"),
    (F, "parameter LG = 4 ", "parameter LG = 3 ", "the FIFOs hold 8 bytes", "test_fifo_depth_and_overflow"),
    (U, "if (w_fifo & ~tx_nf) tx_ovf <= 1'b1;", "if (1'b0) tx_ovf <= 1'b1;", "a byte the host loses is not reported", "test_fifo_depth_and_overflow"),
    (U, "if (rx_drop) rx_ovf <= 1'b1;\n        else if (w_stat & wd[15]) rx_ovf <= 1'b0;",
        "if (w_stat & wd[15]) rx_ovf <= 1'b0;\n        else if (rx_drop) rx_ovf <= 1'b1;", "clearing an overflow bit beats setting it", "test_fifo_depth_and_overflow"),
    (U, "else if (w_stat & wd[14]) tx_ovf <= 1'b0;", "else if (w_stat) tx_ovf <= 1'b0;", "any write to FSTAT clears the host-side overflow bit", "test_fifo_depth_and_overflow"),
    (U, "presc <= wd[7:0]; frac <= wd[15:8]; end", "presc <= wd[7:0]; end", "FRAC cannot be written", "test_fractional_period"),
    (U, "4'd14: rd = {7'd0, link};", "4'd14: rd = 16'd0;", "LINK reads back zero", "test_memory_calls_and_pages"),
    (U, "4'd1: entry <= wd[8:0];", "4'd1: entry <= {1'b0, wd[7:0]};", "ENTRY cannot reach the second page", "test_memory_calls_and_pages"),
    (U, ".pop((pop & (ra == 4'd6)) | dn_pop)", ".pop(pop & (ra == 4'd6))", "the next engine's take does not remove the byte", "test_engine_to_engine_bytes"),
    (T, "({4{h_bcast}} | (4'd1 << h_addr[10:9]))", "(4'd1 << h_addr[10:9])", "a broadcast write reaches one engine only", "test_memory_calls_and_pages"),
    (T, "wire [3:0] hm_rd = {4{h_mrd}} & (4'd1 << h_addr[10:9]);", "wire [3:0] hm_rd = {4{h_mrd}} & 4'd1;", "memory reads always use engine 0's port", "test_memory_calls_and_pages"),
    (T, "if (mcap) mdata <= ir_all[16*mcap_e+:16];", "if (h_mrd) mdata <= ir_all[16*h_addr[10:9]+:16];", "the host takes a memory word a clock early", "test_memory_calls_and_pages"),
    (T, "if (h_mrd) mcap_e <= h_addr[10:9];", "if (h_mrd) mcap_e <= 2'd0;", "the host gets engine 0's word whatever it asked for", "test_memory_calls_and_pages"),
    (T, ".up_data(dn_data[8*((g+3)%4)+:8]), .up_ne(dn_ne[(g+3)%4]), .up_pop(dn_pop[(g+3)%4]),",
        ".up_data(dn_data[8*((g+1)%4)+:8]), .up_ne(dn_ne[(g+1)%4]), .up_pop(dn_pop[(g+1)%4]),", "the ring of engines runs the other way", "test_engine_to_engine_bytes"),
    (T, ".din(hm_wr[1] ? h_wdata : mwd_all[31:16])", ".din(mwd_all[31:16])", "the host cannot write engine 1's memory", "test_memory_calls_and_pages"),
    (T, ".we(hm_wr[2] | mwe_all[2])", ".we(hm_wr[2])", "engine 2 cannot store", "test_memory_calls_and_pages"),
    (H, "addr <= {ahi, wdata[7:0]};", "addr <= {3'd0, wdata[7:0]};", "the high address bits are ignored", "test_memory_calls_and_pages"),
    (H, "wire next   = rise & ((ph == 2'd1 & last8) | (data & last16));", "wire next   = rise & (ph == 2'd1 & last8);", "a memory read burst repeats its first word", "test_memory_calls_and_pages"),
    (H, "bcast <= sin[3];", "bcast <= 1'b0;", "the broadcast bit is ignored", "test_memory_calls_and_pages"),
    (H, "mrd   <= next & ~wmode & ~space;", "mrd   <= next & ~space;", "a memory write also reads: the engine loses two more clocks per word", "test_memory_calls_and_pages"),
    # the three errors the review of December 24 found in the hardware, put back one at a time,
    # and the ways the repair of the third could itself be wrong
    (E, "acc_n[8] & ~&p}", "acc_n[8]}", "the longest period wraps to zero when its fraction carries", "test_fractional_period"),
    (E, "(run | step_pend & ~hold)", "(run | step_pend)", "a step that waits for the memory counts time twice", "test_host_port_corner_cases"),
    (U, "rx_ne & ~(hclaim & (ra == 4'd6))", "rx_ne", "the next engine takes the byte the host is reading, and the one after it is lost", "test_engine_to_engine_bytes"),
    (H, "(ld ? fall : vld)", "vld", "the byte is not yet the host's on the clock the host latches it", "test_engine_to_engine_bytes"),
    (U, "~(hclaim & (ra == 4'd6))", "~hclaim", "reading any register of a unit hides its FIFO from the next engine", "test_engine_to_engine_bytes"),
    (T, ".hclaim(h_claim & sel)", ".hclaim(h_claim)", "reading one unit's FIFO hides every unit's", "test_engine_to_engine_bytes"),
]

def run(src, env=None):
    test = src.parent / "test"
    (test / "results.xml").unlink(missing_ok=True)
    cmd = ["make", "-B", f"SRC_DIR={src}", "SIM_BUILD=sim_build/mut"]
    r = subprocess.run(cmd, cwd=test, capture_output=True, text=True,
                       env={**os.environ, "PWD": str(test), **(env or {})})   # the Makefile uses $(PWD)
    out = r.stdout + r.stderr
    if "TESTS=" not in out:
        return "broken", out                    # did not compile: not a meaningful mutant
    return ("killed" if "FAIL=0" not in out else "survived"), out

def main():
    args = sys.argv[1:]
    if args[:1] == ["--shard"]:
        k, n = map(int, args[1].split("/"))
        pick = list(range(k, len(MUTANTS), n))
    else:
        pick = [int(a) for a in args] or list(range(len(MUTANTS)))
    tally = {"killed": 0, "survived": 0, "broken": 0}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("sim_build", "*.fst", ".git", "syn", "build"))
        res, out = run(work / "src", {"COCOTB_TEST_FILTER": "test_random", "LYRE_ROUNDS": "2"})
        assert res == "survived", "the unmodified design must pass:\n" + out[-2000:]
        for i in pick:
            name, old, new, why, *rest = MUTANTS[i]
            eq = [r for r in rest if not r.startswith("test_")]
            hint = [r for r in rest if r.startswith("test_")]
            text = (ROOT / "src" / name).read_text()
            assert text.count(old) == 1, f"mutant {i}: pattern must match exactly once: {old}"
            (work / "src" / name).write_text(text.replace(old, new))
            # fast pass first (two random rounds); only survivors get the full suite
            res, out = run(work / "src", {"COCOTB_TEST_FILTER": "test_random", "LYRE_ROUNDS": "2"})
            if res == "survived" and hint:
                res, out = run(work / "src", {"COCOTB_TEST_FILTER": hint[0]})
            if res == "survived":
                res, out = run(work / "src")
            failed = sorted({l.split()[1] for l in out.splitlines() if l.strip().startswith("** test.") and "FAIL" in l})
            if res == "survived" and eq:
                res, why = "equiv", f"{why}   ({eq[0]})"
            tally[res] = tally.get(res, 0) + 1
            print(f"{i:2d} {res:8s} {name:14s} {why}" + (f"   [{', '.join(t.split('.')[-1] for t in failed)}]" if failed else ""), flush=True)
            (work / "src" / name).write_text(text)
    print(f"\n{tally['killed']} killed, {tally['survived']} survived, {tally.get('equiv', 0)} equivalent, "
          f"{tally['broken']} did not compile, of {len(pick)}")
    return 1 if tally["survived"] or tally["broken"] else 0

if __name__ == "__main__":
    sys.exit(main())
