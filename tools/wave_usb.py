#!/usr/bin/env python3
"""Draw one USB transaction of the keyboard in fw/usb_*.s, as simulated on the golden model
against the host model: the host asks for a key report (IN), the chip answers with DATA0 and
eight bytes, the host acknowledges. Where the chip drives the bus is shaded.

    python3 tools/wave_usb.py > docs/img/usb_key_report.svg
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "test")]
import test_model as tm

DM, DP, TBIT = ("uio", 0), ("uio", 1), 80 / 3
b, port, host = tm.usb_bench()
host.enumerate()
b.push(1, 0, 0, 0x0F, 0, 0, 0, 0, 0)                          # the letter l
b.tick(400)
tr, tick = [], host.tick
def rec(n=1):
    for _ in range(n):
        tick(1); tr.append((b.pads.get(DM), b.pads.get(DP), b.pads.driven(DM)))
host.tick = port.tick = rec
rec(60)
pk = host.in_(5, 1)
rec(120)
assert pk.name == "DATA0" and pk.payload[2] == 0x0F

chip = [i for i, s in enumerate(tr) if s[2]]
c0, c1 = chip[0], chip[-1] + 1
busy = [i for i, s in enumerate(tr) if (s[0], s[1]) != (1, 0)]            # anything but idle (J)
h_end = max(i for i in busy if i < c0) + 1                             # the end of the host's IN packet
k0 = min(i for i in busy if i >= c0)                                   # the chip's first edge (it drives idle before it)
a_start = min(i for i in busy if i >= c1)                              # the start of the host's ACK
W, X0, H = 1000, 60, 40
x = lambda i: X0 + i * (W - X0 - 10) / len(tr)
def wave(k, y):
    pts = []
    for i, s in enumerate(tr):
        if i and s[k] != tr[i - 1][k]: pts.append(f"{x(i):.1f},{y + (0 if tr[i - 1][k] else H):.0f}")
        pts.append(f"{x(i):.1f},{y + (0 if s[k] else H):.0f}")
    return f'<polyline points="{" ".join(pts)}" fill="none" stroke="#222" stroke-width="1.5"/>'
def span(a, z, y, text, colour="#c33"):
    return [f'<line x1="{x(a):.1f}" y1="{y}" x2="{x(z):.1f}" y2="{y}" stroke="{colour}" stroke-width="2"/>',
            f'<text x="{(x(a) + x(z)) / 2:.1f}" y="{y + 17}" text-anchor="middle">{text}</text>']
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="270" font-family="sans-serif" font-size="13">',
       '<rect width="100%" height="100%" fill="white"/>',
       f'<rect x="{x(c0):.1f}" y="22" width="{x(c1) - x(c0):.1f}" height="118" fill="#dde9f7"/>',
       '<text x="10" y="50">D+</text>', wave(1, 30), '<text x="10" y="120">D-</text>', wave(0, 95)]
out += span(next(i for i in busy), h_end, 160, "host: IN, address 5, endpoint 1", "#555")
out += span(c0, c1, 160, f"chip: DATA0, 8 bytes, CRC16 ({(c1 - c0) / TBIT:.0f} bit times)", "#36c")
out += span(a_start, max(busy) + 1, 160, "host: ACK", "#555")
out += [f'<line x1="{x(i):.1f}" y1="22" x2="{x(i):.1f}" y2="205" stroke="#c33" stroke-dasharray="3,3"/>' for i in (h_end, k0)]
out += [f'<text x="{x(k0) + 8:.1f}" y="210">the answer starts {(k0 - h_end) / TBIT:.1f} bit times after the end of the host packet '
        f'(USB: 2 to 7.5)</text>']
out += ['<text x="10" y="245">fw/usb_rx.s, usb_crc.s, usb_dev.s and usb_tx.s on the four engines, 40 MHz clock (26.67 clocks per bit): '
        'a key report is polled.</text>',
        '<text x="10" y="262">Golden model with the host model of tools/lyre/usb.py; the RTL is compared with the golden model on every clock.</text>',
        '</svg>']
print("\n".join(out))
