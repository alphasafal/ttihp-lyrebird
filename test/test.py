# SPDX-License-Identifier: Apache-2.0
"""RTL tests for Lyrebird.

Two independent checks run at once:
  1. Protocol level: the chip talks to independent device models (lyre/models.py).
  2. Clock level:   the golden model (lyre/sim.py) runs in lock-step with the RTL and every
     architectural register of every engine is compared after every clock edge.
In gate-level simulation the internals are not visible, so only check 1 runs.
"""
import collections, itertools, os, random
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer
from cocotb.task import bridge, resume

from lyre.isa import *
from lyre.isa import OPS, MISC, JMP, ALU, SRC, EVT, SACT
from lyre.asm import assemble, link, min_period
from lyre.sim import Chip
from lyre.models import Pads, BusPads, UartMon, UartDrv, SpiTarget, I2cTarget, Ws2812Mon, OneWireDev, SpiCtrl, Ps2Dev, I2cCtrl, ManchesterMon, ManchesterDrv, I2cTiming, EthMon, SwdTarget, CanSender, JtagTap
from lyre import eth
from lyre.usb import UsbPort, UsbHost

from pathlib import Path
FW = lambda n: (Path(__file__).resolve().parent.parent / "fw" / (n + ".s")).read_text()
CS, SCK, MOSI = ("ui", 0), ("ui", 1), ("ui", 2)
RST_SYNC = 2          # clocks between rst_n going high and the chip leaving reset
FIELDS = [("pc", 9), ("r0", 16), ("r1", 16), ("r2", 16), ("r3", 16), ("t", 16), ("p", 16),
          ("out", 4), ("oe", 4), ("c", 1), ("late", 1), ("stale", 1), ("chain", 1), ("prev", 8),
          ("cnt", 8), ("step", 1), ("link", 9), ("acc", 8), ("bub", 1), ("ldp", 1), ("ldd", 2),
          ("txn", 5), ("rxn", 5), ("run", 1), ("rst", 1), ("txo", 1), ("rxo", 1)]
DBG_W = 176           # bits of the debug vector per engine


class Env:
    """Clock, reset, the outside world, the SPI host and the lock-step golden model."""

    def __init__(s, dut, half=4):
        s.dut, s.half = dut, half
        s.core = getattr(dut.user_project, "core", None)       # None in gate-level simulation
        s.checked, s.cov = 0, None
        s._fresh()

    def _fresh(s, *models, pads=None):
        s.pads, s.models, s.n = pads or Pads(), list(models), 0
        s.iss = Chip() if s.core is not None else None

    async def start(s, *models, pads=None):
        s._fresh(*models, pads=pads)
        d = s.dut
        d.ena.value, d.rst_n.value, d.ui_in.value, d.uio_ext.value = 1, 0, s.pads.ui, 0xFF
        s.clock = cocotb.start_soon(Clock(d.clk, 25, unit="ns").start())
        cocotb.start_soon(s._loop())
        await s.wait(12)
        return s

    async def restart(s, *models, pads=None):
        """Reset the chip (and the golden model) and attach a new set of external devices."""
        s._fresh(*models, pads=pads)
        await s.wait(12)

    async def _loop(s):
        d, c = s.dut, s.core
        while True:
            await FallingEdge(d.clk)
            s.n += 1
            if s.n <= 6:                                  # hold reset for a few clocks
                d.rst_n.value = int(s.n == 6)
                d.ui_in.value, d.uio_ext.value = s.pads.ui, s.pads.ext
                if s.n < 6:
                    continue
            uo, uio_o, uio_oe = int(d.uo_out.value), int(d.uio_out.value), int(d.uio_oe.value)
            if s.iss and s.n > 6 + RST_SYNC:
                s._compare(uo, uio_o, uio_oe)
            s.pads.update(uo, uio_o, uio_oe)
            for m in s.models:
                m.step(s.pads)
            d.ui_in.value, d.uio_ext.value = s.pads.ui, s.pads.ext
            if s.iss and s.n >= 6 + RST_SYNC:             # mirror the host port's bus activity
                wr = pop = mrd = claim = None
                space, addr = int(c.h_space.value), int(c.h_addr.value)
                if int(c.h_wr.value):
                    wr = (space, addr if space == SP_PROG else addr & 255, int(c.h_wdata.value), int(c.h_bcast.value))
                if int(c.h_pop.value):
                    pop = addr & 255
                if int(c.h_mrd.value):
                    mrd = addr
                if int(c.h_claim.value):
                    claim = addr & 255
                before = [(u.out, u.oe) for u in s.iss.u]
                s.iss.step(s.pads.ui, s.pads.uio_in(), wr, pop, miso=uo >> 3 & 1, mrd=mrd, claim=claim)
                if s.cov is not None:
                    for u, w, pre in zip(s.iss.u, s.iss.executed, before):
                        s.cov.update(bins(w, u, pre) if w is not None else [])
                        s.cov.update([("tx level", len(u.tx)), ("rx level", len(u.rx)), ("late", u.late),
                                      ("tx overflow", u.tx_ovf), ("rx overflow", u.rx_ovf), ("held", u.bub)])

    def _compare(s, uo, uio_o, uio_oe):
        """RTL state after the last clock edge must equal the golden model's."""
        dbg, bad = int(s.core.dbg.value), []
        for e, u in enumerate(s.iss.u):
            exp = u.state()
            exp.update(r0=u.r[0], r1=u.r[1], r2=u.r[2], r3=u.r[3], run=u.run, rst=u.rst)
            v = dbg >> (DBG_W * e)
            for name, width in FIELDS:
                got, v = v & ((1 << width) - 1), v >> width
                if got != exp[name]:
                    bad.append(f"engine {e} {name}: rtl={got:#x} model={exp[name]:#x}")
        pads = s.iss.pads()
        for name, got, exp in (("uo_out", uo & ~8, pads[0]), ("uio_out", uio_o, pads[1]),
                               ("uio_oe", uio_oe, pads[2]), ("flags", int(s.core.flags.value), s.iss.flags)):
            if got != exp:
                bad.append(f"{name}: rtl={got:#x} model={exp:#x}")
        assert not bad, f"clock {s.n}: RTL and golden model disagree: " + "; ".join(bad)
        s.checked += 1

    # ------------------------------------------------------------- time
    async def wait(s, n=1):
        for _ in range(n):
            await FallingEdge(s.dut.clk)

    async def until(s, cond, limit=400000):
        for _ in range(limit):
            if cond():
                return
            await FallingEdge(s.dut.clk)
        raise AssertionError("timeout waiting for condition")

    # --------------------------------------------------- SPI host port
    async def xfer(s, tx, bits=None, lead=None, hold=None, gap=None):
        """One SPI frame. bits: deselect after this many bits (an aborted transfer).
        lead: clocks from chip select low to the first SCK edge; hold: clocks from the last
        rising SCK edge to chip select high; gap: clocks chip select stays high afterwards."""
        p, rx = s.pads, []
        p.put(CS, 0)
        await s.wait(s.half if lead is None else lead)
        last = (len(tx) - 1, 0)
        for k, byte in enumerate(tx):
            v = 0
            for i in range(7, -1, -1):
                if bits is not None and 8 * k + 7 - i >= bits:
                    break
                p.put(MOSI, byte >> i & 1); p.put(SCK, 0)
                await s.wait(s.half)
                v = v << 1 | (int(s.dut.uo_out.value) >> 3 & 1)
                p.put(SCK, 1)
                await s.wait(hold if hold is not None and (k, i) == last else s.half)
            rx.append(v)
        p.put(SCK, 0)
        if hold is None:
            await s.wait(s.half)
        p.put(CS, 1)
        await s.wait(s.half if gap is None else gap)
        return rx

    async def wr(s, addr, *words, space=SP_REG, bcast=False):
        """Memory addresses are engine << 9 | word; bcast writes the words to all four engines."""
        await s.xfer([0x80 | bcast << 4 | (addr >> 8) << 1 | space, addr & 255] + [b for w in words for b in (w >> 8, w & 255)])

    async def rd(s, addr, n=1, space=SP_REG):
        r = (await s.xfer([(addr >> 8) << 1 | space, addr & 255] + [0] * (2 * n)))[2:]
        return [r[2 * i] << 8 | r[2 * i + 1] for i in range(n)]

    async def load(s, image, base=0, eng=None):
        """Write a program into one engine's memory, or (eng=None) the same image into all four."""
        await s.wr((eng or 0) << AW | base, *image, space=SP_PROG, bcast=eng is None)

    async def push(s, e, *data):
        await s.wr(e << 4 | R_FIFO, *data)

    async def pop(s, e):
        v = (await s.rd(e << 4 | R_FIFO))[0]
        return v & 255 if v >> 15 else None

    async def recv(s, e, n, limit=300000):
        """Pop n bytes from engine e, polling until they arrive (at most `limit` clocks)."""
        got, start = [], s.n
        while s.n - start < limit:
            v = await s.pop(e)
            if v is not None:
                got.append(v)
                if len(got) == n:
                    return got
        raise AssertionError(f"timeout waiting for FIFO data from engine {e}: got {got}")

    async def setup(s, e, entry, period, ins=(0, 0, 0, 0), od=0, oinit=0, presc=0, pins=()):
        """Configure engine e and start it. pins: {output pin index: slot}."""
        b = e << 4
        await s.wr(b | R_ENTRY, entry); await s.wr(b | R_PERIOD, period); await s.wr(b | R_PRESC, presc)
        await s.wr(b | R_INSEL, ins[0] | ins[1] << 5 | ins[2] << 10)
        await s.wr(b | R_INSEL2, ins[3] | od << 8 | oinit << 12)
        await s.wr(b | R_CTRL, 2)
        for pin, slot in dict(pins).items():
            await s.wr(R_PINMAP + pin, pinmap(e, slot))
        await s.wr(b | R_CTRL, 1)


@cocotb.test()
async def test_two_line_receiver(dut):
    """Decode MSB-first bytes on two independently driven pulse inputs."""
    env = await Env(dut).start()
    for k in (3, 4):
        env.pads.put(("ui", k), 1)
    await env.load(assemble(FW("two_line_rx"))[0])
    await env.setup(0, 0, 0, ins=(3, 4, 0, 0))
    await env.wait(24)
    rng = random.Random(7)
    for byte in range(256):
        edges = []
        for bit in range(7, -1, -1):
            k = 3 + ((byte >> bit) & 1)
            edges.append((env.n, k))
            env.pads.put(("ui", k), 0)
            await env.wait(rng.randint(6, 15))
            env.pads.put(("ui", k), 1)
            await env.wait(rng.randint(9, 30))
        got = await env.pop(0)
        assert got == byte, (byte, got)
        if byte == 0xA5:
            dut._log.info("two-line RX falling edges (stimulus clock, ui pin) %s, FIFO=%02x", edges, got)


def rnd(n):
    return [random.randrange(256) for _ in range(n)]

def rnd16(n):
    return [random.randrange(1 << 16) for _ in range(n)]


