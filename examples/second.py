#!/usr/bin/env python3
"""A program that answers an input, and a model that plays the outside world.
docs/first-protocol.md walks through this file."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from lyre.asm import assemble
from lyre.isa import UI
from lyre.models import Bench
from lyre.lab import start, Rec, wave


class Knock:
    """The outside world: raises the chip input `pin` for 10 clocks, every `every` clocks,
    the first time after 100 clocks."""
    def __init__(s, pin, every):
        s.pin, s.every, s.t = pin, every, 0

    def step(s, pads):                   # called once per chip clock, before the chip's own step
        pads.put(s.pin, 1 if 100 <= s.t % s.every < 110 else 0)
        s.t += 1


words = assemble((ROOT / "examples" / "answer.s").read_text())[0]
rec = Rec(("ui", 4), ("uo", 5))          # channel 0: what we send in, channel 1: what comes out
b = Bench(Knock(("ui", 4), 200), rec)
b.load(words, eng=1)                     # engine 1 this time
start(b, 1, period=40 - 1,               # a tick every 40 clocks
      ins=[UI(4)],                       # input slot in0 listens to the pin ui_in[4]
      pins={5: 0})                       # the pin uo_out[5] shows output slot 0
b.tick(600)

print("in :", wave(rec, 0, per_char=4, start=280, width=60))
print("out:", wave(rec, 1, per_char=4, start=280, width=60))
ins, outs = rec.levels(0), rec.levels(1)
rise = [t for t in range(1, len(ins)) if ins[t] > ins[t - 1]]
up = [t for t in range(1, len(outs)) if outs[t] > outs[t - 1]]
down = [t for t in range(1, len(outs)) if outs[t] < outs[t - 1]]
print("clocks from the edge on the pin to the start of the pulse:", [u - r for r, u in zip(rise, up)])
print("length of the pulse in clocks:", [d - u for u, d in zip(up, down)])
assert len(up) == len(rise) == 3 and [d - u for u, d in zip(up, down)] == [40] * 3
assert len(set(u - r for r, u in zip(rise, up))) == 1
print("PASS")
