"""Checks beyond the decoder: held LATCH, more than 8 clocks, omitted repeat flag."""
import sys
from pathlib import Path
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parent / "tools"))
from lyre.asm import assemble
from lyre.isa import UI
from lyre.models import Bench
from lyre.lab import start, Rec, sigrok
b = Bench(); D = lambda: b.pads.get(("uo", 4))
def put(l, c, n=240): b.pads.put(("ui", 3), l); b.pads.put(("ui", 4), c); b.tick(n)
def read(n):
    r = []
    for _ in range(n): put(0, 0); r.append(D()); put(0, 1)
    return "".join(map(str, r))
put(0, 1, 10)
b.load(assemble((OUT / "nes_pad.s").read_text())[0], eng=0)
start(b, 0, ins=[UI(3), UI(4)], oinit=1, pins={4: 0})
b.tick(100)
put(1, 1); put(0, 1); print("nothing pushed yet, 10 clocks:", read(10))
b.push(0, 1); print("pushed A without LATCH, 2 clocks  :", read(2))
put(1, 1); a = D(); b.push(0, 2); b.tick(100); print("LATCH high, DATA with A, then only B:", a, D())
put(1, 0); put(1, 1); put(0, 1); print("after CLK during LATCH, 10 clocks:", read(10))
b.push(0, *range(16)); put(1, 1); put(0, 1); print("16 bytes queued, newest 0x0f:     ", read(8))
r = Rec(("uo", 4)); b = Bench(r)
b.load(assemble((OUT / "ir_nec_tx.s").read_text())[0], eng=0)
start(b, 0, period=224, oinit=1, pins={4: 0}); b.tick(225)
b.push(0, 0x00, 0xFF); b.tick(225 * 250); b.push(0, 0xFF, 0x00); b.tick(225 * 300)
print("NEC, two bytes only, twice:", sigrok(r, "ir_nec:ir=0", "ir_nec=addr:cmd:repeat-code:warnings", hz=400000), "late", b.chip.u[0].late)