@cocotb.test()
async def test_host_port(dut):
    """ID, register read-back, program memory write and read-back."""
    env = await Env(dut).start()
    assert await env.rd(R_ID) == [ID]
    image = [random.randrange(1 << 16) for _ in range(MEM)]
    await env.load(image)                                    # the same words into all four memories
    assert await env.rd(0, MEM, space=SP_PROG) == image
    for e in (1, 2, 3):
        assert await env.rd(maddr(e, 250), 12, space=SP_PROG) == image[250:262]
    own = [rnd16(6) for _ in range(4)]                       # then different words in each
    for e in (2, 0, 3, 1):
        await env.load(own[e], base=509 - 3 * e, eng=e)
    for e in range(4):
        exp = list(image)
        exp[509 - 3 * e:515 - 3 * e] = own[e][:3 + 3 * e]
        assert await env.rd(maddr(e, 490), 22, space=SP_PROG) == exp[490:512], e
    # a write that runs past the end of one memory continues in the next engine's
    assert await env.rd(maddr(1, 0), 3, space=SP_PROG) == own[0][3:] and await env.rd(maddr(2, 0), 1, space=SP_PROG) == image[:1]
    for addr, val in ((R_ENTRY, 0x155), (R_PERIOD, 0xBEEF), (R_PRESC, 0x3CA5), (R_INSEL, 0x7ABC),
                      (R_INSEL2, 0x5A1F), (0x30 | R_PERIOD, 0x1234), (R_PINMAP + 9, 0x6B), (R_FLAGS, 0xC3)):
        await env.wr(addr, val)
        assert await env.rd(addr) == [val], hex(addr)
    pins = (await env.rd(R_PINS))[0]
    assert pins >> 8 == 0xFF and pins & 8                    # pulled-up uio pads, UART RX idle
    assert await env.pop(0) is None
    # Reading or writing an engine's memory while it runs takes the memory away from it for
    # two clocks per word and disturbs nothing else (lock-step checks that).
    await env.load(assemble("top: addi r0, 1\n xor r1, r0\n addi r2, 1\n addi r3, 2\n jmp top")[0])
    for e in range(4):
        await env.setup(e, 0, (0, 1, 5, 0)[e], presc=(0, 0, 0, 3)[e])   # undoes the register tests above
    for e in range(4):
        assert await env.rd(maddr(e, 0x20), 4, space=SP_PROG) == image[0x20:0x24]
        await env.load([0x1234 + e], base=300, eng=e)
        assert (await env.rd(e << 4 | R_CTRL))[0] & 1
    assert await env.rd(maddr(3, 300), 1, space=SP_PROG) == [0x1237]


@cocotb.test()
async def test_host_port_corner_cases(dut):
    """A single step that falls inside a program read-back runs the right instruction, and a
    FIFO read the host abandons before the last bit loses nothing."""
    env = await Env(dut).start()
    await env.load(assemble("ldi r0, 0x11\n" + "ldi r0, 0xEE\n" * 7)[0])
    await env.wr(R_PRESC, 255)
    for d in range(0, 256, 32):                              # move the prescaler tick across the read
        await env.wr(R_CTRL, 2); await env.wr(R_CTRL, 0)     # reset, stopped, PC = 0
        await env.wait(d)
        await env.wr(R_CTRL, 4)                              # one step, on the next prescaler tick
        await env.rd(1, 6, space=SP_PROG)
        assert (await env.rd(R_CTRL))[0] >> 7 == 1           # the step happened ...
        assert await env.rd(R_R0) == [0x11]                  # ... and ran address 0, not the word being read
    # The exact clock: a step is taken on a prescaler tick, and if the host has the memory on
    # that very clock (or the one after, while the memory reads the instruction again) the step
    # waits for the next tick. It is not lost and it does not run the word the host asked for.
    # Each step toggles a pin, so the clock it ran on is visible from outside.
    class Edges:
        def __init__(s, pin): s.pin, s.level, s.at = pin, 0, []
        def step(s, p):
            if p.get(s.pin) != s.level: s.level ^= 1; s.at.append(p.cycle)
    tick, seen = 160, Edges(("uo", 4))
    await env.restart(seen)
    await env.load(assemble("ldi r0, 200\n tld r0\n" + "tgl 0\n" * 198 + ".org 300\n" + "jmp 250\n" * 4)[0])
    await env.setup(0, 0, 0, presc=tick - 1, pins={4: 0})
    await env.wr(R_CTRL, 2); await env.wr(R_CTRL, 0)         # reset, stopped, PC = 0
    for _ in range(2):                                       # two steps set the timer to 200
        await env.wr(R_CTRL, 4)
        await env.wait(tick + 8)
    seen.at.clear()
    await env.wr(R_CTRL, 4)
    await env.wait(tick + 8)
    grid, steps, held = seen.at[0], 1, []                    # one step has run: this is where the ticks are
    for phase in range(68, 90):                              # the read's first access lands on a tick at 78
        await env.until(lambda: (env.pads.cycle - grid) % tick == phase)
        await env.wr(R_CTRL, 4)
        end = env.pads.cycle
        await env.rd(maddr(0, 300), 1, space=SP_PROG)
        await env.wait(tick)
        steps += 1
        assert len(seen.at) == steps, f"phase {phase}: the step was lost"
        if seen.at[-1] - end > tick:
            held.append(phase)
    dut._log.info(f"steps held back by a read-back: at phases {held}")
    assert (await env.rd(R_CTRL))[0] >> 7 == steps + 2       # every step ran one 'tgl', never the word being read
    assert len(held) == 2, held                              # the memory access and the clock after it
    # A step is one engine clock, also when it had to wait for the memory: the timer has
    # counted the steps and nothing else. (A step that waited used to count twice.)
    assert (await env.rd(R_T))[0] == 200 - steps
    await env.load(assemble("ldi r0, 0x5A\npush r0\nldi r0, 0xA5\npush r0\nhalt")[0])
    await env.setup(0, 0, 0)
    await env.wait(20)
    for bits in (17, 20, 31):                                # command + address + part of the word
        await env.xfer([SP_REG, R_FIFO, 0, 0], bits=bits)
    assert [await env.pop(0) for _ in range(3)] == [0x5A, 0xA5, None]


@cocotb.test()
async def test_uart(dut):
    """UART TX and RX at 115200 baud (33 MHz clock) and at clk/16, cycle-exact bit timing."""
    env = await Env(dut).start()
    for div in (286, 16):
        mon, drv = UartMon(("uo", 4), div), UartDrv(("ui", 3), div)
        await env.restart(mon, drv)
        image, entry = link({"tx": FW("uart_tx"), "rx": FW("uart_rx")})
        await env.load(image)
        await env.setup(0, entry["tx"], div - 1, oinit=1, pins={4: 0})   # TX on uo_out[4]
        await env.setup(1, entry["rx"], div - 1, ins=(UI(3), 0, 0, 0))   # RX on ui_in[3]
        data = rnd(4)
        await env.push(0, *data)
        await env.until(lambda: len(mon.bytes) == 4)
        assert mon.bytes == data and mon.exact and not mon.errors
        for x in rnd(3):
            drv.send(x)
            assert await env.recv(1, 1) == [x]
        drv.send(0x42, bad_stop=True)                                    # framing error is dropped
        await env.until(lambda: drv.idle)
        await env.wait(2 * div)
        assert await env.pop(1) is None
        drv.send(0x00, 0xFF, 0x55, 0xAA)                                 # back to back, no idle bits
        await env.until(lambda: drv.idle)
        await env.wait(2 * div)
        assert await env.recv(1, 4) == [0x00, 0xFF, 0x55, 0xAA]
        assert not (await env.rd(R_CTRL))[0] & 0x10, "TX engine missed a deadline"
        dut._log.info(f"uart div={div}: {env.checked} clocks compared with the golden model")
    for div, err in ((8, -0.015), (8, 0.02), (16, -0.02), (16, 0.02)):  # a sender with its own clock
        drv = UartDrv(("ui", 3), div, err=err, phase=random.random())
        await env.restart(drv)
        await env.load(assemble(FW("uart_rx"))[0])
        await env.setup(1, 0, div - 1, ins=(UI(3), 0, 0, 0))
        await env.wait(4 * div)
        data = rnd(4)
        drv.send(*data)                                                  # back to back
        await env.until(lambda: drv.idle)
        await env.wait(2 * div)
        assert await env.recv(1, 4) == data, (div, err)
    data = list(range(0x41, 0x44 + FIFO_DEPTH))                          # three frames too many, nobody reading
    drv.send(*data)
    await env.until(lambda: drv.idle)
    await env.wait(2 * div)
    assert (await env.rd(R_FLAGS))[0] & 0x80, "overrun flag set by the firmware"
    assert (await env.rd(0x10 | R_FSTAT))[0] == RX_OVF | FIFO_DEPTH << 8, "overrun flag of the FIFO"
    await env.wr(0x10 | R_FSTAT, RX_OVF)                                 # write 1 to clear
    assert (await env.rd(0x10 | R_FSTAT))[0] == FIFO_DEPTH << 8
    assert await env.recv(1, FIFO_DEPTH) == data[:FIFO_DEPTH]
    drv.send(0x5A)                                                       # still in step
    assert await env.recv(1, 1) == [0x5A] and await env.pop(1) is None


@cocotb.test()
async def test_spi(dut):
    """SPI controller in all four modes against an independent SPI peripheral."""
    env = await Env(dut).start()
    # (mode, PERIOD, clocks the peripheral takes to answer): the usual case, then the limits
    for mode, period, delay in [(m, 3, 0) for m in range(4)] + [(0, 1, 0), (2, 1, 0), (0, 2, 1), (2, 2, 1), (1, 2, 0), (3, 3, 1)]:
        data, reply = rnd(4), rnd(4)
        tgt = SpiTarget(cs=("uio", 0), sck=("uio", 3), mosi=("uio", 1), miso=("uio", 2), mode=mode, reply=list(reply), delay=delay)
        await env.restart(tgt)
        await env.load(assemble(FW("spi_cpha%d" % (mode & 1)))[0])
        await env.setup(2, 0, period, ins=(UIO(2), 0, 0, 0), oinit=4 | (mode >> 1) << 1, pins={8: 2, 9: 0, 11: 1})
        await env.push(2, len(data))
        got = []
        for x in data:
            await env.push(2, x)
            got += await env.recv(2, 1)
        await env.wait(40)
        assert tgt.rx == data and got == reply and tgt.frames == 1, (mode, period, delay, tgt.rx, data, got, reply)


START, NODATA, READ, NAK, STOP = 1, 2, 4, 8, 16

@cocotb.test()
async def test_i2c(dut):
    """I2C controller: write, repeated start, read, NAK, clock stretching, absent device, with
    every interval on the wires checked against the Fast-mode minimums (40 MHz clock)."""
    tgt = I2cTarget(("uio", 6), ("uio", 7), 0x50, stretch=97)
    tm = I2cTiming(("uio", 6), ("uio", 7), 40e6, "fm")
    env = await Env(dut).start(tgt, tm)
    await env.load(assemble(FW("i2c_ctrl"))[0])
    await env.setup(3, 0, 26, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})  # 357 kHz at 40 MHz

    async def i2c(cmd, data=None):
        await env.push(3, cmd, *([] if data is None else [data]))
        return (await env.recv(3, 1))[0]

    assert await i2c(START, 0xA0) == 0
    assert await i2c(0, 0x10) == 0
    assert await i2c(0, 0xDE) == 0
    assert await i2c(STOP, 0xAD) == 0
    assert await i2c(START, 0xA0) == 0
    assert await i2c(0, 0x10) == 0
    assert await i2c(START, 0xA1) == 0
    assert await i2c(READ) == 0xDE
    assert await i2c(READ | NAK | STOP) == 0xAD
    assert await i2c(START | STOP, 0x42 << 1) == 1          # nobody at this address
    await env.wait(400)
    assert tgt.mem == {0x10: 0xDE, 0x11: 0xAD} and tgt.starts == 4 and tgt.stops == 3
    assert all(tm.seen.values()) and not tm.bad, tm.bad[:3]


