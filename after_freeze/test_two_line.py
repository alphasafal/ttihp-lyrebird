"""ff0f270's fw/two_line_rx.s: what one lost pulse does (the wait has no third event for a timeout)."""
from bench2 import *
class Snd:
    def __init__(s, bits, drop=None, gap=20, w=4):
        s.ev, s.t, t = [(0, 4, 1), (0, 5, 1)], 0, 100
        for i, bit in enumerate(bits):
            if i != drop: s.ev += [(t, 5 if bit else 4, 0), (t + w, 5 if bit else 4, 1)]
            t += gap
        s.ev.sort()
    def step(s, p):
        while s.ev and s.ev[0][0] <= s.t:
            _, k, v = s.ev.pop(0); p.put(("ui", k), v)
        s.t += 1
data = [0xA5, 0x3C, 0x5A, 0xF0, 0x0F, 0x81]
bits = [b >> i & 1 for b in data for i in range(7, -1, -1)]
img, lab = assemble(open("two_line_rx_ff0f270.s").read())
for drop in (None, 10):
    m = Snd(bits, drop); b = Bench2(m); b.load(img); b.tick(3)
    setup(b, 0, 0, 0, ins=(UI(4), UI(5), 0, 0)); got = []
    for _ in range(1400):
        b.tick(); v = b.pop(0)
        if v is not None: got.append(v)
    print(f"two_line_rx ({len(img)} words), pulse {drop} lost:" if drop is not None else f"two_line_rx ({len(img)} words), clean:", [hex(x) for x in got], "sent", [hex(x) for x in data])
