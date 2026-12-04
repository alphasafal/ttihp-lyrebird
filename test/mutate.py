#!/usr/bin/env python3
"""Mutation testing: does the test suite notice when the RTL is wrong?

Each mutant is one deliberately planted bug. The suite must fail on every one of them; a
mutant that survives points at something the tests never look at.

    python3 test/mutate.py            # run all mutants (about 10 minutes)
    python3 test/mutate.py 3 7        # run only mutants 3 and 7
"""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E, F, U, T, H = "lyre_engine.v", "lyre_fifo.v", "lyre_unit.v", "lyre_top.v", "lyre_host.v"
MUTANTS = [
    (E, "taken = a != 16'd1;", "taken = a != 16'd0;", "djnz loops once too often"),
    (E, "a + {{8{ir[7]}}, ir[7:0]}", "a + {8'd0, ir[7:0]}", "addi does not sign-extend"),
    (E, "c_n = dif[16];", "c_n = ~dif[16];", "sub borrow inverted"),
    (E, "{16{a[0] ^ c}}", "{16{a[0]}}", "lfsr ignores the data bit"),
    (E, "(ir[7] ? a[15] : a[7])", "a[15]", "8-bit msb-first shift-out taps bit 15"),
    (E, "{a[15:8], sbit, a[7:1]}", "{sbit, a[15:1]}", "8-bit lsb-first shift-in inserts at bit 15"),
    (E, "2'd3: out_n[rsi] = ~out[rsi];", "2'd3: out_n[rsi] = ~out_n[rsi];", "side toggle uses the new data bit"),
    (E, "(exec & sync) ? p :", "(exec & sync) ? p - 16'd1 :", "bit period one clock short"),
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
    (E, "wval = {8'd0, tx_data};", "wval = {a[15:8], tx_data};", "pull keeps the high byte"),
    (E, "prev  <= src;", "prev  <= src & 8'hEF;", "edge history loses the tick source"),
    (E, "if (p_we) p <= p_wd;\n      else if (p_ld) p <= b;", "if (p_ld) p <= b;\n      else if (p_we) p <= p_wd;", "pld beats a host write to PERIOD"),
    (F, "assign nf    = ~n[2];", "assign nf    = 1'b1;", "fifo never full"),
    (F, "if (do_pop) rp <= rp + 2'd1;", "if (pop) rp <= rp + 2'd1;", "pop moves the pointer when empty",
     "equivalent: neither the engine (pull checks tx_ne) nor the host port (pop needs the valid bit) ever pops an empty FIFO"),
    (U, "if (halt) run <= 1'b0;", "", "halt does not stop the engine"),
    (U, "wire [15:0] f_seq = (pw & (pwa == a_seq)) ? pwd : d_seq;", "wire [15:0] f_seq = d_seq;", "no write forwarding on the sequential fetch"),
    (U, "wire [15:0] f_cur = (pw & (pwa == pc))    ? pwd : ir;", "wire [15:0] f_cur = ir;", "no write forwarding while stalled"),
    (U, "assign a_tgt = erst ? entry : ir[AW-1:0];", "assign a_tgt = ir[AW-1:0];", "reset does not fetch from ENTRY"),
    (U, ".pop(pop & (ra == 4'd6))", ".pop(pop)", "any register read pops the fifo"),
    (U, ".clr_late(w_ctrl & wd[3])", ".clr_late(w_ctrl)", "every control write clears late"),
    (T, "(od_all[ib] ? ~vb : oe_all[ib])", "oe_all[ib]", "open-drain mode ignored"),
    (T, "((flags & ~fclr) | fset) ^ ftgl", "((flags | fset) & ~fclr) ^ ftgl", "flag clear beats set"),
    (T, "ui_s <= ui_s1;", "ui_s <= ui_in;", "one synchroniser stage missing"),
    (T, "wire       vo = out_all[io] ^ mo[6];", "wire       vo = out_all[io];", "pin invert ignored on uo"),
    (T, "(g == 0 && h_progrd && !run)", "(g == 0 && h_progrd)", "read-back steals the port from a running engine"),
    (T, ".d_tgt(mem[a_tgt])", ".d_tgt(mem[a_seq])", "jumps fetch the next word instead of the target"),
    (H, "assign pop    = commit & sout[15] & space;", "assign pop    = commit & space;", "pop of an empty fifo"),
    (H, "if (~space) addr <= addr + 8'd1;", "addr <= addr + 8'd1;", "register address auto-increments"),
    (H, "wire commit = rise & data & ~wmode & (bc == 4'd0);", "wire commit = rise & data & ~wmode & last16;", "fifo pop one word late"),
]

def run(src, env=None):
    test = src.parent / "test"
    cmd = ["make", "-B", f"SRC_DIR={src}", "SIM_BUILD=sim_build/mut"]
    r = subprocess.run(cmd, cwd=test, capture_output=True, text=True,
                       env={**os.environ, "PWD": str(test), **(env or {})})   # the Makefile uses $(PWD)
    out = r.stdout + r.stderr
    if "TESTS=" not in out:
        return "broken", out                    # did not compile: not a meaningful mutant
    return ("killed" if "FAIL=0" not in out else "survived"), out

def main():
    pick = [int(a) for a in sys.argv[1:]] or range(len(MUTANTS))
    tally = {"killed": 0, "survived": 0, "broken": 0}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(ROOT, work, ignore=shutil.ignore_patterns("sim_build", "*.fst", ".git", "syn", "build"))
        res, out = run(work / "src", {"COCOTB_TEST_FILTER": "test_random", "LYRE_ROUNDS": "2"})
        assert res == "survived", "the unmodified design must pass:\n" + out[-2000:]
        for i in pick:
            name, old, new, why, *eq = MUTANTS[i]
            text = (ROOT / "src" / name).read_text()
            assert text.count(old) == 1, f"mutant {i}: pattern must match exactly once: {old}"
            (work / "src" / name).write_text(text.replace(old, new))
            # fast pass first (two random rounds); only survivors get the full suite
            res, out = run(work / "src", {"COCOTB_TEST_FILTER": "test_random", "LYRE_ROUNDS": "2"})
            if res == "survived":
                res, out = run(work / "src")
            failed = sorted({l.split()[1] for l in out.splitlines() if l.strip().startswith("** test.") and "FAIL" in l})
            if res == "survived" and eq:
                res, why = "equiv", f"{why}   ({eq[0]})"
            tally[res] = tally.get(res, 0) + 1
            print(f"{i:2d} {res:8s} {name:14s} {why}" + (f"   [{', '.join(t.split('.')[-1] for t in failed)}]" if failed else ""), flush=True)
            (work / "src" / name).write_text(text)
    print(f"\n{tally['killed']} killed, {tally['survived']} survived, {tally.get('equiv', 0)} equivalent, "
          f"{tally['broken']} did not compile, of {len(list(pick))}")
    return 1 if tally["survived"] or tally["broken"] else 0

if __name__ == "__main__":
    sys.exit(main())
