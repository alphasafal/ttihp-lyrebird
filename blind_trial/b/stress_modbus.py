#!/usr/bin/env python3
"""Not part of the judged run: random and damaged requests, sender 0, 2% slow and 2% fast, with shortened
silences (arguments: clocks a bit, seed, frames), compared with a server written in Python here. No sigrok."""
import random
from judge import *
from lyre.models import UartDrv, UartMon
D = int(sys.argv[1]) if len(sys.argv) > 1 else 120; C = 10 * D
words, sym = program("modbus.s")
random.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
def crc(d):
    c = 0xFFFF
    for x in d:
        c ^= x
        for _ in range(8): c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return bytes([c & 255, c >> 8])
regs = [random.getrandbits(16) for _ in range(16)]
def server(f):
    if len(f) < 4 or crc(f[:-2]) != f[-2:] or f[0] != 0x11: return b""
    def ex(k): r = bytes([0x11, f[1] | 0x80, k]); return r + crc(r)
    if f[1] != 3: return ex(1)
    if len(f) != 8: return ex(3)
    a, n = f[2] << 8 | f[3], f[4] << 8 | f[5]
    if not 1 <= n <= 125: return ex(3)
    if a + n > 16: return ex(2)
    r = bytes([0x11, 3, 2 * n]) + b"".join(v.to_bytes(2, "big") for v in regs[a:a + n]); return r + crc(r)
bad = 0; kinds = {}
for err in (0, .02, -.02):
    rx, mon = UartDrv(("ui", 3), D, err=err), UartMon(("uo", 4), D); b = Bench(rx, mon)
    b.load(words, eng=1); b.wr(maddr(1, sym["REGS"]), *regs, space=SP_PROG)
    b.wr(maddr(1, sym["t15"]), 3 * C // 2 + D // 2, 2 * C, space=SP_PROG)
    start(b, 1, period=D - 1, oinit=1, ins=[UI(3)], pins={4: 0}); b.tick(4 * C)
    for i in range(int(sys.argv[3]) if len(sys.argv) > 3 else 60):
        kind = random.choice("valid edge fn len flip addr gap1 gap2 stop glitch".split())
        a, n = random.randrange(17), random.randrange(1, 17)
        if kind == "edge": a, n = random.choice([0, 1, 15, 16, 255, 256, 0xFFFF, 0xFFF0]), random.choice([0, 1, 2, 16, 17, 125, 126, 256, 0xFFFF])
        q = bytes([0x11, 3, a >> 8, a & 255, n >> 8, n & 255])
        if kind == "fn": q = bytes([0x11, random.choice([0, 1, 4, 6, 16, 0x83, 255])]) + random.randbytes(random.randrange(0, 40))
        if kind == "len": q = bytes([0x11, 3]) + random.randbytes(random.choice([0, 1, 3, 5, 6, 7, 20]))
        if kind == "addr": q = bytes([random.choice([0, 0x10, 0x12, 255])]) + q[1:]
        f = q + crc(q); due = server(f)
        if kind == "flip":
            k = random.randrange(8 * len(f)); f = bytearray(f); f[k // 8] ^= 1 << k % 8; f = bytes(f); due = b""
        mon.bytes.clear()
        if kind == "glitch": rx.edges += [(rx.t, 0), (rx.t + 5, 1)]; rx.end = rx.t + 100   # a spike before the frame
        k = random.randrange(1, len(f))
        for j, x in enumerate(f):
            if j == k and kind == "gap1": rx.end += C                  # 1 character: still one frame
            if j == k and kind == "gap2": rx.end += 5 * C // 2; due = b""   # 2.5 characters: broken
            rx.send(x, bad_stop=kind == "stop" and j == k)
        if kind == "stop": due = b""
        b.until(lambda: rx.idle); b.tick(5 * C + 37 * C * bool(due) + 6 * C * (not due))
        good = bytes(mon.bytes) == due; kinds[kind] = kinds.get(kind, 0) + 1
        if not good: bad += 1; print("BAD", err, kind, f.hex(), "due", due.hex(), "got", bytes(mon.bytes).hex())
    bad += mon.errors + (not mon.exact) + b.chip.u[1].late
print(kinds, "wrong:", bad); sys.exit(bad > 0)
