#!/usr/bin/env python3
"""A first program on the golden model. docs/first-protocol.md walks through this file."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from lyre.asm import assemble
from lyre.models import Bench
from lyre.lab import start, Rec, wave, sigrok

words = assemble((ROOT / "fw" / "uart_tx.s").read_text())[0]    # the program as 16-bit words

rec = Rec(("uo", 4))                 # record the pin uo_out[4], one sample per chip clock
b = Bench(rec)                       # the chip, with the recorder looking at its pins
b.load(words, eng=0)                 # the host writes the program into engine 0's memory
start(b, 0,
      period=347 - 1,                # 40 MHz / 115,200 baud = 347 clocks per bit
      oinit=1,                       # output slot 0 is high while in reset: a UART idles high
      pins={4: 0})                   # the pin uo_out[4] shows output slot 0 of this engine
b.tick(1000)                         # 1,000 clocks pass
b.push(0, *b"Hi")                    # the host pushes two bytes into engine 0's FIFO
b.tick(347 * 22)                     # two frames of ten bits each, and a little more

print(wave(rec, per_char=347, start=1000 - 347))                # one character per bit
print("late:", b.chip.u[0].late)                                # did a pinned instruction miss its tick?
got = sigrok(rec, "uart:baudrate=115200:rx=0", "uart=rx-data")
print("sigrok's UART decoder read:", got)
assert [int(x, 16) for x in got] == list(b"Hi") and not b.chip.u[0].late
print("PASS")
