"""DHT22 reader against an independent sensor model (pulse widths in chip clocks)."""
import random
from bench2 import *
PIN = ("uio", 2)

class Dht22:
    def __init__(s, pin, data5, us=33, present=True, tol=0.0, seed=1):
        s.pin, s.us, s.present, s.data, s.tol = pin, us, present, data5, tol
        s.rng = random.Random(seed)
        s.t, s.low_since, s.sched, s.busy, s.count = 0, None, [], False, 0
    def d(s, usec): return int(usec * s.us * (1 + s.rng.uniform(-s.tol, s.tol)))
    def step(s, p):
        v = p.get(s.pin)
        while s.sched and s.sched[0][0] <= s.t:
            _, lvl = s.sched.pop(0)
            if lvl == 0: p.put(s.pin, 0)
            else: p.release(s.pin)
            if not s.sched: s.busy = False
        if not s.busy and s.present:
            if v == 0:
                if s.low_since is None: s.low_since = s.t
            else:
                if s.low_since is not None and s.t - s.low_since >= 1000 * s.us: s.respond()
                s.low_since = None
        s.t += 1
    def respond(s):
        t = s.t + s.d(30); ev = [(t, 0)]; t += s.d(80); ev.append((t, 1)); t += s.d(80)
        for byte in s.data:
            for i in range(7, -1, -1):
                ev.append((t, 0)); t += s.d(50)
                ev.append((t, 1)); t += s.d(70 if byte >> i & 1 else 27)
        ev.append((t, 0)); t += s.d(50); ev.append((t, 1))
        s.sched, s.busy, s.count = ev, True, s.count + 1

def read(data5, present=True, tol=0.0):
    dev = Dht22(PIN, data5, present=present, tol=tol)
    b = Bench2(dev, od_mask=1 << 2)
    img, lab = assemble(open("dht22.s").read()); b.load(img)
    setup(b, 0, 0, 100, ins=(UIO(2), 0, 0, 0), od=1, oinit=1, presc=32, pins={10: 0})
    b.tick(200); b.push(0, 0x01)
    got = []
    for _ in range(260000):
        b.tick()
        v = b.pop(0)
        if v is not None:
            got.append(v)
            if (present and len(got) == 5) or (not present and len(got) == 1): break
    return got, len(img), late(b, 0)

if __name__ == "__main__":
    ok = True
    for tol in (0.0, 0.08):
        d = [0x02, 0x8C, 0x01, 0x5F]; d5 = d + [sum(d) & 255]
        got, words, lt = read(d5, tol=tol); ok &= got == d + [0]
        print(f"DHT22 good frame (timing tolerance +-{tol*100:.0f}%): got {got} expect {d + [0]}", "PASS" if got == d + [0] else "FAIL")
    d = [0xFF, 0x00, 0x80, 0x7F]; d5 = d + [(sum(d) + 1) & 255]
    got, words, lt = read(d5); ok &= got == d + [2]
    print("DHT22 bad checksum: got", got, "PASS" if got == d + [2] else "FAIL")
    got, words, lt = read(d5, present=False); ok &= got == [1]
    print("DHT22 no sensor (timeout): got", got, "PASS" if got == [1] else "FAIL", "| words:", words)
