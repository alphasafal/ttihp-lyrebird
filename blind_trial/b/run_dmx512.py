#!/usr/bin/env python3
"""Task 1: dmx_tx.s on engine 0 sends DMX512 on uo_out[4]; sigrok's dmx512 decoder judges.

Two runs at the real clock and bit time:
  512 slots  two packets, decoded in one pass over the whole recording;
   24 slots  two packets. The installed decoder looks for the next break only after channel
             512, so it is run twice on the one recording: from its start, and from the end
             of the first packet's last slot (the place the decoder itself reported)."""
from judge import *

BIT = 160                                       # 4 us at 40 MHz
SHOW = "dmx512=break:mab:startcode:channel:interframe:interpacket:data:error"
words, sym = program("dmx_tx.s")
ok = True


def check(name, good):
    global ok
    ok &= bool(good)
    print(f"  {'ok ' if good else 'BAD'} {name}")


def run(n, changes, when):
    """n slots; after `when` bit times the host changes the slots in `changes`."""
    slots = [(37 * k + 11) & 255 for k in range(n)]
    rec = Rec(("uo", 4)); b = Bench(rec)
    b.load(words, eng=0)
    b.wr(maddr(0, sym["count"]), n, space=SP_PROG)
    padded = slots + [0] * (512 - n)
    b.wr(maddr(0, sym["TABLE"]), *[padded[i] | padded[i + 1] << 8 for i in range(0, 512, 2)], space=SP_PROG)
    start(b, 0, period=BIT - 1, oinit=1, pins={4: 0})
    first = list(slots)
    b.tick(when * BIT)
    changed_at = len(rec.buf)
    for slot, v in changes.items():             # slot numbers count from 1; two slots share a word
        a, sh = maddr(0, sym["TABLE"] + (slot - 1) // 2), 8 * ((slot - 1) % 2)
        old = b.mem(0, a, 1)[0]
        b.wr(a, old & ~(255 << sh) | v << sh, space=SP_PROG)
        slots[slot - 1] = v
    packet = (48 + 23 * (n + 1) // 2 + 6) * BIT
    b.tick(2 * packet + 600 - when * BIT)       # two packets and the start of the third break
    check("no pinned instruction was late", not b.chip.u[0].late)
    return rec.buf, first, slots, changed_at


def packets(ann):
    """The decoder's lines as packets: break and MAB (start, end), the start code, the slots."""
    out, what = [], None
    for a, z, t in ann:
        if t == "Break":
            out.append(dict(brk=(a, z), mab=None, code=None, slots=[], end=0, errors=[]))
        elif not out:
            continue
        elif t == "MAB":
            out[-1]["mab"] = (a, z)
        elif t.startswith("Invalid"):
            out[-1]["errors"].append(t)
        elif t == "Start code" or t.startswith("Channel"):
            what = t
        elif " / 0x" in t:
            v = int(t.split(" / ")[0])
            if what == "Start code":
                out[-1]["code"] = v
            else:
                assert what == f"Channel {len(out[-1]['slots']) + 1}", what
                out[-1]["slots"].append(v); out[-1]["end"] = z
    return out


def judge(p, want):
    us = lambda x: (x[1] - x[0]) / 40
    print(f"  decoder: break {us(p['brk']):.2f} us, MAB {us(p['mab']):.2f} us, start code {p['code']}, "
          f"{len(want)} slots: {' '.join(map(str, p['slots'][:min(24, len(want))]))}{' ...' if len(want) > 24 else ''}")
    check("break of 92 us or more, MAB of 12 us or more", us(p["brk"]) >= 92 and us(p["mab"]) >= 12)
    check("start code 0", p["code"] == 0)
    check("every slot has the value in the engine's memory", p["slots"][:len(want)] == want)


print("512 slots, one pass of the decoder:")
buf, one, two, at = run(512, {1: 200, 300: 99}, 5500)
ps = packets(decode(buf, 1, "dmx512:dmx=0", SHOW))
check("two whole packets", len(ps) >= 2 and all(len(p["slots"]) == 512 for p in ps[:2]))
if ok:
    judge(ps[0], one); judge(ps[1], two)
    print("  decoder: slots that differ:", {i + 1: (x, y) for i, (x, y) in enumerate(zip(ps[0]["slots"], ps[1]["slots"])) if x != y})
    check("the host's change came during the first packet", ps[0]["brk"][0] < at < ps[0]["end"])
    check("the decoder reports no error", not ps[0]["errors"] + ps[1]["errors"])

print("24 slots, two passes over one recording:")
buf, one, two, at = run(24, {3: 200, 20: 99}, 330)
ann = decode(buf, 1, "dmx512:dmx=0", SHOW)
p = packets(ann)[0]
last = [z for a, z, t in ann if t == "Channel 24"][0]
q = packets(decode(buf[last:], 1, "dmx512:dmx=0", SHOW))[0]
judge(p, one); judge(q, two)
check("the decoder reports no error inside either packet", not [t for a, z, t in ann if a < last and t.startswith("Invalid")]
      and not q["errors"])
check("the host's change came during the first packet", p["brk"][0] < at < last)
b2b = (last + q["brk"][0] - p["brk"][0]) / 40
print(f"  break to break {b2b:.2f} us")
check("break to break of 1204 us or more", b2b >= 1204)
ua = [t for a, z, t in decode(buf, 1, "uart:baudrate=250000:rx=0", "uart=rx-data")]
check("sigrok's uart decoder reads the same bytes, one pass", ua[:52] == [f"{v:02X}" for v in [0, 0, *one, 0, 0, *two]])

print("PASS" if ok else "FAIL", "task 1, DMX512 transmitter")
sys.exit(not ok)
