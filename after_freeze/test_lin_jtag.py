import random
from bench2 import *
# ---------------------------------------------------------------- LIN
RX = ("ui", 3)
class LinMaster:
    def __init__(s, pin): s.pin, s.ev, s.t = pin, [], 0
    def send(s, tb, pid, data, chk, brk=13):
        t = s.t + 200.0; ev = [(t, 0)]; t += brk * tb; ev.append((t, 1)); t += 1.5 * tb
        for byte in [0x55, pid] + list(data) + [chk]:
            ev.append((t, 0)); t += tb
            for i in range(8): ev.append((t, byte >> i & 1)); t += tb
            ev.append((t, 1)); t += 1.3 * tb
        s.ev += [(int(round(a)), v) for a, v in ev]; return int(t - s.t)
    def step(s, p):
        while s.ev and s.ev[0][0] <= s.t: p.put(s.pin, s.ev.pop(0)[1])
        s.t += 1
def lin_chk(pid, data):
    x = pid + sum(data)
    while x > 0xFF: x = (x & 0xFF) + (x >> 8)
    return ~x & 0xFF
rng = random.Random(4)
img, lab = assemble(open("lin_slave.s").read())
print("LIN slave words:", len(img))
for tb in (1650, 1718.75, 3437.5, 1375, 2511.3, 6000, 300, 60):
    m = LinMaster(RX); b = Bench2(m); b.load(img); setup(b, 0, 0, 100, ins=(UI(3), 0, 0, 0)); b.tick(50)
    ok = True; detail = []
    for trial in range(2):
        pid, data = rng.randrange(256), [rng.randrange(256), rng.randrange(256)]
        chk = lin_chk(pid, data) ^ (0x10 if trial else 0)             # second frame: bad checksum
        n = m.send(tb, pid, data, chk); got = []
        for _ in range(n + int(20 * tb) + 400):
            b.tick(); v = b.pop(0)
            if v is not None: got.append(v)
        exp = [pid] + data + [1 if trial else 0]; ok &= got == exp; detail.append((got, exp))
    print(f"  LIN at {33e6/tb:8.0f} baud ({tb} clocks/bit), rate unknown to the firmware: good frame and bad-checksum frame:", "PASS" if ok else f"FAIL {detail}")
# ---------------------------------------------------------------- JTAG
NEXT = {"TLR": ("RTI", "TLR"), "RTI": ("RTI", "SDRS"), "SDRS": ("CDR", "SIRS"), "CDR": ("SDR", "E1DR"), "SDR": ("SDR", "E1DR"),
        "E1DR": ("PDR", "UDR"), "PDR": ("PDR", "E2DR"), "E2DR": ("SDR", "UDR"), "UDR": ("RTI", "SDRS"), "SIRS": ("CIR", "TLR"),
        "CIR": ("SIR", "E1IR"), "SIR": ("SIR", "E1IR"), "E1IR": ("PIR", "UIR"), "PIR": ("PIR", "E2IR"), "E2IR": ("SIR", "UIR"), "UIR": ("RTI", "SDRS")}
class Tap:
    def __init__(s, idcode): s.id, s.state, s.ir, s.sh, s.dr, s.len, s.pt, s.tdo, s.edges = idcode, "TLR", 0xE, 0, 0, 32, 0, 0, 0
    def step(s, p):
        tck = p.get(("uo", 0))
        if tck and not s.pt:
            tms, tdi, st = p.get(("uo", 1)), p.get(("uo", 2)), s.state; s.edges += 1
            if st == "TLR": s.ir = 0xE
            if st == "CDR": s.dr, s.len = (s.id, 32) if s.ir == 0xE else (0, 1)
            if st == "SDR": s.dr = (s.dr >> 1) | tdi << (s.len - 1)
            if st == "CIR": s.sh = 1
            if st == "SIR": s.sh = (s.sh >> 1) | tdi << 3
            if st == "UIR": s.ir = s.sh
            s.state = NEXT[st][tms]
        if not tck and s.pt:
            if s.state == "SDR": p.put(("ui", 4), s.dr & 1)
            elif s.state == "SIR": p.put(("ui", 4), s.sh & 1)
        s.pt = tck
def xfer(b, n, tms, tdi):
    b.push(0, n, tms, tdi)
    for _ in range(4000):
        b.tick(); v = b.pop(0)
        if v is not None: return v
img, lab = assemble(open("jtag.s").read())
for period in (3, 2, 1):
    tap = Tap(0x4BA00477); b = Bench2(tap); b.load(img)
    setup(b, 0, 0, period, ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2}); b.tick(20)
    xfer(b, 5, 0x1F, 0); xfer(b, 4, 0b0010, 0)
    idc = sum(xfer(b, 8, 0x80 if i == 3 else 0, 0) << (8 * i) for i in range(4))
    xfer(b, 5, 0b00111, 0); xfer(b, 4, 0b1000, 0xF); xfer(b, 4, 0b0011, 0)
    byp = xfer(b, 8, 0, 0xA5)
    print(f"JTAG TCK = clk/{2*(period+1)} ({33/(2*(period+1)):.2f} MHz): IDCODE read {idc:#010x}, BYPASS 0xA5 -> {byp:#04x} (expect 0x4a):",
          "PASS" if idc == 0x4BA00477 and byp == 0x4A else "FAIL", f"LATE={late(b,0)} words={len(img)}")
