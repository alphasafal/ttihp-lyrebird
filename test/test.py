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

from lyre.isa import *
from lyre.isa import OPS, MISC, ALU, SRC, EVT, SACT
from lyre.asm import assemble, link, min_period
from lyre.sim import Chip
from lyre.models import Pads, UartMon, UartDrv, SpiTarget, I2cTarget, Ws2812Mon, OneWireDev, SpiCtrl, Ps2Dev, I2cCtrl, ManchesterMon, ManchesterDrv, I2cTiming

from pathlib import Path
FW = lambda n: (Path(__file__).resolve().parent.parent / "fw" / (n + ".s")).read_text()
CS, SCK, MOSI = ("ui", 0), ("ui", 1), ("ui", 2)
RST_SYNC = 2          # clocks between rst_n going high and the chip leaving reset
FIELDS = [("pc", 8), ("r0", 16), ("r1", 16), ("r2", 16), ("r3", 16), ("t", 16), ("p", 16),
          ("out", 4), ("oe", 4), ("c", 1), ("late", 1), ("stale", 1), ("chain", 1), ("prev", 8),
          ("cnt", 8), ("step", 1), ("txn", 3), ("rxn", 3), ("run", 1), ("rst", 1)]


class Env:
    """Clock, reset, the outside world, the SPI host and the lock-step golden model."""

    def __init__(s, dut, half=4):
        s.dut, s.half = dut, half
        s.core = getattr(dut.user_project, "core", None)       # None in gate-level simulation
        s.checked, s.cov = 0, None
        s._fresh()

    def _fresh(s, *models):
        s.pads, s.models, s.n = Pads(), list(models), 0
        s.iss = Chip() if s.core is not None else None

    async def start(s, *models):
        s._fresh(*models)
        d = s.dut
        d.ena.value, d.rst_n.value, d.ui_in.value, d.uio_ext.value = 1, 0, s.pads.ui, 0xFF
        s.clock = cocotb.start_soon(Clock(d.clk, 30, unit="ns").start())
        cocotb.start_soon(s._loop())
        await s.wait(12)
        return s

    async def restart(s, *models):
        """Reset the chip (and the golden model) and attach a new set of external devices."""
        s._fresh(*models)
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
                wr = pop = None
                if int(c.h_wr.value):
                    wr = (int(c.h_space.value), int(c.h_addr.value), int(c.h_wdata.value))
                if int(c.h_pop.value):
                    pop = int(c.h_addr.value)
                before = [(u.out, u.oe) for u in s.iss.u]
                s.iss.step(s.pads.ui, s.pads.uio_in(), wr, pop, miso=uo >> 3 & 1, progrd=int(c.h_progrd.value))
                if s.cov is not None:
                    for u, w, pre in zip(s.iss.u, s.iss.executed, before):
                        s.cov.update(bins(w, u, pre) if w is not None else [])
                        s.cov.update([("tx level", len(u.tx)), ("rx level", len(u.rx)), ("late", u.late)])

    def _compare(s, uo, uio_o, uio_oe):
        """RTL state after the last clock edge must equal the golden model's."""
        dbg, bad = int(s.core.dbg.value), []
        for e, u in enumerate(s.iss.u):
            exp = u.state()
            exp.update(r0=u.r[0], r1=u.r[1], r2=u.r[2], r3=u.r[3], run=u.run, rst=u.rst)
            v = dbg >> (144 * e)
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

    async def wr(s, addr, *words, space=SP_REG):
        await s.xfer([0x80 | space, addr] + [b for w in words for b in (w >> 8, w & 255)])

    async def rd(s, addr, n=1, space=SP_REG):
        r = (await s.xfer([space, addr] + [0] * (2 * n)))[2:]
        return [r[2 * i] << 8 | r[2 * i + 1] for i in range(n)]

    async def load(s, image, base=0):
        await s.wr(base, *image, space=SP_PROG)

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


