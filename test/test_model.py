"""Firmware tests on the golden model alone (no RTL simulator needed):  pytest test/test_model.py

The same device models and the same firmware are used again on the RTL in test.py.
"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from lyre.isa import *
import re
from lyre.asm import assemble, link, min_period, unchecked
from lyre.models import Bench, UartMon, UartDrv, SpiTarget, I2cTarget, Ws2812Mon, OneWireDev, SpiCtrl, Ps2Dev, I2cCtrl, ManchesterMon, ManchesterDrv, I2cTiming, EthMon, BusPads, SwdTarget, CanSender, JtagTap
from lyre import eth
from lyre.usb import UsbPort, UsbHost, Stall, data as usb_data

from pathlib import Path
FW = lambda n: (Path(__file__).resolve().parent.parent / "fw" / (n + ".s")).read_text()

def setup(b, e, entry, period, ins=(0, 0, 0, 0), od=0, oinit=0, presc=0, pins=()):
    """Configure engine e and start it. pins: {output pin index: slot}."""
    base = e << 4
    b.wr(base | R_ENTRY, entry); b.wr(base | R_PERIOD, period); b.wr(base | R_PRESC, presc)
    b.wr(base | R_INSEL, ins[0] | ins[1] << 5 | ins[2] << 10)
    b.wr(base | R_INSEL2, ins[3] | od << 8 | oinit << 12)
    b.wr(base | R_CTRL, 2)                              # stay in reset: latch entry and OINIT
    for pin, slot in dict(pins).items():
        b.wr(R_PINMAP + pin, pinmap(e, slot))
    b.wr(base | R_CTRL, 1)                              # run

def test_uart_tx_exact_timing():
    # clocks per bit, prescaler. 286 = 115200 baud at 33 MHz; the last one is 165 baud.
    for div, presc in ((2, 0), (16, 0), (286, 0), (32, 3), (200000, 3)):
        mon = UartMon(("uo", 4), div)
        b = Bench(mon)
        b.load(assemble(FW("uart_tx"))[0])
        setup(b, 0, 0, div // (presc + 1) - 1, oinit=1, pins={4: 0}, presc=presc)
        data = [0x55, 0x00, 0xFF, 0xA7] if div < 1000 else [0xA7]
        b.push(0, *data)
        b.until(lambda: len(mon.bytes) == len(data), 10 * div * len(data) + 1000)
        assert mon.bytes == data and mon.exact and not mon.errors and not b.chip.u[0].late

def test_uart_rx():
    for div in (5, 16, 286):
        drv = UartDrv(("ui", 3), div)
        b = Bench(drv)
        b.load(assemble(FW("uart_rx"))[0])
        setup(b, 0, 0, div - 1, ins=(UI(3), 0, 0, 0))
        b.tick(4 * div)
        data = [random.randrange(256) for _ in range(6)]
        got = []
        for x in data:
            drv.send(x)
            b.until(lambda: drv.idle)
            b.tick(div)
            got.append(b.pop(0))
        assert got == data
        drv.send(0x42, bad_stop=True)                   # framing error: byte must be dropped
        b.until(lambda: drv.idle); b.tick(2 * div)
        assert b.pop(0) is None

def uart_burst(div, gap, err=0.0, n=12):
    drv = UartDrv(("ui", 3), div, gap=gap, err=err, phase=random.random())
    b = Bench(drv)
    b.load(assemble(FW("uart_rx"))[0])
    setup(b, 0, 0, div - 1, ins=(UI(3), 0, 0, 0))
    b.tick(4 * div + random.randrange(div))             # any phase between line and engine
    data = [0x00, 0xFF, 0x55, 0xAA] + [random.randrange(256) for _ in range(n - 4)]
    drv.send(*data)
    got = []
    for _ in range(len(data) * (12 * div + gap)):
        b.tick()
        if (v := b.pop(0)) is not None:
            got.append(v)
    return got, data

def test_uart_rx_back_to_back():
    """Frames that follow each other with no idle time, from 8 clocks per bit up. At 5 to 7
    clocks per bit the receiver needs one idle bit between frames (docs/architecture.md)."""
    for _ in range(8):
        for div, gap in ((8, 0), (16, 0), (286, 0), (5, 5)):
            got, data = uart_burst(div, gap)
            assert got == data, (div, gap, got, data)

def test_uart_rx_sender_off_frequency():
    """A real sender has its own clock. 20 frames back to back from a sender that is fast or
    slow by the usual 2%, at any phase: 8 clocks per bit takes 2% slow and 1.5% fast, 16 and
    more take 2% either way (err < 0 is a fast sender)."""
    for div, errs in ((8, (-0.015, 0.02)), (16, (-0.02, 0.02)), (33, (-0.02, 0.02)), (286, (-0.02, 0.02))):
        for err in errs:
            for _ in range(2 if div == 286 else 6):
                got, data = uart_burst(div, 0, err, n=20)
                assert got == data, (div, err, got, data)

def test_uart_rx_overrun():
    """Host not reading: the FIFO keeps the bytes that fit, later ones are dropped, flag 7 and
    the FIFO's own overrun bit say so, and the receiver is still in step with the line."""
    drv = UartDrv(("ui", 3), 16, phase=0.3)
    b = Bench(drv)
    b.load(assemble(FW("uart_rx"))[0])
    setup(b, 0, 0, 15, ins=(UI(3), 0, 0, 0))
    b.tick(64)
    data = list(range(0x41, 0x49 + FIFO_DEPTH))
    drv.send(*data)
    b.tick(int((FIFO_DEPTH + 2.4) * 160))                # the host wakes up three frames after the FIFO filled
    assert b.rd(R_FLAGS) & 0x80 and b.rd(R_FSTAT) == RX_OVF | FIFO_DEPTH << 8
    b.wr(R_FSTAT, RX_OVF)
    assert b.rd(R_FSTAT) == FIFO_DEPTH << 8
    got = []
    while not drv.idle or b.chip.u[0].rx:
        b.tick(4)
        if (v := b.pop(0)) is not None:
            got.append(v)
    assert got[:FIFO_DEPTH] == data[:FIFO_DEPTH], got
    rest = got[FIFO_DEPTH:]
    assert rest == data[len(data) - len(rest):] and len(rest) >= 5, got   # only whole bytes, in order

def test_uart_loopback_through_pin_readback():
    b = Bench()
    image, entry = link({"tx": FW("uart_tx"), "rx": FW("uart_rx")})
    b.load(image)
    setup(b, 0, entry["tx"], 15, oinit=1, pins={4: 0})
    setup(b, 1, entry["rx"], 15, ins=(UO(4), 0, 0, 0))  # RX listens to uo_out[4] inside the chip
    b.tick(40)                                          # the receiver measures PERIOD first
    for x in (0x12, 0xFE, 0x80):
        b.push(0, x)
        b.until(lambda: b.chip.u[1].rx)
        assert b.pop(1) == x

def spi_run(mode, period, data, reply, delay=0):
    tgt = SpiTarget(cs=("uio", 0), sck=("uio", 3), mosi=("uio", 1), miso=("uio", 2), mode=mode, reply=reply, delay=delay)
    b = Bench(tgt)
    b.load(assemble(FW("spi_cpha%d" % (mode & 1)))[0])
    setup(b, 0, 0, period, ins=(UIO(2), 0, 0, 0), oinit=4 | (mode >> 1) << 1,
          pins={8: 2, 9: 0, 11: 1})                     # TT pinout: CS uio0, MOSI uio1, MISO uio2, SCK uio3
    got = []
    b.push(0, len(data))
    for x in data:
        b.push(0, x)
        b.until(lambda: b.chip.u[0].rx)
        got.append(b.pop(0))
    b.tick(4 * (period + 1) + 8)
    return tgt, got

def test_spi_all_modes():
    """Writes work up to SCK = clk/4 in every mode. Reads: a peripheral that answers `delay`
    whole clocks after the SCK edge is read correctly from PERIOD = delay + 1 in modes 0 and 2
    (MISO is sampled a clock after the edge) and from delay + 2 in modes 1 and 3."""
    for mode in range(4):
        for period in (1, 2, 5):
            for delay in (0, 1, 3):
                data = [random.randrange(256) for _ in range(5)]
                reply = [random.randrange(256) for _ in range(5)]
                tgt, got = spi_run(mode, period, data, list(reply), delay)
                assert tgt.rx == data and tgt.frames == 1, (mode, period, tgt.rx, data)
                if period >= delay + 1 + (mode & 1):
                    assert got == reply, (mode, period, delay, got, reply)

def i2c_bench(period=9, stretch=0):
    tgt = I2cTarget(("uio", 6), ("uio", 7), 0x50, stretch)
    b = Bench(tgt)
    b.load(assemble(FW("i2c_ctrl"))[0])
    setup(b, 0, 0, period, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})
    return b, tgt

def i2c(b, cmd, data=None):
    b.push(0, cmd, *([] if data is None else [data]))
    if cmd & 2:
        b.tick(4000); return None
    b.until(lambda: b.chip.u[0].rx)
    return b.pop(0)

START, NODATA, READ, NAK, STOP = 1, 2, 4, 8, 16

def test_i2c_write_then_read():
    for stretch in (0, 137):
        b, tgt = i2c_bench(stretch=stretch)
        assert i2c(b, START, 0xA0) == 0                 # address + W: acked
        assert i2c(b, 0, 0x10) == 0                     # pointer
        assert i2c(b, 0, 0xDE) == 0
        assert i2c(b, STOP, 0xAD) == 0
        b.tick(100)
        assert tgt.mem == {0x10: 0xDE, 0x11: 0xAD} and tgt.stops == 1
        assert i2c(b, START, 0xA0) == 0
        assert i2c(b, 0, 0x10) == 0
        assert i2c(b, START, 0xA1) == 0                 # repeated START, address + R
        assert i2c(b, READ) == 0xDE
        assert i2c(b, READ | NAK | STOP) == 0xAD
        b.tick(100)
        assert tgt.starts == 3 and tgt.stops == 2 and not b.chip.u[0].late

