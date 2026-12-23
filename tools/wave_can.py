#!/usr/bin/env python3
"""Draw one CAN frame as fw/can_rx.s received it on the golden model: the bus, where the
receiver sampled it (a red mark where it threw a stuff bit away), and the acknowledge.

    python3 tools/wave_can.py > docs/img/can_frame.svg
"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "test")]
import test_model as tm
from lyre.asm import assemble

N, BUS, IDENT, DATA = 80, ("uio", 3), 0x123, b"\x0f"
b, node, sym = tm.can_bench(N)
tst, tr = assemble("@ tst 0")[0][0], []
def rec(n=1):
    for _ in range(n):
        b.tick()
        tr.append((b.pads.get(BUS), b.chip.executed[0] == tst, b.chip.flags >> 1 & 1, b.pads.driven(BUS)))
rec(2 * N)
node.send(IDENT, DATA)
while node.busy:
    rec()
assert tm.can_records(tm.can_run(b, node)) == [tm.can_expect(IDENT, DATA)] and node.frames[0]["acked"]

t0 = next(i for i, s in enumerate(tr) if not s[0]) - 1                   # the start bit
end = t0 + (node.frames[0]["n"] + 10) * N + N // 2                      # to the end of the frame
samples = [i for i in range(t0, end) if tr[i][1]]
kept = {max(s for s in samples if s <= i) for i in range(t0, end) if tr[i][2] and not tr[i - 1][2]}
ack = [i for i in range(t0, end) if tr[i][3]]
W, X0, Y, H = 1000, 14, 40, 44
x = lambda i: X0 + (i - t0 + N) * (W - 2 * X0) / (end - t0 + N)
pts = []
for i in range(t0 - N, end):
    if i > t0 - N and tr[i][0] != tr[i - 1][0]: pts.append(f"{x(i):.1f},{Y + (0 if tr[i - 1][0] else H)}")
    pts.append(f"{x(i):.1f},{Y + (0 if tr[i][0] else H)}")
out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="230" font-family="sans-serif" font-size="13">',
       '<rect width="100%" height="100%" fill="white"/>',
       f'<rect x="{x(ack[0]):.1f}" y="{Y - 8}" width="{x(ack[-1] + 1) - x(ack[0]):.1f}" height="{H + 16}" fill="#dde9f7"/>',
       f'<polyline points="{" ".join(pts)}" fill="none" stroke="#222" stroke-width="1.5"/>']
stuffed = len(samples) - len(kept)                                       # in the stuffed part: the samples not handed on
n = node.frames[0]["n"]
for k, s in enumerate(samples):
    dropped = s not in kept and k < n
    out.append(f'<line x1="{x(s):.1f}" y1="{Y + H + 12}" x2="{x(s):.1f}" y2="{Y + H + (26 if dropped else 20)}" '
               f'stroke="{"#c33" if dropped else "#555"}" stroke-width="{2 if dropped else 1}"/>')
drops = sum(1 for k, s in enumerate(samples) if s not in kept and k < n)
fields, pos, wire = [("start", 1), (f"identifier {IDENT:#05x}", 11), ("control", 7), ("data 0x%02x" % DATA[0], 8), ("CRC", 15)], 0, node.frames[0]["wire"]
bounds, count, run = [], 0, []                                           # wire index where each field ends
for k in range(n):
    is_stuff = len(run) == 5 and len(set(run)) == 1
    run = (run + [wire[k]])[-5:] if not is_stuff else [wire[k]]
    count += not is_stuff
    if fields and count == sum(f[1] for f in fields[:len(bounds) + 1]) and len(bounds) < len(fields): bounds.append(k + 1)
edges = [0] + bounds + [n + 1, n + 2, n + 3, n + 10]
names = [f[0] for f in fields] + ["", "ACK", "", "end of frame"]
for (a, z), name in zip(zip(edges, edges[1:]), names):
    xa, xz = x(t0 + a * N) + 1.5, x(t0 + z * N) - 1.5
    if name:
        out += [f'<line x1="{xa:.1f}" y1="{Y + H + 40}" x2="{xz:.1f}" y2="{Y + H + 40}" stroke="{"#36c" if name == "ACK" else "#555"}" stroke-width="2"/>',
                f'<text x="{(xa + xz) / 2:.1f}" y="{Y + H + 57}" text-anchor="middle">{name}</text>']
out += [f'<text x="{X0}" y="20">CAN bus, 500 kbit/s (1 = recessive). Shaded: the chip pulls the line, {len(ack)} clocks, in the acknowledge slot.</text>',
        f'<text x="{X0}" y="{Y + H + 90}">Marks: where engine 0 sampled the bus ({len(samples)} bits, clock taken from the edges). Red: the {drops} stuff bits it removed.</text>',
        f'<text x="{X0}" y="{Y + H + 108}">fw/can_rx.s on three engines of the golden model, 80 clocks per bit, against the sending node of tools/lyre/models.py;</text>',
        f'<text x="{X0}" y="{Y + H + 126}">the same program runs on the RTL in lock-step with this model (test_can_receiver).</text>', '</svg>']
print("\n".join(out))