@cocotb.test()
async def test_host_port(dut):
    """ID, register read-back, program memory write and read-back."""
    env = await Env(dut).start()
    assert await env.rd(R_ID) == [ID]
    image = [random.randrange(1 << 16) for _ in range(1 << AW)]
    await env.load(image)
    assert await env.rd(0, len(image), space=SP_PROG) == image
    for addr, val in ((R_ENTRY, 0x55), (R_PERIOD, 0xBEEF), (R_PRESC, 0xA5), (R_INSEL, 0x7ABC),
                      (R_INSEL2, 0x5A1F), (0x30 | R_PERIOD, 0x1234), (R_PINMAP + 9, 0x6B), (R_FLAGS, 0xC3)):
        await env.wr(addr, val)
        assert await env.rd(addr) == [val], hex(addr)
    pins = (await env.rd(R_PINS))[0]
    assert pins >> 8 == 0xFF and pins & 8                    # pulled-up uio pads, UART RX idle
    assert await env.pop(0) is None
    # Reading program memory borrows engine 0's fetch port, so it is only valid while engine 0
    # is stopped. If the host does it anyway the engine must not notice (lock-step checks that).
    await env.load(assemble("top: addi r0, 1\n xor r1, r0\n addi r2, 1\n addi r3, 2\n jmp top")[0])
    await env.setup(0, 0, 0)                                 # undo the register tests above
    await env.rd(0x20, 4, space=SP_PROG)
    assert (await env.rd(R_CTRL))[0] & 1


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
        assert (await env.rd(R_CTRL))[0] >> 8 == 1           # the step happened ...
        assert await env.rd(R_R0) == [0x11]                  # ... and ran address 0, not the word being read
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
    drv.send(*range(0x41, 0x47))                                         # six frames, nobody reading
    await env.until(lambda: drv.idle)
    await env.wait(2 * div)
    assert (await env.rd(R_FLAGS))[0] & 0x80, "overrun flag"
    assert await env.recv(1, 4) == [0x41, 0x42, 0x43, 0x44]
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
    every interval on the wires checked against the Fast-mode minimums (33 MHz clock)."""
    tgt = I2cTarget(("uio", 6), ("uio", 7), 0x50, stretch=97)
    tm = I2cTiming(("uio", 6), ("uio", 7), 33e6, "fm")
    env = await Env(dut).start(tgt, tm)
    await env.load(assemble(FW("i2c_ctrl"))[0])
    await env.setup(3, 0, 21, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})  # 359 kHz at 33 MHz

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
    dut._log.info(f"image: {len(image)} of {1 << AW} words")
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
    dut._log.info(f"image: {len(image)} of {1 << AW} words")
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
    ctl.start(); ctl.write(0x42 << 1)                               # host not reading: 4 fit,
    for x in (1, 2, 3, 4, 5):                                       # the fifth must be NACKed
        ctl.write(x)
    ctl.stop()
    await env.until(lambda: ctl.idle)
    assert ctl.acks[5:] == [True] * 5 + [False] and await env.recv(1, 4) == [1, 2, 3, 4]
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0x99); ctl.stop()  # and the bus still works
    await env.until(lambda: ctl.idle)
    assert ctl.acks[11:] == [True, True] and await env.recv(1, 1) == [0x99]
    await env.push(1, 0x11)                                         # a controller that ACKs its
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.stop()   # last byte and then stops
    await env.until(lambda: ctl.idle)
    await env.push(1, 0x00)
    ctl.start(); ctl.write(0x20 << 1); ctl.write(0xF0); ctl.stop()  # not for us: stay off the bus
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.read()   # a read cut short by ...
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0x77); ctl.stop()  # ... a repeated START
    await env.until(lambda: ctl.idle)
    assert ctl.acks[13:] == [True, False, False, True, True, True], ctl.acks[13:]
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
    assert (await env.rd(R_CTRL))[0] >> 8 == 5
    await env.wr(R_CTRL, 1)                                  # let it run into the HALT
    await env.wait(4)
    ctrl = (await env.rd(R_CTRL))[0]
    assert ctrl >> 8 == 6 and not ctrl & 1, "HALT must stop the engine after itself"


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
    assert (await env.rd(0x10 | R_FSTAT))[0] == 0x30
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
        await env.wr(a, random.choice((loop, alt))[a % 4], space=SP_PROG)
        if i % 10 == 9:                                      # also while held in reset
            e = random.randrange(4)
            await env.wr(e << 4 | R_CTRL, 2)
            await env.wr(4 * e + random.randrange(3), alt[random.randrange(3)], space=SP_PROG)
            await env.wr(e << 4 | R_CTRL, 1)
    # The word at pc of a stopped engine is replaced, then single-stepped: the new one runs.
    await env.wr(0 << 4 | R_CTRL, 0)
    pc = (await env.rd(R_CTRL))[0] >> 8
    await env.wr(pc, assemble("ldi r3, 0xA5")[0][0], space=SP_PROG)
    await env.wr(R_CTRL, 4)
    await env.wait(4)
    assert (await env.rd(R_R0 + 3))[0] == 0xA5


# ---------------------------------------------------------------- functional coverage
def bins(w, u, pre):
    """Coverage bins hit by engine u executing instruction word w. Besides which variant ran,
    this records what it did: pre is (outputs, directions) before the clock."""
    op, b = w >> 11 & 15, w & 0x7FF
    out = [("op", OPS[op] if op < 15 else "RSVD", "@" if w >> 15 else "free")]
    out += [("output", "rise")] * bool(u.out & ~pre[0]) + [("output", "fall")] * bool(~u.out & pre[0])
    out += [("direction", "drive")] * bool(u.oe & ~pre[1]) + [("direction", "release")] * bool(~u.oe & pre[1])
    if 2 <= op <= 5: out.append(("branch", OPS[op], "taken" if u.taken else "not taken"))
    if op == 9: out.append(("wait fired", "B" if u.c else "A"))
    if op == 13 and b & 1: out.append(("fifo nb", "push" if b >> 10 else "pull", "ok" if u.c else "refused"))
    if op == 0: out.append(("misc", MISC[b >> 8]))
    elif op == 8: out.append(("alu", ALU[b >> 4 & 15] if (b >> 4 & 15) < len(ALU) else "rsvd"))
    elif op == 9: out += [("wait type", EVT[b >> 5 & 3]), ("wait source", SRC[b >> 7 & 7])]
    elif op == 10: out.append(("pin", ("out", "dir", "tgl", "reg")[b >> 8 & 3]))
    elif op in (11, 12):
        out.append((OPS[op], "msb" if b >> 10 else "lsb", "w16" if b >> 7 & 1 else "w8",
                    "ns" if b >> 6 & 1 else "shift", SACT[b >> 2 & 3] or "none"))
    elif op == 13: out.append(("fifo", "push" if b >> 10 else "pull", "nb" if b & 1 else "blocking"))
    elif op == 14: out.append(("flag", ("clr", "set", "tgl", "rsvd")[b >> 8 & 3]))
    return out

ALL_BINS = set(
    [("op", o, k) for o in OPS + ["RSVD"] for k in ("@", "free")]
    + [("misc", m) for m in MISC if m != "halt"] + [("alu", a) for a in ALU + ["rsvd"]]
    + [("wait type", t) for t in EVT] + [("wait source", x) for x in SRC]
    + [("pin", k) for k in ("out", "dir", "tgl", "reg")]
    + [(o, d, w, n, a) for o in ("SHO", "SHI") for d in ("msb", "lsb") for w in ("w16", "w8")
       for n in ("ns", "shift") for a in ("none", "clr", "set", "tgl")]
    + [("fifo", d, k) for d in ("push", "pull") for k in ("nb", "blocking")]
    + [("flag", k) for k in ("clr", "set", "tgl", "rsvd")]
    + [(f, n) for f in ("tx level", "rx level") for n in range(5)] + [("late", 0), ("late", 1)]
    + [("output", k) for k in ("rise", "fall")] + [("direction", k) for k in ("drive", "release")]
    + [("branch", o, k) for o in ("DJNZ", "JZ", "JHI", "JLO") for k in ("taken", "not taken")]
    + [("wait fired", k) for k in "AB"]
    + [("fifo nb", d, k) for d in ("push", "pull") for k in ("ok", "refused")])


def random_word(n_words):
    """A random instruction. Mostly legal encodings, sometimes arbitrary bits; never HALT so
    the engines keep running."""
    if random.random() < 0.08:
        w = random.randrange(1 << 16)
    else:
        op = random.choice([0, 1, 2, 3, 4, 5, 6, 6, 7, 8, 8, 8, 9, 10, 10, 11, 11, 11, 11, 12, 12, 12, 12, 13, 13, 14])
        w = (random.random() < 0.3) << 15 | op << 11 | random.randrange(1 << 11)
        if op in (1, 2, 3, 4, 5):
            w = w & ~0xFF | random.randrange(n_words)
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
    g += [op(13, d << 10 | r4() << 8 | 1) for d in (0, 1)]
    # behaviour that depends on state, as short straight-line sequences
    pin = lambda kind, mask, val: 10 << 11 | kind << 8 | mask << 4 | val
    m = random.randrange(1, 16)
    g += [[pin(1, 15, 15), pin(1, m, 0)], [pin(0, 15, 15), pin(0, m, 0)]]   # drive/release, set/clear
    g += [[13 << 11 | 1 << 10 | r4() << 8 | 1] * 5]                         # non-blocking push until full
    g += [[6 << 11 | r << 8 | n, 2 << 11 | r << 8] for r, n in ((r4(), 1), (r4(), 2))]     # djnz falls through / jumps
    g += [[6 << 11 | r << 8 | n, 3 << 11 | r << 8] for r, n in ((r4(), 0), (r4(), 1))]     # jz jumps / falls through
    g += [[7 << 8 | c, o << 11 | 7 << 8] for c in (0, 1) for o in (4, 5)]                   # jhi/jlo on C, both ways
    g += [[7 << 8, 9 << 11 | (7 << 2 | 1) << 5 | tick_hi], [9 << 11 | tick_hi << 5 | tick_hi]]  # wait: B fires / A fires
    g += [[9 << 11 | (5 << 2 | 1) << 5 | (5 << 2 | 1), 13 << 11 | r4() << 8 | 1]]            # wait for host data, pull nb
    for o in range(16):                                      # every opcode, pinned and free-running
        body = {9: random.randrange(32) << 5 | tick_hi, 13: random.randrange(8) << 8 | 1,
                0: random.choice([0, 2, 5, 6, 7]) << 8 | r4()}.get(o, random.randrange(1 << 11))
        g += [[s << 15 | o << 11 | body] for s in (0, 1)]
    random.shuffle(g)
    return g

def sweep_program(groups, n):
    """Lay groups out from address 0; branches go to the next word so execution stays linear."""
    words = [w for grp in groups for w in grp]
    words = [w & ~0xFF | i + 1 if 1 <= (w >> 11 & 15) <= 5 else w for i, w in enumerate(words)]
    return words + [1 << 11 | random.randrange(n)]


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
        assert (await env.rd(0x20 | R_CTRL))[0] >> 8 == 0 and (await env.rd(0x20 | R_R0))[0] == 0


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
    sweep = sweep_groups()
    for r in range(rounds):
        random.seed(seed * 1000 + r)

        class Noise:                                         # random pin activity
            def step(self, p):
                if random.random() < 0.2:
                    k = random.randrange(3, 16)
                    p.put(("ui", k) if k < 8 else ("uio", k - 8), random.getrandbits(1))

        await env.restart(Noise())
        n = 1 << AW
        head = sweep_program(sweep[r::rounds], n)
        await env.load(head + [random_word(n) for _ in range(n - len(head))])
        for k in range(16):
            await env.wr(R_PINMAP + k, random.randrange(128))
        for e in range(4):
            b = e << 4
            await env.wr(b | R_ENTRY, random.randrange(n) if e else 0)   # engine 0 runs the sweep
            # engine 0 is fast so its sweep is over long before the host starts interfering
            await env.wr(b | R_PERIOD, random.choice([0, 1, 2, 3, 5, 9, 40] if e else [0, 1, 2, 3]))
            await env.wr(b | R_PRESC, random.choice([0, 0, 0, 1, 2]) if e else 0)
            await env.wr(b | R_INSEL, random.randrange(1 << 15))
            await env.wr(b | R_INSEL2, random.randrange(1 << 16) & 0xFF1F)
            await env.wr(b | R_CTRL, 1)
        await env.push(0, *rnd(2))                           # the sweep waits for host data once
        for _ in range(60):                                  # host traffic while engines run
            e, what = random.randrange(4), random.random()
            if what < 0.35: await env.push(e, *rnd(random.randrange(1, 4)))
            elif what < 0.62: await env.pop(e)
            elif what < 0.70: await env.wr(e << 4 | R_CTRL, random.choice([0, 1, 1, 1, 5, 9]))
            elif what < 0.93:                                # restart the engine somewhere else
                await env.wr(e << 4 | R_ENTRY, random.randrange(n))
                await env.wr(e << 4 | R_PERIOD, random.choice([0, 1, 2, 3, 5, 9, 40]))
                await env.wr(e << 4 | R_CTRL, 2)
                await env.wr(e << 4 | R_CTRL, 1)
            elif what < 0.95: await env.wr(R_FLAGS, random.randrange(256))
            elif what < 0.98: await env.rd(e << 4 | random.randrange(14))   # debug reads disturb nothing
            else: await env.wait(random.randrange(200))
    missing = sorted(ALL_BINS - set(env.cov), key=str)
    dut._log.info(f"lock-step: {env.checked} clocks compared, 4 engines each, {rounds} random programs, "
                  f"{sum(v for k, v in env.cov.items() if k[0] == 'op')} instructions executed")
    dut._log.info(f"functional coverage: {len(ALL_BINS) - len(missing)}/{len(ALL_BINS)} bins")
    assert not missing or rounds < 6, f"coverage holes: {missing}"   # short runs are for mutate.py
