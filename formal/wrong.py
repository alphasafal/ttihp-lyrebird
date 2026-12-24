#!/usr/bin/env python3
"""The proofs have to reject wrong hardware.

engine: every planted error of test/mutate.py that is in src/lyre_engine.v, and the errors
listed below, are put into the engine one at a time; formal/fv_engine.v must fail on each.
An error the proof accepts is a hole in the properties (the review of December 24 found three
that way: a `djnz` that always jumps, a `jz` that never does, and a `pld` that does nothing).

host: the same for formal/fv_fifo_read.v, with errors in the host port, the unit and the
FIFO. The first of them is the hardware as it was before that review.

    python3 formal/wrong.py engine           all wrong engines
    python3 formal/wrong.py host 3 17        only these wrong host ports
"""
import subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "test"))
from mutate import MUTANTS

EXTRA = [
    ("wire ready   = (~sync | tz) &", "wire ready   = (~sync | (tz & stale)) &", "every pinned instruction runs one clock late"),
    ("wire ready   = (~sync | tz) &", "wire ready   = (~sync | (t <= 16'd1)) &", "a pinned instruction runs one clock early"),
    ("cnt - 8'd1", "cnt - 8'd2", "the prescaler counts by two"),
    ("wire eclk    = ce & (run | step_pend & ~hold) & ~erst;", "wire eclk    = ce & ~erst;", "the engine executes while stopped"),
    ("chain <= ~brk & (sync | chain);", "chain <= 1'b0;", "LATE can never rise"),
    ("          stale <= ~reload & (stale | tz);", "          stale <= ~reload & (stale | tz); c <= c_n;", "C changes on a clock without an instruction"),
    ("        if (eclk) begin", "        if (eclk & ~hmem) begin", "the timer stops while the host uses the memory"),
    ("assign m_we   = mem_x & ir[10];", "assign m_we   = bub & ir[10];", "a store writes one clock late"),
    ("    tgt = {pc[8], ir[7:0]}; ", "    tgt = {ir[8], ir[7:0]}; ", "a conditional branch can leave its page"),
    # the three the review of December 24 planted, which the proof then accepted
    ("taken = a != 16'd1; tgt", "taken = 1'b1; tgt", "djnz always jumps"),
    ("4'd4: taken = src[sub];", "4'd4: taken = 1'b1;", "jhi always jumps"),
    ("4'd3: taken = (a == 16'd0) ^ ir[10];", "4'd3: taken = 1'b0;", "jz and jnz never jump"),
    ("else if (p_ld) p <= b;", "", "pld does nothing"),
    # more of the same kind: one for every row of the instruction table that has none above
    ("3'd5: begin wen = 1'b1; wdst = rsi; wval = t; end", "3'd5: begin wen = 1'b1; wdst = rsi; wval = p; end", "trd reads PERIOD"),
    ("3'd6: begin wen = 1'b1; wdst = rsi; wval = {12'd0, in}; end", "3'd6: begin wen = 1'b1; wdst = rdi; wval = {12'd0, in}; end", "inp writes the wrong register"),
    ("3'd7: c_n = ir[0];", "3'd7: c_n = ~c;", "sec and clc toggle C"),
    ("wval = ir[10] ? {ir[7:0], a[7:0]} : {8'd0, ir[7:0]};", "wval = ir[10] ? {ir[7:0], 8'd0} : {8'd0, ir[7:0]};", "ldih clears the low byte"),
    ("4'd0:  begin wen = 1'b1; wval = b; end", "4'd0:  begin wen = 1'b1; wval = b; c_n = 1'b0; end", "mov clears C"),
    ("4'd1:  begin wen = 1'b1; wval = sum[15:0]; c_n = sum[16]; end", "4'd1:  begin wen = 1'b1; wval = sum[15:0]; end", "add leaves C alone"),
    ("4'd3:  begin wen = 1'b1; wval = a & b; end", "4'd3:  begin wen = 1'b1; wval = a | b; end", "and is or"),
    ("4'd5:  begin wen = 1'b1; wval = a ^ b; end", "4'd5:  begin wen = 1'b1; wval = a ^ ~b; end", "xor is xnor"),
    ("4'd6:  begin wen = 1'b1; wval = {b[14:0], 1'b0}; c_n = b[15]; end", "4'd6:  begin wen = 1'b1; wval = {b[14:0], c}; c_n = b[15]; end", "shl shifts C in"),
    ("4'd7:  begin wen = 1'b1; wval = {1'b0, b[15:1]}; c_n = b[0]; end", "4'd7:  begin wen = 1'b1; wval = {b[15], b[15:1]}; c_n = b[0]; end", "shr is arithmetic"),
    ("4'd9:  begin wen = 1'b1; wval = {b[7:0], b[15:8]}; end", "4'd9:  begin wen = 1'b1; wval = {a[7:0], a[15:8]}; end", "swap reads its destination"),
    ("4'd10: begin wen = 1'b1; wval = ~b; end", "4'd10: begin wen = 1'b1; wval = -b; end", "not negates"),
    ("4'd11: c_n = a == b;", "4'd11: c_n = a[14:0] == b[14:0];", "cmp ignores bit 15"),
    ("2'd0: out_n = (out & ~m) | (ir[3:0] & m);", "2'd0: out_n = ir[3:0] & m;", "outm clears the slots outside its mask"),
    ("2'd2: out_n = out ^ m;", "2'd2: out_n = out ^ ir[3:0];", "tglm toggles the value field"),
    ("default: out_n = (out & ~m) | (b[3:0] & m);", "default: out_n = (out & ~m) | (a[3:0] & m);", "outr uses the wrong register"),
    ("wval = ir[10] ? {a[14:0], 1'b0} : {1'b0, a[15:1]};", "wval = ir[10] ? {a[14:0], 1'b0} : {a[15:8], 1'b0, a[7:1]};", "sho lsb shifts the low byte only"),
    ("          sbit = in[slot];", "          sbit = in[rsi];", "shi samples the side slot"),
    ("        wen = ~ir[6];", "        wen = 1'b1;", "ns still shifts"),
    ("          2'd1: out_n[rsi] = 1'b0;", "          2'd1: out_n[rsi] = 1'b1;", "the side action clr sets"),
    ("        c_n = f_ok;", "        c_n = 1'b1;", "a pull that found nothing reports a byte"),
    ("assign rx_data = a[7:0];", "assign rx_data = a[15:8];", "push sends the high byte"),
    ("assign tx_pop  = exec & is_fifo & ~f_push & ~f_up & tx_ne;", "assign tx_pop  = exec & is_fifo & ~f_push & tx_ne;", "a take also removes a byte from the host's FIFO"),
    ("assign halt    = exec & is_misc & (sub == 3'd1);", "assign halt    = eclk & is_misc & (sub == 3'd1);", "a pinned halt stops the engine before its tick"),
    ("assign f_set = (is_flag & ir[9:8] == 2'd1) ? fbit : 8'd0;", "assign f_set = (is_flag & ir[9]) ? fbit : 8'd0;", "tglf also sets"),
    ("wire [7:0] fbit    = 8'd1 << ir[2:0];", "wire [7:0] fbit    = 8'd1 << ir[1:0];", "flags 4 to 7 cannot be reached"),
    ("        if (clr_late) late <= 1'b0;", "        if (clr_late | step) late <= 1'b0;", "a step clears LATE"),
    ("t_ld ? b :", "t_ld ? a :", "tld loads the wrong register"),
    ("link <= 9'd0; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0; r3 <= 16'd0;\n        c <= 1'b0; t <= 16'd0; out <= oinit;",
     "link <= 9'd0; r0 <= 16'd0; r1 <= 16'd0; r2 <= 16'd0;\n        c <= 1'b0; t <= 16'd0; out <= oinit;", "a restart keeps r3"),
    ("c <= 1'b0; t <= 16'd0; out <= oinit; oe <= 4'd0; acc <= 8'd0;", "c <= 1'b0; t <= 16'd0; out <= oinit; acc <= 8'd0;", "a restart leaves the pins driven"),
]
H, U = "lyre_host.v", "lyre_unit.v"
HOST = [
    (U, "rx_ne & ~(hclaim & (ra == 4'd6))", "rx_ne", "as it was: the next engine can take the byte the host is reading"),
    (H, "(ld ? fall : vld)", "vld", "the byte is not the host's on the clock the host latches it"),
    (H, "assign claim = ~csn & data", "assign claim = data", "a frame that was given up holds the next engine back for a clock"),
    (H, "assign claim = ~csn & data & ~wmode & space & (ld ? fall : vld);",
        "assign claim = ~csn & data & ~wmode & space & (ld ? fall : vld) & ~last16;", "the claim is dropped on the word's last bit"),
    (H, "assign claim = ~csn & data & ~wmode & space & (ld ? fall : vld);",
        "assign claim = ~csn & data & space & (ld ? fall : vld);", "a write holds the next engine back"),
    (H, "assign pop   = commit & vld & space;", "assign pop   = commit & space;", "the host removes a byte it was not shown"),
    (H, "wire commit = rise & data & ~wmode & last16;", "wire commit = rise & data & ~wmode & (bc == 4'd0);", "the byte is removed on the word's first bit"),
    (H, "wire commit = rise & data & ~wmode & last16;", "wire commit = rise & data & last16;", "a write to the FIFO register also removes a byte"),
    (H, "if (ld) begin sout <= rdata; vld <= rdata[15]; ld <= 1'b0; end", "if (ld) begin sout <= rdata; vld <= 1'b1; ld <= 1'b0; end", "an empty FIFO is popped all the same"),
    (H, "else sout <= {sout[14:0], 1'b0};", "else sout <= {sout[14:0], sout[15]};", "the word rotates instead of shifting"),
    (H, "              ld <= ~wmode;", "              ld <= ~wmode & ~space;", "a register read burst repeats the first word"),
    (U, ".pop((pop & (ra == 4'd6)) | dn_pop)", ".pop(pop | dn_pop)", "a read of any register removes a byte"),
    (U, ".pop((pop & (ra == 4'd6)) | dn_pop)", ".pop(dn_pop)", "the host's read removes nothing"),
    (U, ".pop((pop & (ra == 4'd6)) | dn_pop)", ".pop((pop & (ra == 4'd6)) | (dn_pop & ~hclaim))", "a take is ignored while any register is read"),
    (U, "~(hclaim & (ra == 4'd6))", "~hclaim", "reading any register of the unit hides its FIFO from the next engine"),
    (U, "4'd6: rd = {rx_ne, 7'd0, rx_ne ? rx_head : 8'd0};", "4'd6: rd = {rx_ne, 7'd0, rx_head};", "an empty FIFO shows its stale head"),
    (U, "4'd6: rd = {rx_ne, 7'd0, rx_ne ? rx_head : 8'd0};", "4'd6: rd = {1'b1, 7'd0, rx_head};", "every word is marked valid"),
    ("lyre_fifo.v", "if (do_pop) rp <= rp + 1'b1;", "if (pop) rp <= rp + 1'b1;", "a pop moves the FIFO's pointer when it is empty"),
    ("lyre_fifo.v", "wire do_push = push & nf;", "wire do_push = push;", "a full FIFO takes a byte, over its head"),
]
SRCDIR = HERE.parent / "src"
ENGINE = [("lyre_engine.v", a, b, what) for f, a, b, what, *_ in MUTANTS if f == "lyre_engine.v"] \
    + [("lyre_engine.v", *c) for c in EXTRA]