def test_i2c_wire_timing():
    """Every interval on the wires meets the I2C specification minimum at the two advertised
    settings (40 MHz clock: PERIOD 99 is 99 kHz, PERIOD 26 is 357 kHz), with and without clock
    stretching; at PERIOD 24 SCL low is 1.25 us, under the Fast-mode minimum of 1.3."""
    for period, mode, stretch in ((99, "sm", 0), (99, "sm", 500), (26, "fm", 0), (26, "fm", 137), (24, "fm", 0)):
        b, tgt = i2c_bench(period, stretch)
        tm = I2cTiming(("uio", 6), ("uio", 7), 40e6, mode)
        b.models.append(tm)
        r = [i2c(b, START, 0xA0), i2c(b, 0, 0x10), i2c(b, START, 0xA1), i2c(b, READ), i2c(b, READ | NAK | STOP)]
        b.tick(4000)                                    # (two bytes read: the controller acknowledges the first itself)
        r.append(i2c(b, START | STOP, 0x42 << 1))
        b.tick(4000)
        assert r[:3] == [0, 0, 0] and r[5] == 1 and all(tm.seen.values())
        assert bool(tm.bad) == (period == 24), (period, mode, stretch, tm.bad[:3])
        assert min(tm.seen["hd_dat"]) >= 0.3e-6 and {x[0] for x in tm.bad} <= {"low"}   # data moves a quarter bit after SCL falls

def test_i2c_nack_on_wrong_address():
    b, tgt = i2c_bench()
    assert i2c(b, START | STOP, 0x42 << 1) == 1         # nobody home: NAK, then STOP
    b.tick(100)
    assert tgt.stops == 1

def test_pin_turnaround():
    """One bidirectional pin: drive low, release (pulled high outside), drive again."""
    b = Bench()
    b.load(assemble(FW("turnaround"))[0])
    setup(b, 0, 0, 7, ins=(UIO(5), 0, 0, 0), pins={13: 0})
    b.until(lambda: len(b.chip.u[0].rx) == 3)
    assert [b.pop(0) for _ in range(3)] == [0, 1, 0]
    assert b.chip.pads()[2] >> 5 & 1                    # still driving at the end

def test_crc16_usb_with_lfsr_instruction():
    """The lfsr instruction against the textbook definition (check value of CRC-16/USB)."""
    def crc16_usb(data):
        crc = 0xFFFF
        for byte in data:
            for k in range(8):
                crc = crc >> 1 ^ (0xA001 if (crc ^ byte >> k) & 1 else 0)
        return crc ^ 0xFFFF
    assert crc16_usb(b"123456789") == 0xB4C8
    for msg in (b"123456789", bytes(random.randrange(256) for _ in range(20))):
        b = Bench()
        b.load(assemble(FW("crc16"))[0])
        setup(b, 0, 0, 0)
        b.push(0, len(msg))
        for x in msg:
            b.until(lambda: len(b.chip.u[0].tx) < 4)
            b.push(0, x)
        b.until(lambda: len(b.chip.u[0].rx) == 2)
        assert b.pop(0) | b.pop(0) << 8 == crc16_usb(msg)
        assert not b.chip.u[0].run                      # halt stopped the engine

def test_ws2812():
    """Bit timing is exact for PERIOD >= 4: between bytes four free instructions run (djnz,
    jmp, pull, ldi) and a pull ends a timing chain, so the analyser does not flag it."""
    for period in (4, 13):
        tick = period + 1
        mon = Ws2812Mon(("uo", 5), thr=3 * tick // 2, latch=20 * tick)
        b = Bench(mon)
        b.load(assemble(FW("ws2812"))[0])
        setup(b, 0, 0, period, pins={5: 0})
        leds = [0x12, 0xFF, 0x00, 0xA5, 0x3C, 0x81]
        for x in leds:
            b.until(lambda: len(b.chip.u[0].tx) < 4)
            b.push(0, x)
        b.until(lambda: mon.frames, 4000 * tick)
        assert mon.frames == [bytes(leds)]
        assert set(mon.periods) == {3 * tick}                # every bit exactly 3 ticks long
        assert not b.chip.u[0].late

def onewire_bench(us, reply=(0x5A,)):
    dev = OneWireDev(("uio", 5), us, nwrite=2, reply=reply)
    b = Bench(dev)
    b.load(assemble(FW("onewire"))[0])
    setup(b, 0, 0, us - 1, ins=(UIO(5), 0, 0, 0), od=1, oinit=1, pins={13: 0})
    return b, dev

def test_onewire():
    for us in (4, 33):                                     # 33 = standard speed at 33 MHz
        b, dev = onewire_bench(us)
        b.push(0, 0)                                       # reset
        b.until(lambda: b.chip.u[0].rx, 2000 * us)
        assert b.pop(0) == 0 and dev.resets == 1           # device present
        for x in (0xCC, 0x44):                             # e.g. SKIP ROM, CONVERT T
            b.push(0, 1, x)
            b.until(lambda: b.chip.u[0].rx, 1000 * us)
            assert b.pop(0) == x                           # a write reads back what it wrote
        b.push(0, 1, 0xFF)                                 # read a byte
        b.until(lambda: b.chip.u[0].rx, 1000 * us)
        assert b.pop(0) == 0x5A and dev.written == [0xCC, 0x44]
        assert not b.chip.u[0].late
    b = Bench()                                            # nobody on the bus: pull-up only
    b.load(assemble(FW("onewire"))[0])
    setup(b, 0, 0, 3, ins=(UIO(5), 0, 0, 0), od=1, oinit=1, pins={13: 0})
    b.push(0, 0)
    b.until(lambda: b.chip.u[0].rx, 10000)
    assert b.pop(0) == 1

def spi_target_run(half, data, reply):
    ctl = SpiCtrl(cs=("ui", 6), sck=("ui", 4), mosi=("ui", 5), miso=("uio", 4), half=half)
    b = Bench(ctl)
    b.load(assemble(FW("spi_target"))[0])
    setup(b, 0, 0, 0, ins=(UI(4), UI(5), UI(6), 0), pins={12: 0})
    b.tick(10)
    b.push(0, *reply)
    ctl.send(data)
    b.until(lambda: ctl.idle, 100000)
    b.tick(20)
    got = []
    while (v := b.pop(0)) is not None:
        got.append(v)
    return ctl, got, b

def test_spi_target():
    """The chip as the peripheral. Works down to 8 clocks per SCK half period."""
    for half in (8, 12, 40):
        data, reply = [random.randrange(256) for _ in range(3)], [random.randrange(256) for _ in range(3)]
        ctl, got, b = spi_target_run(half, data, reply)
        assert got == data and ctl.got == reply, (half, got, data, ctl.got, reply)
        assert ctl.unstable == 0                           # MISO never moves while SCK is high
        assert not b.chip.pads()[2] >> 4 & 1               # MISO released after the frame
    rnd = random.Random(6)                                 # too fast: must fail, not pass by luck
    runs = [([rnd.randrange(256) for _ in range(3)], [rnd.randrange(256) for _ in range(3)]) for _ in range(10)]
    assert not all((r := spi_target_run(6, d, list(q)))[1] == d and r[0].got == q and not r[0].unstable for d, q in runs)

def test_ps2_receiver():
    dev = Ps2Dev(clk=("uio", 2), data=("uio", 3), half=40)
    b = Bench(dev)
    b.load(assemble(FW("ps2_rx"))[0])
    setup(b, 0, 0, 0, ins=(UIO(2), UIO(3), 0, 0))
    dev.send(0x1C, 0xF0, 0x1C)                            # 'A' pressed and released
    dev.send(0x55, bad_parity=True)                        # dropped
    dev.send(0x29)
    b.until(lambda: dev.idle, 100000)
    b.tick(50)
    got = []
    while (v := b.pop(0)) is not None:
        got.append(v)
    assert got == [0x1C, 0xF0, 0x1C, 0x29]

def i2c_target_run(half):
    ctl = I2cCtrl(scl=("uio", 6), sda=("uio", 7), half=half)
    b = Bench(ctl)
    b.load(assemble(FW("i2c_target"))[0])
    setup(b, 0, 0, 0, ins=(UIO(7), UIO(6), 0, 0), od=1, oinit=1, pins={15: 0})
    b.push(0, 0x42 << 1, 0x11, 0x22)                       # address, then two bytes to be read
    ctl.start(); ctl.write(0x50 << 1); ctl.stop()          # someone else's address: ignored
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0xDE); ctl.write(0xAD)
    ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.read(nak=True); ctl.stop()
    ctl.start(); ctl.write(0x42 << 1); ctl.write(0x77); ctl.stop()   # the NAK really ended the read
    b.until(lambda: ctl.idle, 400000)
    b.tick(20)
    got = []
    while (v := b.pop(0)) is not None:
        got.append(v)
    return ctl, got

def test_i2c_target():
    """The chip as an I2C peripheral at address 0x42, against an independent controller."""
    for half in (8, 40):                                   # 40 = 400 kHz at 33 MHz
        ctl, got = i2c_target_run(half)
        assert ctl.acks == [False, True, True, True, True, True, True], (half, ctl.acks)
        assert got == [0xDE, 0xAD, 0x77] and ctl.got == [0x11, 0x22], (half, got, ctl.got)