@cocotb.test()
async def test_all_protocols_at_once(dut):
    """Four engines, four protocols, one chip: UART TX + UART RX + SPI + I2C concurrently."""
    div = 64
    mon, drv = UartMon(("uo", 4), div), UartDrv(("ui", 3), div, gap=div)
    spi = SpiTarget(cs=("uio", 0), sck=("uio", 3), mosi=("uio", 1), miso=("uio", 2), mode=0, reply=[0xC0, 0xFF, 0xEE])
    i2c = I2cTarget(("uio", 6), ("uio", 7), 0x50)
    env = await Env(dut).start(mon, drv, spi, i2c)
    image, entry = link({"tx": FW("uart_tx"), "rx": FW("uart_rx"), "spi": FW("spi_cpha0"), "i2c": FW("i2c_ctrl")})
    dut._log.info(f"image: {len(image)} of {MEM} words")
    await env.load(image)
    await env.setup(0, entry["tx"], div - 1, oinit=1, pins={4: 0})
    await env.setup(1, entry["rx"], div - 1, ins=(UI(3), 0, 0, 0))
    await env.setup(2, entry["spi"], 5, ins=(UIO(2), 0, 0, 0), oinit=4, pins={8: 2, 9: 0, 11: 1})
    await env.setup(3, entry["i2c"], 21, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})
    drv.send(0x31, 0x32, 0x33)                               # arrives while everything else runs
    await env.push(0, 0x4C, 0x59)
    await env.push(2, 3, 0x9F, 0x00, 0x00)
    await env.push(3, START, 0xA0)
    await env.push(3, STOP, 0x07)
    assert await env.recv(3, 2) == [0, 0]
    assert await env.recv(2, 3) == [0xC0, 0xFF, 0xEE] and spi.rx == [0x9F, 0, 0]
    assert await env.recv(1, 3) == [0x31, 0x32, 0x33]
    await env.until(lambda: len(mon.bytes) == 2)
    assert mon.bytes == [0x4C, 0x59] and mon.exact and i2c.ptr == 7
    for e in range(4):
        assert not (await env.rd(e << 4 | R_CTRL))[0] & 0x10, f"engine {e} missed a deadline"


@cocotb.test()
async def test_four_more_protocols(dut):
    """WS2812 LEDs, 1-Wire, SPI in the target role and a PS/2 receiver, concurrently. None of
    them needed a hardware change: they are firmware for the same chip."""
    # WS2812 third of a bit (one LED byte = 24 ticks must outlast one host FIFO write, 128
    # clocks here); 1-Wire microsecond
    tick, us = 8, 4
    leds = Ws2812Mon(("uo", 5), thr=3 * tick // 2, latch=20 * tick)
    ow = OneWireDev(("uio", 5), us, nwrite=1, reply=[0xB7])
    spi = SpiCtrl(cs=("ui", 6), sck=("ui", 4), mosi=("ui", 5), miso=("uio", 4), half=10)
    kbd = Ps2Dev(clk=("uio", 2), data=("uio", 3), half=30)
    env = await Env(dut).start(leds, ow, spi, kbd)
    image, entry = link({n: FW(n) for n in ("ws2812", "onewire", "spi_target", "ps2_rx")})
    dut._log.info(f"image: {len(image)} of {MEM} words")
    await env.load(image)
    await env.setup(0, entry["ws2812"], tick - 1, pins={5: 0})
    await env.setup(1, entry["onewire"], us - 1, ins=(UIO(5), 0, 0, 0), od=1, oinit=1, pins={13: 0})
    await env.setup(2, entry["spi_target"], 0, ins=(UI(4), UI(5), UI(6), 0), pins={12: 0})
    await env.setup(3, entry["ps2_rx"], 0, ins=(UIO(2), UIO(3), 0, 0))
    await env.push(2, 0xA1, 0xB2, 0xC3)                      # SPI replies, ready before the frame
    await env.push(0, 0x00, 0xFF, 0x5A)                      # one LED: green 0, red 255, blue 0x5A
    await env.push(1, 0)                                     # 1-Wire reset
    spi.send([0x10, 0x20, 0x30])
    kbd.send(0x1C, 0xF0, 0x1C)
    assert await env.recv(1, 1) == [0]                       # presence
    await env.push(1, 1, 0xCC)
    assert await env.recv(1, 1) == [0xCC]
    await env.push(1, 1, 0xFF)
    assert await env.recv(1, 1) == [0xB7] and ow.written == [0xCC]
    assert await env.recv(3, 3) == [0x1C, 0xF0, 0x1C]
    await env.until(lambda: spi.idle and leds.frames)
    assert await env.recv(2, 3) == [0x10, 0x20, 0x30] and spi.got == [0xA1, 0xB2, 0xC3]
    assert spi.unstable == 0                                 # MISO only moves while SCK is low
    assert leds.frames == [bytes([0x00, 0xFF, 0x5A])] and set(leds.periods) == {3 * tick}
    for e in range(4):
        assert not (await env.rd(e << 4 | R_CTRL))[0] & 0x10, f"engine {e} missed a deadline"


@cocotb.test()
async def test_i2c_target(dut):
    """The chip as an I2C peripheral (address 0x42) for an independent controller model."""
    ctl = I2cCtrl(scl=("uio", 6), sda=("uio", 7), half=12)
    env = await Env(dut).start(ctl)
    await env.load(assemble(FW("i2c_target"))[0])
    await env.setup(1, 0, 0, ins=(UIO(7), UIO(6), 0, 0), od=1, oinit=1, pins={15: 0})
    await env.push(1, 0x42 << 1, 0x11, 0x22)
    ctl.start(); ctl.write(0x50 << 1); ctl.stop()                  # another address: ignored
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0xDE); ctl.write(0xAD)
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.read(nak=True); ctl.stop()
    await env.until(lambda: ctl.idle)
    assert ctl.acks == [False, True, True, True, True] and ctl.got == [0x11, 0x22]
    assert await env.recv(1, 2) == [0xDE, 0xAD]
    ctl.start(); ctl.write(0x42 << 1)                               # host not reading: the FIFO fills,
    for x in range(1, FIFO_DEPTH + 2):                              # the byte after that must be NACKed
        ctl.write(x)
    ctl.stop()
    await env.until(lambda: ctl.idle)
    assert ctl.acks[5:] == [True] * (FIFO_DEPTH + 1) + [False]
    assert await env.recv(1, FIFO_DEPTH) == list(range(1, FIFO_DEPTH + 1))
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0x99); ctl.stop()  # and the bus still works
    await env.until(lambda: ctl.idle)
    del ctl.acks[5:7 + FIFO_DEPTH]
    assert ctl.acks[5:] == [True, True] and await env.recv(1, 1) == [0x99]
    await env.push(1, 0x11)                                         # a controller that ACKs its
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.stop()   # last byte and then stops
    await env.until(lambda: ctl.idle)
    await env.push(1, 0x00)
    ctl.start(); ctl.write(0x20 << 1); ctl.write(0xF0); ctl.stop()  # not for us: stay off the bus
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.read()   # a read cut short by ...
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0x77); ctl.stop()  # ... a repeated START
    await env.until(lambda: ctl.idle)
    assert ctl.acks[7:] == [True, False, False, True, True, True], ctl.acks[7:]
    assert ctl.got[2:] == [0x11, 0x00, 0xFF] and await env.recv(1, 1) == [0x77]


@cocotb.test()
async def test_manchester_clock_recovery(dut):
    """Manchester out on one engine (every edge on the half-bit grid) and in on another, from a
    transmitter whose clock runs 7% slow: the receiver re-phases its bit clock in firmware."""
    half, quarter = 10, 10
    mon = ManchesterMon(("uo", 6), half)
    drv = ManchesterDrv(("ui", 7), 4 * quarter * 1.07)
    env = await Env(dut).start(mon, drv)
    image, entry = link({"tx": FW("manchester_tx"), "rx": FW("manchester_rx")})
    await env.load(image)
    await env.setup(0, entry["tx"], half - 1, pins={6: 0})
    await env.setup(1, entry["rx"], quarter - 1, ins=(UI(7), 0, 0, 0))
    await env.push(1, quarter - 1)
    data = [0x4C, 0x59, 0x52, 0x45]
    drv.send([0x55, 0x55, 0xD5] + data)
    await env.push(0, 0x55, 0x55, 0xD5, *data)
    assert await env.recv(1, len(data)) == data
    await env.until(lambda: drv.idle)
    await env.wait(40 * half)
    assert mon.data() == bytes(data) and set(mon.gaps[:-1]) <= {half, 2 * half}
    assert not (await env.rd(R_CTRL))[0] & 0x10


@cocotb.test()
async def test_deadline_monitor_and_debug(dut):
    """The LATE flag agrees with the assembler's static bound; single-step and register read."""
    src = "top: @ tgl 0\n nop\n nop\n nop\n @ tgl 0\n jmp top"
    words = assemble(src)[0]
    bound = min_period(words)[0]
    assert bound == 3
    env = await Env(dut).start()
    await env.load(words)
    for period, late in ((bound, 0), (bound - 1, 1)):
        await env.setup(0, 0, period)
        await env.wait(60)
        assert (await env.rd(R_CTRL))[0] >> 4 & 1 == late
    # single-step a small program and watch the registers through the host port
    await env.load(assemble("ldi r0, 0x12\n ldih r0, 0x34\n mov r1, r0\n addi r1, -1\n swap r2, r1\n halt")[0])
    await env.wr(R_CTRL, 2)
    await env.wr(R_CTRL, 0)                                  # out of reset, not running
    seen = []
    for _ in range(5):
        await env.wr(R_CTRL, 4)                              # step
        seen.append([(await env.rd(R_R0 + i))[0] for i in range(3)])
    assert seen[-1] == [0x3412, 0x3411, 0x1134], seen
    assert (await env.rd(R_CTRL))[0] >> 7 == 5
    await env.wr(R_CTRL, 1)                                  # let it run into the HALT
    await env.wait(4)
    ctrl = (await env.rd(R_CTRL))[0]
    assert ctrl >> 7 == 6 and not ctrl & 1, "HALT must stop the engine after itself"
    # Loads and stores, single-stepped: each takes one step (its second clock passes by itself
    # while the engine is stopped), and the loaded word arrives although the engine does not run.
    image, sym = assemble("ldi r1, d\n ldm r0, [r1]+\n stm r0, [r1]\n ldm r2, [r1]\n halt\nd: .word 0x5AC3\n .word 0\n .word 0")
    await env.load(image)                                    # (the last word is there because a host read fetches one ahead)
    await env.wr(R_CTRL, 2)
    await env.wr(R_CTRL, 0)
    seen = []
    for _ in range(4):
        await env.wr(R_CTRL, 4)
        seen.append(((await env.rd(R_CTRL))[0] >> 7, (await env.rd(R_R0))[0], (await env.rd(R_R0 + 2))[0]))
    assert seen == [(1, 0, 0), (2, 0x5AC3, 0), (3, 0x5AC3, 0), (4, 0x5AC3, 0x5AC3)], seen
    assert await env.rd(maddr(0, sym["d"] + 1), 1, space=SP_PROG) == [0x5AC3]


@cocotb.test()
async def test_pin_turnaround(dut):
    """One bidirectional pin: drive low, release (pulled high outside), drive again."""
    env = await Env(dut).start()
    await env.load(assemble(FW("turnaround"))[0])
    await env.setup(0, 0, 7, ins=(UIO(5), 0, 0, 0), pins={13: 0})
    assert await env.recv(0, 3) == [0, 1, 0]
    assert int(dut.uio_oe.value) >> 5 & 1 and not int(dut.uio_out.value) >> 5 & 1


