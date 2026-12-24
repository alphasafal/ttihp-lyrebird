"""A low-speed USB host for testing fw/usb_*.s. It follows the USB 2.0 specification (chapters
7, 8 and 9: the signalling, the packets and transactions, the enumeration requests) and knows
nothing about the chip: it drives and watches two lines, D- and D+.

  UsbPort   the wire level: sends packets as NRZI with bit stuffing and an end-of-packet,
            decodes whatever the device drives, and measures its timing
  UsbHost   transactions, control transfers and the enumeration a host performs

Time is counted in clocks of the simulation; `tbit` is the host's bit time in clocks
(26.67 at 40 MHz), `dev_tbit` the bit time the device is expected to transmit with.
"""
PID = dict(OUT=0xE1, IN=0x69, SETUP=0x2D, DATA0=0xC3, DATA1=0x4B, ACK=0xD2, NAK=0x5A, STALL=0x1E)
NAME = {v: k for k, v in PID.items()}
J, K, SE0, SE1 = "J", "K", "0", "1"
LEVEL = {J: (1, 0), K: (0, 1), SE0: (0, 0)}             # (D-, D+) at low speed


def crc5(v, n=11):
    c = 0x1F
    for i in range(n):
        c = (c >> 1) ^ (0x14 if (c ^ v >> i) & 1 else 0)
    return ~c & 0x1F


def crc16(data):
    c = 0xFFFF
    for b in data:
        for i in range(8):
            c = (c >> 1) ^ (0xA001 if (c ^ b >> i) & 1 else 0)
    return ~c & 0xFFFF


def token(pid, addr, ep):
    w = addr | ep << 7
    w |= crc5(w) << 11
    return bytes([PID[pid], w & 255, w >> 8])


def data(pid, payload=b""):
    c = crc16(payload)
    return bytes([PID[pid]]) + bytes(payload) + bytes([c & 255, c >> 8])


def line_bits(packet):
    """SYNC and the packet as the bits NRZI encodes (0 = change of state), stuffing included."""
    out, ones = [], 0
    for byte in bytes([0x80]) + bytes(packet):
        for i in range(8):
            b = byte >> i & 1
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                out.append(0)
                ones = 0
    return out


class Packet:
    """A packet the device sent, as the port decoded it."""
    def __init__(s):
        s.pid = s.name = None
        s.payload, s.raw, s.problems = b"", b"", []
        s.sop = s.eop = s.end = None        # clocks: first K, start of SE0, the device lets go
        s.crc_ok = True
        s.grid = 0.0                        # worst distance of an edge from the ideal bit grid, clocks

    def __repr__(s):
        return f"<{s.name or 'bad'} {s.payload.hex()}{' ' + '; '.join(s.problems) if s.problems else ''}>"