def test_i2c_target_stop_while_transmitting():
    """A controller that acknowledges its last byte and then stops, or that restarts in the
    middle of a read. The target must see the STOP or START, must not answer the next
    transfer (which is for another device) and must answer the one after."""
    for half in (12, 40):
        ctl = I2cCtrl(scl=("uio", 6), sda=("uio", 7), half=half)
        b = Bench(ctl)
        b.load(assemble(FW("i2c_target"))[0])
        setup(b, 0, 0, 0, ins=(UIO(7), UIO(6), 0, 0), od=1, oinit=1, pins={15: 0})
        b.push(0, 0x42 << 1, 0x11)
        ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.stop()          # ACK, then STOP
        b.until(lambda: ctl.idle, 400000)
        b.push(0, 0x00)                                                         # a reply for later
        ctl.start(); ctl.write(0x20 << 1); ctl.write(0xF0); ctl.stop()         # someone else's transfer
        ctl.start(); ctl.write(0x42 << 1 | 1); ctl.read(); ctl.read()           # read, cut short by ...
        ctl.start(); ctl.write(0x42 << 1); ctl.write(0x77); ctl.stop()         # ... a repeated START
        b.until(lambda: ctl.idle, 400000); b.tick(20)
        assert ctl.acks == [True, False, False, True, True, True], (half, ctl.acks)
        assert ctl.got == [0x11, 0x00, 0xFF] and b.pop(0) == 0x77, (half, ctl.got)

def test_i2c_target_nacks_when_full():
    """With the host not reading, the fifth data byte finds the FIFO full: it must be NACKed,
    and the next transfer must work once the host has drained the FIFO."""
    for half in (8, 40):
        ctl = I2cCtrl(scl=("uio", 6), sda=("uio", 7), half=half)
        b = Bench(ctl)
        b.load(assemble(FW("i2c_target"))[0])
        setup(b, 0, 0, 0, ins=(UIO(7), UIO(6), 0, 0), od=1, oinit=1, pins={15: 0})
        b.push(0, 0x42 << 1)
        ctl.start(); ctl.write(0x42 << 1)
        for x in range(1, FIFO_DEPTH + 2):
            ctl.write(x)
        ctl.stop()
        b.until(lambda: ctl.idle, 400000)
        assert ctl.acks == [True] * (FIFO_DEPTH + 1) + [False]
        assert [b.pop(0) for _ in range(FIFO_DEPTH + 1)] == list(range(1, FIFO_DEPTH + 1)) + [None]
        ctl.start(); ctl.write(0x42 << 1); ctl.write(0x99); ctl.stop()
        b.until(lambda: ctl.idle, 400000); b.tick(20)
        assert ctl.acks[FIFO_DEPTH + 2:] == [True, True] and b.pop(0) == 0x99

FRAME = [0x55, 0x55, 0xD5]

def test_manchester_tx():
    for period in (5, 9):
        half = period + 1
        mon = ManchesterMon(("uo", 6), half)
        b = Bench(mon)
        b.load(assemble(FW("manchester_tx"))[0])
        setup(b, 0, 0, period, pins={6: 0})
        data = [0x00, 0xFF, 0xA5, 0x3C]
        for x in FRAME + data:
            b.until(lambda: len(b.chip.u[0].tx) < 4)
            b.push(0, x)
        b.until(lambda: not b.chip.u[0].tx, 100000)
        b.tick(40 * half)
        assert mon.data() == bytes(data), (period, mon.data())
        assert set(mon.gaps[:-1]) <= {half, 2 * half}        # every edge on the half-bit grid
        assert not b.chip.u[0].late

def manchester_rx_run(quarter, error, data):
    """error: the transmitter's clock relative to the receiver's (0.1 = 10% slower)."""
    drv = ManchesterDrv(("ui", 7), 4 * quarter * (1 + error))
    b = Bench(drv)
    b.load(assemble(FW("manchester_rx"))[0])
    setup(b, 0, 0, quarter - 1, ins=(UI(7), 0, 0, 0))
    b.push(0, quarter - 1)
    b.tick(50)
    drv.send(FRAME + data)
    got = []
    while not drv.idle or b.chip.u[0].rx:                   # the host reads as bytes arrive
        b.tick(8 * quarter)
        while (v := b.pop(0)) is not None:
            got.append(v)
    return got

def test_manchester_rx_clock_recovery():
    """The receiver follows a transmitter whose clock is 10% off either way. A receiver that
    sampled on its own clock (no re-phasing) would be a quarter bit out after 2.5 bits and
    lose the data within one byte. Measured range at quarter = 8: -10% to +30%."""
    data = [random.randrange(256) for _ in range(12)]          # 96 data bits
    for quarter in (8, 20):
        for error in (-0.10, 0.0, 0.10):
            assert manchester_rx_run(quarter, error, list(data)) == data, (quarter, error)

def test_engines_as_pipeline_stages():
    """take: UART in at one bit rate, UART out at another, with no host in the data path.
    Engine 0 receives and pushes; engine 1 takes what engine 0 pushed and transmits it."""
    rx = assemble(FW("uart_rx"))[0]
    tx, sym = assemble(FW("uart_tx").replace("pull", "take"))       # the same transmitter, fed by an engine
    drv, mon = UartDrv(("ui", 3), 40), UartMon(("uo", 4), 16)
    b = Bench(drv, mon)
    b.load(rx, eng=0)
    b.load(tx, eng=1)
    setup(b, 0, 0, 39, ins=(UI(3), 0, 0, 0))
    setup(b, 1, 0, 15, oinit=1, pins={4: 0})
    data = [random.randrange(256) for _ in range(20)]
    drv.send(*data)
    b.until(lambda: len(mon.bytes) == 20, 20 * 10 * 40 + 2000)
    assert mon.bytes == data and mon.exact and not mon.errors
    assert not b.chip.u[1].late and b.chip.peek(R_FSTAT) == 0 and b.chip.peek(0x10 | R_FSTAT) == 0

def eth_setup(b, mon_pins=(2, 3)):
    """fw/eth_tx.s: engine 0 streams the frame, engine 1 drives TX+ (uio[2], inverted) and TX- (uio[3])."""
    image, sym = assemble(FW("eth_tx"))
    b.load(image)
    setup(b, 0, sym["strm"], 0)
    setup(b, 1, sym["enc"], 0)
    b.wr(R_PINMAP + 8 + mon_pins[0], pinmap(1, 0, inv=1))
    b.wr(R_PINMAP + 8 + mon_pins[1], pinmap(1, 0))
    return sym

def test_ethernet_10base_t_transmit():
    """Frames of 64 to 718 bytes leave as 10 Mbit/s Manchester code with every half bit exactly
    2 clocks (40 MHz), complete preamble, correct check sequence and a proper end; link pulses
    of 100 ns come every 16 ms while the line is idle."""
    mon = EthMon(("uio", 2), ("uio", 3))
    b = Bench(mon)
    sym = eth_setup(b)
    mac = bytes.fromhex("02004c595245")
    frames = [eth.udp(mac, "192.168.1.77", "192.168.1.255", 4660, 9, b"hello from Lyrebird\n"),
              eth.frame(b"\xff" * 6, mac, 0x0806, bytes(28)),                      # minimum size, all padding
              eth.frame(b"\xff" * 6, mac, 0x88B5, bytes(random.randrange(256) for _ in range(101))),   # odd length
              eth.frame(b"\xff" * 6, mac, 0x88B5, bytes(random.randrange(256) for _ in range(700)))]
    for f in frames:
        f0 = b.chip.flags & 1
        b.load(eth.image(f), base=sym["buf"], eng=0)
        b.push(0, 1)
        b.until(lambda: b.chip.flags & 1 != f0, 60 * len(f))
        b.tick(1200)
    assert not mon.errors and [fr["data"] for fr in mon.frames] == frames
    assert all(fr["fcs_ok"] and fr["exact"] and not fr["problems"] and fr["idle_high"] == 12 for fr in mon.frames), \
        [fr["problems"] for fr in mon.frames]
    assert not b.chip.u[1].late and not b.chip.u[0].late
    # two frames back to back: the gap between them is at least 9.6 us (384 clocks)
    b.push(0, 1, 1)
    b.until(lambda: len(mon.frames) == 6, 200000)
    g = mon.frames[5]["t"] - (mon.frames[4]["t"] + (8 + len(frames[3])) * 32 + 14)
    assert mon.frames[4]["data"] == mon.frames[5]["data"] == frames[3] and g >= 384, g
    # idle: link pulses, 4 clocks wide, 16 ms apart, the first one 16 ms after the last frame
    n = len(mon.pulses)
    t_end = b.chip.cycle
    b.tick(3 * 640000 + 5000)
    new = mon.pulses[n:]
    assert len(new) == 3 and all(w == 4 for _, w in new), new
    assert all(630000 < b2 - a2 < 650000 for (a2, _), (b2, _) in zip(new, new[1:])), new
    assert not b.chip.u[1].late and not mon.errors
    # a frame right after a link pulse is as good as any
    b.push(0, 1)
    b.until(lambda: len(mon.frames) == 7, 200000)
    assert mon.frames[6]["data"] == frames[3] and not mon.frames[6]["problems"]

def swd_bench(period=9, **kw):
    tgt = SwdTarget(("uo", 5), ("uio", 4), **kw)
    b = Bench(tgt, pads=BusPads(pull=0xFF))
    b.load(assemble(FW("swd"))[0])
    setup(b, 0, 0, period, ins=(UIO(4), 0, 0, 0), pins={5: 0, 12: 1})
    return b, tgt

def swd(b, ap, rnw, addr, data=None, limit=20000):
    """One SWD transfer through fw/swd.s. Returns (ack, data or None, parity fault)."""
    bits = (ap, rnw, addr >> 2 & 1, addr >> 3 & 1)
    b.push(0, 0x81 | ap << 1 | rnw << 2 | (addr >> 2 & 3) << 3 | (sum(bits) & 1) << 5,
           *([] if rnw else data.to_bytes(4, "little")))
    def get(n):
        out = []
        for _ in range(n):
            b.until(lambda: b.chip.u[0].rx, limit)
            out.append(b.pop(0))
        return out
    ack = get(1)[0] >> 5
    if not (rnw and ack == 1):
        return ack, None, 0
    r = get(5)
    return ack, int.from_bytes(bytes(r[:4]), "little"), r[4]