@cocotb.test()
async def test_host_races(dut):
    """Two sides touching the same thing on the same clock."""
    env = await Env(dut).start()
    # 1. An engine pushes one byte per host poll, one clock later each time, so the push lands
    #    on every phase of the read frame, including the gap between the host being told
    #    "empty" and the read being committed. No byte may be lost or repeated.
    frame = 67 * env.half                                    # clocks one pop() takes
    await env.load(assemble("top: @ push r0\n addi r0, 1\n jmp top")[0])
    await env.setup(0, 0, frame)                             # one push every frame + 1 clocks
    got = await env.recv(0, frame + 12, limit=2 * frame * (frame + 12))
    assert got == [i & 255 for i in range(len(got))]

    # 2. Reading any other register never disturbs a FIFO, whatever value comes back.
    await env.restart()
    await env.load(assemble("ldw r1, 0x8001\n ldi r0, 0xA0\n push r0\n addi r0, 1\n push r0\n"
                            " addi r0, 1\n push r0\n halt")[0])
    await env.setup(1, 0, 0x8000)
    await env.wait(20)
    assert await env.rd(0x10 | R_PERIOD) == [0x8000] and await env.rd(0x10 | R_R0 + 1) == [0x8001]
    assert (await env.rd(0x10 | R_FSTAT))[0] == 3 << 8
    assert await env.recv(1, 3) == [0xA0, 0xA1, 0xA2]

    # 3. Engines set, clear and toggle the same flag on the same clock while the host writes
    #    the flags and a period register that an engine is also writing. The golden model
    #    (in lock-step) defines who wins; set beats clear, the host beats everyone.
    await env.restart()
    image, entry = link({"set": "a: setf 3\n setf 3\n setf 3\n jmp a", "clr": "b: clrf 3\n jmp b",
                         "tgl": "c: tglf 3\n tglf 5\n jmp c", "pld": "ldi r0, 7\nd: pld r0\n jmp d"})
    await env.load(image)
    for e, name in enumerate(("set", "clr", "tgl", "pld")):
        await env.setup(e, entry[name], 0)
    for _ in range(12):
        await env.wr(R_FLAGS, random.randrange(256))
        await env.wr(0x30 | R_PERIOD, random.randrange(1 << 16))
        await env.wait(random.randrange(7))
    await env.wr(0x20 | R_CTRL, 0)                           # stop the toggler and the clearer
    await env.wr(0x10 | R_CTRL, 0)
    await env.wait(8)
    assert (await env.rd(R_FLAGS))[0] & 8

    # 4. The host rewrites program words while engines execute them, so writes land on the
    #    clock an instruction is fetched, executed, jumped to, or (in reset) loaded from ENTRY.
    #    Lock-step checks every engine against the model, which simply reads mem[pc].
    await env.restart()
    loop = assemble("top: addi r0, 1\n @ xor r1, r0\n addi r2, 3\n jmp top")[0]   # '@': stalls too
    alt = assemble("top: addi r0, -1\n @ or r1, r0\n addi r2, 5\n jmp top")[0]
    await env.load(loop + loop + loop + loop)
    for e in range(4):
        await env.setup(e, 4 * e, (0, 3, 17, 60)[e])
    for i in range(80):
        a = random.randrange(16)
        await env.wr(a, random.choice((loop, alt))[a % 4], space=SP_PROG, bcast=True)
        if i % 10 == 9:                                      # also while held in reset
            e = random.randrange(4)
            await env.wr(e << 4 | R_CTRL, 2)
            await env.wr(4 * e + random.randrange(3), alt[random.randrange(3)], space=SP_PROG, bcast=True)
            await env.wr(e << 4 | R_CTRL, 1)
    # The word at pc of a stopped engine is replaced, then single-stepped: the new one runs.
    await env.wr(0 << 4 | R_CTRL, 0)
    pc = (await env.rd(R_CTRL))[0] >> 7
    await env.wr(pc, assemble("ldi r3, 0xA5")[0][0], space=SP_PROG)
    await env.wr(R_CTRL, 4)
    await env.wait(4)
    assert (await env.rd(R_R0 + 3))[0] == 0xA5

    # 5. The host writes a byte into a full FIFO on the very clock the engine takes one out.
    #    The FIFO was full when the byte came, so it is refused and the overflow bit says so.
    #    A pin tells the engine when to pull; moving it a clock at a time puts the pull before,
    #    on and after the clock of the write.
    await env.restart()
    await env.load(assemble("top: wait in0.rise\n pull r0, nb\n jmp top")[0])
    await env.setup(0, 0, 0, ins=(UI(4), 0, 0, 0))
    await env.push(0, *range(FIFO_DEPTH))
    seen = []
    for d in range(64 * env.half - 6, 64 * env.half + 8):
        job = cocotb.start_soon(env.push(0, 0xEE))
        await env.wait(d)
        env.pads.put(("ui", 4), 1)
        await job
        env.pads.put(("ui", 4), 0)
        st = (await env.rd(R_FSTAT))[0]
        seen.append((st & 31, st >> 14 & 1))                 # bytes waiting, overflow
        await env.wr(R_FSTAT, TX_OVF)
        if st & 31 < FIFO_DEPTH:
            await env.push(0, 0x77)                          # full again for the next round
    dut._log.info(f"write into a full FIFO against a pull, (bytes waiting, overflow) per clock of delay: {seen}")
    assert set(seen) == {(FIFO_DEPTH, 0), (FIFO_DEPTH - 1, 1)}, seen      # never both a byte kept and one refused
    assert seen == sorted(seen, reverse=True), seen          # pull first: kept; from the same clock on: refused


# ---------------------------------------------------------------- functional coverage
def bins(w, u, pre):
    """Coverage bins hit by engine u executing instruction word w. Besides which variant ran,
    this records what it did: pre is (outputs, directions) before the clock."""
    op, b = w >> 11 & 15, w & 0x7FF
    out = [("op", OPS[op], "@" if w >> 15 else "free"), ("page", u.pc >> 8)]
    if w >> 15 and not (op == 0 and b >> 8 in (2, 3)): out.append(("period stretched", u.carry))
    out += [("output", "rise")] * bool(u.out & ~pre[0]) + [("output", "fall")] * bool(~u.out & pre[0])
    out += [("direction", "drive")] * bool(u.oe & ~pre[1]) + [("direction", "release")] * bool(~u.oe & pre[1])
    if 2 <= op <= 5: out.append(("branch", OPS[op], "taken" if u.taken else "not taken"))
    if op == 9: out.append(("wait fired", "B" if u.c else "A"))
    fifo = "push" if b >> 10 else "take" if b & 2 else "pull"
    if op == 13 and b & 1: out.append(("fifo nb", fifo, "ok" if u.c else "refused"))
    if op == 0: out.append(("misc", MISC[b >> 8]))
    elif op == 1: out.append(("jump", JMP[b >> 9]))
    elif op == 15: out.append(("mem", "stm" if b >> 10 else "ldm", "[r]+" if b >> 4 & 1 else "[r]"))
    elif op == 8: out.append(("alu", ALU[b >> 4 & 15] if (b >> 4 & 15) < len(ALU) else "rsvd"))
    elif op == 9: out += [("wait type", EVT[b >> 5 & 3]), ("wait source", SRC[b >> 7 & 7])]
    elif op == 10: out.append(("pin", ("out", "dir", "tgl", "reg")[b >> 8 & 3]))
    elif op in (11, 12):
        out.append((OPS[op], "msb" if b >> 10 else "lsb", "w16" if b >> 7 & 1 else "w8",
                    "ns" if b >> 6 & 1 else "shift", SACT[b >> 2 & 3] or "none"))
    elif op == 13: out.append(("fifo", fifo, "nb" if b & 1 else "blocking"))
    elif op == 14: out.append(("flag", ("clr", "set", "tgl", "rsvd")[b >> 8 & 3]))
    return out

ALL_BINS = set(
    [("op", o, k) for o in OPS for k in ("@", "free")] + [("page", 0), ("page", 1)]
    + [("jump", j) for j in JMP] + [("mem", o, a) for o in ("ldm", "stm") for a in ("[r]", "[r]+")]
    + [(k, v) for k in ("tx overflow", "rx overflow", "held", "period stretched") for v in (0, 1)]
    + [("misc", m) for m in MISC if m != "halt"] + [("alu", a) for a in ALU + ["rsvd"]]
    + [("wait type", t) for t in EVT] + [("wait source", x) for x in SRC]
    + [("pin", k) for k in ("out", "dir", "tgl", "reg")]
    + [(o, d, w, n, a) for o in ("SHO", "SHI") for d in ("msb", "lsb") for w in ("w16", "w8")
       for n in ("ns", "shift") for a in ("none", "clr", "set", "tgl")]
    + [("fifo", d, k) for d in ("push", "pull", "take") for k in ("nb", "blocking")]
    + [("flag", k) for k in ("clr", "set", "tgl", "rsvd")]
    + [(f, n) for f in ("tx level", "rx level") for n in range(FIFO_DEPTH + 1)] + [("late", 0), ("late", 1)]
    + [("output", k) for k in ("rise", "fall")] + [("direction", k) for k in ("drive", "release")]
    + [("branch", o, k) for o in ("DJNZ", "JZ", "JHI", "JLO") for k in ("taken", "not taken")]
    + [("wait fired", k) for k in "AB"]
    + [("fifo nb", d, k) for d in ("push", "pull", "take") for k in ("ok", "refused")])


def random_word(n_words):
    """A random instruction. Mostly legal encodings, sometimes arbitrary bits; never HALT so
    the engines keep running."""
    if random.random() < 0.08:
        w = random.randrange(1 << 16)
    else:
        op = random.choice([0, 1, 1, 2, 3, 4, 5, 6, 6, 7, 8, 8, 8, 9, 10, 10, 11, 11, 11, 11, 12, 12, 12, 12, 13, 13, 14, 15, 15])
        w = (random.random() < 0.3) << 15 | op << 11 | random.randrange(1 << 11)
    if w >> 11 & 15 == 0 and w >> 8 & 7 == 1:
        w ^= 1 << 8
    return w


def sweep_groups():
    """Every variant of every instruction, arranged so that none can block for long, in random
    order with random operands. A slice of this list runs straight-line on engine 0 in each
    round; it closes the coverage that purely random programs only reach by luck."""
    r4, bit = (lambda: random.randrange(4)), (lambda: random.getrandbits(1) << 15)
    op = lambda o, body: [bit() | o << 11 | body]
    tick_hi = 4 << 2 | 1                                     # second wait event: timer expired
    g = [op(o, d << 10 | r4() << 8 | w << 7 | ns << 6 | r4() << 4 | a << 2 | r4())
         for o in (11, 12) for d in (0, 1) for w in (0, 1) for ns in (0, 1) for a in range(4)]
    g += [op(0, sub << 8 | r4()) for sub in (0, 2, 5, 6, 7)]
    g += [[6 << 11 | r << 8 | 3, sub << 8 | r] for sub in (3, 4) for r in (r4(), r4())]   # ldi; tld/pld
    g += [op(8, r4() << 8 | f << 4 | r4()) for f in range(14)]
    g += [op(10, k << 8 | random.randrange(256)) for k in range(4)]
    g += [op(9, (src << 2 | random.randrange(4)) << 5 | tick_hi) for src in range(8)]
    g += [op(14, k << 8 | random.randrange(8)) for k in range(4)]
    g += [op(13, d << 10 | r4() << 8 | 1) for d in (0, 1)] + [op(13, r4() << 8 | 3)]   # push, pull, take; non-blocking
    # behaviour that depends on state, as short straight-line sequences
    pin = lambda kind, mask, val: 10 << 11 | kind << 8 | mask << 4 | val
    m = random.randrange(1, 16)
    g += [[pin(1, 15, 15), pin(1, m, 0)], [pin(0, 15, 15), pin(0, m, 0)]]   # drive/release, set/clear
    g += [[13 << 11 | 1 << 10 | r4() << 8 | 1] * (FIFO_DEPTH + 1)]          # non-blocking push until full
    ldw = lambda r, f: [lambda i: 6 << 11 | r << 8 | f(i) & 255, lambda i: 6 << 11 | 1 << 10 | r << 8 | f(i - 1) >> 8]
    jm = lambda kind, rel: (lambda i: bit() | 1 << 11 | kind << 9 | i + rel)
    g += [[jm(1, 2), jm(0, 2), bit() | 1 << 11 | 2 << 9]]                   # call, and the ret comes back
    g += [ldw(r, lambda i: i + 3) + [bit() | 1 << 11 | 3 << 9 | r] for r in (r4(),)]   # jmpr to the next word
    for st in (0, 1):                                                       # ldm / stm, [r] and [r]+,
        for inc in (0, 1):                                                  # at the top of the memory
            ra = r4()
            g += [ldw(ra, lambda i: random.randrange(MEM - 16, MEM)) + [bit() | 15 << 11 | st << 10 | r4() << 8 | inc << 4 | ra]]
    g += [[6 << 11 | r << 8 | n, 2 << 11 | r << 8] for r, n in ((r4(), 1), (r4(), 2))]     # djnz falls through / jumps
    g += [[6 << 11 | r << 8 | n, 3 << 11 | r << 8] for r, n in ((r4(), 0), (r4(), 1))]     # jz jumps / falls through
    g += [[7 << 8 | c, o << 11 | 7 << 8] for c in (0, 1) for o in (4, 5)]                   # jhi/jlo on C, both ways
    g += [[7 << 8, 9 << 11 | (7 << 2 | 1) << 5 | tick_hi], [9 << 11 | tick_hi << 5 | tick_hi]]  # wait: B fires / A fires
    g += [[9 << 11 | (5 << 2 | 1) << 5 | (5 << 2 | 1), 13 << 11 | r4() << 8 | 1]]            # wait for host data, pull nb
    for o in range(16):                                      # every opcode, pinned and free-running
        body = {9: random.randrange(32) << 5 | tick_hi, 13: random.randrange(8) << 8 | 1,
                0: random.choice([0, 2, 5, 6, 7]) << 8 | r4(), 1: random.randrange(2) << 9,
                15: random.randrange(1 << 10)}.get(o, random.randrange(1 << 11))   # loads only: a store could hit the sweep
        g += [[s << 15 | o << 11 | body] for s in (0, 1)]
    random.shuffle(g)
    return g

