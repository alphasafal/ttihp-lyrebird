#!/usr/bin/env python3
"""Task 2: the chip is a NES controller, this script the console; sigrok's spi + nes_gamepad judge."""
import sys
from pathlib import Path
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parent / "tools"))
from lyre.asm import assemble
from lyre.isa import UI
from lyre.models import Bench
from lyre.lab import start, Rec, sigrok

US = 40                                          # clocks per microsecond
NAMES = ["A", "B", "Select", "Start", "Up", "Down", "Left", "Right"]   # bit 0 first
SIGROK = {"Up": "North", "Down": "South", "Left": "West", "Right": "East"}     # the decoder's words for the pad
LATCH, CLK, DATA = ("ui", 3), ("ui", 4), ("uo", 4)


class Console:
    """LATCH high for 12 us, 6 us later eight CLK pulses, 6 us low and 6 us high; CLK idles high.
    Notes DATA at every falling CLK edge."""
    def __init__(s):
        s.t, s.last, s.seen = None, 1, []

    def step(s, pads):
        latch, clk = 0, 1
        if s.t is not None:
            latch = s.t < 12 * US
            k = s.t - 18 * US
            clk = not (0 <= k < 8 * 12 * US and k % (12 * US) < 6 * US)
            s.t += 1
        if s.last and not clk:
            s.seen.append(pads.get(DATA))
        s.last = clk
        pads.put(LATCH, int(latch)); pads.put(CLK, int(clk))


con, rec = Console(), Rec(CLK, DATA, LATCH)
b = Bench(con, rec)
b.load(assemble((OUT / "nes_pad.s").read_text())[0], eng=0)
start(b, 0, ins=[UI(3), UI(4)], oinit=1, pins={4: 0})
b.tick(50 * US)

polls = [["A", "Right"], ["B", "Start", "Up"], ["Select", "Down", "Left"]]
for want in polls:
    b.push(0, sum(1 << NAMES.index(n) for n in want))
    b.tick(100 * US)
    con.t = 0
    b.tick(300 * US)

got = sigrok(rec, "spi:clk=0:miso=1:cpol=1:cpha=0:bitorder=msb-first:wordsize=8,nes_gamepad", "nes_gamepad")
print("sigrok's nes_gamepad printed:", *got, sep="\n  ")
print("pressed:", *polls, sep="\n  ")
print("DATA at the falling CLK edges:", ["".join(map(str, con.seen[i:i + 8])) for i in range(0, 24, 8)])
ok = [set(g.split(" + ")) for g in got] == [{SIGROK.get(n, n) for n in w} for w in polls]
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
