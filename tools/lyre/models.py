"""The world outside the chip: independent, clock-stepped models of the devices it talks to.

None of this code shares anything with the chip model or the RTL, so a protocol test that
passes here is evidence about the firmware, not a tautology. Every model has step(pads), called
once per clock, so the same models drive the golden model (Bench below) and the RTL (cocotb).
A pin is ("ui"|"uo"|"uio", index).
"""
from .isa import SP_PROG, SP_REG, R_FIFO, AW
from .sim import Chip

class Pads:
    def __init__(s):
        s.ui, s.ext = 0x09, 0xFF        # ui[0] host CSn and ui[3] UART RX idle high
        s.uo, s.uio, s.cycle = 0, 0xFF, 0
        s._o = s._oe = 0

    def update(s, uo, uio_out, uio_oe):
        s.uo, s._o, s._oe = uo, uio_out, uio_oe
        s.uio = s.uio_in()
        s.cycle += 1

    def uio_in(s):
        """Each uio line is wired-AND: the chip (when driving) and the outside world can both
        pull it low; released lines read high (pull-up)."""
        return (s._o | ~s._oe) & s.ext & 0xFF

    def get(s, pin):
        return getattr(s, pin[0]) >> pin[1] & 1

    def put(s, pin, v):
        name = "ui" if pin[0] == "ui" else "ext"
        setattr(s, name, getattr(s, name) & ~(1 << pin[1]) | (v & 1) << pin[1])

    def driven(s, pin):
        """Whether the chip drives the pin right now (a uio pin can be released)."""
        return pin[0] != "uio" or bool(s._oe >> pin[1] & 1)

    def out(s, pin):
        """The level the chip puts on the pin, whatever else pulls on the line."""
        return s._o >> pin[1] & 1 if pin[0] == "uio" else s.get(pin)


class BusPads(Pads):
    """Pads whose uio lines behave like a real bus: while the chip drives a line it wins;
    otherwise an outside driver, if one is switched on; otherwise the line's pull resistor
    (`pull`, one bit per uio line). `clash` lists (clock, pin) where the chip and an outside
    driver were both on with different levels. Plain Pads are wired-AND, which suits
    open-drain buses; this suits push-pull ones such as USB."""
    def __init__(s, pull=0xFF):
        s.pull, s.drv_en, s.drv_v, s.clash = pull, 0, 0, []
        super().__init__()

    def resolved(s):
        return ((s._o & s._oe) | (s.drv_v & s.drv_en & ~s._oe) | (s.pull & ~s._oe & ~s.drv_en)) & 0xFF

    def uio_in(s):
        return s.resolved()

    @property
    def ext(s):                 # what the test bench has to apply so that the RTL sees the same
        return (s.resolved() | s._oe) & 0xFF     # levels: uio_in = (uio_out | ~uio_oe) & ext

    @ext.setter
    def ext(s, v):
        pass

    def update(s, uo, uio_out, uio_oe):
        both = uio_oe & s.drv_en & (uio_out ^ s.drv_v)
        s.clash += [(s.cycle, k) for k in range(8) if both >> k & 1]
        super().update(uo, uio_out, uio_oe)

    def put(s, pin, v):
        if pin[0] == "ui":
            return super().put(pin, v)
        s.drv_en |= 1 << pin[1]
        s.drv_v = s.drv_v & ~(1 << pin[1]) | (v & 1) << pin[1]

    def release(s, pin):
        s.drv_en &= ~(1 << pin[1])


class UartMon:
    """Receives 8N1 frames from a chip output. `div` = clocks per bit. Besides decoding, it
    checks that every bit lasts exactly `div` clocks (exact=False on any early transition)."""
    def __init__(s, pin, div):
        s.pin, s.div, s.bytes, s.errors, s.exact = pin, div, [], 0, True
        s.t, s.last = None, 0          # a line that is low at power-up is not a start bit

    def step(s, p):
        v = p.get(s.pin)
        if s.t is None:
            if s.last and not v:
                s.t, s.cur, s.bits = 0, v, []
        else:
            s.t += 1
            i, ph = divmod(s.t, s.div)
            if ph == 0:
                s.cur = v
            elif v != s.cur:
                s.exact = False
            if ph == s.div // 2:
                s.bits.append(v)
            if i == 9 and ph == s.div - 1:
                if s.bits[0] or not s.bits[9]:
                    s.errors += 1
                else:
                    s.bytes.append(sum(b << k for k, b in enumerate(s.bits[1:9])))
                s.t = None
        s.last = v


class UartDrv:
    """Sends 8N1 frames into a chip input. `div` clocks per bit, `gap` idle clocks after each
    frame. `err` makes the sender's bit time div * (1 + err), so its bits are not in step with
    the chip's clock; `phase` (0..1 clock) moves where the first edge falls."""
    def __init__(s, pin, div, gap=0, err=0.0, phase=0.0):
        s.pin, s.bit, s.gap, s.phase, s.edges, s.t, s.end = pin, div * (1 + err), gap, phase, [], 0, 0.0

    def send(s, *data, bad_stop=False):
        t = max(s.end, s.t + s.phase)
        for b in data:
            for i, v in enumerate([0] + [b >> k & 1 for k in range(8)] + [0 if bad_stop else 1, 1]):
                s.edges.append((t + i * s.bit, v))
            t += 10 * s.bit + s.gap
        s.end = t

    def step(s, p):
        while len(s.edges) > 1 and s.edges[1][0] <= s.t:
            s.edges.pop(0)
        p.put(s.pin, s.edges[0][1] if s.edges and s.edges[0][0] <= s.t else 1)
        s.t += 1

    @property
    def idle(s):
        return s.t >= s.end