def sweep_program(groups, n):
    """Lay groups out from address 0; branches go to the next word so execution stays linear."""
    words = [w for grp in groups for w in grp]
    words = [w(i) if callable(w) else w for i, w in enumerate(words)]
    def linear(i, w):                                        # jmp, call, djnz, jz, jhi, jlo: to the next word
        op = w >> 11 & 15
        if op == 1 and w >> 10 & 1 or not 1 <= op <= 5: return w           # ret and jmpr go where they go
        if op == 1: return w if w & 511 else w | i + 1                     # (targets set above are kept)
        return w & ~0x4FF | (i + 1) >> 8 << 10 | (i + 1) & 255 if op == 2 else w & ~0xFF | (i + 1) & 255
    words = [linear(i, w) for i, w in enumerate(words)]
    assert len(words) < 250, "the sweep must stay inside the first page"
    return words + [1 << 11 | random.randrange(n)]


@cocotb.test()
async def test_memory_calls_and_pages(dut):
    """Loads and stores, tables, call and return, a computed jump, both pages of the memory."""
    env = await Env(dut).start()
    src = """
            ldi   r1, tab
            ldm   r0, [r1]+         ; 0x1234
            push  r0                ; -> 0x34
            ldm   r2, [r1]          ; 0xBEEF
            swap  r2
            push  r2                ; -> 0xBE
            ldi   r3, buf
            stm   r0, [r3]+         ; buf[0] = 0x1234
            stm   r2, [r3]          ; buf[1] = 0xEFBE
            call  inc
            push  r0                ; -> 0x35
            ldi   r1, there
            jmpr  r1
            halt
    there:  ldi   r0, 0x77
            push  r0                ; -> 0x77
            jmp   far               ; into the second page
    inc:    addi  r0, 1
            ret
    tab:    .word 0x1234
            .word 0xBEEF
    buf:    .word 0
            .word 0
            .org  300
    far:    ldi   r1, 3
    spin:   addi  r0, 1             ; a loop and conditional branches inside page 1
            djnz  r1, spin
            cmpi  r0, 0x7A
            jnc   bad
            call  inc               ; a call from page 1 into page 0 and back
            push  r0                ; -> 0x7B
            ldw   r1, 511
            ldm   r2, [r1]+         ; the last word; the address wraps to 0 (512 is masked)
            push  r2                ; -> 0xC3
            ldm   r2, [r1]          ; word 0 again: the first instruction
            stm   r2, [r3]          ; buf[1] = that
            halt
    bad:    ldi   r0, 0xEE
            push  r0
            halt
            .org  511
            .word 0x5AC3
    """
    image, sym = assemble(src)
    await env.load(image, eng=2)
    await env.setup(2, 0, 0)
    assert await env.recv(2, 6) == [0x34, 0xBE, 0x35, 0x77, 0x7B, 0xC3]
    await env.wait(8)
    assert await env.rd(maddr(2, sym["buf"]), 2, space=SP_PROG) == [0x1234, image[0]]
    assert await env.rd(0x20 | R_LINK) == [sym["far"] + 6]
    ctrl = (await env.rd(0x20 | R_CTRL))[0]
    assert ctrl >> 7 == sym["bad"] and not ctrl & 1           # halted just before "bad"

    # A load or store takes two clocks. Inside a chain of pinned instructions that is seen by
    # the deadline monitor like any other code: here it fits PERIOD = 2 and not PERIOD = 1.
    chain = assemble("ldi r1, 100\ntop: @ nop\n ldm r0, [r1]\n @ nop\n stm r0, [r1]\n jmp top")
    assert min_period(chain[0]) == (3, 3)                     # stm (2 clocks) + jmp before the next '@'
    await env.restart()
    await env.load(chain[0] + [0] * 100)
    for e, period in ((0, 3), (1, 2), (2, 2), (3, 3)):
        await env.setup(e, 0, period, presc=(0, 0, 3, 1)[e])
    await env.wait(400)
    late = [(await env.rd(e << 4 | R_CTRL))[0] >> 4 & 1 for e in range(4)]
    assert late == [0, 1, 0, 0], late                         # with a prescaler the second clock is hidden

    # The host reads and writes the memory of an engine that is itself loading and storing.
    await env.restart()
    await env.load(assemble("ldi r1, 64\ntop: ldm r0, [r1]\n addi r0, 1\n stm r0, [r1]+\n cmpi r1, 80\n jnc top\n ldi r1, 64\n jmp top")[0] + [0] * 100)
    for e in range(4):
        await env.setup(e, 0, 0, presc=(0, 0, 1, 2)[e])
    for _ in range(40):
        e = random.randrange(4)
        if random.random() < 0.5: await env.rd(maddr(e, random.randrange(60, 84)), random.randrange(1, 4), space=SP_PROG)
        else: await env.wr(maddr(e, random.randrange(64, 80)), *rnd16(random.randrange(1, 3)), space=SP_PROG)
        await env.wait(random.randrange(9))
    a = await env.rd(maddr(0, 64), 16, space=SP_PROG)         # the counters keep moving
    await env.wait(600)
    assert a != await env.rd(maddr(0, 64), 16, space=SP_PROG)

    # What the host's access to a memory costs the engine that owns it: two clocks for every
    # word written, two for every word read and two more for the word a read fetches ahead.
    # Measured with a loop that counts once every two clocks.
    await env.restart()
    await env.load(assemble("top: addi r0, 1\n jmp top")[0])
    await env.setup(0, 0, 0)

    async def counted(action):
        before = (await env.rd(R_R0))[0]
        await action()
        return ((await env.rd(R_R0))[0] - before) & 0xFFFF
    n = 6
    await env.wr(maddr(0, 400), *rnd16(n + 1), space=SP_PROG)      # the read below also fetches the word after its last
    free = await counted(lambda: env.wr(R_PINMAP + 7, *([0] * n)))                   # a frame as long, not to a memory
    wrote = await counted(lambda: env.wr(maddr(0, 400), *rnd16(n), space=SP_PROG))
    read = await counted(lambda: env.rd(maddr(0, 400), n, space=SP_PROG))
    other = await counted(lambda: env.wr(maddr(1, 400), *rnd16(n), space=SP_PROG))   # another engine's memory
    assert (free - wrote, free - read, free - other) == (n, n + 1, 0), (free, wrote, read, other)


class EdgeTimes:
    """Clock numbers at which a pin changes."""
    def __init__(s, pin):
        s.pin, s.t, s.last, s.edges = pin, 0, None, []
    def step(s, p):
        v = p.get(s.pin)
        if s.last is not None and v != s.last:
            s.edges.append(s.t)
        s.last, s.t = v, s.t + 1


@cocotb.test()
async def test_fractional_period(dut):
    """PERIOD has a fraction: every FRAC/256 of the reloads take one clock more, so the average
    spacing of pinned instructions is PERIOD + 1 + FRAC/256 clocks and no edge is more than
    one clock from the ideal grid."""
    mon = EdgeTimes(("uo", 4))
    env = await Env(dut).start(mon)
    await env.load(assemble("top: @ tgl 0\n jmp top")[0])
    for period, frac in ((3, 128), (25, 171), (7, 0), (2, 255), (12, 1)):
        await env.wr(R_CTRL, 2)
        await env.wr(R_PERIOD, period); await env.wr(R_PRESC, frac << 8)
        await env.wr(R_PINMAP + 4, pinmap(0, 0)); await env.wr(R_CTRL, 1)
        await env.wait(40)
        mon.edges.clear()
        await env.wait(600 * (period + 2))
        e = mon.edges
        gaps = {b - a for a, b in zip(e, e[1:])}
        ideal = period + 1 + frac / 256
        assert gaps <= {period + 1, period + 2} and (frac == 0) == (gaps == {period + 1}), (period, frac, gaps)
        assert all(abs(t - e[0] - k * ideal) < 1 for k, t in enumerate(e)), (period, frac)
        assert (await env.rd(R_PRESC))[0] == frac << 8 and not (await env.rd(R_CTRL))[0] & 16

    # The longest period takes no extra clock. 65535 + 1 does not fit the timer: it used to
    # wrap to 0, which put the next tick two clocks away instead of 65,536 and set LATE (found
    # by the review of December 24; the proof of the timing rule had the same wrap in it).
    # Seen here without waiting 65,536 clocks: the second reload is the one with the carry.
    await env.wr(R_CTRL, 2)
    await env.load(assemble("@ nop\n tld r0\n @ nop\n halt")[0])
    await env.wr(R_PERIOD, 0xFFFF); await env.wr(R_PRESC, 255 << 8); await env.wr(R_CTRL, 1)
    await env.wait(8)
    assert (await env.rd(R_T))[0] == 0xFFFE and not (await env.rd(R_CTRL))[0] & 16


@cocotb.test()
async def test_fifo_depth_and_overflow(dut):
    """Sixteen bytes each way; a byte that does not fit is dropped and remembered."""
    env = await Env(dut).start()
    await env.load(assemble("go: wait in0.hi\n ldi r1, 20\nfill: mov r0, r1\n push r0, nb\n djnz r1, fill\n"
                            "drain: pull r0\n push r0\n jmp drain")[0])
    await env.setup(0, 0, 0, ins=(UI(4), 0, 0, 0))
    data = rnd(FIFO_DEPTH + 2)
    await env.push(0, *data)                                  # two too many
    assert (await env.rd(R_FSTAT))[0] == TX_OVF | FIFO_DEPTH
    await env.wr(R_FSTAT, RX_OVF)                             # clearing the other flag changes nothing
    assert (await env.rd(R_FSTAT))[0] == TX_OVF | FIFO_DEPTH
    await env.wr(R_FSTAT, TX_OVF)
    assert (await env.rd(R_FSTAT))[0] == FIFO_DEPTH
    env.pads.put(("ui", 4), 1)                                # the engine now pushes 20 bytes: four are lost
    await env.wait(80)
    assert (await env.rd(R_FSTAT))[0] == RX_OVF | FIFO_DEPTH << 8 | FIFO_DEPTH - 1   # it has pulled one byte and waits
    await env.wr(R_FSTAT, RX_OVF | TX_OVF)
    assert await env.recv(0, FIFO_DEPTH) == list(range(20, 20 - FIFO_DEPTH, -1))
    assert await env.recv(0, FIFO_DEPTH) == data[:FIFO_DEPTH]     # and then the host's own bytes come back
    assert (await env.rd(R_FSTAT))[0] == 0 and await env.pop(0) is None

    # The host clears the overflow bit on the very clock another byte is lost: the new loss
    # must be remembered. The engine loses one byte per period and the host's write takes one
    # clock less than that, so the write lands on every clock of the period in turn.
    await env.restart()
    frame = 67 * env.half                                     # clocks one register write takes
    await env.load(assemble("ldi r1, 16\nfill: push r0, nb\n djnz r1, fill\ntop: @ push r0, nb\n jmp top")[0])
    await env.setup(0, 0, frame)
    for _ in range(frame + 12):
        await env.wr(R_FSTAT, RX_OVF)
    await env.wr(R_CTRL, 0)                                   # stop losing bytes, then the bit can be cleared for good
    assert (await env.rd(R_FSTAT))[0] >> 8 & 31 == FIFO_DEPTH
    await env.wr(R_FSTAT, RX_OVF)
    assert (await env.rd(R_FSTAT))[0] == FIFO_DEPTH << 8


