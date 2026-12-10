"""8-bit parallel bus: needs three engines because an engine has four output slots."""
import random
from bench2 import *
class ParMon:
    def __init__(s): s.pw, s.log, s.t, s.hist, s.pend = 1, [], 0, [], None
    def step(s, p):
        wr, dc, d = p.get(("uo", 0)), p.get(("uo", 1)), p.uio
        if s.pend is not None:
            s.pend["hold_ok"] = d == s.pend["d"]; s.pend = None
        if wr and not s.pw:
            s.pend = dict(t=s.t, d=d, dc=dc, setup_ok=bool(s.hist) and s.hist[-1] == d, hold_ok=None)
            s.log.append(s.pend)
        s.hist.append(d); s.pw = wr; s.t += 1
if __name__ == "__main__":
    mon = ParMon(); b = Bench2(mon)
    img, lab = assemble(open("par8080.s").read()); b.load(img)
    setup(b, 0, lab["lo"], 0, ins=(FLAG(2), 0, 0, 0), pins={8: 0, 9: 1, 10: 2, 11: 3})
    setup(b, 1, lab["hi"], 0, ins=(FLAG(2), 0, 0, 0), pins={12: 0, 13: 1, 14: 2, 15: 3})
    setup(b, 2, lab["st"], 0, ins=(FLAG(0), FLAG(1), 0, 0), oinit=2, pins={1: 0, 0: 1})
    b.tick(20); mon.log.clear()      # WR rises once when the pin map is enabled: not a strobe
    rng = random.Random(5); sent = []
    for rnd in range(6):
        data = [rng.randrange(256) for _ in range(4)]; dcs = [rng.randrange(2) for _ in range(4)]
        b.push(0, *data); b.push(1, *data); b.push(2, *dcs)
        sent += list(zip(data, dcs)); b.tick(120)
    got = [(x["d"], x["dc"]) for x in mon.log]
    gaps = [mon.log[i + 1]["t"] - mon.log[i]["t"] for i in range(len(mon.log) - 1)]
    ok = got == sent and all(x["setup_ok"] and x["hold_ok"] for x in mon.log)
    print("8080 parallel write, 24 bytes:", "PASS" if ok else "FAIL", "| words:", len(img),
          "| clocks between WR strobes inside a 4-byte burst:", sorted(set(g for g in gaps if g < 60)),
          "| DC=1 bytes:", sum(d for _, d in sent), "| host-port bound: 3 FIFO bytes per bus byte = 384 clocks per byte at SCK = clk/8")
    if not ok: print("  sent", sent[:8], "got", got[:8], [ (x['setup_ok'], x['hold_ok']) for x in mon.log[:8]])

    # the WR pin at configuration time: uo pins drive 0 until the pin map is enabled
    for idle_first in (False, True):
        mon = ParMon(); b = Bench2(mon); b.load(img)
        if idle_first: b.wr(R_PINMAP + 0, pinmap(2, 1, en=0, idle=1))
        b.tick(5); mon.log.clear(); mon.pw = mon.pw
        setup(b, 2, lab["st"], 0, ins=(FLAG(0), FLAG(1), 0, 0), oinit=2, pins={1: 0, 0: 1}); b.tick(30)
        print(f"  WR edges seen by the bus while the host configures the chip (idle level written first: {idle_first}): {len(mon.log)}")