class SpiTarget:
    """SPI peripheral, any mode, MSB first. Replies with bytes from `reply` (then 0xFF)."""
    def __init__(s, cs, sck, mosi, miso, mode=0, reply=(), delay=0):
        s.cs, s.sck, s.mosi, s.miso = cs, sck, mosi, miso
        s.delay, s.q, s.t = delay, [], 0                 # MISO changes `delay` clocks after its cause
        s.cpol, s.cpha = mode >> 1, mode & 1
        s.reply, s.rx, s.frames = list(reply), [], 0
        s.pcs, s.psck = 1, s.cpol

    def _next(s):
        s.out, s.n, s.sh = (s.reply.pop(0) if s.reply else 0xFF), 0, 0

    def step(s, p):
        cs, sck = p.get(s.cs), p.get(s.sck)
        if s.pcs and not cs:
            s.frames += 1
            s._next()
            if not s.cpha:
                s.q.append((s.t + s.delay, s.out >> 7))
        elif not cs and sck != s.psck:
            leading = sck != s.cpol
            if leading != bool(s.cpha):               # sampling edge
                s.sh = s.sh << 1 | p.get(s.mosi)
                s.n += 1
                if s.n == 8:
                    s.rx.append(s.sh)
            else:                                     # shifting edge
                if s.n == 8:
                    s._next()
                s.q.append((s.t + s.delay, s.out >> (7 - s.n) & 1))
        if cs:
            s.q.append((s.t + s.delay, 1))
        while s.q and s.q[0][0] <= s.t:
            p.put(s.miso, s.q.pop(0)[1])
        s.t += 1
        s.pcs, s.psck = cs, sck


class I2cTarget:
    """I2C peripheral that behaves like a small EEPROM: the first written byte is a pointer,
    further bytes are stored there; reads return data from the pointer onwards.
    `stretch` > 0 holds SCL low that many clocks after the address byte (clock stretching)."""
    def __init__(s, scl, sda, addr, stretch=0):
        s.scl, s.sda, s.addr, s.stretch = scl, sda, addr, stretch
        s.mem, s.ptr, s.state = {}, 0, "idle"          # idle | addr | wr | rd
        s.pscl = s.psda = 1
        s.n = s.sh = s.hold = s.starts = s.stops = 0   # n: SCL rising edges in this byte
        s.mack = True

    def step(s, p):
        scl, sda = p.get(s.scl), p.get(s.sda)
        if s.hold:
            s.hold -= 1
            if not s.hold:
                p.put(s.scl, 1)
        if s.pscl and scl and s.psda != sda:           # SDA moved while SCL high
            p.put(s.sda, 1)
            if sda:
                s.stops += 1; s.state = "idle"
            else:
                s.starts += 1; s.state, s.n, s.sh = "addr", 0, 0
        elif s.state != "idle" and scl != s.pscl:
            if scl:                                    # rising edge: sample
                s.n += 1
                if s.n <= 8: s.sh = (s.sh << 1 | sda) & 255
                elif s.state == "rd": s.mack = not sda
            else:                                      # falling edge: drive
                s._fall(p)
        s.pscl, s.psda = scl, sda

    def _fall(s, p):
        if s.n < 8:
            if s.n and s.state == "rd":
                p.put(s.sda, s.byte >> (7 - s.n) & 1)
        elif s.n == 8:                                 # byte complete: acknowledge slot
            if s.state == "addr":
                if s.sh >> 1 != s.addr:
                    s.state = "idle"
                    return
                s.rw, s.first = s.sh & 1, True
                p.put(s.sda, 0)
                if s.stretch:
                    s.hold = s.stretch; p.put(s.scl, 0)
            elif s.state == "wr":
                if s.first: s.ptr, s.first = s.sh, False
                else: s.mem[s.ptr] = s.sh; s.ptr = (s.ptr + 1) & 255
                p.put(s.sda, 0)
            else:
                p.put(s.sda, 1)                        # reading: controller acknowledges
        else:                                          # acknowledge clock is over
            s.n = 0
            if s.state == "addr":
                s.state, s.mack = ("rd" if s.rw else "wr"), True
            if s.state == "rd" and s.mack:
                s.byte = s.mem.get(s.ptr, 0xFF); s.ptr = (s.ptr + 1) & 255
                p.put(s.sda, s.byte >> 7)
            else:
                if s.state == "rd": s.state = "idle"   # controller sent NAK: stop
                p.put(s.sda, 1)


class Ws2812Mon:
    """WS2812 LED strip input: a high pulse longer than `thr` clocks is a 1. The line low for
    `latch` clocks ends a frame. Also records the clocks between bit starts (`periods`)."""
    def __init__(s, pin, thr, latch):
        s.pin, s.thr, s.latch = pin, thr, latch
        s.bits, s.frames, s.periods = [], [], []
        s.hi = s.lo = s.last = 0
        s.since = None

    def step(s, p):
        v = p.get(s.pin)
        if s.since is not None:
            s.since += 1
        if v and not s.last:
            if s.bits and s.since is not None:
                s.periods.append(s.since)
            s.since = 0
        if v:
            s.hi += 1; s.lo = 0
        else:
            if s.last:
                s.bits.append(int(s.hi > s.thr)); s.hi = 0
            s.lo += 1
            if s.lo == s.latch and s.bits:
                b = s.bits
                s.frames.append(bytes(sum(x << (7 - k) for k, x in enumerate(b[i:i + 8])) for i in range(0, len(b), 8)))
                s.bits, s.since = [], None
        s.last = v


