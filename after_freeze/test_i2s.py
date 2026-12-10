"""I2S transmit: the bit layer is easy; the 4-byte FIFO holds exactly one stereo frame."""
import random, subprocess, sys
from bench2 import *
class I2sMon:
    def __init__(s): s.pb, s.bits, s.t, s.rise = 0, [], 0, []
    def step(s, p):
        bclk = p.get(("uo", 0))
        if bclk and not s.pb: s.bits.append((p.get(("uo", 1)), p.get(("uo", 2)))); s.rise.append(s.t)
        s.pb = bclk; s.t += 1
    def words(s):
        out, cur = [], []
        for i, (ws, sd) in enumerate(s.bits):
            cur.append(sd)
            if i and ws != s.bits[i - 1][0]:
                out.append((s.bits[i - 1][0], int("".join(map(str, cur[-16:])), 2), len(cur))); cur = []
        return out
img, lab = assemble(open("i2s_tx.s").read())
print(subprocess.run([sys.executable, "../tools/lyre-as", "i2s_tx.s"], capture_output=True, text=True).stdout.strip().splitlines()[-2:])
rng = random.Random(8)
samples = [rng.randrange(65536) for _ in range(120)]                  # L, R, L, R ...
by = [x for v in samples for x in (v >> 8, v & 255)]
for gap in (176, 172, 180):
    mon = I2sMon(); b = Bench2(mon); b.load(img); setup(b, 0, 0, 10, pins={0: 0, 1: 1, 2: 2}); b.tick(20)
    for x in by:
        b.push(0, x); b.tick(gap - 1)
    b.tick(2000)
    w = mon.words(); got = [v for _, v, _ in w]
    chan_ok = all(ch == i % 2 for i, (ch, _, _) in enumerate(w)) and all(n == 16 for _, _, n in w[1:])
    per = [mon.rise[i + 1] - mon.rise[i] for i in range(len(mon.rise) - 1)]
    n_ok = sum(1 for a, c in zip(got, samples) if a == c)
    print(f"I2S 16-bit stereo, BCLK = clk/22 (fs 46.9 kHz), host delivers one byte per {gap} clocks (needed: 176): "
          f"{n_ok}/{len(samples)} samples right, channel order ok: {chan_ok}, BCLK period min/max {min(per)}/{max(per)} clocks, words {len(img)}")