def test_swd_debug_port():
    """fw/swd.s as a debugger: line reset and JTAG-to-SWD, then the first steps every debugger
    takes with an ARM core: read DPIDR, power up the debug domain, select the access port's
    ID bank and read its ID through a posted read. Every bit the target sees is checked."""
    b, tgt = swd_bench()
    b.push(0, 0)
    b.until(lambda: b.chip.u[0].rx)
    assert b.pop(0) == 0xFF and tgt.resets == 1 and tgt.state == "reset"
    assert swd(b, 0, 1, 0x0) == (1, 0x2BA01477, 0)                  # DPIDR
    assert swd(b, 1, 1, 0xC)[0] == 4                                # the access port before power-up: FAULT
    assert swd(b, 0, 0, 0x4, 0x50000000) == (1, None, 0)            # CTRL/STAT: power up, please
    assert swd(b, 0, 1, 0x4) == (1, 0xF0000000, 0)                  # ... acknowledged
    assert swd(b, 0, 0, 0x8, 0x000000F0) == (1, None, 0)            # SELECT: access port 0, bank 15
    assert swd(b, 1, 1, 0xC)[0] == 1                                # read its ID register (posted)
    assert swd(b, 0, 1, 0xC) == (1, 0x24770011, 0)                  # RDBUFF: here it is
    assert swd(b, 0, 0, 0x8, 0) == (1, None, 0)
    for v in (0xDEADBEEF, 0x00000001, 0x80000000, 0xFFFFFFFF, 0):   # write and read back, both parities
        assert swd(b, 1, 0, 0x4, v) == (1, None, 0)
        assert swd(b, 1, 1, 0x4)[0] == 1 and swd(b, 0, 1, 0xC) == (1, v, 0)
    b.tick(400)
    assert not tgt.errors and not b.pads.clash and not b.chip.u[0].late, tgt.errors[:3]
    assert ("AP", "write", 4, 0xDEADBEEF) in tgt.log
    gaps = {y - x for x, y in zip(tgt.rises, tgt.rises[1:])}
    assert min(gaps) == 20, sorted(gaps)[:4]                        # SWCLK never faster than 2 x (PERIOD + 1) clocks

def test_swd_wait_parity_and_silence():
    """A target that says WAIT, one that sends wrong parity, and no target at all."""
    b, tgt = swd_bench(waits=2)
    b.push(0, 0); b.until(lambda: b.chip.u[0].rx); b.pop(0)
    assert swd(b, 0, 1, 0x0)[1] == 0x2BA01477
    assert swd(b, 0, 0, 0x4, 0x50000000)[0] == 1
    assert [swd(b, 1, 1, 0x0)[0] for _ in range(3)] == [2, 2, 1]    # WAIT twice, then OK
    assert swd(b, 0, 1, 0x0) == (1, 0x2BA01477, 0)                  # the line still works after a WAIT
    tgt.bad_parity = 1
    assert swd(b, 0, 1, 0x0)[1:] == (0x2BA01477, 1)                 # the firmware reports the bad parity
    assert swd(b, 0, 1, 0x0) == (1, 0x2BA01477, 0)
    b.tick(400)
    assert not tgt.errors and not b.pads.clash and not b.chip.u[0].late, tgt.errors[:3]
    b, tgt = swd_bench(present=False)
    b.push(0, 0); b.until(lambda: b.chip.u[0].rx); b.pop(0)
    assert swd(b, 0, 1, 0x0) == (7, None, 0)                        # nobody there: the pull-up answers 111
    assert swd(b, 0, 0, 0x4, 0x12345678) == (7, None, 0)            # ... and the data of a write is not sent
    b.tick(400)
    assert not b.chip.u[0].late and b.chip.u[0].run

def jtag(b, tms, tdi=()):
    """Clock TMS bits (and TDI bits, 0 where none are given) out through fw/jtag.s, eight to a
    command. Returns the TDO bits."""
    tms, out = list(tms), []
    tdi = list(tdi) + [0] * (len(tms) - len(tdi))
    for i in range(0, len(tms), 8):
        n = len(tms[i:i + 8])
        b.push(0, n, *(sum(x << k for k, x in enumerate(bits[i:i + 8])) for bits in (tms, tdi)))
        b.until(lambda: b.chip.peek(R_FSTAT) >> 8 & 31, 4000)
        v = b.pop(0)
        assert v & ((1 << 8 - n) - 1) == 0 and not b.pads.get(("uo", 0))       # nothing left over; TCK rests low
        out += [v >> 8 - n + k & 1 for k in range(n)]
    return out

def jtag_scan(b, value, n, ir=False):
    """From Run-Test/Idle and back: shift n bits through the instruction register or the
    selected data register. Returns what came out."""
    jtag(b, [1, 1, 0, 0] if ir else [1, 0, 0])
    out = jtag(b, [0] * (n - 1) + [1], [value >> k & 1 for k in range(n)])
    jtag(b, [1, 0])
    return sum(x << k for k, x in enumerate(out))

def test_jtag_host():
    """fw/jtag.s against a TAP model that checks setup and hold of TMS and TDI: reset, IDCODE,
    an instruction scan, a data register written and read back, BYPASS; TCK from clk/6 down."""
    for period in (2, 3, 9):
        tap = JtagTap(("uo", 0), ("uo", 1), ("uo", 2), ("ui", 4))
        b = Bench(tap)
        b.load(assemble(FW("jtag"))[0], eng=0)
        setup(b, 0, 0, period, ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2})
        jtag(b, [1] * 5 + [0])                                  # Test-Logic-Reset, then Run-Test/Idle
        assert tap.state == "RTI"
        assert jtag_scan(b, 0, 32) == 0x4BA00477                # reset selects IDCODE
        assert jtag_scan(b, 0x8, 4, ir=True) == 0b0001 and tap.ir == 0x8
        assert jtag_scan(b, 0xBEEF, 16) == 0 and tap.user == 0xBEEF
        assert jtag_scan(b, 0x1234, 16) == 0xBEEF
        assert jtag_scan(b, 0xF, 4, ir=True) == 0b0001
        assert jtag_scan(b, 0xA5, 9) == 0xA5 << 1               # BYPASS: every bit comes out one clock later
        gaps = [y - x for x, y in zip(tap.rises, tap.rises[1:])]
        assert min(gaps) == 2 * (period + 1) == sorted(gaps)[len(gaps) // 2]         # TCK = clk / (2 * (PERIOD + 1))
        assert not tap.errors and not b.chip.u[0].late and tap.state == "RTI"
    tap = JtagTap(("uo", 0), ("uo", 1), ("uo", 2), ("ui", 4))   # the stated limit is real: at clk/4 TDO arrives a bit late
    b = Bench(tap)
    b.load(assemble(FW("jtag"))[0], eng=0)
    setup(b, 0, 0, 1, ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2})
    jtag(b, [1] * 5 + [0])
    assert jtag_scan(b, 0, 32) != 0x4BA00477 and not tap.errors

def can_bench(n=80, tbit=None, at=0.7):
    """fw/can_rx.s on engines 0 to 2 (one image, three entries), the bus on uio[3] as an
    open-drain line, and a node that sends frames. n: the clocks per bit the receiver is set
    up for; tbit: the sender's (default n); at: where in the bit the receiver samples."""
    img, sym = assemble(FW("can_rx"))
    assert (sym["sp"], sym["ad"], sym["nbad"], sym["ncut"]) == (3, 4, 5, 6)      # where the host looks
    node = CanSender(("uio", 3), tbit or n)
    b = Bench(node)
    b.load(img)                                                 # one image for all engines
    s = round(at * n)                                           # the sample point, in clocks
    b.wr(maddr(0, 3), s - 5, space=SP_PROG)
    b.wr(maddr(2, 4), n - s - 14, space=SP_PROG)
    setup(b, 2, 2, n - 1, ins=(FLAG(0), FLAG(1), FLAG(2), FLAG(4)), od=1, oinit=1, pins={11: 0})
    setup(b, 1, 1, 0, ins=(FLAG(0), FLAG(1), FLAG(2), 0))
    setup(b, 0, 0, n - 3, ins=(UIO(3), 0, FLAG(2), 0))
    b.tick(13 * n)                                              # 11 recessive bits: the bus is free
    return b, node, sym

def can_records(raw):
    """The receiver's byte stream as (identifier, data, 29-bit, remote, length code) per frame."""
    raw, out = list(raw), []
    while raw:
        kind, ident = raw[0], int.from_bytes(bytes(raw[1:5]), "big")
        n = 0 if kind & 0x40 else min(kind & 15, 8)
        assert not kind & 0x30 and len(raw) >= 5 + n, raw
        out.append((ident, bytes(raw[5:5 + n]), bool(kind & 0x80), bool(kind & 0x40), kind & 15))
        del raw[:5 + n]
    return out

def can_run(b, node, raw=None, read=True):
    """Let the node send everything it has queued; collect what the receiver hands the host."""
    raw = [] if raw is None else raw
    while node.busy:
        b.tick(40)
        while read and (v := b.pop(2)) is not None:
            raw.append(v)
    for _ in range(8 * read):
        b.tick(40)
        while (v := b.pop(2)) is not None:
            raw.append(v)
    return raw

def can_expect(ident, data=b"", ext=False, rtr=False, dlc=None, **_):
    return ident, b"" if rtr else bytes(data[:8]), ext, rtr, len(data) if dlc is None else dlc