class UsbPort:
    """The host's port and its view of the bus. A model for Bench / the RTL test bench: step(p)
    once per clock. `dm`, `dp`: the two pins. The pads must be BusPads with D- pulled up and D+
    pulled down (the resistors of a low-speed device and of the host).

    The two lines need not move together. `skew`: every edge of D+ comes this many clocks
    after the edge of D- it belongs to (negative: before), as with two paths of unequal
    delay. `late_rise`: every rising edge, on either line, comes this many clocks late
    (negative: every falling edge), as with slow edges and a receiver threshold that is not
    in the middle: between two states both lines are then low, or both high, for that long."""
    def __init__(s, dm, dp, tbit=80 / 3, dev_tbit=80 / 3, jitter=0.0, seed=1, skew=0, late_rise=0):
        import random
        s.dm, s.dp, s.tbit, s.dev_tbit, s.jitter = dm, dp, tbit, dev_tbit, jitter
        s.skew, s.late_rise = skew, late_rise
        s.lines, s.level = [], {}   # changes of one line still to come: [clock, pin, level]; the level last asked of a pin
        s.rnd = random.Random(seed)
        s.t = 0
        s.plan = []                 # (clock, state or None = let go), in order
        s.host_eop = None           # clock at which the host's last SE0 ended
        s.trace = []                # what the device drives: (clock, state), one entry per change
        s.cur = None
        s.packets, s.errors = [], []

    # ---- sending
    def busy(s):
        return bool(s.plan or s.lines)

    def _edges(s, states, t0=None):
        """states: list of (state, bit times). Appends to the plan, starting at t0 or now + 2."""
        t = float(max(s.t + 2, s.plan[-1][0] if s.plan else 0) if t0 is None else t0)
        for st, n in states:
            j = s.rnd.uniform(-s.jitter, s.jitter) if st in (J, K) else 0
            s.plan.append((round(t + j), st))
            t += n * s.tbit
        return t

    def send(s, packet, se0_bits=2.0):
        """A whole packet: SYNC, the bytes, end-of-packet. The host lets go one bit time after."""
        runs, st = [], J
        for b in line_bits(packet):
            if b == 0:
                st = K if st == J else J
                runs.append([st, 1])
            elif runs:
                runs[-1][1] += 1
            else:
                runs.append([st, 1])
        t = s._edges([(J, 1)] + [tuple(r) for r in runs] + [(SE0, se0_bits)])
        s.plan += [(round(t), J), (round(t + s.tbit), None)]
        s.host_eop = round(t)

    def keepalive(s):
        t = s._edges([(SE0, 2)])
        s.plan += [(round(t), J), (round(t + s.tbit), None)]
        s.host_eop = round(t)

    def reset(s, clocks):
        t0 = max(s.t + 2, s.plan[-1][0] if s.plan else 0)
        s.plan += [(t0, SE0), (t0 + clocks, None)]
        s.host_eop = t0 + clocks

    # ---- every clock
    def step(s, p):
        while s.plan and s.plan[0][0] <= s.t:
            st = s.plan.pop(0)[1]
            for pin, v, d in ((s.dm, None if st is None else LEVEL[st][0], max(0, -s.skew)),
                              (s.dp, None if st is None else LEVEL[st][1], max(0, s.skew))):
                was = s.level.get(pin)
                if v is not None and v != (was if was is not None else pin == s.dm):   # an edge (a released line rests at J)
                    d += max(0, s.late_rise) if v else max(0, -s.late_rise)
                s.level[pin] = v
                s.lines.append([s.t + (0 if v is None else d), pin, v])
        for x in [x for x in s.lines if x[0] <= s.t]:
            s.lines.remove(x)
            p.release(x[1]) if x[2] is None else p.put(x[1], x[2])
        a, b = p.driven(s.dm), p.driven(s.dp)
        if a != b:
            s.errors.append((s.t, "the device drives only one of the two lines"))
        if (a or b) and p.drv_en & (1 << s.dm[1] | 1 << s.dp[1]):
            s.errors.append((s.t, "host and device drive the bus at the same time"))
        st = None
        if a and b:
            st = {(1, 0): J, (0, 1): K, (0, 0): SE0, (1, 1): SE1}[(p.out(s.dm), p.out(s.dp))]
        if st != s.cur:
            s.trace.append((s.t, st))
            if st is None:
                s._decode()
            s.cur = st
        s.t += 1

    def _decode(s):
        """The device has let go of the bus: turn what it drove into a Packet."""
        tr, s.trace = s.trace, []
        pk = Packet()
        s.packets.append(pk)
        pk.end = tr[-1][0]
        runs = [(st, t, tr[i + 1][0] - t) for i, (st, t) in enumerate((x[1], x[0]) for x in tr[:-1])]
        if any(st == SE1 for st, _, _ in runs):
            pk.problems.append("both lines high")
        while runs and runs[0][0] == J:                      # it may hold J before the SYNC
            runs.pop(0)
        if not runs or runs[0][0] != K:
            pk.problems.append("no start of packet")
            return
        pk.sop = runs[0][1]
        body = []
        while runs and runs[0][0] in (J, K):
            body.append(runs.pop(0))
        if len(runs) != 2 or runs[0][0] != SE0 or runs[1][0] != J:
            pk.problems.append("no proper end of packet (SE0, then J)")
            return
        pk.eop = runs[0][1]
        se0, idle = runs[0][2] / s.dev_tbit, runs[1][2] / s.dev_tbit
        if not 1.8 <= se0 <= 2.2:                            # 1.25 to 2.25 us at the source, allowing our tolerance
            pk.problems.append(f"SE0 lasts {se0:.2f} bit times")
        if idle > 1.3:
            pk.problems.append(f"J is driven for {idle:.2f} bit times after SE0")
        bits = []
        for st, t, d in body:
            n = round(d / s.dev_tbit)
            if n < 1 or n > 7:
                pk.problems.append(f"a state lasts {d} clocks")
                n = max(1, min(n, 7))
            pk.grid = max(pk.grid, abs(t - pk.sop - len(bits) * s.dev_tbit))
            bits += [0] + [1] * (n - 1)
        pk.grid = max(pk.grid, abs(pk.eop - pk.sop - len(bits) * s.dev_tbit))
        out, ones = [], 0
        for b in bits:                                       # take the stuffed bits out again
            if ones == 6:
                if b:
                    pk.problems.append("seven ones in a row")
                ones = 0
                continue
            out.append(b)
            ones = ones + 1 if b else 0
        if out[:8] != [0] * 7 + [1]:
            pk.problems.append("SYNC wrong")
        out = out[8:]
        if len(out) % 8 or len(out) < 8:
            pk.problems.append(f"{len(out)} bits after SYNC")
        pk.raw = bytes(sum(b << i for i, b in enumerate(out[k:k + 8])) for k in range(0, len(out) - 7, 8))
        if not pk.raw:
            return
        pk.pid, pk.name = pk.raw[0], NAME.get(pk.raw[0])
        if pk.name is None:
            pk.problems.append(f"PID {pk.raw[0]:#04x}")
        elif pk.name.startswith("DATA"):
            if len(pk.raw) < 3:
                pk.problems.append("data packet without CRC")
                pk.crc_ok = False
            else:
                pk.payload = pk.raw[1:-2]
                pk.crc_ok = crc16(pk.payload) == pk.raw[-2] | pk.raw[-1] << 8
                if not pk.crc_ok:
                    pk.problems.append("CRC16 wrong")
        elif len(pk.raw) != 1:
            pk.problems.append("handshake with extra bytes")