Z3 = ["-s", "z3", "--unroll", "--noprogress"]
FILES = ["lyre_fifo.v", "lyre_unit.v", "lyre_host.v"]

def failed(*args):
    out = subprocess.run(["yosys-smtbmc", *Z3, *args], capture_output=True, text=True).stdout
    return "Status: FAILED" in out

def main():
    build = HERE / "build"
    build.mkdir(exist_ok=True)
    suite, *nums = sys.argv[1:] or ["engine"]
    cases = {"engine": ENGINE, "host": HOST}[suite]
    pick = [int(a) for a in nums] or range(len(cases))
    missed = 0
    for i in pick:
        f, a, b, what = cases[i]
        src = (SRCDIR / f).read_text()
        assert src.count(a) == 1, f"{i}: the text to change is not there exactly once: {a!r}"
        (build / "wrong.v").write_text(src.replace(a, b))
        if suite == "engine":
            read, top = "build/wrong.v fv_engine.v", "fv_engine"
        else:
            read = "cut_engine.v " + " ".join("build/wrong.v" if g == f else f"../src/{g}" for g in FILES) + " fv_fifo_read.v"
            top = "fv_fifo_read; flatten; memory_map"
        subprocess.run(["yosys", "-q", "-p", f"read_verilog -formal {read}; prep -top {top}; "
                        "flatten; async2sync; dffunmap; write_smt2 -wires build/wrong.smt2"], cwd=HERE, check=True)
        smt = str(build / "wrong.smt2")
        how = "from reset" if failed("-t", "6", smt) else "by induction" if failed("-i", "-t", "2", smt) else None
        missed += how is None
        print(f"{i:3d} {'caught ' + how if how else 'NOT CAUGHT':19s} {what}", flush=True)
    print(f"{len(pick) - missed} of {len(pick)} wrong {'engines' if suite == 'engine' else 'host ports and units'} rejected")
    sys.exit(1 if missed else 0)

if __name__ == "__main__":
    main()
