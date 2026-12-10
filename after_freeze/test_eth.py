"""Numbers for 10BASE-T: how fast can Manchester go out, how fast can it come in, link pulses."""
import sys
from common import *
class Tr:
    def __init__(s, pin): s.pin, s.r = pin, []
    def step(s, p): s.r.append(p.get(s.pin))
def manch(bytes_, half):
    out = []
    for B in bytes_:
        for i in range(8):
            b = B >> i & 1; out += [1 - b] * half + [b] * half
    return out
def find(hay, needle):
    return "".join(map(str, hay)).find("".join(map(str, needle)))
# 1. own unrolled transmitter, one free slot per half bit (PERIOD 1): bit = 4 clocks
body = "mf:     drv  0\nmi:     pull r2\n        pull r0\ntop:  @ sho  r0, lsb, 0\n        pull r1, nb\n      @ tgl  0\n        nop\n"
for i in range(1, 7): body += "      @ sho  r0, lsb, 0\n        nop\n      @ tgl  0\n        nop\n"
body += "      @ sho  r0, lsb, 0\n        mov  r0, r1\n      @ tgl  0\n        djnz r2, top\n      @ clr  0\n        jmp  mi\n"
open("manch_fast.s", "w").write("; manch_fast.s - Manchester at one half bit per tick, unrolled (flex audit)\n" + body)
img, lab = assemble(body)
data = [0x55, 0xD5, 0xA7]
for period in (1, 2):
    t = Tr(("uo", 6)); b = Bench(t); b.load(img); setup(b, 0, 0, period, pins={6: 0}); b.tick(10)
    b.push(0, len(data), *[x ^ 0xFF for x in data]); b.tick(60 * (period + 1) + 40)
    pos = find(t.r, manch(data, period + 1))
    print(f"Manchester TX, unrolled, PERIOD {period}: bit = {2*(period+1)} clocks = {33/(2*(period+1)):.2f} Mbit/s at 33 MHz (10 Mbit/s needs clk = {20*(period+1)} MHz):",
          "3 bytes back to back, every half bit exact" if pos >= 0 else "FAIL", f"LATE={late(b,0)} words={len(img)}")
# 2. PERIOD 0: pinned instructions on consecutive clocks, no room for a loop
src0 = "p0:     drv 0\npi:     pull r0\n" + "      @ sho r0, lsb, 0\n      @ tgl 0\n" * 8 + "        jmp pi\n"
img0, _ = assemble(src0)
t = Tr(("uo", 6)); b = Bench(t); b.load(img0); setup(b, 0, 0, 0, pins={6: 0}); b.tick(10)
b.push(0, 0x55 ^ 0xFF, 0xD5 ^ 0xFF); b.tick(80)
one = find(t.r, manch([0x55], 1)); two = find(t.r, manch([0x55, 0xD5], 1))
print(f"Manchester TX, PERIOD 0 (bit = 2 clocks, clk/2): one byte exact: {one >= 0}; two bytes back to back: {two >= 0} (jmp + pull cost 2 clocks between bytes); LATE={late(b,0)}")
# 3. the repo's own receiver, used as a black box through the repo's test helper
sys.path.insert(0, os.path.join(ROOT, "test"))
import test_model as tm
for quarter in (8, 6, 5, 4, 3, 2):
    res = []
    for err in (0.0, -0.05, 0.05):
        d = [0x12, 0xF0, 0x55, 0xAA, 0x00, 0xFF, 0x3C, 0x81]
        try: res.append(tm.manchester_rx_run(quarter, err, list(d)) == d)
        except Exception as e: res.append(type(e).__name__)
    print(f"fw/manchester_rx.s at quarter = {quarter} ({4*quarter} clocks/bit = {33/(4*quarter):.2f} Mbit/s at 33 MHz): clock error 0 / -5% / +5% -> {res}")
# 4. normal link pulses: about 100 ns high every 16 ms (+-8 ms)
lp = "lp:  drv 0\nl1:  set 0\n     nop\n     nop\n     clr 0\n     ldi r1, 8\nl2:@ nop\n     djnz r1, l2\n     jmp l1\n"
img, _ = assemble(lp); t = Tr(("uo", 6)); b = Bench(t); b.load(img); setup(b, 0, 0, 65535, pins={6: 0}); b.tick(1100000)
rise = [i for i in range(1, len(t.r)) if t.r[i] and not t.r[i - 1]]; fall = [i for i in range(1, len(t.r)) if not t.r[i] and t.r[i - 1]]
print(f"link pulse: width {fall[0]-rise[0]} clocks = {(fall[0]-rise[0])*30.3:.0f} ns, period {rise[1]-rise[0] if len(rise) > 1 else None} clocks = {(rise[1]-rise[0])/33e3 if len(rise) > 1 else 0:.2f} ms, words {len(img)}")
