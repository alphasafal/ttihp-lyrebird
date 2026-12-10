"""CAN transmitter against an independent node model (receiver with ACK, optional competitor)."""
import random, subprocess, sys
from bench2 import *
PIN = ("uio", 3)
def frame_bits(ident, data):
    bits = [0] + [(ident >> i) & 1 for i in range(10, -1, -1)] + [0, 0, 0] + [(len(data) >> i) & 1 for i in range(3, -1, -1)]
    for byte in data: bits += [(byte >> i) & 1 for i in range(7, -1, -1)]
    return bits
def crc15(bits):
    crc = 0
    for b in bits:
        nxt = b ^ (crc >> 14 & 1); crc = (crc << 1) & 0x7FFF
        if nxt: crc ^= 0x4599
    return crc
def stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        if b == last: run += 1
        else: run, last = 1, b
        if run == 5: out.append(1 - b); last, run = 1 - b, 1
    return out
def wire(ident, data):
    body = frame_bits(ident, data); c = crc15(body)
    return stuff(body + [(c >> i) & 1 for i in range(14, -1, -1)])
def host_bytes(ident, data):
    bits = frame_bits(ident, data)
    out = [bits[0] | bits[1] << 1 | bits[2] << 2 | 8]
    rest = bits[3:]
    return out + [sum(rest[i + j] << j for j in range(8)) for i in range(0, len(rest), 8)]
num = lambda bits: int("".join(map(str, bits)), 2)

class CanNode:
    def __init__(s, pin, div, sample=0.7, ack=True):
        s.pin, s.div, s.sp, s.ack = pin, div, int(div * sample), ack
        s.t, s.prev, s.state, s.frames, s.tx, s.tx_result, s.idle = 0, 1, "idle", [], None, None, 0
    def want_tx(s, ident, data):
        s.tx, s.tx_result = wire(ident, data) + [1] * 10, None
    def step(s, p):
        v = p.get(s.pin)
        if s.state == "idle" and s.prev == 1 and v == 0:
            s.t0, s.bits, s.run, s.last, s.stuff_next, s.pend = s.t, [], 0, None, False, False
            s.phase, s.dlc, s.err, s.ack_at, s.crc_ok, s.acked = "body", None, None, None, None, False
            s.txing, s.state = s.tx is not None, "frame"
        if s.state == "frame":
            if not s.txing and s.prev == 1 and v == 0:
                ph = (s.t - s.t0) % s.div
                if 0 < ph <= s.div // 4: s.t0 += ph
                elif ph >= s.div - s.div // 4: s.t0 -= s.div - ph
            ph, k = (s.t - s.t0) % s.div, (s.t - s.t0) // s.div
            if ph == 0:
                if s.txing:
                    if k < len(s.tx):
                        if s.tx[k]: p.release(s.pin)
                        else: p.put(s.pin, 0)
                    else:
                        p.release(s.pin); s.txing, s.tx_result, s.tx = False, "sent", None
                elif s.ack_at == k: p.put(s.pin, 0)
                elif s.ack_at is not None and k == s.ack_at + 1: p.release(s.pin)
            if ph == s.sp:
                if s.txing and k < len(s.tx) - 12 and s.tx[k] == 1 and v == 0:
                    s.txing, s.tx_result, s.tx = False, "lost", None; p.release(s.pin)
                s.bit(v, k)
        elif s.state == "wait_idle":
            s.idle = s.idle + 1 if v else 0
            if s.idle >= 7 * s.div: s.state = "idle"
        s.prev = v; s.t += 1
    def bit(s, v, k):
        if s.phase == "body":
            if s.stuff_next:
                if v == s.last: s.err = "stuff"; s.end(); return
                s.last, s.run, s.stuff_next = v, 1, False
                if s.pend: s.phase = "crcdel"
                return
            s.bits.append(v)
            if v == s.last: s.run += 1
            else: s.last, s.run = v, 1
            if s.run == 5: s.stuff_next = True
            n = len(s.bits)
            if n == 19: s.dlc = min(8, num(s.bits[15:19])); s.total = 19 + 8 * s.dlc + 15
            if s.dlc is not None and n == s.total:
                if s.stuff_next: s.pend = True
                else: s.phase = "crcdel"
        elif s.phase == "crcdel":
            s.crc_ok = crc15(s.bits[:-15]) == num(s.bits[-15:]) and v == 1
            if s.crc_ok and s.ack and not s.txing: s.ack_at = k + 1
            s.phase = "ack"
        elif s.phase == "ack": s.acked, s.phase = v == 0, "ackdel"
        elif s.phase == "ackdel":
            s.frames.append(dict(id=num(s.bits[1:12]), data=bytes(num(s.bits[19 + 8 * i:27 + 8 * i]) for i in range(s.dlc)),
                                 crc_ok=s.crc_ok, acked=s.acked, err=None))
            s.end()
    def end(s):
        if s.err: s.frames.append(dict(id=None, data=b"", crc_ok=False, acked=False, err=s.err))
        s.state, s.idle = "wait_idle", 0

