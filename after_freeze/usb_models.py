"""Independent low-speed USB line models (bit layer).  Nothing here uses the chip model.
Low speed: idle J = D- high, D+ low;  K = D+ high, D- low;  SE0 = both low.
Packet: SYNC (KJKJKJKK), NRZI data LSB first with a 0 stuffed after six 1s, EOP = 2 bits SE0 + J."""
import random

def crc5(v, nbits=11):
    crc = 0x1F
    for i in range(nbits):
        b = v >> i & 1
        fb = (crc & 1) ^ b
        crc >>= 1
        if fb: crc ^= 0x14
    return crc ^ 0x1F

def crc16(data):
    crc = 0xFFFF
    for byte in data:
        for i in range(8):
            fb = (crc ^ (byte >> i)) & 1
            crc >>= 1
            if fb: crc ^= 0xA001
    return crc ^ 0xFFFF

def token(pid, addr, endp):
    v = addr | endp << 7
    v |= crc5(v) << 11
    return bytes([pid, v & 0xFF, v >> 8])

def data_pkt(pid, payload):
    c = crc16(payload)
    return bytes([pid]) + bytes(payload) + bytes([c & 0xFF, c >> 8])

def stuff(bits):
    out, ones = [], 0
    for b in bits:
        out.append(b)
        ones = ones + 1 if b else 0
        if ones == 6:
            out.append(0); ones = 0
    return out

def packet_bits(pkt_bytes):
    bits = [0, 0, 0, 0, 0, 0, 0, 1]
    for byte in pkt_bytes:
        bits += [byte >> i & 1 for i in range(8)]
    return bits

def line_states(pkt_bytes, bad_stuff_at=None):
    """list of symbols 'J','K','0' (SE0), one per bit period, for a whole packet."""
    bits = stuff(packet_bits(pkt_bytes))
    out, cur = [], "J"
    for b in bits:
        if not b:
            cur = "K" if cur == "J" else "J"
        out.append(cur)
    return out + ["0", "0", "J"]

LEV = {"J": (1, 0), "K": (0, 1), "0": (0, 0)}      # (D-, D+)

class UsbDrv:
    """Drives packets onto D-/D+ from outside the chip (a host or a hub port).
    tbit = bit period in chip clocks (float: 22.0 nominal; 22*(1+-0.015) = spec limits),
    jitter = max +- clocks of random displacement of every transition,
    skew = clocks by which D+ lags (positive) or leads (negative) D- on every transition."""
    def __init__(s, dm, dp, tbit=22.0, jitter=0.0, skew=0, seed=1):
        s.dm, s.dp, s.tbit, s.jitter, s.skew = dm, dp, tbit, jitter, skew
        s.rng = random.Random(seed)
        s.ev = []                  # (cycle, kind, value): kind 'm'/'p' level change, 'r' release
        s.t = 0
        s.driving = False
        s.idle = True
        s.sop = s.eop_end = None   # cycle numbers of the last packet's first edge and SE0->J edge

    def send(s, pkt_bytes, at=None, states=None):
        t0 = float(s.t + 2 if at is None else at)
        st = states or line_states(pkt_bytes)
        prev = "J"
        s.ev.append((int(t0) - 1, "d", None))           # start driving J just before the packet
        for i, sym in enumerate(st):
            if sym != prev:
                t = t0 + i * s.tbit + s.rng.uniform(-s.jitter, s.jitter)
                tm, tp = (t, t + s.skew) if s.skew >= 0 else (t - s.skew, t)
                (m0, p0), (m1, p1) = LEV[prev], LEV[sym]
                if m0 != m1: s.ev.append((int(round(tm)), "m", m1))
                if p0 != p1: s.ev.append((int(round(tp)), "p", p1))
                if i == 0: s.sop = int(round(t))
                if prev == "0": s.eop_end = int(round(t))
            prev = sym
        tend = t0 + len(st) * s.tbit
        s.ev.append((int(round(tend)), "r", None))
        s.ev.sort(key=lambda e: e[0])
        s.idle = False
        return tend

    def step(s, p):
        while s.ev and s.ev[0][0] <= s.t:
            _, kind, v = s.ev.pop(0)
            if kind == "d":
                p.put(s.dm, 1); p.put(s.dp, 0); s.driving = True
            elif kind == "m": p.put(s.dm, v)
            elif kind == "p": p.put(s.dp, v)
            else:
                p.release(s.dm); p.release(s.dp); s.driving = False
                s.idle = not s.ev
        s.t += 1