def can_clean(b, node, n, slack=0.0):
    """Nothing on the bus that should not be there: the chip pulls the line only in the
    acknowledge slot of a frame it acknowledges (within `slack` of a bit), and never late."""
    assert not node.errors, node.errors[:3]
    for f in node.frames:
        assert bool(f["pulls"]) == bool(f["acked"]), f
        assert not f["pulls"] or (-slack * n - 1 < min(f["pulls"]) and max(f["pulls"]) < (1 + slack) * n), (min(f["pulls"]), max(f["pulls"]))
    assert not any(u.late for u in b.chip.u) and all(b.chip.peek(e << 4 | R_FSTAT) >> 14 == 0 for e in range(3))

CAN_FRAMES = [dict(ident=0x000), dict(ident=0x7FF, data=b"\xff"), dict(ident=0x123, data=b"\x00"), dict(ident=0x555, data=b"\xaa" * 8),
              dict(ident=0x400, data=bytes(8)), dict(ident=0x3FF, data=b"\xff" * 8), dict(ident=0x2A5, data=bytes(range(1, 9))),
              dict(ident=0x1FFFFFFF, data=b"\xff" * 8, ext=True), dict(ident=0, ext=True), dict(ident=0x12345678, data=b"\xde\xad", ext=True),
              dict(ident=0x321, rtr=True, dlc=4), dict(ident=0x1ABCDEF0, rtr=True, dlc=8, ext=True), dict(ident=0x111, data=bytes(8), dlc=13),
              dict(ident=0x016, data=b"\x5a"), dict(ident=0x065, data=b"\x5a")]      # the last two: a stuff bit follows the CRC

def test_can_receiver_with_acknowledge():
    """Classic CAN at 500 kbit/s, back to back: 11-bit and 29-bit identifiers, remote frames,
    every length. Each frame is acknowledged in its slot, to the clock, and reaches the host."""
    rng = random.Random(5)
    frames = list(CAN_FRAMES)
    for _ in range(25):
        ext = rng.random() < 0.4
        frames.append(dict(ident=rng.randrange(1 << (29 if ext else 11)), ext=ext,
                           data=bytes(rng.choice((0, 0xFF, rng.randrange(256))) for _ in range(rng.randrange(9)))))
    stuffed = lambda f: CanSender.stuffed(CanSender.fields(**f) + [CanSender.crc(CanSender.fields(**f)) >> k & 1 for k in range(14, -1, -1)])
    assert all(stuffed(f)[-6:-1] in ([0] * 5, [1] * 5) for f in CAN_FRAMES[-2:])     # they are what the comment says
    b, node, sym = can_bench()
    for f in frames:
        node.send(**f)
    got = can_records(can_run(b, node))
    assert got == [can_expect(**f) for f in frames]
    assert all(f["acked"] and (min(f["pulls"]), max(f["pulls"])) == (0, 79) for f in node.frames)
    can_clean(b, node, 80)
    assert b.mem(2, sym["nbad"], 2) == [0, 0]

def test_can_receiver_with_spikes_and_after_an_error():
    """Two things the review of December 24 found. A dominant spike of 25 ns inside a
    recessive bit moved the bit clock all the way to the spike and cost the frame at about
    half of the places it could fall; and a frame that started within a clock or two of the
    moment the receiver had finished waiting out an error could be missed, because the
    receiver waited for the edge and the edge was past (it now waits for the level; the sweep
    below did not show a loss with the old program either, so it guards, it does not prove).
    Here: spikes of one and two clocks at 13 places in a recessive bit, in four bits of the
    frame that follow a recessive bit (after a dominant bit the receiver does not look for
    edges until it has sampled again, so a spike there never mattered); and a frame at each of 160 distances, clock by clock, from 10 to 12 bits after a
    broken one (11 is the least CAN allows, and where the receiver has just finished waiting)."""
    n = 80
    b, node, sym = can_bench(n)
    want = []
    wire = node.stuffed(node.fields(0x333, b"\xcc\x33"))
    rec = [i for i in range(2, 30) if wire[i - 1:i + 1] == [1, 1]][:4]     # four recessive bits after a recessive bit
    assert len(rec) == 4
    for bit in rec:
        for width in (1, 2):
            for off in (0, 6, 12, 18, 24, 30, 36, 42, 48, 54, 63, 70, 77):     # not on the sender's own sample point
                node.send(0x333, b"\xcc\x33", spikes=[(bit, off, width)])
                want.append(can_expect(0x333, b"\xcc\x33"))
    raw = can_run(b, node)
    assert can_records(raw) == want and all(f["acked"] for f in node.frames)
    assert all(0 <= min(f["pulls"]) and max(f["pulls"]) < n for f in node.frames)      # each acknowledge inside its slot
    assert not any(u.late for u in b.chip.u)
    # after a frame that broke off (six equal bits), the next frame at every phase
    b, node, sym = can_bench(n)
    late = [d for d in range(2 * n) if d >= n - 8]                # 11 bits less 8 clocks, and later: all of these must be received
    for d in range(2 * n):
        node.send(0x000, bytes(2), stuff_error=0, rest=10)
        node.idle(d)
        node.send(0x300 + d, bytes([d & 255]), gap=12)
    got = [r[0] - 0x300 for r in can_records(can_run(b, node))]
    assert [d for d in got if d in late] == late, sorted(set(late) - set(got))
    assert not node.errors and not any(u.late for u in b.chip.u)

def test_can_receiver_drops_what_is_wrong():
    """A wrong CRC, a dominant bit after the CRC, six equal bits, a start bit that does not last:
    none is acknowledged, none reaches the host, each is counted, and the next frame is fine."""
    b, node, sym = can_bench()
    good = []
    def ok(ident, data):
        node.send(ident, data); good.append(can_expect(ident, data))
    ok(0x100, b"\x01")
    node.send(0x101, b"\x02", bad_crc=True)
    ok(0x102, b"\x03")
    node.send(0x103, b"\x04", form_error=True)
    ok(0x104, b"\x05")
    node.send(0x000, bytes(2), stuff_error=0)                   # six dominant bits
    ok(0x106, b"\x06")
    node.send(0x7FF, b"\xff\xff", stuff_error=1)                # six recessive bits
    ok(0x108, b"\x07")
    node.send(0x016, b"\x5a", stuff_error=-1)                   # the stuff bit after the CRC
    ok(0x10A, b"\x08")
    node.glitch(20)                                             # the bus stays free after these two
    ok(0x10C, b"\x09")
    node.glitch(54, gap=1)
    ok(0x10E, b"\x0a")
    assert can_records(can_run(b, node)) == good
    assert [bool(f["acked"]) for f in node.frames] == [True, False] * 5 + [True] * 3
    can_clean(b, node, 80)
    assert b.mem(2, sym["nbad"], 2) == [2, 5]                   # CRC and form; three stuff errors and two false starts

def test_can_receiver_bit_rates_and_senders_off_frequency():
    """125 kbit/s to 1 Mbit/s at a 40 MHz clock, and senders whose bits are up to 2% shorter
    or 3% longer than the receiver expects (it moves its bit clock on every edge towards
    dominant; 2.5% shorter and 3.5% longer fail). At 1 Mbit/s the sample point has to be
    earlier (60%) to leave time for the acknowledge."""
    for n, at, off in ((80, 0.7, 0.03), (80, 0.7, -0.02), (160, 0.7, 0.015), (320, 0.7, -0.015), (40, 0.6, 0.01), (40, 0.6, -0.01), (40, 0.6, 0)):
        b, node, sym = can_bench(n, n * (1 + off), at)
        frames = CAN_FRAMES if n < 160 else CAN_FRAMES[5:12]
        for f in frames:
            node.send(**f)
        assert can_records(can_run(b, node)) == [can_expect(**f) for f in frames], (n, off)
        assert all(f["acked"] for f in node.frames)
        can_clean(b, node, n, slack=0.25)                       # the slot is where the receiver's clock puts it

def test_can_receiver_when_the_host_does_not_read():
    """The FIFO fills: the receiver stops taking frames, does not acknowledge what it cannot
    store, and carries on with a whole frame once the host has read. Nothing is torn, wherever
    in a record the FIFO filled: before it, inside the identifier, inside the data."""
    b, node, sym = can_bench()
    raw, sent, acked, ident = [], [], [], 0x500
    for before in ((3, 3), (0, 5), (2, 2), (3,)):                # data bytes of the frames that fit: 16, 15, 14, 8 bytes
        for k, n in enumerate(before + (8, 8)):                 # then one that does not, and one nobody has room for
            node.send(ident, bytes([ident & 255] * n))
            if k <= len(before):
                sent.append(can_expect(ident, bytes([ident & 255] * n)))
            acked.append(k <= len(before))
            ident += 1
        can_run(b, node, read=False)
        assert b.chip.peek(0x20 | R_FSTAT) >> 8 & 31 == FIFO_DEPTH        # full, with a record on its way
        can_run(b, node, raw)
    assert [f["acked"] for f in node.frames] == acked
    assert can_records(raw) == sent
    can_clean(b, node, 80)

def test_can_to_uart_gateway_without_a_host():
    """All four engines as one device: three receive CAN and acknowledge it, the fourth takes
    the records they produce and sends them out of a UART at 1 Mbaud. The host loads the
    programs and then does nothing."""
    b, node, sym = can_bench()
    mon = UartMon(("uo", 4), 40)
    b.models.append(mon)
    b.load(assemble(FW("uart_tx").replace("pull", "take"))[0], eng=3)   # the same transmitter, fed by an engine
    setup(b, 3, 0, 39, oinit=1, pins={4: 0})
    for f in CAN_FRAMES:
        node.send(**f)
    can_run(b, node, read=False)
    b.tick(14 * 10 * 40)                                        # the last record leaves the UART
    assert can_records(mon.bytes) == [can_expect(**f) for f in CAN_FRAMES] and mon.exact and not mon.errors
    assert all(f["acked"] for f in node.frames)
    can_clean(b, node, 80)

