#!/usr/bin/env python3
"""Draw one I2C Fast-mode transfer by fw/i2c_ctrl.s, as simulated on the golden model, with the
measured START hold, SCL low, SCL high and STOP setup marked (33 MHz clock, PERIOD 21).

    python3 tools/wave_i2c.py > docs/img/i2c_fast_mode.svg
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pathlib import Path
from lyre.isa import *
from lyre.asm import assemble
from lyre.models import Bench, I2cTarget

CLK, P = 33e6, 21
SCL, SDA = ("uio", 6), ("uio", 7)
b = Bench(I2cTarget(SCL, SDA, 0x50))
b.load(assemble((Path(__file__).resolve().parent.parent / "fw" / "i2c_ctrl.s").read_text())[0])
for reg, v in ((R_PERIOD, P), (R_INSEL, UIO(7) | UIO(6) << 5), (R_INSEL2, 3 << 8 | 3 << 12), (R_CTRL, 2)):
    b.wr(reg, v)
b.wr(R_PINMAP + 15, pinmap(0, 0)); b.wr(R_PINMAP + 14, pinmap(0, 1)); b.wr(R_CTRL, 1)
b.tick(200)
b.push(0, 1 | 16, 0xA0)                                     # START, address 0x50 + W, STOP
tr = []
for _ in range(1400):
    b.tick(); tr.append((b.pads.get(SCL), b.pads.get(SDA)))
t0 = next(i for i, (c, d) in enumerate(tr) if not d) - 30
tr = tr[t0:next(i for i in range(len(tr) - 1, 0, -1) if tr[i - 1][1] != tr[i][1]) + 30]

def edges(k, v):
    return [i for i in range(1, len(tr)) if tr[i][k] == v and tr[i - 1][k] != v]
scl_f, scl_r, sda_f, sda_r = edges(0, 0), edges(0, 1), edges(1, 0), edges(1, 1)
us = lambda n: n / CLK * 1e6
marks = [("tHD;STA", sda_f[0], scl_f[0], 0.6), ("tLOW", scl_f[0], scl_r[0], 1.3),
         ("tHIGH", scl_r[0], scl_f[1], 0.6), ("tSU;STO", scl_r[-1], sda_r[-1], 0.6)]

W, X0, H = 900, 70, 46
x = lambda i: X0 + i * (W - X0 - 10) / len(tr)
def wave(k, y):
    pts = []
    for i, s in enumerate(tr):
        if i and s[k] != tr[i - 1][k]: pts.append(f"{x(i):.1f},{y + (0 if tr[i - 1][k] else H):.0f}")
        pts.append(f"{x(i):.1f},{y + (0 if s[k] else H):.0f}")
    return f'<polyline points="{" ".join(pts)}" fill="none" stroke="#222" stroke-width="2"/>'
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="300" font-family="sans-serif" font-size="13">',
       '<rect width="100%" height="100%" fill="white"/>',
       '<text x="10" y="58">SCL</text>', wave(0, 30), '<text x="10" y="138">SDA</text>', wave(1, 110)]
for n, (name, a, z, spec) in enumerate(marks):
    y = 200 + 22 * (n % 4)
    label, right = f"{name} {us(z - a):.2f} us (min {spec})", x(z) + 230 < W
    out += [f'<line x1="{x(i):.1f}" y1="30" x2="{x(i):.1f}" y2="{y}" stroke="#c33" stroke-dasharray="3,3"/>' for i in (a, z)]
    out += [f'<line x1="{x(a):.1f}" y1="{y}" x2="{x(z):.1f}" y2="{y}" stroke="#c33" stroke-width="2"/>',
            f'<text x="{x(z) + 6 if right else x(a) - 6:.1f}" y="{y + 5}" text-anchor="{"start" if right else "end"}">{label}</text>']
out += [f'<text x="10" y="{290}">fw/i2c_ctrl.s, PERIOD {P}, {CLK / 1e6:g} MHz clock: START, 0xA0, ACK, STOP '
        f'(golden model; the RTL is compared with it on every clock)</text>', '</svg>']
print("\n".join(out))