class OneWireDev:
    """1-Wire device on an open-drain line. Answers a reset with a presence pulse, records the
    first `nwrite` bytes written after it, then answers read slots with `reply` (LSB first).
    `us` = clocks per microsecond."""
    def __init__(s, pin, us, nwrite, reply):
        s.pin, s.us, s.nwrite, s.reply = pin, us, nwrite, list(reply)
        s.written, s.resets = [], 0
        s.last, s.mlow, s.t, s.hold, s.wait = 1, 0, None, 0, 0
        s._clear()

    def _clear(s):
        s.bits, s.nbytes, s.rbits = [], 0, []

    def _pull(s, p, clocks):
        p.put(s.pin, 0); s.hold = clocks

    def step(s, p):
        us, v = s.us, p.get(s.pin)
        mine = s.hold > 0
        if s.hold:
            s.hold -= 1
            if not s.hold:
                p.put(s.pin, 1)
        elif s.wait:
            s.wait -= 1
            if not s.wait:
                s._pull(p, 120 * us)                    # presence pulse
        if not v and not mine:
            s.mlow += 1
        if v and not s.last and s.mlow > 400 * us:      # end of a reset pulse
            s.resets += 1; s._clear(); s.t = None; s.wait = 20 * us
        if v:
            s.mlow = 0
        if not v and s.last and not mine and not s.wait:  # the controller starts a slot
            s.t = 0
            if s.nbytes >= s.nwrite:                    # read slot
                if not s.rbits:
                    byte = s.reply.pop(0) if s.reply else 0xFF
                    s.rbits = [byte >> k & 1 for k in range(8)]
                if not s.rbits.pop(0):
                    s._pull(p, 30 * us)
        elif s.t is not None:
            s.t += 1
            if s.t == 30 * us and s.nbytes < s.nwrite and s.mlow < 100 * us:
                s.bits.append(v)
                if len(s.bits) == 8:
                    s.written.append(sum(b << k for k, b in enumerate(s.bits)))
                    s.bits, s.nbytes = [], s.nbytes + 1
        s.last = v


class SpiCtrl:
    """SPI controller, mode 0, MSB first, driving a chip that acts as the target.
    `half` = clocks per SCK half period. send() queues one frame; `got` collects MISO bytes."""
    def __init__(s, cs, sck, mosi, miso, half):
        s.cs, s.sck, s.mosi, s.miso, s.half = cs, sck, mosi, miso, half
        s.plan, s.got, s.sh, s.n = [], [], 0, 0
        s.unstable, s.last_sck, s.held = 0, 0, 1

    def send(s, data):
        h = s.half
        s.plan += [(0, 0, data[0] >> 7, 0)] * h
        for i, byte in enumerate(data):
            for k in range(7, -1, -1):
                s.plan += [(0, 1, byte >> k & 1, 1)] + [(0, 1, byte >> k & 1, 0)] * (h - 1)
                nxt = byte >> (k - 1) & 1 if k else (data[i + 1] >> 7 if i + 1 < len(data) else 0)
                s.plan += [(0, 0, nxt, 0)] * h
        s.plan += [(1, 0, 0, 0)] * (2 * h)

    def step(s, p):
        cs, sck, mosi, sample = s.plan.pop(0) if s.plan else (1, 0, 0, 0)
        miso = p.get(s.miso)
        if sample:                                      # rising edge: read MISO first
            s.sh, s.n = (s.sh << 1 | miso) & 255, s.n + 1
            s.held = miso
            if s.n == 8:
                s.got.append(s.sh); s.n = 0
        elif s.last_sck and not cs and miso != s.held:  # MISO moved while SCK was high
            s.unstable += 1
        s.last_sck = sck and not cs
        p.put(s.cs, cs); p.put(s.sck, sck); p.put(s.mosi, mosi)

    @property
    def idle(s):
        return not s.plan


class Ps2Dev:
    """PS/2 device: sends frames (start 0, 8 data bits LSB first, odd parity, stop 1) on
    open-collector CLK and DATA. Data changes while CLK is high; the host reads on CLK falling."""
    def __init__(s, clk, data, half):
        s.clk, s.data, s.half, s.plan = clk, data, half, []

    def send(s, *codes, bad_parity=False):
        for c in codes:
            bits = [0] + [c >> k & 1 for k in range(8)]
            bits += [(sum(bits) + 1 + bad_parity) & 1, 1]
            for b in bits:
                s.plan += [(1, b)] * s.half + [(0, b)] * s.half
            s.plan += [(1, 1)] * (4 * s.half)

    def step(s, p):
        clk, d = s.plan.pop(0) if s.plan else (1, 1)
        p.put(s.clk, clk); p.put(s.data, d)

    @property
    def idle(s):
        return not s.plan