def usb_bench(tbit=80 / 3, jitter=0.0, seed=1, **lines):
    """fw/usb_*.s on the four engines, D- on uio[0] and D+ on uio[1], and a host on the bus."""
    port = UsbPort(("uio", 0), ("uio", 1), tbit=tbit, jitter=jitter, seed=seed, **lines)
    b = Bench(port, pads=BusPads(pull=0xFD))                    # D- pulled up, D+ pulled down
    for e, name in enumerate(("usb_rx", "usb_dev", "usb_tx", "usb_crc")):
        b.load(assemble(FW(name))[0], eng=e)
    setup(b, 3, 0, 0, ins=(FLAG(0), FLAG(1), FLAG(2), 0))
    setup(b, 2, 0, 25, ins=(UIO(0), 0, 0, 0), presc=171 << 8, pins={8: 0, 9: 1})
    setup(b, 1, 0, 0, ins=(FLAG(3), FLAG(4), FLAG(7), 0))
    setup(b, 0, 0, 23, ins=(UIO(0), UIO(1), FLAG(5), 0), presc=171 << 8)
    b.tick(200)
    return b, port, UsbHost(port, b.tick)

def usb_check_descriptors(d):
    dev, cfg = d["device"], d["config"]
    assert len(dev) == 18 and dev[:2] == b"\x12\x01" and dev[7] == 8 and dev[8:12] == bytes.fromhex("09120100") and dev[17] == 1
    assert d["device8"] == dev                                 # asked for 64, got all 18
    assert len(cfg) == 34 == cfg[2] and d["config9"] == cfg[:9] and d["config255"] == cfg
    assert cfg[9:18] == bytes([9, 4, 0, 0, 1, 3, 0, 0, 0])     # one interface, HID, one endpoint
    assert cfg[27:34] == bytes([7, 5, 0x81, 3, 8, 0, 10])      # endpoint 1 IN, interrupt, 8 bytes
    assert d["langs"] == bytes([4, 3, 9, 4])
    text = lambda x: x[2:].decode("utf-16-le")
    assert (text(d["manufacturer"]), text(d["product"])) == ("S Gupta", "Lyrebird")

def usb_clean(b, port, host):
    """Nothing went wrong on the way: every answer came 2 to 7.5 bit times after the host's
    packet (checked per answer by the host), no edge more than a clock off the bit grid."""
    assert not port.errors and not b.pads.clash
    assert max(host.turnaround) < 3 and max(p.grid for p in port.packets) <= 1.0
    assert not any(u.late for u in b.chip.u) and all(b.chip.peek(e << 4 | R_FSTAT) == 0 for e in range(4))

def test_usb_low_speed_device_enumerates():
    """A low-speed USB host resets the bus, reads the descriptors, gives the device an address
    and configures it, in the order and with the lengths real hosts use, with keep-alives in
    between. The device is four programs on the four engines; the host model knows USB only."""
    b, port, host = usb_bench()
    d = host.enumerate()
    usb_check_descriptors(d)
    assert b.chip.flags >> 6 & 1                               # configured
    assert len(host.turnaround) == 45 and host.naks == 0      # every transaction answered, never "not ready"
    usb_clean(b, port, host)
    # the manufacturer string is 16 bytes: two full packets, so an empty one has to end it
    assert [l for l in host.log if "IN 5.0" in l][-7:-4] == [
        "IN 5.0: DATA1 1003530020004700 after 2.51 bit times", "IN 5.0: DATA0 7500700074006100 after 2.48 bit times",
        "IN 5.0: DATA1  after 2.48 bit times"], host.log[-12:]

def test_usb_device_reports_errors_and_reset():
    b, port, host = usb_bench()
    d = host.enumerate()
    rep = host.hid_setup(d["config"])                          # SET_IDLE, then the report descriptor
    assert len(rep) == 45 and rep[:4] == bytes([5, 1, 9, 6]) and rep[-1] == 0xC0      # a keyboard
    # endpoint 1 says NAK until the host computer's side has pushed a whole 8-byte report
    assert host.in_(5, 1).name == "NAK"
    keys = [bytes([0, 0, 0x0F, 0, 0, 0, 0, 0]), bytes(8), bytes([2, 0, 0x1C, 0, 0, 0, 0, 0]), bytes(8)]
    got = []
    for k in keys:
        b.push(1, *k[:5])
        assert host.in_(5, 1).name == "NAK"                    # five bytes are not a report
        b.push(1, *k[5:])
        b.tick(60)
        pk = host.in_(5, 1)
        got.append((pk.name, pk.payload))
        assert host.in_(5, 1).name == "NAK"
    assert got == list(zip(("DATA0", "DATA1", "DATA0", "DATA1"), keys))
    # the host misses a report (it sends no ACK): the same report comes again, with the same PID
    b.push(1, *range(1, 9))
    b.tick(60)
    first, again = host.in_(5, 1, ack=False), host.in_(5, 1)
    assert (first.name, first.payload) == (again.name, again.payload) == ("DATA0", bytes(range(1, 9)))
    assert host.in_(5, 1).name == "NAK"
    # tokens for other addresses or endpoints: not a sound
    assert host.in_(6, 0) is None and host.in_(5, 2) is None and host.setup(7, bytes(8)) is None
    # a SETUP whose data has a wrong CRC16 gets no answer; sent again, it does
    assert host.setup(5, bytes([0x80, 6, 0, 1, 0, 0, 18, 0]), corrupt=True) is None
    assert host.get_descriptor(1, length=18) == d["device"]
    # requests the device does not know: STALL; the next request works
    for bm, req, value in ((0x80, 6, 0x0600), (0xA1, 3, 0), (0x80, 6, 0x0303)):   # no such descriptor; GET_PROTOCOL (not a boot device); no such string
        try:
            host.control_in(5, bm, req, value, 0, 10)
            raise AssertionError("no STALL")
        except Stall:
            pass
    assert host.control_in(5, 0x80, 0, 0, 0, 2) == b"\0\0"     # GET_STATUS
    assert host.get_descriptor(2, length=9) == d["config"][:9]
    assert host.get_descriptor(0x21, length=9, bm=0x81) == d["config"][18:27]
    host.control_out(5, 0x21, 0x09, 0x0200, 0, b"\x01")        # SET_REPORT: a data stage towards the device
    host.control_out(5, 0x21, 0x0B, 0, 0)                      # SET_PROTOCOL
    # a bus reset in the middle of it all: back to address 0, not configured
    port.reset(600)
    b.tick(2600)
    assert host.in_(5, 0) is None and not b.chip.flags >> 6 & 1
    host.addr = 0
    assert host.get_descriptor(1, length=8) == d["device"][:8]
    usb_clean(b, port, host)

def test_usb_device_standard_requests_and_another_device_on_the_hub():
    """What chapter 9 of the specification asks of every device beyond enumeration, and what a
    second low-speed device on the same hub does to this one. All of it was missing or wrong
    until the review of December 24: fw/usb_dev.s took a stranger's ACK for its own, kept its
    data toggle through SET_CONFIGURATION, refused GET_CONFIGURATION and HID GET_REPORT, and
    accepted every request it did not know."""
    b, port, host = usb_bench()
    d = host.enumerate()                                       # ends with SET_CONFIGURATION(1)
    cfg = lambda: host.control_in(5, 0x80, 8, 0, 0, 1)         # GET_CONFIGURATION
    assert cfg() == b"\x01" and b.chip.flags >> 6 & 1
    host.control_out(5, 0x00, 9, 0)                            # SET_CONFIGURATION(0): addressed, not configured
    assert cfg() == b"\x00" and not b.chip.flags >> 6 & 1
    for bm, req, value, index in ((0x00, 9, 7, 0),             # a configuration that does not exist
                                  (0x00, 0x55, 0, 0), (0x00, 7, 0x0100, 0),   # no such request; SET_DESCRIPTOR
                                  (0x00, 3, 1, 0), (0x00, 1, 1, 0),           # remote wake-up, set and cleared: there is none
                                  (0x01, 11, 0, 0),                           # SET_INTERFACE: there is one setting
                                  (0x02, 3, 0, 0x81)):                        # SET_FEATURE(ENDPOINT_HALT): not implemented, and it says so
        try:
            host.control_out(5, bm, req, value, index)
            raise AssertionError(f"no STALL for request {req} to {bm:#04x}")
        except Stall:
            pass
    assert cfg() == b"\x00"                                    # ... and none of them changed anything
    host.control_out(5, 0x00, 9, 1)
    assert cfg() == b"\x01" and b.chip.flags >> 6 & 1
    assert host.control_in(5, 0x80, 8, 0, 0, 8) == b"\x01"     # asked for more than there is: still one byte
    assert host.control_in(5, 0x81, 10, 0, 0, 1) == b"\x00"    # GET_INTERFACE
    assert host.control_in(5, 0x81, 0, 0, 0, 2) == host.control_in(5, 0x82, 0, 0, 0x81, 2) == b"\0\0"   # GET_STATUS: interface, endpoint
    assert host.control_in(5, 0xA1, 2, 0, 0, 1) == b"\x00"     # HID GET_IDLE

    def report(k):
        b.push(1, *k)
        b.tick(60)
        pk = host.in_(5, 1)
        return pk.name, pk.payload
    k1, k2, k3 = bytes([0, 0, 4, 0, 0, 0, 0, 0]), bytes(8), bytes([2, 0, 5, 6, 0, 0, 0, 0])
    assert report(k1) == ("DATA0", k1)
    assert host.control_in(5, 0xA1, 1, 0x0100, 0, 8) == k1     # HID GET_REPORT: the last report
    # the data toggle of endpoint 1 starts again at DATA0 with SET_CONFIGURATION and with
    # CLEAR_FEATURE(ENDPOINT_HALT) (USB 2.0, 9.1.1.5 and 9.4.5); otherwise the host drops a report
    host.control_out(5, 0x00, 9, 1)
    assert [report(k) for k in (k2, k3, k1)] == [("DATA0", k2), ("DATA1", k3), ("DATA0", k1)]
    host.control_out(5, 0x02, 1, 0, 0x81)
    assert [report(k) for k in (k2, k3)] == [("DATA0", k2), ("DATA1", k3)]

    # Another device on the hub. The host does not get our report (so sends no ACK), then
    # talks to the other device and acknowledges that device's data. That ACK is not ours: the
    # report comes again, with the same PID, the next time we are asked.
    b.push(1, *k1)
    b.tick(60)
    first = host.in_(5, 1, ack=False)
    host.other(9)
    again = host.in_(5, 1)
    assert (first.name, first.payload) == (again.name, again.payload) == ("DATA0", k1)
    assert report(k2) == ("DATA1", k2)
    # The same in the middle of a control transfer: a descriptor in three packets, the ACK of
    # the second lost and two strangers' transactions before it is asked for again.
    assert host.setup(5, bytes([0x80, 6, 0, 1, 0, 0, 18, 0])).name == "ACK"
    b.tick(200)
    p1, p2 = host.in_(5, 0), host.in_(5, 0, ack=False)
    host.other(9)
    host.other(11, bytes(8), "DATA1")
    p2b, p3 = host.in_(5, 0), host.in_(5, 0)
    assert [p.name for p in (p1, p2, p2b, p3)] == ["DATA1", "DATA0", "DATA0", "DATA1"] and p2.payload == p2b.payload
    assert p1.payload + p2.payload + p3.payload == d["device"]
    assert host.out(5, 0, "DATA1").name == "ACK"               # the status stage
    assert host.get_descriptor(2, length=9) == d["config"][:9]
    usb_clean(b, port, host)
    port.reset(600)                                            # a bus reset: no configuration any more
    b.tick(2600)
    assert host.control_in(0, 0x80, 8, 0, 0, 1) == b"\x00"

