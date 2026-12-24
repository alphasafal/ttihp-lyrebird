#!/usr/bin/env python3
"""Task 1: the chip sends NEC frames, sigrok's ir_nec reads them off the pin.
No arguments: real timing, 22500 clocks (562.5 us) per unit; about 9 million clocks, so several
minutes. A number as argument = clocks per unit, for development only."""
import sys
from pathlib import Path
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parent / "tools"))
from lyre.asm import assemble
from lyre.models import Bench
from lyre.lab import start, Rec, sigrok, HZ

UNIT = int(sys.argv[1]) if len(sys.argv) > 1 else 22500
rec = Rec(("uo", 4))
b = Bench(rec)
b.load(assemble((OUT / "ir_nec_tx.s").read_text())[0], eng=0)
start(b, 0, period=UNIT - 1, oinit=1, pins={4: 0})
b.tick(UNIT)
b.push(0, 0x59, 0x16, 0)                # frame without repeat
b.push(0, 0x04, 0x08, 1)                # frame with repeat, queued behind it
b.tick((192 + 192 + 21 + 20) * UNIT)

got = sigrok(rec, "ir_nec:ir=0", "ir_nec=leader-code:addr:addr-inv:cmd:cmd-inv:repeat-code:remote:warnings", hz=HZ * UNIT // 22500 if UNIT != 22500 else HZ)
print("sigrok's ir_nec printed:", *got, sep="\n  ")

# our own measurement, in addition to the judge: the edges in units from the first falling one
lv = rec.levels()
e = [t for t in range(1, len(lv)) if lv[t] != lv[t - 1]]
first = next(t for t in e if lv[t] == 0)
e = [t - first for t in e if t >= first]
grid = all(t % UNIT == 0 for t in e)
starts = [e[i] // UNIT for i in range(0, len(e) - 1, 2) if e[i + 1] - e[i] == 16 * UNIT]
late = b.chip.u[0].late
print(f"every edge on the unit grid: {grid}; 16-unit bursts start at units {starts}; late: {late}")

def frame(a, c):
    return [("Address", a), ("Address#", a ^ 255), ("Command", c), ("Command#", c ^ 255)]
fields = [(k, int(v, 16)) for k, v in (l.split(": ") for l in got if l.count(": ") == 1) if k in dict(frame(0, 0))]
tail = [l for l in got if "epeat" in l]
ok = (fields == frame(0x59, 0x16) + frame(0x04, 0x08) and len(tail) >= 1
      and got.index(tail[0]) > max(i for i, l in enumerate(got) if l.startswith("Command#"))
      and grid and starts == [0, 192, 384] and not late)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