class I2cCtrl:
    """I2C controller on open-drain SCL/SDA (does not support clock stretching).
    `half` = clocks per SCL half period. Queue start(), write(), read(), stop(); results land
    in `acks` (True = acknowledged) and `got` (bytes read)."""
    def __init__(s, scl, sda, half):
        s.scl, s.sda, s.half, s.plan, s.acks, s.got, s.sh, s.n = scl, sda, half, [], [], [], 0, 0

    def _seg(s, scl, sda, n, mark=None):
        s.plan += [(scl, sda, None)] * n
        if mark:
            s.plan[-(n // 2) - 1] = (scl, sda, mark)            # sample in the middle

    def start(s):                                                # also a repeated START
        h = s.half
        s._seg(0, 1, h); s._seg(1, 1, h); s._seg(1, 0, h); s._seg(0, 0, h)

    def _bit(s, b, mark=None):
        s._seg(0, b, s.half); s._seg(1, b, s.half, mark); s._seg(0, b, 1)

    def write(s, byte):
        for k in range(7, -1, -1):
            s._bit(byte >> k & 1)
        s._bit(1, "ack")

    def read(s, nak=False):
        for _ in range(8):
            s._bit(1, "rd")
        s._bit(int(nak))

    def stop(s):
        h = s.half
        s._seg(0, 0, h); s._seg(1, 0, h); s._seg(1, 1, 2 * h)

    def step(s, p):
        scl, sda, mark = s.plan.pop(0) if s.plan else (1, 1, None)
        if mark == "ack":
            s.acks.append(not p.get(s.sda))
        elif mark == "rd":
            s.sh, s.n = (s.sh << 1 | p.get(s.sda)) & 255, s.n + 1
            if s.n == 8:
                s.got.append(s.sh); s.n = 0
        p.put(s.scl, scl); p.put(s.sda, sda)

    @property
    def idle(s):
        return not s.plan


class ManchesterMon:
    """Decodes IEEE 802.3 Manchester from a chip output whose half bit is `half` clocks: locks
    on the first rising edge (the mid-bit edge of the first preamble bit) and then samples every
    half bit. Also records every interval between edges (`gaps`)."""
    def __init__(s, pin, half):
        s.pin, s.half, s.halves, s.gaps = pin, half, [], []
        s.last, s.t, s.since = 0, None, None

    def step(s, p):
        v = p.get(s.pin)
        if s.since is not None:
            s.since += 1
        if v != s.last:
            if s.since is not None:
                s.gaps.append(s.since)
            s.since = 0
            if s.t is None and v:
                s.t, s.halves = 0, [0]            # first edge: the first bit was low, then high
        if s.t is not None:
            s.t += 1
            if s.t % s.half == s.half // 2:
                s.halves.append(v)
        s.last = v

    def data(s):
        """Bytes after the start byte 0xD5 (LSB first): pairs (first half, second half)."""
        h = s.halves
        bits = [h[i + 1] for i in range(0, len(h) - 1, 2) if h[i] != h[i + 1]]
        for k in range(len(bits) - 7):
            if sum(b << j for j, b in enumerate(bits[k:k + 8])) == 0xD5:
                rest = bits[k + 8:]
                return bytes(sum(b << j for j, b in enumerate(rest[i:i + 8])) for i in range(0, len(rest) - 7, 8))
        return None


class EthMon:
    """A 10BASE-T receiver on the chip's TX+ / TX- pair. It knows IEEE 802.3 and nothing about
    the chip. `half` = clocks per half bit (2 at 40 MHz: 50 ns).

    Whenever the chip drives the pair, both lines must be driven and at opposite levels. A burst
    of at most 6 clocks at the positive level is a link pulse (`pulses`: start, clocks). Any
    other burst is a frame (`frames`): it is aligned on its first rising edge, after which
    every half bit must last exactly `half` clocks; preamble and start byte must be complete,
    and the frame must end with the pair positive for at least 250 ns before it is released.
    Each frame is a dict: t (first clock), data (bytes after the start byte, check sequence
    included), fcs_ok, exact, idle_high (clocks), problems (list of strings)."""
    def __init__(s, txp, txn, half=2, clk_hz=40e6):
        s.txp, s.txn, s.half, s.clk = txp, txn, half, clk_hz
        s.t, s.run, s.frames, s.pulses, s.errors = 0, None, [], [], []

    def step(s, p):
        dp, dn = p.driven(s.txp), p.driven(s.txn)
        if dp != dn:
            s.errors.append((s.t, "only one line of the pair is driven"))
        if dp and dn:
            a, b = p.out(s.txp), p.out(s.txn)
            if a == b:
                s.errors.append((s.t, "both lines at the same level"))
            if s.run is None:
                s.run = (s.t, [])
            s.run[1].append(1 if a else -1)
        elif s.run is not None:
            s._burst(*s.run)
            s.run = None
        s.t += 1

    def _burst(s, t0, lv):
        import zlib
        if len(lv) <= 6 and min(lv) > 0:
            s.pulses.append((t0, len(lv)))
            return
        h, bad = s.half, []
        rise = next((i for i in range(1, len(lv)) if lv[i - 1] < 0 < lv[i]), None)
        if rise is None or rise < h or max(lv[:rise]) > 0:
            s.frames.append(dict(t=t0, data=b"", fcs_ok=False, exact=False, idle_high=0, problems=["no clean start"]))
            return
        bits, i, exact = [1], rise + h, True               # the first bit: low, then high = 1
        while i + 2 * h <= len(lv):
            a, b = lv[i:i + h], lv[i + h:i + 2 * h]
            if a[0] == b[0] and len(set(a)) == len(set(b)) == 1:
                break                                       # no edge in the middle: the data is over
            exact &= len(set(a)) == 1 and len(set(b)) == 1
            bits.append(int(b[0] > 0))
            i += 2 * h
        tail = lv[i:]
        if not exact: bad.append("a half bit is not exactly %d clocks" % h)
        if min(tail, default=-1) < 0: bad.append("the end of the frame is not a positive level")
        if len(tail) * 1e9 / s.clk < 250: bad.append("positive for only %d clocks at the end" % len(tail))
        pre = [1, 0] * 31 + [1, 1]
        if bits[:64] != pre: bad.append("preamble or start byte wrong")
        body = bits[64:]
        if len(body) % 8: bad.append("%d bits after the last whole byte" % (len(body) % 8))
        data = bytes(sum(b << k for k, b in enumerate(body[j:j + 8])) for j in range(0, len(body) - 7, 8))
        if len(data) < 64: bad.append("shorter than 64 bytes")
        ok = len(data) >= 4 and zlib.crc32(data[:-4]).to_bytes(4, "little") == data[-4:]
        if not ok: bad.append("frame check sequence wrong")
        s.frames.append(dict(t=t0, data=data, fcs_ok=ok, exact=exact, idle_high=len(tail), problems=bad))


class ManchesterDrv:
    """Sends IEEE 802.3 Manchester frames whose bit lasts `bit` clocks, which need not be an
    integer: this is how a transmitter with a different clock is modelled. Idles low."""
    def __init__(s, pin, bit):
        s.pin, s.bit, s.plan = pin, bit, []

    def send(s, data):
        levels, t = [], 0.0
        for byte in data:
            for k in range(8):
                b = byte >> k & 1
                for half in (1 - b, b):
                    t += s.bit / 2
                    levels += [half] * (round(t) - len(levels))
        s.plan += levels + [0] * round(4 * s.bit)

    def step(s, p):
        p.put(s.pin, s.plan.pop(0) if s.plan else 0)

    @property
    def idle(s):
        return not s.plan


class SwdTarget:
    """A debug port that speaks Serial Wire Debug (ARM ADIv5), written from the protocol's
    rules: it takes SWDIO on every rising edge of SWCLK and changes its own output on that
    edge. After the JTAG-to-SWD sequence and a line reset (50 clocks with SWDIO high) it
    answers requests: the DP registers DPIDR, CTRL/STAT, SELECT and RDBUFF, and an access port
    whose reads are posted (the value comes with the next read, or from RDBUFF).
    `errors` lists what a real port would not have accepted. Needs BusPads."""
    OK, WAIT, FAULT = 1, 2, 4

    def __init__(s, clk, dio, idcode=0x2BA01477, waits=0, bad_parity=0, present=True):
        s.clk, s.dio, s.idcode, s.waits, s.bad_parity, s.present = clk, dio, idcode, waits, bad_parity, present
        s.pclk, s.pdio, s.t = 0, 1, 0
        s.ones, s.hist, s.sel, s.last50 = 0, 0, False, None    # last50: the edge that ended the last run of 50 ones
        s.state, s.bits, s.plan, s.n = "off", [], [], 0     # plan: what is done on the coming rising edges
        s.ctrl = s.select = s.rdbuff = 0
        s.ap = {(0, 0xF, 0xC): 0x24770011}                     # the access port's ID register
        s.rises, s.errors, s.log, s.resets = [], [], [], 0
        s.req, s.first = None, True

    def _err(s, what):
        s.errors.append((s.t, what))

    def _request(s, p):
        b = s.bits
        apndp, rnw, a = b[1], b[2], (b[3] | b[4] << 1) << 2
        if not (b[0] == 1 and b[6] == 0 and b[7] == 1 and b[5] == b[1] ^ b[2] ^ b[3] ^ b[4]):
            if b != [1] * 8:                                   # (eight ones are the start of a line reset)
                s._err(f"bad request {b}")
            s.state = "off"
            return
        ack = s.OK
        if s.first and not (not apndp and rnw and a == 0):
            s._err("the first transfer after a line reset must read DPIDR")
        s.first = False
        if apndp and s.waits:
            s.waits, ack = s.waits - 1, s.WAIT
        elif apndp and not s.ctrl >> 29 & 1:
            ack = s.FAULT                                      # the debug domain is not powered up
        s.req = (apndp, rnw, a, ack)
        out = [ack & 1, ack >> 1 & 1, ack >> 2]
        if ack == s.OK and rnw:
            if apndp:
                v, s.rdbuff = s.rdbuff, s.ap.get((s.select >> 24, s.select >> 4 & 15, a), 0)
            else:
                v = {0: s.idcode, 4: s.ctrl, 8: 0, 12: s.rdbuff}[a]
            par = bin(v).count("1") & 1
            if s.bad_parity:
                s.bad_parity, par = s.bad_parity - 1, par ^ 1
            out += [v >> k & 1 for k in range(32)] + [par]
            s.log.append(("AP" if apndp else "DP", "read", a, v))
        # The request was rising edges 1 to 8. Edge 9 (the end of the turnaround) puts the first
        # bit of the answer on the line, each edge after it the next, then the line is released
        # and one more edge passes (turnaround). The data of a write is taken on edges 14 to 46.
        s.plan = [("out", x) for x in out] + [("release",), ("idle",)]
        if ack == s.OK and not rnw:
            s.plan += [("in",)] * 32 + [("write",)]
        s.state, s.bits = "busy", []

    def _write(s):
        apndp, rnw, a, ack = s.req
        v = sum(x << k for k, x in enumerate(s.bits[:32]))
        if bin(v).count("1") & 1 != s.bits[32]:
            s._err("write data parity")
            return
        s.log.append(("AP" if apndp else "DP", "write", a, v))
        if apndp:
            s.ap[(s.select >> 24, s.select >> 4 & 15, a)] = v
        elif a == 4:
            s.ctrl = v & 0x50000000 | (v & 0x50000000) << 1    # power-up requests are acknowledged at once
        elif a == 8:
            s.select = v

    def step(s, p):
        s.t += 1
        clk, dio = p.get(s.clk), p.get(s.dio)
        if clk and not s.pclk and s.present:
            s.rises.append(s.t)
            act = s.plan.pop(0) if s.plan else None
            host = act is None or act[0] in ("in", "write")
            if act and act[0] == "out":
                if p.driven(s.dio):
                    s._err("the host drives SWDIO while the target answers")
                p.put(s.dio, act[1])
            elif act and act[0] == "release":
                p.release(s.dio)
            if host:                                           # a bit from the host
                if not p.driven(s.dio):
                    s._err("SWDIO is not driven for a bit the host sends")
                if dio != s.pdio:
                    s._err("SWDIO changed as SWCLK rose")
                s.ones = s.ones + 1 if dio else 0
                if s.ones >= 50:
                    s.last50 = len(s.rises)
                s.hist = (s.hist >> 1 | dio << 15) & 0xFFFF
                if s.hist == 0xE79E and s.last50 == len(s.rises) - 16:   # the sequence counts only right after 50 ones
                    s.sel = True
                if act and act[0] == "in":
                    s.bits.append(dio)
                elif act and act[0] == "write":
                    s.bits.append(dio); s._write(); s.state, s.bits = "idle", []
                elif s.ones >= 50:
                    if s.sel and s.state != "reset":
                        s.resets += 1
                    s.state, s.bits, s.first = ("reset" if s.sel else "off"), [], True
                elif s.state in ("idle", "reset") and (s.bits or dio):
                    s.state = "idle"
                    s.bits.append(dio)
                    if len(s.bits) == 8:
                        s._request(p)
            if s.state == "busy" and not s.plan:
                s.state = "idle"
        s.pclk, s.pdio = clk, dio


class I2cTiming:
    """Measures I2C bus timing on the wires and records every interval shorter than the
    specification. `clk_hz` converts clocks to seconds; `mode` is "sm" (100 kHz) or "fm"
    (400 kHz). Minimum times from the I2C-bus specification (NXP UM10204, table 10).
    hd_dat and su_dat are measured for the changes of SDA the chip itself makes while SCL is
    low: from the fall of SCL to the change (the specification asks a device for 300 ns
    there, to bridge the fall of SCL), and from the change to the rise of SCL."""
    SPEC = {"sm": dict(hd_sta=4.0e-6, su_sta=4.7e-6, su_sto=4.0e-6, low=4.7e-6, high=4.0e-6, buf=4.7e-6, hd_dat=0.3e-6, su_dat=0.25e-6),
            "fm": dict(hd_sta=0.6e-6, su_sta=0.6e-6, su_sto=0.6e-6, low=1.3e-6, high=0.6e-6, buf=1.3e-6, hd_dat=0.3e-6, su_dat=0.1e-6)}

    def __init__(s, scl, sda, clk_hz, mode):
        s.scl, s.sda, s.dt, s.spec = scl, sda, 1 / clk_hz, s.SPEC[mode]
        s.t = 0
        s.pscl = s.psda = 1
        s.scl_rise = s.scl_fall = s.start = s.stop = s.moved = None
        s.started, s.pull = False, False
        s.seen, s.bad = {k: [] for k in s.spec}, []

    def _check(s, name, clocks):
        sec = clocks * s.dt
        s.seen[name].append(sec)
        if sec < s.spec[name] * (1 - 1e-9):
            s.bad.append((name, round(sec * 1e6, 3), s.spec[name] * 1e6, s.t))

    def step(s, p):
        scl, sda = p.get(s.scl), p.get(s.sda)
        pull = bool(p.driven(s.sda) and not p.out(s.sda))      # the chip holds SDA low
        if pull != s.pull and not scl and not s.pscl and s.started and s.scl_fall is not None:
            s._check("hd_dat", s.t - s.scl_fall)
            s.moved = s.t
        s.pull = pull
        if scl and not s.pscl:
            if s.moved is not None and s.started:
                s._check("su_dat", s.t - s.moved)
            s.moved = None
            s.scl_rise = s.t
            if s.scl_fall is not None and s.started:
                s._check("low", s.t - s.scl_fall)
        if not scl and s.pscl:
            if s.scl_rise is not None and s.started:
                s._check("high", s.t - s.scl_rise)
            if s.start is not None:
                s._check("hd_sta", s.t - s.start); s.start = None
            s.scl_fall = s.t
        if scl and s.pscl and sda != s.psda:
            if not sda:                                  # START or repeated START
                if s.started and s.scl_rise is not None:
                    s._check("su_sta", s.t - s.scl_rise)
                elif s.stop is not None:
                    s._check("buf", s.t - s.stop)
                s.start, s.started = s.t, True
            else:                                        # STOP
                if s.scl_rise is not None:
                    s._check("su_sto", s.t - s.scl_rise)
                s.stop, s.started = s.t, False
        s.pscl, s.psda, s.t = scl, sda, s.t + 1


class JtagTap:
    """A JTAG test access port: the 16-state controller, a 4-bit instruction register that
    captures 0b0001, and three data registers: IDCODE (instruction 0xE, selected by reset),
    a 16-bit register that can be written and read back (0x8), and BYPASS (anything else).
    TMS and TDI are taken on the rising edge of TCK and must not move in the clock before or
    after it; TDO changes on the falling edge. `errors` lists violations."""
    NEXT = dict(TLR=("RTI", "TLR"), RTI=("RTI", "SDR"), SDR=("CDR", "SIR"), CDR=("SHDR", "E1DR"), SHDR=("SHDR", "E1DR"),
                E1DR=("PDR", "UDR"), PDR=("PDR", "E2DR"), E2DR=("SHDR", "UDR"), UDR=("RTI", "SDR"), SIR=("CIR", "TLR"),
                CIR=("SHIR", "E1IR"), SHIR=("SHIR", "E1IR"), E1IR=("PIR", "UIR"), PIR=("PIR", "E2IR"), E2IR=("SHIR", "UIR"),
                UIR=("RTI", "SDR"))

    def __init__(s, tck, tms, tdi, tdo, idcode=0x4BA00477):
        s.pins, s.tdo, s.idcode = (tck, tms, tdi), tdo, idcode
        s.state, s.ir, s.user, s.sh, s.n = "TLR", 0xE, 0, 0, 1
        s.hist, s.check, s.errors, s.rises = [], None, [], []            # rises: the clocks on which TCK rose

    def step(s, p):
        now = tuple(p.get(x) for x in s.pins)
        s.hist = (s.hist + [now])[-2:]
        if s.check is not None and now[1:] != s.check:
            s.errors.append((p.cycle, "TMS or TDI moved in the clock after TCK rose"))
        s.check = None
        if len(s.hist) < 2 or s.hist[0][0] == now[0]:
            return
        tck, tms, tdi = now
        if not tck:                                             # falling edge: TDO
            p.put(s.tdo, s.sh & 1 if s.state in ("SHDR", "SHIR") else 1)
            return
        s.rises.append(p.cycle)
        if s.hist[0][1:] != now[1:]:
            s.errors.append((p.cycle, "TMS or TDI moved in the clock before TCK rose"))
        s.check = now[1:]
        st = s.state
        if st == "TLR":
            s.ir = 0xE
        elif st == "CDR":
            s.sh, s.n = {0xE: (s.idcode, 32), 0x8: (s.user, 16)}.get(s.ir, (0, 1))
        elif st == "CIR":
            s.sh, s.n = 0b0001, 4
        elif st in ("SHDR", "SHIR"):
            s.sh = s.sh >> 1 | tdi << (s.n - 1)
        elif st == "UDR" and s.ir == 0x8:
            s.user = s.sh
        elif st == "UIR":
            s.ir = s.sh
        s.state = s.NEXT[st][tms]


class CanSender:
    """A CAN node that sends frames and looks for the acknowledgement.

    It builds each frame itself (fields, CRC-15, bit stuffing) and drives it at `tbit` clocks
    per bit, which can be any real number, so a sender whose clock is off is one whose `tbit`
    is not the receiver's. It samples the bus once per bit, at `sample` of the bit. For every
    frame it records whether the acknowledge slot was dominant and on which clocks, counted
    from the start of that slot, the chip pulled the line low. `errors` lists what must never
    happen: a level on the bus that is not the one this node sends (outside the acknowledge
    slot), and the chip pulling the line while no frame is on the bus."""
    def __init__(s, pin, tbit, sample=0.75):
        s.pin, s.tbit, s.sample = pin, tbit, sample
        s.queue, s.done, s.errors, s.cur = [], [], [], None

    @staticmethod
    def fields(ident, data=b"", ext=False, rtr=False, dlc=None):
        """The bits of a frame from the start bit to the end of the data."""
        word = lambda v, n: [v >> i & 1 for i in range(n - 1, -1, -1)]
        if ext:
            head = [0] + word(ident >> 18, 11) + [1, 1] + word(ident & 0x3FFFF, 18) + [int(rtr), 0, 0]
        else:
            head = [0] + word(ident, 11) + [int(rtr), 0, 0]
        return head + word(len(data) if dlc is None else dlc, 4) + [x for v in (b"" if rtr else data) for x in word(v, 8)]

    @staticmethod
    def crc(bits):
        c = 0
        for x in bits:
            c = (c << 1 ^ (0x4599 if (c >> 14 ^ x) & 1 else 0)) & 0x7FFF
        return c

    @staticmethod
    def stuffed(bits):
        out = []
        for x in bits:
            out.append(x)
            if out[-5:] in ([0] * 5, [1] * 5):
                out.append(1 - x)
        return out

    def send(s, ident, data=b"", ext=False, rtr=False, dlc=None, bad_crc=False, stuff_error=None,
             form_error=False, gap=0, spikes=(), rest=12):
        """Queue a frame. bad_crc: one CRC bit is wrong. stuff_error: stuff bit number
        `stuff_error` (0 = the first, -1 = the last) is sent with the wrong level, a sixth
        equal bit, and the frame stops there. form_error: the bit after the CRC is dominant.
        gap: bits of idle bus after the three bits of intermission. rest: bits of idle bus
        after a frame that broke off (11 are the least CAN allows). spikes: disturbances,
        each (bit of the frame as sent, clocks into that bit, clocks it lasts): the bus is
        dominant for that long whatever the frame says."""
        body = s.fields(ident, data, ext, rtr, dlc)
        c = s.crc(body) ^ (0x10 if bad_crc else 0)
        wire = s.stuffed(body + [c >> i & 1 for i in range(14, -1, -1)])
        n = len(wire)
        if stuff_error is not None:
            k = [i for i in range(5, n) if wire[i - 5:i] in ([0] * 5, [1] * 5)][stuff_error]
            wire, n, gap = wire[:k] + [wire[k - 1]], None, max(gap, rest)
        else:                                       # CRC delimiter, ACK slot and its delimiter, end of frame, intermission
            wire = wire + [0 if form_error else 1] + [1] * 12
        s.queue.append(dict(ident=ident, data=bytes(data), ext=ext, rtr=rtr, wire=wire + [1] * gap, n=n,
                            acked=None, pulls=[], spikes=tuple(spikes)))

    def idle(s, clocks):
        """Queue an idle bus for that many clocks (not a whole number of bits, if you like)."""
        s.queue.append(dict(wire=[1] * clocks, n=None, acked=None, pulls=[], tbit=1))

    def glitch(s, clocks, gap=2):
        """Queue a dominant pulse of that many clocks on an idle bus, then `gap` idle bits."""
        s.queue.append(dict(wire=[0] * clocks + [1] * round(gap * s.tbit), n=None, acked=None, pulls=[], tbit=1))

    @property
    def frames(s):
        """The frames sent so far (not the glitches)."""
        return [f for f in s.done if "ident" in f]

    @property
    def busy(s):
        return bool(s.queue or s.cur)

    def step(s, p):
        low = p.driven(s.pin) and not p.out(s.pin)          # the chip is pulling the line
        if s.cur is None:
            if low:
                s.errors.append((p.cycle, "the chip pulls the line with no frame on the bus"))
            if not s.queue:
                return
            s.cur, s.t, s.k = s.queue.pop(0), 0, -1
        f = s.cur
        tbit = f.get("tbit", s.tbit)
        k = int(s.t / tbit)
        if k >= len(f["wire"]):
            s.done.append(f)
            s.cur = None
            p.put(s.pin, 1)
            return s.step(p) if s.queue else None           # the next frame starts on this clock
        if k != s.k:
            s.k, s.at = k, int((k + s.sample) * tbit)
        hit = any(b == k and 0 <= s.t - int(k * tbit) - o < w for b, o, w in f.get("spikes", ()))
        p.put(s.pin, 0 if hit else f["wire"][k])
        if low:
            f["pulls"].append(s.t - ((f["n"] or 0) + 1) * tbit)
        if s.t == s.at and "ident" in f:
            if k == (f["n"] or -9) + 1:
                f["acked"] = not p.get(s.pin)
            elif p.get(s.pin) != f["wire"][k]:
                s.errors.append((p.cycle, f"bit {k} of frame {len(s.done)}: the bus is not what was sent"))
        s.t += 1


class Bench:
    """Golden model + external models, for developing firmware without an RTL simulator."""
    def __init__(s, *models, pads=None):
        s.chip, s.pads, s.models = Chip(), pads or Pads(), list(models)

    def tick(s, n=1, wr=None, pop=None, mrd=None):
        for _ in range(n):
            s.pads.update(*s.chip.pads())
            for m in s.models:
                m.step(s.pads)
            s.chip.step(s.pads.ui, s.pads.uio_in(), wr, pop, mrd=mrd)
            wr = pop = mrd = None

    def wr(s, addr, *words, space=SP_REG, bcast=False):
        for i, w in enumerate(words):
            s.tick(wr=(space, addr + (i if space == SP_PROG else 0), w, bcast))

    def rd(s, addr):
        v = s.chip.peek(addr)
        if addr >> 4 < 4 and addr & 15 == R_FIFO and v:
            s.tick(pop=addr)
        return v

    def load(s, image, base=0, eng=None):
        """Write a program into one engine's memory, or (eng=None) the same image into all four."""
        s.wr((eng or 0) << AW | base, *image, space=SP_PROG, bcast=eng is None)

    def mem(s, eng, addr, n=1):
        """Read n words of an engine's memory the way the host does (two clocks each)."""
        out = []
        for a in range(addr, addr + n):
            s.tick(mrd=eng << AW | a); s.tick()
            out.append(s.chip.mdata)
        return out

    def push(s, e, *data):
        s.wr(e << 4 | R_FIFO, *data)

    def pop(s, e):
        v = s.rd(e << 4 | R_FIFO)
        return v & 255 if v >> 15 else None

    def until(s, cond, limit=200000):
        for _ in range(limit):
            if cond():
                return
            s.tick()
        raise TimeoutError("condition not reached")