@cocotb.test()
async def test_engine_to_engine_bytes(dut):
    """take: an engine reads the bytes the engine before it pushes, so engines can be stages of
    one job. Here engine 3 -> engine 0 -> engine 1 (the ring wraps), the host at both ends."""
    env = await Env(dut).start()
    image, sym = assemble("""
    first:  pull  r0                 ; from the host
            addi  r0, 1
            push  r0                 ; to whoever takes it: engine 0
            jmp   first
    mid:    take  r0                 ; from engine 3
            ldi   r1, 0x10
            xor   r0, r1
            push  r0
            jmp   mid
    last:   take  r0                 ; from engine 0
            ldi   r1, 60             ; a slow stage: the FIFOs before it fill up, nothing is lost
    slow:   djnz  r1, slow
            push  r0                 ; to the host
            jmp   last
    poll:   take  r0, nb             ; non-blocking: C says whether a byte came
            jnc   poll
            push  r0
            jmp   poll
    """)
    await env.load(image)
    await env.setup(3, sym["first"], 0)
    await env.setup(0, sym["mid"], 0)
    await env.setup(1, sym["last"], 0)
    data = rnd(40)
    got = []
    for i in range(0, 40, 8):
        await env.push(3, *data[i:i + 8])
        got += await env.recv(1, 8)
    assert got == [(x + 1 & 255) ^ 0x10 for x in data]
    for e in (3, 0, 1):
        assert (await env.rd(e << 4 | R_FSTAT))[0] == 0     # every FIFO empty, nothing overflowed

    # With the last stage stopped, bytes pile up: 16 in engine 0's FIFO, 16 in engine 3's, one in
    # each of their registers, the rest in the FIFO from the host. Nothing is dropped.
    await env.wr(0x10 | R_CTRL, 0)
    data = rnd(40)
    for i in range(0, 40, 8):
        await env.push(3, *data[i:i + 8])
    await env.wait(40)
    lv = [(await env.rd(e << 4 | R_FSTAT))[0] for e in (3, 0)]
    assert lv == [FIFO_DEPTH << 8 | 40 - 2 * FIFO_DEPTH - 2, FIFO_DEPTH << 8], [hex(x) for x in lv]
    await env.wr(0x10 | R_CTRL, 1)
    assert await env.recv(1, 40) == [(x + 1 & 255) ^ 0x10 for x in data]

    # The host can still read a FIFO that an engine takes from; each byte goes to one of them.
    await env.wr(0x10 | R_CTRL, 2)                          # engine 1 out of the way
    await env.setup(1, sym["poll"], 0, presc=200)           # and back as a slow poller
    data = rnd(30)
    host = []
    for i in range(0, 30, 6):
        await env.push(3, *data[i:i + 6])
        v = await env.pop(0)                                # the host takes some of engine 0's bytes itself
        host += [] if v is None else [v]
    await env.wr(0x10 | R_PRESC, 0)
    await env.wait(600)
    rest = []
    while (v := await env.pop(1)) is not None:
        rest.append(v)
    want = [(x + 1 & 255) ^ 0x10 for x in data]
    assert len(host) >= 1 and len(host) + len(rest) == 30 and sorted(host + rest) == sorted(want)
    it = iter(want)                                          # each side sees its bytes in order
    assert all(any(x == y for y in it) for x in rest)

    # A stage that is reset loses what it had; the stages around it carry on.
    await env.push(3, 1, 2, 3)
    await env.wait(20)
    await env.wr(R_CTRL, 2)                                 # engine 0: its FIFO is emptied
    await env.wr(R_CTRL, 1)
    await env.push(3, 0x40)
    await env.wait(300)
    tail = []
    while (v := await env.pop(1)) is not None:
        tail.append(v)
    assert tail[-1] == 0x51 and (await env.rd(R_FSTAT))[0] == 0

    # The host is reading a byte from a FIFO when the next engine wants one. The byte the host
    # was shown is the host's, and the engine gets the one after it: nothing is lost and
    # nothing is delivered twice, wherever in the host's read the engine asks. (Until the
    # review of December 24 both got the same byte and the next one was thrown away, and
    # this test, with one byte in the FIFO, called that correct.)
    await env.restart()
    image, sym = assemble("src: ldi r0, 1\n push r0\n ldi r0, 2\n push r0\n ldi r0, 3\n push r0\n halt\n"
                          "dst: wait in0.rise\n take r1\n halt")
    await env.load(image)
    await env.setup(0, sym["src"], 0)
    await env.setup(1, sym["dst"], 0, ins=(UI(4), 0, 0, 0))
    frame, seen = 67 * env.half, []
    for d in range(frame + 9):                              # every clock of the read, and past its end
        for e in (0, 1):
            await env.wr(e << 4 | R_CTRL, 2)                # both start again; the FIFO is emptied
            await env.wr(e << 4 | R_CTRL, 1)
        job = cocotb.start_soon(env.pop(0))                 # the host reads one byte ...
        await env.wait(d)
        env.pads.put(("ui", 4), 1)                          # ... and d clocks into the read the engine asks
        host = await job
        await env.wait(8)
        env.pads.put(("ui", 4), 0)
        eng = (await env.rd(0x10 | R_R0 + 1))[0]
        rest = [await env.pop(0), await env.pop(0)]
        assert {host, eng} == {1, 2} and rest == [3, None], (d, host, eng, rest)
        seen.append(host)
    assert seen == sorted(seen, reverse=True) and set(seen) == {1, 2}      # the engine first, then the host first
    dut._log.info(f"asked in the first {seen.index(1)} clocks of the read, the engine has the first byte; after that the host")

    # Reading another register of that unit hides nothing: with bytes waiting, a take that
    # does not wait never comes back empty, whatever the host reads meanwhile.
    await env.restart()
    image, sym = assemble("src: push r0\n jmp src\n"         # a take every third clock: a word of a read is 128
                          "dst: take r0, nb\n jnc miss\n jmp dst\nmiss: addi r2, 1\n jmp dst")   # clocks, so it meets every phase
    await env.load(image)
    await env.setup(0, sym["src"], 0)
    await env.wait(40)                                       # the FIFO is full by now
    await env.setup(1, sym["dst"], 0)
    for reg in (R_CTRL, R_FSTAT, R_R0, R_T) * 6:
        await env.rd(reg, 3)                                 # bursts: three words each
    assert (await env.rd(0x10 | R_R0 + 2))[0] == 0           # engine 1 never found the FIFO empty


@cocotb.test()
async def test_ethernet_transmit(dut):
    """fw/eth_tx.s: UDP frames as 10BASE-T on a differential pair (4 clocks per bit), checked by
    an IEEE 802.3 receiver model, and link pulses between frames."""
    mon = EthMon(("uio", 2), ("uio", 3))
    env = await Env(dut).start(mon)
    image, sym = assemble(FW("eth_tx"))
    slow, fast = assemble("ldi r3, 160")[0][0], assemble("ldi r3, 4")[0][0]
    assert image.count(slow) == 2
    await env.load([fast if w == slow else w for w in image])   # link pulses 0.4 ms apart: a shorter simulation
    await env.setup(0, sym["strm"], 0)
    await env.setup(1, sym["enc"], 0)
    await env.wr(R_PINMAP + 10, pinmap(1, 0, inv=1))            # TX+ = uio[2], the complement of the slot
    await env.wr(R_PINMAP + 11, pinmap(1, 0))                   # TX- = uio[3]
    mac = bytes.fromhex("02004c595245")
    frames = [eth.udp(mac, "192.168.1.77", "192.168.1.255", 4660, 9, b"hello from Lyrebird\n"),
              eth.frame(b"\xff" * 6, mac, 0x88B5, bytes(rnd(151)))]
    for f in frames:
        n = len(mon.frames)
        await env.load(eth.image(f), base=sym["buf"], eng=0)
        await env.push(0, 1)
        await env.until(lambda: len(mon.frames) > n, 60 * len(f))
    assert [fr["data"] for fr in mon.frames] == frames and not mon.errors
    assert all(fr["fcs_ok"] and fr["exact"] and not fr["problems"] and fr["idle_high"] == 12 for fr in mon.frames)
    n = len(mon.pulses)
    await env.wait(3 * 16000 + 2000)
    new = mon.pulses[n:]
    assert len(new) >= 3 and all(w == 4 for _, w in new) and all(15900 < b2 - a2 < 16100 for (a2, _), (b2, _) in zip(new, new[1:])), new
    assert not (await env.rd(0x10 | R_CTRL))[0] & 16 and not (await env.rd(R_CTRL))[0] & 16   # LATE


@cocotb.test()
async def test_usb_device(dut):
    """fw/usb_*.s: a low-speed USB host enumerates the chip (reset, descriptors, address,
    configuration, as real hosts do, with keep-alives), reads the HID report descriptor and
    polls key reports. The host model runs as ordinary blocking code in a thread; every
    clock it asks for passes through the test bench, in lock-step with the golden model."""
    port = UsbPort(("uio", 0), ("uio", 1))
    env = await Env(dut).start(port, pads=BusPads(pull=0xFD))   # D- pulled up, D+ pulled down
    for e, name in enumerate(("usb_rx", "usb_dev", "usb_tx", "usb_crc")):
        await env.load(assemble(FW(name))[0], eng=e)
    await env.setup(3, 0, 0, ins=(FLAG(0), FLAG(1), FLAG(2), 0))
    await env.setup(2, 0, 25, ins=(UIO(0), 0, 0, 0), presc=171 << 8, pins={8: 0, 9: 1})
    await env.setup(1, 0, 0, ins=(FLAG(3), FLAG(4), FLAG(7), 0))
    await env.setup(0, 0, 23, ins=(UIO(0), UIO(1), FLAG(5), 0), presc=171 << 8)
    await env.wait(200)
    host = UsbHost(port, resume(env.wait))
    d = await bridge(host.enumerate)()
    text = lambda x: x[2:].decode("utf-16-le")
    assert len(d["device"]) == 18 and d["device8"] == d["device"] and d["device"][8:12] == bytes.fromhex("09120100")
    assert len(d["config"]) == 34 and d["config255"] == d["config"] and d["config9"] == d["config"][:9]
    assert (text(d["manufacturer"]), text(d["product"])) == ("S Gupta", "Lyrebird")
    rep = await bridge(host.hid_setup)(d["config"])
    assert len(rep) == 45 and rep[-1] == 0xC0
    assert (await bridge(host.in_)(5, 1)).name == "NAK"         # no key report yet
    for want, keys in (("DATA0", [0, 0, 0x0F, 0, 0, 0, 0, 0]), ("DATA1", [0] * 8)):
        await env.push(1, *keys)
        pk = await bridge(host.in_)(5, 1)
        assert (pk.name, pk.payload) == (want, bytes(keys))
    assert (await bridge(host.in_)(6, 0)) is None                # another device's address
    # another device on the hub: the host misses our report, talks to that device and
    # acknowledges its data; that ACK is not ours, and the report comes again
    await env.push(1, *range(1, 9))
    first = await bridge(host.in_)(5, 1, False)
    await bridge(host.other)(9)
    again = await bridge(host.in_)(5, 1)
    assert (first.name, first.payload) == (again.name, again.payload) == ("DATA0", bytes(range(1, 9)))
    assert await bridge(host.control_in)(5, 0x80, 8, 0, 0, 1) == b"\x01"      # GET_CONFIGURATION
    assert (await env.rd(R_FLAGS))[0] >> 6 & 1                   # configured
    assert not port.errors and not env.pads.clash and max(host.turnaround) < 3
    assert max(p.grid for p in port.packets) <= 1.0
    for e in range(4):
        assert not (await env.rd(e << 4 | R_CTRL))[0] & 16 and (await env.rd(e << 4 | R_FSTAT))[0] == 0