class Stall(Exception):
    pass


class UsbHost:
    """Transactions and transfers on top of a UsbPort. `tick(n)` advances the simulation.

    Checks made on every answer of the device: it starts 2 to 7.5 bit times after the end of
    the host's packet; it is well formed (SYNC, PID, stuffing, CRC16, SE0 for two bit times);
    every edge is within `grid_limit` clocks of the bit grid. The results are in `turnaround`
    (bit times, one per answer) and `log` (text, one line per transaction)."""
    def __init__(s, port, tick, grid_limit=1.01, keepalives=True):
        s.p, s.tick, s.grid_limit, s.keepalives = port, tick, grid_limit, keepalives
        s.addr, s.turnaround, s.log, s.naks = 0, [], [], 0
        s.frame = port.t

    # ---- packets
    def _idle(s, bits):
        s.tick(round(bits * s.p.tbit))

    def _begin(s):
        """Before a transaction: a low-speed port sees a keep-alive (an end-of-packet with no
        packet) every millisecond. Here one comes every 1500 clocks or so, to have many."""
        if s.keepalives and s.p.t - s.frame > 1500:
            s.frame = s.p.t
            s.p.keepalive()
            s._wait_sent()
            s._idle(3)

    def _wait_sent(s):
        while s.p.busy():
            s.tick(max(1, s.p.plan[-1][0] - s.p.t + 1))

    def _send(s, packet):
        s.p.send(packet)
        s._wait_sent()

    def _answer(s, what, timeout=18):
        """The device's packet after ours, or None when it stays silent for 18 bit times."""
        n = len(s.p.packets)
        t0 = s.p.host_eop
        while len(s.p.packets) == n:
            if s.p.t - t0 > timeout * s.p.tbit and s.p.cur is None:
                s.log.append(f"{what}: no answer")
                return None
            s.tick(4)
        pk = s.p.packets[-1]
        assert not pk.problems, (what, pk)
        assert not s.p.errors, s.p.errors
        ta = (pk.sop - t0) / s.p.tbit
        s.turnaround.append(ta)
        assert 2.0 <= ta <= 7.5, f"{what}: the device answered after {ta:.2f} bit times"
        assert pk.grid <= s.grid_limit, f"{what}: an edge is {pk.grid:.2f} clocks off the bit grid"
        s.log.append(f"{what}: {pk.name} {pk.payload.hex()} after {ta:.2f} bit times")
        return pk

    def _gap(s):
        s._idle(3)                                           # the host waits at least 2 bit times too

    # ---- transactions
    def setup(s, addr, request, corrupt=False):
        s._begin()
        s._send(token("SETUP", addr, 0))
        s._idle(3)
        d = data("DATA0", request)
        if corrupt:
            d = d[:-1] + bytes([d[-1] ^ 0x40])
        s._send(d)
        pk = s._answer("SETUP")
        s._gap()
        return pk

    def in_(s, addr, ep, ack=True):
        """An IN transaction: the Packet (data, NAK or STALL), or None when nobody answers."""
        s._begin()
        s._send(token("IN", addr, ep))
        pk = s._answer(f"IN {addr}.{ep}")
        if pk is not None and pk.name.startswith("DATA") and pk.crc_ok and ack:
            s._gap()
            s._send(bytes([PID["ACK"]]))
        s._gap()
        return pk

    def other(s, addr, payload=b"\x01\x02\x03", pid="DATA0", ack=True):
        """An IN transaction with another low-speed device on the same hub, which this model
        plays as well: the token, that device's data packet, the host's ACK. The device under
        test sees all three and has to keep quiet."""
        n = len(s.p.packets)
        s._begin()
        s._send(token("IN", addr, 1))
        s._idle(3)
        s._send(data(pid, payload))
        if ack:
            s._gap()
            s._send(bytes([PID["ACK"]]))
        s._gap()
        s._idle(18)
        assert len(s.p.packets) == n and not s.p.errors, "the device spoke during another device's transaction"

    def out(s, addr, ep, pid, payload=b""):
        s._begin()
        s._send(token("OUT", addr, ep))
        s._idle(3)
        s._send(data(pid, payload))
        pk = s._answer(f"OUT {addr}.{ep}")
        s._gap()
        return pk

    # ---- control transfers (chapter 8.5.3 and 9.3)
    def _in_data(s, addr, ep, want, tries=40):
        """IN transactions until one brings the data packet with the toggle we expect."""
        for _ in range(tries):
            pk = s.in_(addr, ep)
            assert pk is not None, "the device does not answer IN"
            if pk.name == "NAK":
                s.naks += 1
                s._idle(20)
                continue
            if pk.name == "STALL":
                raise Stall()
            if pk.name == want:
                return pk
            # the other toggle: a repeat of a packet whose ACK the device did not get; drop it
        raise AssertionError("the device keeps saying NAK")

    def control_in(s, addr, bm, req, value, index, length, maxpacket=8):
        rq = bytes([bm, req, value & 255, value >> 8, index & 255, index >> 8, length & 255, length >> 8])
        pk = s.setup(addr, rq)
        assert pk is not None and pk.name == "ACK", f"SETUP not acknowledged: {pk}"
        got, want = b"", "DATA1"
        while len(got) < length:
            pk = s._in_data(addr, 0, want)
            got += pk.payload
            want = "DATA0" if want == "DATA1" else "DATA1"
            if len(pk.payload) < maxpacket:
                break
        assert len(got) <= length, "the device sent more than was asked for"
        pk = s.out(addr, 0, "DATA1")                         # status stage: an empty packet from us
        assert pk is not None and pk.name == "ACK", f"status stage: {pk}"
        return got

    def control_out(s, addr, bm, req, value=0, index=0, payload=b""):
        n = len(payload)
        pk = s.setup(addr, bytes([bm, req, value & 255, value >> 8, index & 255, index >> 8, n & 255, n >> 8]))
        assert pk is not None and pk.name == "ACK", f"SETUP not acknowledged: {pk}"
        if payload:
            pk = s.out(addr, 0, "DATA1", payload)
            assert pk is not None and pk.name == "ACK", f"data stage: {pk}"
        pk = s._in_data(addr, 0, "DATA1")                    # status stage: an empty packet from the device
        assert pk.payload == b"", f"status stage carries data: {pk}"

    # ---- what a host does with a new device (chapter 9.1.2, in the order Linux and Windows use)
    def get_descriptor(s, kind, index=0, length=64, bm=0x80, windex=0):
        return s.control_in(s.addr, bm, 6, kind << 8 | index, windex, length)

    def enumerate(s, new_addr=5, reset_clocks=600, recovery=2000):
        """Reset, read the device descriptor, give the device an address, read everything,
        select the configuration. Returns the descriptors as a dict of bytes."""
        d = {}
        s.p.reset(reset_clocks)
        s.tick(reset_clocks + recovery)
        s.addr = 0
        d["device8"] = s.get_descriptor(1, length=64)        # a host first asks for 64 and takes what comes
        s.p.reset(reset_clocks)                              # ... and resets the port again
        s.tick(reset_clocks + recovery)
        s.control_out(0, 0x00, 5, new_addr)                  # SET_ADDRESS
        s.tick(recovery)                                     # 2 ms for the device to settle
        s.addr = new_addr
        d["device"] = s.get_descriptor(1, length=18)
        d["config9"] = s.get_descriptor(2, length=9)
        total = d["config9"][2] | d["config9"][3] << 8
        d["config"] = s.get_descriptor(2, length=total)
        d["config255"] = s.get_descriptor(2, length=255)     # Windows asks for 255
        if d["device"][14] or d["device"][15]:
            d["langs"] = s.get_descriptor(3, 0, length=255)
            lang = d["langs"][2] | d["langs"][3] << 8
            for name, idx in (("manufacturer", d["device"][14]), ("product", d["device"][15])):
                if idx:
                    d[name] = s.get_descriptor(3, idx, length=255, windex=lang)
        s.control_out(s.addr, 0x00, 9, d["config"][5])       # SET_CONFIGURATION
        return d

    def hid_setup(s, config, interface=0):
        """What a HID driver does next: SET_IDLE, then the report descriptor."""
        s.control_out(s.addr, 0x21, 0x0A, 0, interface)
        i = 0
        while i < len(config) and config[i + 1] != 0x21:
            i += config[i]
        n = config[i + 7] | config[i + 8] << 8
        return s.control_in(s.addr, 0x81, 6, 0x2200, interface, n)