def test_usb_device_when_the_two_lines_do_not_move_together():
    """D- and D+ are two wires, two pads and two synchronisers, and low-speed edges take 75 to
    300 ns: the two lines do not cross the receivers' thresholds on the same clock. Until the
    review of December 24 the receiver gave D+ three clocks to follow D- at the start of a
    packet and took anything later for an end-of-packet, so 100 ns of skew made the device
    deaf; the host model moved both lines on the same clock and could not show it.
    Here: D+ 6 clocks (150 ns) behind and ahead of D-; every rising edge, and every falling
    edge, 8 clocks late; and 3 clocks of skew together with a host 1.5% off frequency or with
    the full 75 ns of jitter on every edge."""
    n = 80 / 3
    for tbit, jitter, lines in ((n, 0, dict(skew=6)), (n, 0, dict(skew=-6)), (n, 0, dict(late_rise=8)), (n, 0, dict(late_rise=-8)),
                                (n * 1.015, 2.0, dict(skew=-3)), (n * 0.985, 2.0, dict(skew=3)),
                                (n, 3.0, dict(skew=3)), (n, 3.0, dict(skew=-3))):
        b, port, host = usb_bench(tbit, jitter, seed=7, **lines)
        usb_check_descriptors(host.enumerate())
        for i, name in enumerate(("DATA0", "DATA1", "DATA0")):
            k = bytes([i, 0, 4 + i, 5, 0, 0, 0, 0])
            b.push(1, *k)
            b.tick(60)
            pk = host.in_(5, 1)
            assert (pk.name, pk.payload) == (name, k), (lines, pk)
        usb_clean(b, port, host)

def test_usb_device_with_a_host_off_frequency_and_jittery():
    """A low-speed device must accept a host 1.5 % fast or slow and edges 75 ns (3 clocks) from
    where the last edge says they should be. Here: 1.5 % with every edge up to 2 clocks either
    way (so up to 4 clocks, 100 ns, between two edges), and 3 clocks either way at nominal."""
    for tbit, jitter in ((80 / 3 * 1.015, 2.0), (80 / 3 * 0.985, 2.0), (80 / 3, 3.0)):
        b, port, host = usb_bench(tbit, jitter, seed=7)
        usb_check_descriptors(host.enumerate())
        usb_clean(b, port, host)
    # the receiver alone: packets of awkward bytes (long runs of ones need stuffing) under jitter
    b, port, host = usb_bench(jitter=4.0, seed=11)
    b.wr(0x10 | R_CTRL, 0)                                     # the device logic stopped: bytes stay in the receiver's FIFO
    rnd = random.Random(5)
    for i in range(60):
        pkt = usb_data("DATA1" if i & 1 else "DATA0", bytes(rnd.choice((0, 0xFF, 0x7E, rnd.randrange(256))) for _ in range(rnd.randrange(9))))
        port.send(pkt)
        b.until(lambda: not port.busy())
        b.tick(60)
        got = []
        while (v := b.pop(0)) is not None:
            got.append(v)
        assert bytes(got) == pkt and b.chip.flags >> 4 & 1, (i, pkt.hex(), bytes(got).hex())

def test_deadline_analysis_matches_hardware_monitor():
    """The assembler's static bound and the chip's LATE flag must agree: at PERIOD = bound the
    program is never late, one below it is."""
    src = "top: @ tgl 0\n nop\n nop\n nop\n @ tgl 0\n jmp top"
    words = assemble(src)[0]
    bound = min_period(words)[0]
    assert bound == 3
    for period, late in ((bound, 0), (bound - 1, 1)):
        b = Bench()
        b.load(words)
        setup(b, 0, 0, period)
        b.tick(100)
        assert b.chip.u[0].late == late

def test_spacing_after_a_wait_that_ends_on_the_tick():
    """A receiver that waits for "an edge or the tick" restarts the timer at the next '@', which
    is not on the tick. The assembler states the spacing this gives; the model must agree."""
    for body, extra in (("", 2), (" jc s\n tld r1\ns:", 3), (" nop\n nop\n", 4)):
        words = assemble("ldi r1, 9\na: wait in0.fall, tick.hi\n" + body + " @ shi r0, msb, 0, tgl 1\n jmp a")[0]
        (note,) = unchecked(words)
        assert int(re.search(r"PERIOD \+ (\d+),", note)[1]) == extra
        b = Bench()
        b.load(words, eng=0)
        setup(b, 0, 0, 40, pins={4: 1})
        seen, level = [], 0
        for i in range(400):
            b.tick()
            if b.pads.get(("uo", 4)) != level:
                level ^= 1; seen.append(i)
        assert {y - x for x, y in zip(seen, seen[1:])} == {40 + extra}
    assert not unchecked(assemble("a: @ wait in0.fall, tick.hi\n @ tgl 1\n jmp a")[0])      # a pinned wait is on the grid

def test_assembler_data_words():
    """`.word` takes a list and checks its values; data is not read as instructions by the
    deadline analysis; the search for the next '@' after a wait does not explode. (All four
    were defects until the review of December 24: `.word 1, 2, 3` gave one word, `.word 70000`
    was cut to 16 bits in silence, a table entry with bit 15 set counted as a pinned
    instruction, and 24 branches after a wait took more than a minute to analyse.)"""
    from lyre.asm import AsmError, pinned_blocking
    words, sym = assemble("t: .word 1, 2, 3\n .word -1, 0xFFFF\nend: nop")
    assert list(words) == [1, 2, 3, 0xFFFF, 0xFFFF, 0] and sym == {"t": 0, "end": 5} and words.data == {0, 1, 2, 3, 4}
    for bad in (".word 70000", ".word -40000", ".word", "@ .word 1", ".word 1,"):
        try:
            assemble(bad)
            raise AssertionError(f"accepted: {bad}")
        except AsmError:
            pass
    code = "top: @ tgl 0\n nop\n @ tgl 0\n jmp top\n"
    table = "t: .word 0x8404, 0xC8A0, 0xE800, 0xFFFF\n"       # as instructions: '@ pld', a pinned wait, a pinned push, ...
    for src in (code + table, table.replace("t:", "jmp top\nt:") + code):
        w = assemble(src)[0]
        assert min_period(w)[0] == 1 and not unchecked(w) and not pinned_blocking(w), src
    assert link({"a": "x: .word 5\n @ nop", "b": ".word 7, 8\n nop"})[0].data == {0, 2, 3}
    many = "w: wait in0.fall, tick.hi\n" + "".join(f" jhi in1, l{i}\nl{i}: nop\n" for i in range(60)) + " @ tgl 0\n jmp w"
    (note,) = unchecked(assemble(many)[0])
    assert "spacing PERIOD + 122" in note

def test_assembler_says_how_fast_inputs_may_change():
    """A wait sees an edge only on its clock, so a receiver whose input is too fast loses bits
    and no flag says so (the review of December 24 showed it with fw/spi_target.s: wrong bytes
    at a 6-clock half period, LATE and FSTAT both clear). The assembler now gives, for every
    wait on an input, how long the program is away before it waits again."""
    from lyre.asm import input_reach
    w = assemble("top: wait in0.rise\n nop\n nop\n wait in1.lo\n push r0\n jmp top\nt: .word 0x4800")[0]
    assert input_reach(w) == [(0, 3, [], 3), (3, 3, ["fifo"], 3)]
    assert input_reach(assemble("a: wait in0.fall\nb: nop\n jmp b")[0]) == [(0, None, [], None)]      # a loop without a wait
    assert input_reach(assemble("a: wait tick.hi\n @ tgl 0\n wait in2.hi, tick.hi\n @ tgl 0\n jmp a")[0]) == [(2, 3, ["tick"], 3)]
    # the SPI target: the tool says 9 clocks; test_spi_target shows it working at 8 and failing at 6
    assert max(c for _, c, _, _ in input_reach(assemble(FW("spi_target"))[0])) == 9
    # no bound for this one, but never under 6: test_mimic shows edges 6 apart heard and 5 apart lost
    assert input_reach(assemble(FW("mimic"))[0]) == [(5, None, ["fifo", "tick"], 6)]
    for name in ("i2c_target", "ps2_rx", "two_line_rx", "usb_rx", "manchester_rx", "can_rx"):
        assert input_reach(assemble(FW(name))[0]), name                 # each of them waits on inputs, and gets a figure