@cocotb.test()
async def test_swd(dut):
    """fw/swd.s: the chip as a debugger on a Serial Wire Debug port. Line reset, DPIDR, power-up,
    a posted read through the access port, a write read back, a target that says WAIT."""
    tgt = SwdTarget(("uo", 5), ("uio", 4), waits=1)
    env = await Env(dut).start(tgt, pads=BusPads(pull=0xFF))
    await env.load(assemble(FW("swd"))[0])
    await env.setup(0, 0, 9, ins=(UIO(4), 0, 0, 0), pins={5: 0, 12: 1})

    async def swd(ap, rnw, addr, data=None):
        bits = (ap, rnw, addr >> 2 & 1, addr >> 3 & 1)
        await env.push(0, 0x81 | ap << 1 | rnw << 2 | (addr >> 2 & 3) << 3 | (sum(bits) & 1) << 5,
                       *([] if rnw else data.to_bytes(4, "little")))
        ack = (await env.recv(0, 1))[0] >> 5
        if not (rnw and ack == 1):
            return ack, None, 0
        r = await env.recv(0, 5)
        return ack, int.from_bytes(bytes(r[:4]), "little"), r[4]

    await env.push(0, 0)
    assert await env.recv(0, 1) == [0xFF] and tgt.resets == 1
    assert await swd(0, 1, 0x0) == (1, 0x2BA01477, 0)
    assert await swd(0, 0, 0x4, 0x50000000) == (1, None, 0)
    assert await swd(0, 1, 0x4) == (1, 0xF0000000, 0)
    assert await swd(0, 0, 0x8, 0x000000F0) == (1, None, 0)
    assert (await swd(1, 1, 0xC))[0] == 2                          # WAIT once
    assert (await swd(1, 1, 0xC))[0] == 1
    assert await swd(0, 1, 0xC) == (1, 0x24770011, 0)
    assert await swd(0, 0, 0x8, 0) == (1, None, 0)
    assert await swd(1, 0, 0x4, 0xC0FFEE01) == (1, None, 0)
    assert (await swd(1, 1, 0x4))[0] == 1 and await swd(0, 1, 0xC) == (1, 0xC0FFEE01, 0)
    await env.wait(300)
    assert not tgt.errors and not env.pads.clash, tgt.errors[:3]
    assert not (await env.rd(R_CTRL))[0] & 16                      # LATE


@cocotb.test()
async def test_jtag(dut):
    """fw/jtag.s: the chip as a JTAG host on a TAP model that checks setup and hold. Reset,
    IDCODE, an instruction scan, a data register written and read back. TCK = clk/6."""
    tap = JtagTap(("uo", 0), ("uo", 1), ("uo", 2), ("ui", 4))
    env = await Env(dut).start(tap)
    await env.load(assemble(FW("jtag"))[0])
    await env.setup(0, 0, 2, ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2})

    async def jtag(tms, tdi=()):
        tms, out = list(tms), []
        tdi = list(tdi) + [0] * (len(tms) - len(tdi))
        for i in range(0, len(tms), 8):
            n = len(tms[i:i + 8])
            await env.push(0, n, *(sum(x << k for k, x in enumerate(bits[i:i + 8])) for bits in (tms, tdi)))
            v = (await env.recv(0, 1))[0]
            assert v & ((1 << 8 - n) - 1) == 0
            out += [v >> 8 - n + k & 1 for k in range(n)]
        return out

    async def scan(value, n, ir=False):
        await jtag([1, 1, 0, 0] if ir else [1, 0, 0])
        out = await jtag([0] * (n - 1) + [1], [value >> k & 1 for k in range(n)])
        await jtag([1, 0])
        return sum(x << k for k, x in enumerate(out))

    await jtag([1] * 5 + [0])
    assert tap.state == "RTI" and await scan(0, 32) == 0x4BA00477
    assert await scan(0x8, 4, ir=True) == 0b0001 and tap.ir == 0x8
    assert await scan(0xBEEF, 16) == 0 and tap.user == 0xBEEF and await scan(0, 16) == 0xBEEF
    gaps = [y - x for x, y in zip(tap.rises, tap.rises[1:])]
    assert min(gaps) == 6 and not tap.errors, tap.errors[:3]
    assert not (await env.rd(R_CTRL))[0] & 16                      # LATE


@cocotb.test()
async def test_can_receiver(dut):
    """fw/can_rx.s on three engines: classic CAN at 500 kbit/s from a node that sends. Good
    frames (11-bit, 29-bit, remote, one with a stuff bit after its CRC) are acknowledged in
    their slot and handed to the host; one with a wrong CRC and one with six equal bits are not."""
    node = CanSender(("uio", 3), 80)
    env = await Env(dut).start(node)
    await env.load(assemble(FW("can_rx"))[0])                      # one image, three entries: words 0, 1, 2
    await env.setup(2, 2, 79, ins=(FLAG(0), FLAG(1), FLAG(2), FLAG(4)), od=1, oinit=1, pins={11: 0})
    await env.setup(1, 1, 0, ins=(FLAG(0), FLAG(1), FLAG(2), 0))
    await env.setup(0, 0, 77, ins=(UIO(3), 0, FLAG(2), 0))
    await env.wait(13 * 80)                                        # 11 recessive bits: the bus is free
    good = [dict(ident=0x2A5, data=bytes(range(1, 9))), dict(ident=0x12345678, data=b"\xde\xad", ext=True),
            dict(ident=0x321, rtr=True, dlc=4), dict(ident=0x016, data=b"\x5a")]
    node.send(**good[0])
    node.send(0x101, b"\x02", bad_crc=True)
    node.send(**good[1])
    node.send(0x000, bytes(2), stuff_error=0)
    node.send(**good[2])
    node.send(**good[3])
    raw, idle = [], 0
    while idle < 4:                                                # read until the node is done and nothing more comes
        v = await env.pop(2)
        idle = 0 if v is not None or node.busy else idle + 1
        raw += [v] * (v is not None)
    exp = []
    for f in good:
        n = 0 if f.get("rtr") else len(f.get("data", b""))
        exp += [bool(f.get("ext")) << 7 | bool(f.get("rtr")) << 6 | f.get("dlc", n), *f["ident"].to_bytes(4, "big"), *f.get("data", b"")[:n]]
    assert raw == exp, (bytes(raw).hex(), bytes(exp).hex())
    assert [bool(f["acked"]) for f in node.frames] == [True, False, True, False, True, True] and not node.errors, node.errors[:3]
    assert all(not f["pulls"] or (min(f["pulls"]), max(f["pulls"])) == (0, 79) for f in node.frames)   # the slot, to the clock
    assert [bool(f["pulls"]) for f in node.frames] == [True, False, True, False, True, True]
    assert await env.rd(maddr(2, 5), 2, space=SP_PROG) == [1, 1]   # counted in the frame engine's memory
    for e in range(3):
        assert not (await env.rd(e << 4 | R_CTRL))[0] & 16 and (await env.rd(e << 4 | R_FSTAT))[0] >> 14 == 0


@cocotb.test()
async def test_corner_values_and_collisions(dut):
    """Situations that random traffic almost never produces. Each one let a planted bug through
    the suite before this test existed (docs/verification.md, review round 3)."""
    env = await Env(dut).start()
    # 1. Compare operands that tell the right circuit from a nearly right one: cmpi looks at
    #    all 16 bits, cmplt is unsigned.
    await env.load(assemble("ldw r0, 0x0134\n cmpi r0, 0x34\n jc bad\n ldw r1, 0x8000\n ldi r2, 1\n"
                            " cmplt r2, r1\n jnc bad\n cmplt r1, r2\n jc bad\n ldi r3, 0xA5\n push r3\n halt\n"
                            "bad: ldi r3, 0xEE\n push r3\n halt")[0])
    await env.setup(0, 0, 0)
    assert await env.recv(0, 1) == [0xA5]

    # 2. The host clears LATE on the clock the engine sets it again: set wins. The engine is
    #    late every 5 clocks; the host's writes are spaced to land on each of the 5 in turn.
    await env.restart()
    await env.load(assemble("top: @ nop\n nop\n nop\n nop\n jmp top")[0])
    await env.setup(0, 0, 1)
    n0 = env.n; await env.wr(R_CTRL, 9); frame = env.n - n0   # clocks one register write takes
    for _ in range(12):
        await env.wait((1 - frame) % 5)
        await env.wr(R_CTRL, 9)                              # run + clear LATE
    assert (await env.rd(R_CTRL))[0] & 0x10

    # 3. halt and a host control write on the same clock: the write wins. The engine halts
    #    PERIOD + 1 clocks after it is started; two writes follow each other `frame` apart.
    await env.restart()
    await env.load(assemble("top: ldi r1, 0\n tld r1\n @ nop\n @ halt\n jmp top")[0])
    await env.setup(0, 0, 8)
    await env.wait(40)
    for period in range(frame - 12, frame + 3):
        await env.wr(R_PERIOD, period)
        await env.wr(R_CTRL, 1)
        await env.wr(R_CTRL, 1)
        await env.wait(2 * frame + 16)
        assert not (await env.rd(R_CTRL))[0] & 1             # halted again either way

    # 4. A full FIFO that is popped does not take a push on that clock (engine to host):
    #    the engine tries on 15 clocks of 16 while the host pops.
    await env.restart()
    await env.load(assemble("ldi r0, 0x3C\ntop:" + " push r0, nb\n" * 15 + " jmp top")[0])
    await env.setup(0, 0, 0)
    for i in range(6):
        await env.wait(i)
        assert await env.pop(0) == 0x3C
    #    ... and host to engine: the host pushes a byte every 16 SCK periods in one long frame,
    #    the engine pulls every 257 clocks, so its pull slides across every phase of a push.
    await env.restart()
    await env.load(assemble("top: @ pull r0, nb\n jmp top")[0])
    await env.setup(1, 0, 256)
    await env.push(1, *[k & 255 for k in range(16 * env.half * 2 + 40)])

    # 5. A single step requested by the write that releases reset is not kept.
    for presc in (0, 5):
        await env.restart()
        await env.load(assemble("top: addi r0, 1\n jmp top")[0])
        await env.wr(0x20 | R_PRESC, presc)
        await env.wr(0x20 | R_CTRL, 2)
        await env.wr(0x20 | R_CTRL, 4)
        await env.wait(20)
        assert (await env.rd(0x20 | R_CTRL))[0] >> 7 == 0 and (await env.rd(0x20 | R_R0))[0] == 0


@cocotb.test()
async def test_reset_without_clock(dut):
    """Reset must reach the pins at once, clock or no clock (the release is synchronised)."""
    env = await Env(dut).start()
    await env.load(assemble("drv 0\n set 0\n halt")[0])
    await env.setup(0, 0, 0, pins={8: 0, 4: 0})
    await env.wait(10)
    assert int(dut.uio_oe.value) & 1 and int(dut.uo_out.value) & 16
    env.clock.cancel()                                       # the clock stops ...
    await Timer(100, unit="ns")
    dut.rst_n.value = 0                                      # ... and reset is asserted
    await Timer(20, unit="ns")
    assert int(dut.uio_oe.value) == 0 and not int(dut.uo_out.value) & 16