class UsbMon:
    """Decodes what the chip transmits.  Records every packet as dict(bytes, sop, eop_end,
    se0_len, grid_err, stuff_err, ...).  Timing is judged against `div` clocks per bit:
    every transition must sit exactly on the grid that starts at the packet's first edge."""
    def __init__(s, dm, dp, div=22, only_when_chip_drives=True):
        s.dm, s.dp, s.div = dm, dp, div
        s.only = only_when_chip_drives
        s.t = 0
        s.prev = "J"
        s.packets = []
        s.cur = None
        s.glitches = 0

    def step(s, p):
        m, pl = p.get(s.dm), p.get(s.dp)
        sym = "J" if (m, pl) == (1, 0) else "K" if (m, pl) == (0, 1) else "0" if (m, pl) == (0, 0) else "1"
        drv = p.chip_drives(s.dm) and p.chip_drives(s.dp) if hasattr(p, "chip_drives") else True
        if s.cur is None:
            if drv and sym == "K" and s.prev == "J":
                s.cur = dict(sop=s.t, edges=[(s.t, "K")], released=None)
        else:
            if sym != s.prev:
                s.cur["edges"].append((s.t, sym))
            if not drv and s.cur["released"] is None:
                s.cur["released"] = s.t
                s._finish()
        if sym == "1": s.glitches += 1
        s.prev = sym
        s.t += 1

    def _finish(s):
        c, div = s.cur, s.div
        s.cur = None
        ed = c["edges"]
        t0 = ed[0][0]
        grid_err = max(abs((t - t0) % div) if (t - t0) % div <= div // 2 else div - (t - t0) % div for t, _ in ed)
        # run lengths -> NRZI bits
        bits, i = [], 0
        syms = []
        for (t, sym), (t2, _) in zip(ed, ed[1:] + [(c["released"], None)]):
            n = int(round((t2 - t) / div))
            syms += [sym] * n
        # split at SE0
        if "0" in syms:
            k = syms.index("0")
            body, tail = syms[:k], syms[k:]
        else:
            body, tail = syms, []
        prev = "J"
        for sym in body:
            bits.append(1 if sym == prev else 0)
            prev = sym
        # unstuff
        out, ones, stuff_err, j = [], 0, 0, 0
        while j < len(bits):
            b = bits[j]
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                j += 1
                if j >= len(bits) or bits[j] != 0: stuff_err += 1
                ones = 0
            j += 1
        sync_ok = out[:8] == [0, 0, 0, 0, 0, 0, 0, 1]
        payload_bits = out[8:]
        nbytes = len(payload_bits) // 8
        by = bytes(sum(payload_bits[8 * n + i] << i for i in range(8)) for n in range(nbytes))
        se0 = tail.count("0")
        c.update(bytes=by, extra_bits=len(payload_bits) % 8, sync_ok=sync_ok, stuff_err=stuff_err,
                 grid_err=grid_err, se0_len=se0, tail=tail, nbits_line=len(body))
        # EOP timing in clocks
        se0_edges = [t for t, sym in ed if sym == "0"]
        j_after = [t for (t, sym), (tp, sp) in zip(ed[1:], ed[:-1]) if sp == "0" and sym == "J"]
        c["se0_clocks"] = (j_after[0] - se0_edges[0]) if se0_edges and j_after else None
        c["eop_end"] = j_after[0] if j_after else None
        c["j_after_clocks"] = (c["released"] - j_after[0]) if j_after else None
        s.packets.append(c)
