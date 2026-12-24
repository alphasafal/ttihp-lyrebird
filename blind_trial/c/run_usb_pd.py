#!/usr/bin/env python3
"""USB-PD GoodCRC on the golden model, judged by sigrok's usb_power_delivery decoder.

The decoder prints a message only when the next one begins, so every recording ends with one
message more than is asked for."""
import re, sys
sys.dont_write_bytecode = True
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
from lyre.asm import assemble
from lyre.isa import UIO
from lyre.models import Bench, BusPads
from lyre.lab import start, Rec, sigrok

CC, UI = ("uio", 0), 400 / 3                        # a bit in chip clocks
SRC = (HERE / "usb_pd.s").read_text()


class Drive:
    """Notes, per clock, whether the chip drives CC."""
    def __init__(s): s.on = []
    def step(s, p): s.on.append(p.driven(CC))


def run(ids, idle, src=SRC):
    """Send a GoodCRC for every id; `idle` is the level of CC while nobody drives it."""
    rec, drv = Rec(CC), Drive()
    b = Bench(rec, drv, pads=BusPads(pull=idle))
    b.load(assemble(src)[0], eng=0)
    start(b, 0, period=66 - 1, frac=171, ins=[UIO(0)], pins={8: 0})
    b.tick(1000)
    for i in ids:
        b.push(0, i)
    for _ in ids:                                   # messages wait in the FIFO; the chip keeps the gap
        b.tick(23000)
    said = sigrok(rec, "usb_power_delivery:cc1=0:fulltext=yes", "usb_power_delivery=text:crc:warnings")
    return said, line(rec.levels(), drv.on), b.chip.u[0].late


def line(lv, on):
    """Measure the wire: edges on the half-bit grid, how each message begins and ends."""
    turn = [t for t in range(1, len(on)) if on[t] != on[t - 1]]
    ends, bad = [], []
    for a, z in zip(turn[::2], turn[1::2]):
        e = [t for t in range(a + 1, z) if lv[t] != lv[t - 1]]
        if lv[a] or not UI - 2 < e[0] - a < UI + 2: bad.append("the first bit is not a low level")
        if any(abs((t - a) / (UI / 2) - round((t - a) / (UI / 2))) * UI / 2 > 1.5 for t in e): bad.append("edge off the grid")
        tail = z - a - 149 * UI                     # 64 + 20 + 20 + 40 + 5 bits, then the tail
        if lv[z - 1] or z - e[-1] < 40 or tail > 23 * 40: bad.append("end of message")
        ends.append(f"{'high, then low' if tail > 1.5 * UI else 'low'} ({tail / 40:.1f} us)")
    gaps = [(b - (a + 149 * UI)) / 40 for a, b in zip(turn[::2], turn[2::2])]
    if min(gaps) < 25: bad.append("gap between messages")
    return ends, [round(g, 1) for g in gaps], bad


def decoded(said):
    """The MessageIDs of the GoodCRC messages the decoder names, and its warnings."""
    ids = [int(m[1]) for l in said if (m := re.search(r"#\d+ .*(?:SNK|SRC)\[(\d)\]: GOOD CRC", l))]
    return ids, [l for l in said if not l.startswith(("#", "CRC:"))]


ok = True
for name, ids, idle, src in (
        ("sink, CC idles low", list(range(8)), 0, SRC),
        ("sink, CC idles high", [2, 5], 1, SRC),
        ("source (header base 0x0161), CC idles low", [2, 5], 0, SRC.replace(".word 0x0041 ", ".word 0x0161 "))):
    said, (ends, gaps, bad), late = run(ids + [0], idle, src)
    got, warnings = decoded(said)
    print(name, *said, sep="\n    ")
    print("  tail of each message:", ends, "\n  gaps, us:", gaps, " wire errors:", bad, " LATE:", late)
    ok = ok and got == ids and not warnings and not bad and not late and sum(l.startswith("CRC:") for l in said) == len(ids)

said, _, _ = run([2, 0], 0, SRC.replace("0xEDB8", "0xEDB9"))          # does the decoder notice a wrong CRC?
print("control, wrong CRC polynomial in the program:", *said, sep="\n    ")
ok = ok and bool(decoded(said)[1])
print("PASS" if ok else "FAIL")
sys.exit(not ok)
