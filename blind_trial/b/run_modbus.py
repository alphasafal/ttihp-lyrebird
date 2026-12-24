#!/usr/bin/env python3
"""Task 2: modbus.s on engine 1, RX on ui_in[3], TX on uo_out[4], 115,200 baud 8N1, real
timing (1.75 ms of silence ends a frame). The client is played here; its CRC is computed
here. The answers, their CRC included, are the chip's. sigrok's uart and modbus judge."""
from judge import *
from lyre.models import UartDrv, UartMon

BIT, CHAR = 347, 3470
GAP = 75_000                                    # the client's pause: more than 1.75 ms (70,000 clocks)
UART = "uart:baudrate=115200:rx=1:tx=0"
KINDS = "server-id function crc address data length error".split()
words, sym = program("modbus.s")
REGS = maddr(1, sym["REGS"])
ok = True


def crc(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8):
            c = c >> 1 ^ (0xA001 if c & 1 else 0)
    return bytes([c & 255, c >> 8])


class LastLow:
    """The last clock at which the chip's TX was low."""
    t = 0
    def step(s, p):
        if not p.get(("uo", 4)):
            s.t = p.cycle


def check(name, good):
    global ok
    ok &= bool(good)
    if not good:
        print("  BAD", name)


regs = [(0x1357 * (k + 1) + 0x80) & 0xFFFF for k in range(16)]
rx, mon, low, rec = UartDrv(("ui", 3), BIT), UartMon(("uo", 4), BIT), LastLow(), Rec(("ui", 3), ("uo", 4))
b = Bench(rx, mon, low, rec)
b.load(words, eng=1)
b.wr(REGS, *regs, space=SP_PROG)
start(b, 1, period=BIT - 1, oinit=1, ins=[UI(3)], pins={4: 0})
b.tick(GAP)

READ = lambda first, n: bytes([0x11, 3, first >> 8, first & 255, n >> 8, n & 255])
values = lambda first, n: bytes([0x11, 3, 2 * n]) + b"".join(v.to_bytes(2, "big") for v in regs[first:first + n])
seen = []                                       # (name, clock, request, answer due or None, CRC right)


def ask(name, req, due, bad_crc=False, during=None):
    c = crc(req)
    if bad_crc:
        c = bytes([c[0] ^ 1, c[1]])
    seen.append((name, len(rec.buf), req + c, due and due + crc(due), not bad_crc))
    rx.send(*req, *c)
    end = b.pads.cycle + CHAR * (len(req) + 2)
    b.tick(CHAR * (len(req) + 2))
    if during:
        b.until(lambda: low.t > end); during()
    b.until(lambda: b.pads.cycle - max(low.t, end) > GAP, 400_000)


def host_looks():                               # the host reads the registers while the chip answers
    check("host reads the registers", b.mem(1, REGS, 16) == regs)


def host_writes(k, v):
    regs[k] = v
    b.wr(REGS + k, v, space=SP_PROG)


ask("read 3 registers", READ(2, 3), values(2, 3))
ask("read all 16, host reading too", READ(0, 16), values(0, 16), during=host_looks)
host_writes(4, 0xBEEF)
ask("register 4 after the host wrote it", READ(4, 1), values(4, 1))
ask("wrong CRC", READ(2, 3), None, bad_crc=True)
ask("another server's address", b"\x12" + READ(2, 3)[1:], None)
ask("register 16", READ(16, 1), b"\x11\x83\x02")
ask("registers 15 and 16", READ(15, 2), b"\x11\x83\x02")
ask("function 6", b"\x11\x06\x00\x01\x00\x03", b"\x11\x86\x01")
ask("function 16, a longer frame", b"\x11\x10\x00\x01\x00\x02\x04\x00\x0A\x01\x02", b"\x11\x90\x01")
ask("read the last register", READ(15, 1), values(15, 1))

line = {d: decode(rec.buf, 2, UART, f"uart={d}-data") for d in ("tx", "rx")}          # tx = the client's line
row = {d: decode(rec.buf, 2, UART + ",modbus", "modbus=" + ":".join(f"{d}-{k}" for k in KINDS)) for d in ("cs", "sc")}
check("uart decoder: no warnings", not decode(rec.buf, 2, UART, "uart=rx-warnings:tx-warnings"))
bad = decode(rec.buf, 2, UART + ",modbus", "modbus=error-indication")

for i, (name, t0, req, due, good) in enumerate(seen):
    t1 = seen[i + 1][1] if i + 1 < len(seen) else len(rec.buf)
    cut = lambda ann: [t for a, z, t in ann if t0 <= a < t1]
    cs, sc = cut(row["cs"]), cut(row["sc"])
    print(f"{name}\n  client: {'; '.join(cs)}\n  server: {'; '.join(sc) or '(no answer)'}")
    check("the request on the wire", bytes(int(x, 16) for x in cut(line["tx"])) == req)
    check("the answer on the wire", bytes(int(x, 16) for x in cut(line["rx"])) == (due or b""))
    check("the request's CRC as the decoder sees it", (cs[-1:] == ["CRC correct"]) == good)
    check("errors the decoder indicates", len(cut(bad)) == (not good))
    if due:
        check("the answer's CRC as the decoder sees it", sc[-1:] == ["CRC correct"] and sc.count("CRC correct") == 1)
        if due[1] == 3:
            check("the values the decoder shows", [int(t.split(" / ")[0], 16) for t in sc if t.startswith("0x")]
                  == [due[k] << 8 | due[k + 1] for k in range(3, len(due) - 2, 2)])
        else:
            check("the exception the decoder shows", any(t.startswith(f"Error {due[2]}:") for t in sc))
    else:
        check("no answer", not sc)

check("every bit of the answers is 347 clocks", mon.exact and not mon.errors)
check("no pinned instruction was late", not b.chip.u[1].late)
print("PASS" if ok else "FAIL", "task 2, Modbus RTU server")
sys.exit(not ok)
