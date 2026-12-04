"""The world outside the chip: independent, clock-stepped models of the devices it talks to.

None of this code shares anything with the chip model or the RTL, so a protocol test that
passes here is evidence about the firmware, not a tautology. Every model has step(pads), called
once per clock, so the same models drive the golden model (Bench below) and the RTL (cocotb).
A pin is ("ui"|"uo"|"uio", index).
"""
from .isa import SP_PROG, SP_REG, R_FIFO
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
    """Sends 8N1 frames into a chip input."""
    def __init__(s, pin, div, gap=0):
        s.pin, s.div, s.gap, s.queue, s.bits = pin, div, gap, [], []

    def send(s, *data, bad_stop=False):
        for b in data:
            frame = [0] + [b >> k & 1 for k in range(8)] + [0 if bad_stop else 1]
            s.queue.append([x for bit in frame for x in [bit] * s.div] + [1] * s.gap)

    def step(s, p):
        if not s.bits and s.queue:
            s.bits = s.queue.pop(0)
        p.put(s.pin, s.bits.pop(0) if s.bits else 1)

    @property
    def idle(s):
        return not s.bits and not s.queue


class SpiTarget:
    """SPI peripheral, any mode, MSB first. Replies with bytes from `reply` (then 0xFF)."""
    def __init__(s, cs, sck, mosi, miso, mode=0, reply=()):
        s.cs, s.sck, s.mosi, s.miso = cs, sck, mosi, miso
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
                p.put(s.miso, s.out >> 7)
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
                p.put(s.miso, s.out >> (7 - s.n) & 1)
        if cs:
            p.put(s.miso, 1)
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


class Bench:
    """Golden model + external models, for developing firmware without an RTL simulator."""
    def __init__(s, *models):
        s.chip, s.pads, s.models = Chip(), Pads(), list(models)

    def tick(s, n=1, wr=None, pop=None):
        for _ in range(n):
            s.pads.update(*s.chip.pads())
            for m in s.models:
                m.step(s.pads)
            s.chip.step(s.pads.ui, s.pads.uio_in(), wr, pop)
            wr = pop = None

    def wr(s, addr, *words, space=SP_REG):
        for i, w in enumerate(words):
            s.tick(wr=(space, addr + (i if space == SP_PROG else 0), w))

    def rd(s, addr):
        v = s.chip.peek(addr)
        if addr >> 4 < 4 and addr & 15 == R_FIFO and v:
            s.tick(pop=addr)
        return v

    def load(s, image, base=0):
        s.wr(base, *image, space=SP_PROG)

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