def test_assembler_follows_a_return_to_its_own_call():
    """Found in the blind trial of December 24. The deadline analysis took a ret to go back
    behind every call of the program, so a subroutine called from two places looked like a
    loop and the answer was "cannot bound"; and a loop that only a blocking pull can follow
    was reported although no pinned instruction can be late after it."""
    from lyre.asm import listing
    two = "a: pull r0\n call q\n call q\n @ set 0\n call p\n jmp a\np: @ nop\n ret\nq: nop\n nop\n nop\n nop\n ret"
    assert min_period(assemble(two)[0]) == (1, 3)                    # '@' at 3, call, '@' at 6
    assert min_period(assemble(two)[0], through_fifo=True) == (15, 6)    # round the loop when the FIFO is ready
    # the same subroutine behind two calls with different code after them: the longer way counts
    assert min_period(assemble("a: @ set 0\n call p\n nop\n nop\n nop\n @ clr 0\n call p\n @ tgl 0\n jmp a\np: @ nop\n ret")[0]) == (4, 9)
    # a loop that leads only to a blocking pull ends the chain; one that an '@' follows cannot be bounded
    assert min_period(assemble("a: pull r0\n @ set 0\n ldi r1, 9\nq: djnz r1, q\n jmp a")[0]) == (0, None)
    assert min_period(assemble("a: @ set 0\n ldi r1, 9\nq: djnz r1, q\n @ clr 0\n jmp a")[0])[0] is None
    # the bound for fw/swd.s came down from 9 to 8 with this, and 8 is exact: never late at 8, late at 7
    assert min_period(assemble(FW("swd"))[0]) == (8, 120)
    for period, late in ((8, 0), (7, 1)):
        b, tgt = swd_bench(period)
        b.push(0, 0)
        b.until(lambda: b.chip.u[0].rx)
        b.pop(0)
        assert swd(b, 0, 1, 0x0) == (1, 0x2BA01477, 0)
        assert swd(b, 0, 0, 0x4, 0x50000000) == (1, None, 0) and swd(b, 0, 1, 0x4) == (1, 0xF0000000, 0)
        b.tick(200)
        assert b.chip.u[0].late == late and not tgt.errors, period
    # the listing shows where a conditional branch goes, not the eight bits it holds
    assert listing(assemble(" nop\nl: nop\n jnc l")[0]).splitlines()[2].split(None, 2)[2] == "jlo c, 1"
    assert "jz r0, 261" in listing(assemble(" .org 256\n" + " nop\n" * 5 + "t: nop\n jz r0, t")[0])

def test_assembler_figures_for_inputs_hold_on_the_model():
    """What tools/lyre-as prints about inputs, checked where it can be: while the CAN, USB
    and SPI target tests run, the clocks of the instructions an engine executes between the
    end of one wait and the end of the next are counted. They are never more than the figure
    the assembler gives for that wait, never fewer than its floor, and the figure is reached
    exactly for the waits listed at the end (so it is not just a generous bound)."""
    import collections
    from lyre import sim
    from lyre.asm import input_reach, _clocks
    img = {n: assemble(FW(n))[0] for n in ("can_rx", "usb_rx", "usb_crc", "spi_target")}
    fig = {n: {a: (c, m) for a, c, hz, m in input_reach(w)} for n, w in img.items()}
    most, bad, state, orig = collections.defaultdict(int), [], {}, sim.Chip.step
    def step(chip, *a, **k):
        pcs = [u.pc for u in chip.u]
        r = orig(chip, *a, **k)
        for e, u in enumerate(chip.u):
            w = chip.executed[e]
            if w is None: continue
            st = state.setdefault((id(chip), e), [None, 0])
            if w >> 11 & 15 != OP["WAIT"]:
                st[1] += _clocks(w)
                continue
            name = next((n for n, im in img.items() if u.mem[:len(im)] == list(im)), None)
            if st[0] and st[0][0] == name and st[0][1] in fig[name]:
                c, m = fig[name][st[0][1]]
                most[st[0]] = max(most[st[0]], st[1] + 1)
                if (c is not None and st[1] + 1 > c) or (m is not None and st[1] + 1 < m): bad.append((st[0], st[1] + 1, c, m))
            at = [p for p in (pcs[e], (pcs[e] - 1) % MEM) if u.mem[p] == w]
            st[0], st[1] = ((name, at[0]) if name and at else None), 0
        return r
    sim.Chip.step = step
    try:
        test_can_receiver_with_acknowledge(); test_can_receiver_drops_what_is_wrong()
        test_usb_low_speed_device_enumerates(); test_spi_target()
    finally:
        sim.Chip.step = orig
    assert not bad, bad[:5]
    for key in (("can_rx", 16), ("can_rx", 40), ("usb_rx", 18), ("usb_rx", 36), ("spi_target", 15), ("usb_crc", 12)):
        assert most[key] == fig[key[0]][key[1]][0], (key, most[key], fig[key[0]][key[1]])

class Edges:
    """Puts edges on a chip input a given number of clocks apart, and notes when an output moves."""
    def __init__(s, pin, out):
        s.pin, s.out, s.plan, s.t, s.level, s.seen, s.last = pin, out, [], 0, 1, [], None

    def play(s, gaps, start=20):
        at, s.plan = s.t + start, []
        for g in [0] + list(gaps):
            at += g; s.plan.append(at)

    def step(s, p):
        s.t += 1
        if s.plan and s.t == s.plan[0]:
            s.plan.pop(0); s.level ^= 1
        p.put(s.pin, s.level)
        v = p.get(s.out)
        if s.last is not None and v != s.last: s.seen.append(s.t)
        s.last = v

def mimic(gaps, presc=0, edit=None, hear=True):
    """Have fw/mimic.s hear edges `gaps` engine clocks apart and say them again. Returns the
    tape as the host reads it and the clocks between the edges it said."""
    w = Edges(("ui", 3), ("uo", 4))
    b = Bench(w)
    img = assemble(FW("mimic"))[0]
    b.load(img)
    setup(b, 0, 0, 0xFFFF, ins=(UI(3), 0, 0, 0), oinit=1, pins={4: 0}, presc=presc)
    n = len(gaps) + 1
    b.push(0, n); b.tick(40 * (presc + 1))
    w.play([g * (presc + 1) for g in gaps])
    b.until(lambda: b.chip.flags & 1, sum(gaps) * (presc + 1) + 2000)
    tape = b.mem(0, len(img) - 1, n)
    if edit:                                            # the tape is the host's between the two
        b.wr(len(img), *edit(tape[1:]), space=SP_PROG)
    w.seen = []
    b.push(0, n)
    b.tick(sum(gaps) * (presc + 1) * 2 + 2000)
    return tape, [y - x for x, y in zip(w.seen, w.seen[1:])]

def test_mimic_hears_a_wire_and_says_it_again():
    """fw/mimic.s knows no protocol: it writes down when a wire moved and moves a pin at the
    same distances. Any distances from 6 to 65,535 engine clocks come back clock for clock."""
    rnd = random.Random(11)
    for gaps in ([6] * 9, [65535, 6, 65535], [rnd.choice((6, 7, 8, 9, 10, 50, 333, 4000)) for _ in range(120)],
                 [rnd.randrange(6, 3000) for _ in range(40)]):
        tape, said = mimic(gaps)
        assert said == gaps and tape[1:] == [65537 - g for g in gaps]
    for presc in (1, 15):                               # slower wires: everything in engine clocks,
        gaps = [rnd.randrange(6, 200) for _ in range(12)]   # also the memory access that is shorter there
        assert mimic(gaps, presc)[1] == [g * (presc + 1) for g in gaps]
    # the limit the program's header and the assembler give: edges 5 clocks apart are not all heard
    try: mimic([5] * 5); assert False
    except TimeoutError: pass
    # the host may change the tape before it is played: the same edges at half the speed
    assert mimic([20, 9, 31], edit=lambda t: [65537 - 2 * (65537 - x) for x in t])[1] == [40, 18, 62]
    # a UART frame it was never told about: recorded from a sender, said again, read by the UART monitor
    div, data = 16, [0x55, 0xA7, 0x00, 0xFF]
    bits = [1] + [x for d in data for x in [0] + [d >> i & 1 for i in range(8)] + [1]]
    gaps, run = [], 0
    for x, y in zip(bits, bits[1:]):
        run += div
        if x != y: gaps.append(run); run = 0
    mon = UartMon(("uo", 4), div)
    w = Edges(("ui", 3), ("uo", 4))
    b = Bench(w, mon)
    img = assemble(FW("mimic"))[0]
    b.load(img)
    setup(b, 0, 0, 0xFFFF, ins=(UI(3), 0, 0, 0), oinit=1, pins={4: 0})
    b.push(0, len(gaps)); b.tick(40)
    w.play(gaps[1:]); b.until(lambda: b.chip.flags & 1)
    b.push(0, len(gaps)); b.tick(sum(gaps) + 400)
    assert mon.bytes == data and mon.exact and not mon.errors

if __name__ == "__main__":                       # python3 test/test_model.py [words]: the tests whose name has all the words
    for k, v in list(globals().items()):
        if k.startswith("test_") and all(w in k for w in sys.argv[1:]):
            v(); print("ok", k, flush=True)
