#!/usr/bin/env python3
"""MDIO controller on the golden model, judged by sigrok's mdio decoder."""
import sys
sys.dont_write_bytecode = True
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from lyre.asm import assemble
from lyre.isa import UIO
from lyre.models import Bench, BusPads
from lyre.lab import start, Rec, sigrok

MDIO, MDC = ("uio", 0), ("uio", 1)


class Phy:
    """A clause 22 PHY. Samples on the rising edge of MDC and changes its output `delay` clocks
    after one (the standard allows 0 to 300 ns, which is 12). Checks the controller's timing."""
    def __init__(s, addr, regs, delay):
        s.addr, s.regs, s.delay = addr, regs, delay
        s.t = s.ones = s.n = s.word = 0
        s.mdc = s.mdio = 1                                  # nobody drives yet: pull-ups
        s.todo, s.errors, s.rise, s.fall, s.moved = [], [], None, None, -99
        s.drives = False

    def step(s, p):
        s.t += 1
        for t, v in [x for x in s.todo if x[0] <= s.t]:
            s.drives = v is not None
            p.release(MDIO) if v is None else p.put(MDIO, v)
        s.todo = [x for x in s.todo if x[0] > s.t]
        mdc, mdio = p.get(MDC), p.get(MDIO)
        if mdio != s.mdio:
            s.moved = s.t
        if mdc and not s.mdc:
            if s.rise and s.t - s.rise < 16: s.errors.append(f"MDC period {s.t - s.rise}")
            if s.fall and s.t - s.fall < 7: s.errors.append(f"MDC low {s.t - s.fall}")
            if s.t - s.moved < 1: s.errors.append("MDIO changes with MDC rising")   # 10 ns either side
            s.rise = s.t
            s.bit(mdio)
        if s.mdc and not mdc:
            if s.rise and s.t - s.rise < 7: s.errors.append(f"MDC high {s.t - s.rise}")
            s.fall = s.t
        s.mdc, s.mdio = mdc, mdio

    def later(s, v): s.todo.append((s.t + s.delay, v))

    def bit(s, b):
        if s.n == 0:                                        # preamble
            if b: s.ones += 1; return
            if s.ones < 32: s.errors.append(f"preamble of {s.ones}")
            s.ones = 0
        s.n, s.word = s.n + 1, s.word << 1 | b
        if s.n == 14:
            s.op, s.pa, s.ra = s.word >> 10 & 3, s.word >> 5 & 31, s.word & 31
            s.mine = s.pa == s.addr
        if s.n >= 15 and s.op == 2 and s.mine:              # read: 0 after bit 15, then the data, then let go
            i = 31 - s.n
            s.later(0 if s.n == 15 else s.regs.get(s.ra, 0xFFFF) >> i & 1 if i >= 0 else None)
        if s.n == 32:
            if s.op == 1:
                if s.word >> 16 & 3 != 2: s.errors.append("write turnaround")
                if s.mine: s.regs[s.ra] = s.word & 0xFFFF
            s.n = s.word = 0


def run(delay):
    phy = Phy(0x15, {2: 0x0141, 3: 0x0CC2}, delay)
    pads, rec = BusPads(), Rec(MDC, MDIO)
    b = Bench(rec, phy, pads=pads)
    b.load(assemble((HERE / "mdio.s").read_text())[0], eng=0)
    start(b, 0, period=8 - 1, ins=[UIO(0)], pins={8: 0, 9: 1})
    b.tick(100)

    def write(pa, ra, v):
        b.push(0, pa, ra, v >> 8, v & 255); b.tick(1200)

    def read(pa, ra):
        b.push(0, pa | 0x80, ra); b.tick(1200)
        hi, lo, st = b.pop(0), b.pop(0), b.pop(0)
        return hi << 8 | lo, st

    write(0x15, 0x04, 0xA5C3)
    got = [read(0x15, 0x02), read(0x15, 0x04), read(0x0A, 0x02)]     # ID, what was written, nobody there
    said = sigrok(rec, "mdio:mdc=0:mdio=1", "mdio=decode:frame-error")
    print(f"PHY output delay {delay * 25} ns")
    print("  sigrok:", *said, sep="\n    ")
    print("  host read:", [f"{v:04X} status {st}" for v, st in got])
    print("  PHY: errors", phy.errors, " both driving:", pads.clash, " LATE:", b.chip.u[0].late)
    return said, got, phy.regs[4] == 0xA5C3 and not phy.errors and not pads.clash and not b.chip.u[0].late


WANT = ["WRITE: A5C3 PHYAD: 21 REGAD: 04", "READ:  0141 PHYAD: 21 REGAD: 02", "READ:  A5C3 PHYAD: 21 REGAD: 04",
        "TA invalid (bit2)", "READ:  FFFF PHYAD: 10 REGAD: 02 ERROR"]     # the last two: no PHY at address 10
ok = True
for delay in (1, 12):
    said, got, clean = run(delay)
    ok = ok and clean and got == [(0x0141, 0), (0xA5C3, 0), (0xFFFF, 1)] and said == WANT
print("PASS" if ok else "FAIL")
sys.exit(not ok)