@cocotb.test()
async def test_host_frame_timing(dut):
    """The documented minimums of a host frame, all at once and in every combination with
    longer times: chip select low 2 clocks before the first SCK edge, low for 2 clocks after
    the last rising SCK edge, and high for 3 clocks between frames."""
    env = await Env(dut).start()
    await env.load(assemble("ldi r0, 0x5A\npush r0\nldi r0, 0xA5\npush r0\nhalt")[0])
    await env.setup(0, 0, 0)
    for lead, hold, gap in itertools.product((2, 3, 6), (2, 3, 6), (3, 4, 7)):
        v = random.randrange(1 << 16)
        t = dict(lead=lead, hold=hold, gap=gap)
        await env.xfer([0x80 | SP_REG, 0x30 | R_PERIOD, v >> 8, v & 255], **t)
        await env.xfer([0x80 | SP_REG, 0x20 | R_PERIOD, ~v >> 8 & 255, ~v & 255], **t)   # two frames in a row stay two frames
        r = await env.xfer([SP_REG, 0x30 | R_PERIOD, 0, 0], **t)
        assert r[2] << 8 | r[3] == v, t
    for t in (dict(lead=2, hold=2, gap=3), dict(lead=6, hold=6, gap=7)):                  # a FIFO byte is popped once
        await env.restart()
        await env.load(assemble("ldi r0, 0x5A\npush r0\nldi r0, 0xA5\npush r0\nhalt")[0])
        await env.setup(0, 0, 0)
        await env.wait(12)
        got = [(await env.xfer([SP_REG, R_FIFO, 0, 0], **t))[2:] for _ in range(3)]
        assert got == [[0x80, 0x5A], [0x80, 0xA5], [0, 0]], (t, got)


@cocotb.test()
async def test_fifo_read_burst(dut):
    """One read frame, five words from a FIFO that holds three bytes."""
    env = await Env(dut).start()
    await env.load(assemble("ldi r0, 0x5A\npush r0\nldi r0, 0xA5\npush r0\nldi r0, 0x3C\npush r0\nhalt")[0])
    await env.setup(0, 0, 0)
    await env.wait(20)
    got = await env.rd(R_FIFO, 5)
    assert got == [0x805A, 0x80A5, 0x803C, 0, 0], [hex(x) for x in got]
    assert await env.pop(0) is None


@cocotb.test()
async def test_readback_all(dut):
    """Every readable register of a halted engine, and the global ones, against the golden model."""
    env = await Env(dut).start()
    if env.core is None:
        return                                               # gate level: no model to compare with
    await env.load(assemble("ldw r0, 0x1234\nldw r1, 0xABCD\nldw r2, 0x0F0F\nldw r3, 0x8001\ntld r1\nsec\n"
                            "dirm 15, 5\noutm 15, 3\npull r2\nhalt")[0])
    await env.setup(1, 0, 0x4321, ins=(3, 3, 3, 3), od=0, oinit=9)
    await env.push(1, 0x77, 0x88, 0x99, 0xAA, 0xBB)
    env.pads.put(("uio", 5), 0); env.pads.put(("ui", 6), 1)   # so PINS is not all ones or all zeros
    await env.wait(40)
    bad = []
    for a in list(range(0x10, 0x1E)) + [0x40 + k for k in range(16)] + [R_FLAGS, R_ID, R_PINS]:
        if a == 0x10 | R_FIFO: continue
        mask = 0xFFF8 if a == R_PINS else 0xFFFF            # CS, SCK and MOSI move during the frame
        got, exp = (await env.rd(a))[0] & mask, env.iss.peek(a) & mask
        if got != exp: bad.append("reg %#x: rtl=%#x model=%#x" % (a, got, exp))
    assert not bad, bad


@cocotb.test()
async def test_miso_is_reserved(dut):
    """PINMAP entry 3 must not be able to take uo_out[3] away from the host port."""
    env = await Env(dut).start()
    await env.wr(R_PINMAP + 3, 0x7F)
    assert await env.rd(R_ID) == [ID]


class Noise:
    """Random levels on the free input pins and the uio pads, each held for a random time."""
    def __init__(s, seed):
        s.r, s.left = random.Random(seed), {}
    def step(s, p):
        for pin in [("ui", k) for k in range(3, 8)] + [("uio", k) for k in range(8)]:
            if s.left.get(pin, 0) == 0:
                p.put(pin, s.r.getrandbits(1)); s.left[pin] = s.r.choice((1, 2, 5, 11, 23, 70))
            s.left[pin] -= 1


AFTER_FREEZE = {   # program: [(engine, entry label or 0, PERIOD, setup arguments)], as in after_freeze/test_*.py
    "usb_tx": [(0, 0, 21, dict(pins={8: 0, 9: 1}))],
    "usb_rx": [(0, "rx", 21, dict(ins=(UIO(0), UIO(1), FLAG(7), 0))), (1, "crc", 0, dict(ins=(FLAG(0), FLAG(1), FLAG(2), 0))),
               (2, "ack", 21, dict(ins=(FLAG(3), UIO(0), FLAG(4), 0), pins={8: 0, 9: 1}))],
    "can_tx": [(0, 0, 21, dict(ins=(UIO(3), 0, 0, 0), od=1, oinit=1, pins={11: 0}))],
    "dht22": [(0, 0, 100, dict(ins=(UIO(2), 0, 0, 0), od=1, oinit=1, presc=3, pins={10: 0}))],
    "lin_slave": [(0, 0, 100, dict(ins=(UI(3), 0, 0, 0)))],
    "jtag": [(0, 0, 5, dict(ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2}))],
    "i2s_tx": [(0, 0, 10, dict(pins={0: 0, 1: 1, 2: 2}))],
    "par8080": [(0, "lo", 0, dict(ins=(FLAG(2), 0, 0, 0), pins={8: 0, 9: 1, 10: 2, 11: 3})),
                (1, "hi", 0, dict(ins=(FLAG(2), 0, 0, 0), pins={12: 0, 13: 1, 14: 2, 15: 3})),
                (2, "st", 0, dict(ins=(FLAG(0), FLAG(1), 0, 0), oinit=2, pins={1: 0, 0: 1}))],
    "manch_fast": [(0, 0, 1, dict(pins={6: 0}))],
}

@cocotb.test()
async def test_after_freeze_programs_lockstep(dut):
    """Every program of after_freeze/ on the RTL, with random pins and random FIFO traffic, the
    golden model in lock-step. The protocol checks for these programs run on the model
    (after_freeze/test_*.py); this shows the RTL does what the model does on the same code."""
    env = await Env(dut).start()
    if env.core is None:
        return                                               # gate level: no model to compare with
    for k, (name, engines) in enumerate(AFTER_FREEZE.items()):
        image, labels = assemble((Path(__file__).resolve().parent.parent / "after_freeze" / (name + ".s")).read_text())
        await env.restart(Noise(k))
        await env.load(image)
        before = env.checked
        for e, entry, period, kw in engines:
            await env.setup(e, labels[entry] if isinstance(entry, str) else entry, period, **kw)
        for _ in range(24):
            e = random.choice(engines)[0]
            await env.push(e, random.randrange(256))
            if random.random() < 0.5:
                await env.pop(e)
        dut._log.info(f"{name}: {len(image)} words, {env.checked - before} clocks compared")


@cocotb.test()
async def test_random_programs_lockstep(dut):
    """Constrained-random programs on all four engines with random pins and random host FIFO
    traffic. Nothing is checked here except that RTL and golden model never diverge."""
    seed = int(os.environ.get("LYRE_SEED", "1"))
    rounds = int(os.environ.get("LYRE_ROUNDS", "6"))
    dut._log.info(f"random test: LYRE_SEED={seed} LYRE_ROUNDS={rounds}")
    env = await Env(dut).start()
    assert env.core is not None or os.environ.get("GATES") == "yes", "lock-step is off: instance 'core' not found"
    if env.core is None:
        return                                               # gate level: nothing to compare
    env.cov = collections.Counter()
    random.seed(seed)
    # The byte path between engines, once in a fixed order (random programs reach all of its
    # cases only by luck): engine 0 finds engine 3's FIFO empty, waits, then gets two bytes.
    await env.load(assemble("a: ldi r0, 7\n push r0\n push r0\n halt\n"
                            "b: take r1, nb\n take r1\n take r2, nb\n take r3, nb\n halt")[0])
    await env.setup(0, 4, 0)
    await env.wait(8)
    await env.setup(3, 0, 0)
    await env.wait(12)
    assert [(await env.rd(R_R0 + k))[0] for k in range(4)] == [0, 7, 7, 0]
    sweep = sweep_groups()
    for r in range(rounds):
        random.seed(seed * 1000 + r)

        class Noise:                                         # random pin activity
            def step(self, p):
                if random.random() < 0.2:
                    k = random.randrange(3, 16)
                    p.put(("ui", k) if k < 8 else ("uio", k - 8), random.getrandbits(1))

        await env.restart(Noise())
        n = MEM
        head = sweep_program(sweep[r::rounds], n)
        await env.load(head + [random_word(n) for _ in range(n - len(head))])
        for k in range(16):
            await env.wr(R_PINMAP + k, random.randrange(128))
        for e in range(4):
            b = e << 4
            await env.wr(b | R_ENTRY, random.randrange(n) if e else 0)   # engine 0 runs the sweep
            # engine 0 is fast so its sweep is over long before the host starts interfering
            await env.wr(b | R_PERIOD, random.choice([0, 1, 2, 3, 5, 9, 40] if e else [0, 1, 2, 3]))
            await env.wr(b | R_PRESC, random.choice([0, 0, 0, 1, 2]) | random.choice([0, 0, 77, 128, 255]) << 8 if e else r % 2 * 0x9000)
            await env.wr(b | R_INSEL, random.randrange(1 << 15))
            await env.wr(b | R_INSEL2, random.randrange(1 << 16) & 0xFF1F)
            await env.wr(b | R_CTRL, 1)
        await env.push(0, *rnd(2))                           # the sweep waits for host data once
        for _ in range(60):                                  # host traffic while engines run
            e, what = random.randrange(4), random.random()
            if what < 0.05:                                  # more than fits, to an engine that is not pulling
                await env.wr(e << 4 | R_CTRL, 0)
                await env.push(e, *rnd(FIFO_DEPTH + 3))
                await env.wr(e << 4 | R_FSTAT, random.choice([0, TX_OVF, RX_OVF, TX_OVF | RX_OVF]))
                await env.wr(e << 4 | R_CTRL, 1)
            elif what < 0.12: await env.rd(maddr(e, random.randrange(MEM)), random.randrange(1, 4), space=SP_PROG)
            elif what < 0.16: await env.wr(maddr(e, random.randrange(MEM)), *[random_word(n) for _ in range(random.randrange(1, 3))], space=SP_PROG)
            elif what < 0.35: await env.push(e, *rnd(random.randrange(1, 4)))
            elif what < 0.62: await env.pop(e)
            elif what < 0.70: await env.wr(e << 4 | R_CTRL, random.choice([0, 1, 1, 1, 5, 9]))
            elif what < 0.93:                                # restart the engine somewhere else
                await env.wr(e << 4 | R_ENTRY, random.randrange(n))
                await env.wr(e << 4 | R_PERIOD, random.choice([0, 1, 2, 3, 5, 9, 40]))
                await env.wr(e << 4 | R_CTRL, 2)
                await env.wr(e << 4 | R_CTRL, 1)
            elif what < 0.95: await env.wr(R_FLAGS, random.randrange(256))
            elif what < 0.98: await env.rd(e << 4 | random.randrange(16))   # debug reads disturb nothing
            else: await env.wait(random.randrange(200))
    missing = sorted(ALL_BINS - set(env.cov), key=str)
    dut._log.info(f"lock-step: {env.checked} clocks compared, 4 engines each, {rounds} random programs, "
                  f"{sum(v for k, v in env.cov.items() if k[0] == 'op')} instructions executed")
    dut._log.info(f"functional coverage: {len(ALL_BINS) - len(missing)}/{len(ALL_BINS)} bins")
    assert not missing or rounds < 6, f"coverage holes: {missing}"   # short runs are for mutate.py