IMG, LAB = assemble(open("can_tx.s").read())
def run(frames, div=66, ack=True, competitor=None):
    node = CanNode(PIN, div, ack=ack)
    b = Bench2(node, od_mask=1 << 3); b.load(IMG)
    setup(b, 0, 0, div // 3 - 1, ins=(UIO(3), 0, 0, 0), od=1, oinit=1, pins={11: 0})
    b.tick(50); out = []
    for ident, data in frames:
        pend, status, nf = host_bytes(ident, data), None, len(node.frames)
        if competitor: node.want_tx(*competitor)
        for i in range(div * 220):
            if pend and (b.chip.peek(R_FSTAT) & 7) < 4: b.push(0, pend.pop(0))
            else: b.tick()
            v = b.pop(0)
            if v is not None: status = v; break
        b.tick(div * (110 if competitor else 14))
        out.append((status, node.frames[nf:], node.tx_result))
    return out, b, node

if __name__ == "__main__":
    # the mirrored-CRC trick, checked without the chip: lfsr with 0x4CD1 = bit-reversed CRC-15
    bits = frame_bits(0x2A5, b"\x12\x34\xff"); r = 0
    for bt in bits:
        fb = (r & 1) ^ bt; r >>= 1
        if fb: r ^= 0x4CD1
    assert num([(r >> i) & 1 for i in range(15)]) == crc15(bits)
    print(subprocess.run([sys.executable, "../tools/lyre-as", "can_tx.s"], capture_output=True, text=True).stdout.strip().splitlines()[-2:])
    rng = random.Random(9)
    fr = [(0x000, b""), (0x7FF, b"\xff"), (0x123, b"\x00"), (0x555, b"\xaa"), (0x400, b"\x00" * 8), (0x3FF, b"\xff" * 8), (0x2A5, bytes(range(1, 9)))]
    fr += [(rng.randrange(0x7F0), bytes(rng.choice([0, 0xFF, rng.randrange(256)]) for _ in range(rng.choice([0, 1, 2, 8])))) for _ in range(25)]
    for div in (66, 264, 63, 60, 57, 33):
        out, b, node = run(fr if div == 66 else fr[:10], div=div)
        good = sum(1 for (st, f, _), (i, d) in zip(out, fr) if st == 0 and len(f) == 1 and f[0]["id"] == i and f[0]["data"] == d and f[0]["crc_ok"] and f[0]["acked"])
        print(f"CAN TX {33000/div:6.1f} kbit/s ({div} clocks/bit, PERIOD {div//3-1}): {good}/{len(out)} frames received with good CRC and ACKed; LATE={late(b,0)}")
        if good != len(out):
            bad = [(o, x) for o, x in zip(out, fr) if not (o[0] == 0 and len(o[1]) == 1 and o[1][0]["id"] == x[0] and o[1][0]["data"] == x[1])][:2]
            for o, x in bad: print("    sent", hex(x[0]), x[1].hex(), "-> status", o[0], "bus", [(f["id"] and hex(f["id"]), f["data"].hex(), f["crc_ok"], f["acked"], f["err"]) for f in o[1]])
    out, b, node = run([(0x123, b"\x55")], ack=False)
    print("no receiver ACK: status", out[0][0], "(expect 1)", "PASS" if out[0][0] == 1 else "FAIL")
    out, b, node = run([(0x555, b"\x99")], competitor=(0x554, b"\x11\x22"))
    st, f, txr = out[0]
    print("arbitration against a lower ID (0x554 beats 0x555): chip status", st, "(expect 2); competitor", txr, "; bus frame",
          [(hex(x["id"]), x["data"].hex(), x["crc_ok"]) for x in f if x["id"] is not None], "PASS" if st == 2 and f and f[0]["id"] == 0x554 and f[0]["data"] == b"\x11\x22" and f[0]["crc_ok"] else "FAIL")
    out, b, node = run([(0x123, b"\x77")], competitor=(0x323, b"\x11"))
    st, f, txr = out[0]
    print("arbitration against a higher ID (0x123 beats 0x323): chip status", st, "(expect 0); competitor", txr, "; bus frame",
          [(hex(x["id"]), x["data"].hex(), x["crc_ok"], x["acked"]) for x in f if x["id"] is not None], "PASS" if st == 0 and txr == "lost" and f and f[0]["id"] == 0x123 and f[0]["acked"] else "FAIL")
