"""Low-speed USB receive (clock recovery, NRZI, unstuffing, EOP, CRC16, automatic ACK)."""
import random, sys
from bench2 import *
from usb_models import *

DM, DP = ("uio", 0), ("uio", 1)
IMG, LAB = assemble(open("usb_rx.s").read())
def flags(b): return b.chip.peek(R_FLAGS)

def run(packets, tbit=22.0, jitter=0.0, skew=0, seed=1, ack=True, pop_every=1, period=19):
    drv = UsbDrv(DM, DP, tbit=tbit, jitter=jitter, skew=skew, seed=seed)
    mon = UsbMon(DM, DP, div=22)
    b = Bench2(drv, mon, pull=0xFD)
    b.load(IMG)
    setup(b, 0, LAB["rx"], period, ins=(UIO(0), UIO(1), FLAG(7), 0))
    setup(b, 1, LAB["crc"], 0, ins=(FLAG(0), FLAG(1), FLAG(2), 0))
    if ack:
        setup(b, 2, LAB["ack"], 21, ins=(FLAG(3), UIO(0), FLAG(4), 0), pins={8: 0, 9: 1})
    b.tick(100)
    res, n = [], 0
    for pkt, want_ack in packets:
        got, f3, crcflag, tflag = [], flags(b) >> 3 & 1, None, 0
        drv.send(pkt)
        npk = len(mon.packets)
        for i in range(int(len(line_states(pkt)) * tbit) + 22 * 34):
            b.tick(); n += 1
            if n % pop_every == 0:
                v = b.pop(0)
                if v is not None: got.append(v)
            if crcflag is None and (flags(b) >> 3 & 1) != f3:
                crcflag, tflag = -1, i
            if crcflag == -1 and i >= tflag + 12:
                crcflag = flags(b) >> 4 & 1
        for _ in range(8):
            v = b.pop(0)
            if v is not None: got.append(v)
        acks = mon.packets[npk:]
        turn = (acks[0]["sop"] - 1 - drv.eop_end) / 22 if acks else None
        res.append(dict(sent=bytes(pkt), got=bytes(got), crcflag=crcflag, acks=acks, turn=turn, want=want_ack))
    return res, b, mon

def judge(res, ack=True):
    bad = []
    for r in res:
        exp = r["sent"] + (b"\xd2" if (r["want"] and ack) else b"")
        ok = r["got"] == exp and r["crcflag"] == (1 if r["want"] else 0)
        if ack and r["want"]:
            a = r["acks"]
            ok = ok and len(a) == 1 and a[0]["bytes"] == b"\xd2" and a[0]["sync_ok"] and a[0]["se0_clocks"] == 44 \
                 and a[0]["grid_err"] == 0 and 2.0 <= r["turn"] <= 6.5
        else:
            ok = ok and not r["acks"]
        if not ok: bad.append(r)
    return bad

def mk(rng, n):
    out = []
    for _ in range(n):
        k = rng.randrange(5)
        if k == 0: out.append((token(rng.choice([0x69, 0xE1, 0x2D]), rng.randrange(128), rng.randrange(16)), False))
        elif k == 1: out.append((bytes([rng.choice([0xD2, 0x5A])]), False))
        else:
            pl = bytes(rng.choice([0xFF, 0x00, 0x7E, rng.randrange(256), rng.randrange(256)]) for _ in range(rng.choice([0, 1, 3, 8, 8])))
            p = data_pkt(rng.choice([0xC3, 0x4B]), pl)
            if rng.randrange(4) == 0:                     # corrupt one payload/CRC bit: must not be ACKed
                i = rng.randrange(1, len(p)); p = p[:i] + bytes([p[i] ^ (1 << rng.randrange(8))]) + p[i + 1:]
                out.append((p, False))
            else: out.append((p, True))
    return out

if __name__ == "__main__":
    # residual sanity (independent of the chip)
    reg = 0xFFFF
    for byte in data_pkt(0xC3, b"hello")[1:]:
        for i in range(8):
            fb = (reg ^ (byte >> i)) & 1; reg >>= 1
            if fb: reg ^= 0xA001
    assert reg == 0xB001, hex(reg)
    import subprocess
    print(subprocess.run([sys.executable, "../tools/lyre-as", "usb_rx.s"], capture_output=True, text=True).stdout.strip().splitlines()[-2:])
    print("words: rx", LAB["crc"] - LAB["rx"], "crc", LAB["ack"] - LAB["crc"], "ack", len(IMG) - LAB["ack"], "total", len(IMG))
    rng = random.Random(3)
    base = [(token(0x2D, 0x15, 0xE), False), (data_pkt(0xC3, bytes([0x80, 6, 0, 1, 0, 0, 0x12, 0])), True),
            (data_pkt(0x4B, b"\xff" * 8), True), (data_pkt(0x4B, b""), True), (bytes([0xD2]), False),
            (data_pkt(0xC3, b"\x00" * 8), True)] + mk(rng, 30)
    res, b, mon = run(base)
    bad = judge(res)
    turns = [r["turn"] for r in res if r["turn"] is not None]
    print(f"nominal 22.00 clocks/bit: {len(res) - len(bad)}/{len(res)} packets right; ACK turnaround {min(turns):.2f}..{max(turns):.2f} bit times"
          f" (allowed 2..6.5); contention={len(b.pads.contention)}" if turns else f"nominal: {len(res)-len(bad)}/{len(res)} no acks")
    for r in bad[:3]:
        print("   BAD sent", r["sent"].hex(), "got", r["got"].hex(), "crcflag", r["crcflag"], "want", r["want"], "acks", [(a["bytes"].hex(), a["se0_clocks"], a["grid_err"]) for a in r["acks"]], "turn", r["turn"])
    if bad:
        print("   pcs", [pc(b, e) for e in range(3)], "regs0", regs(b, 0), "flags", bin(flags(b)))
    for tb, jit, sk in ((22 * 0.985, 0, 0), (22 * 1.015, 0, 0), (22 * 0.985, 2, 1), (22 * 1.015, 2, -1), (22.0, 3, 2),
                        (22 * 0.97, 1, 0), (22 * 1.03, 1, 0), (22 * 0.95, 0, 0), (22 * 1.05, 0, 0), (22 * 0.92, 0, 0), (22 * 1.08, 0, 0)):
        pk = mk(random.Random(11), 40)
        res, b, mon = run(pk, tbit=tb, jitter=jit, skew=sk, ack=False)
        bad = judge(res, ack=False)
        print(f"  sender bit time {tb:6.2f} clocks ({(22/tb-1)*100:+5.1f}% rate), jitter +-{jit}, D+/D- skew {sk:+d}: {len(res)-len(bad)}/{len(res)} packets right")
    for pe in (128, 176, 256, 400):
        pk = [(data_pkt(0xC3, bytes(range(1, 9))), True)] * 6
        res, b, mon = run(pk, ack=False, pop_every=pe)
        bad = judge(res, ack=False)
        print(f"  host pops one byte per {pe} clocks, 11-byte DATA0 packets: {len(res)-len(bad)}/{len(res)} complete")
