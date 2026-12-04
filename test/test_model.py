"""Firmware tests on the golden model alone (no RTL simulator needed):  pytest test/test_model.py

The same device models and the same firmware are used again on the RTL in test.py.
"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from lyre.isa import *
from lyre.asm import assemble, link, min_period
from lyre.models import Bench, UartMon, UartDrv, SpiTarget, I2cTarget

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
    # clocks per bit, prescaler. 521 = 115200 baud at 60 MHz; the last one is 300 baud.
    for div, presc in ((2, 0), (16, 0), (521, 0), (32, 3), (200000, 3)):
        mon = UartMon(("uo", 4), div)
        b = Bench(mon)
        b.load(assemble(FW("uart_tx"))[0])
        setup(b, 0, 0, div // (presc + 1) - 1, oinit=1, pins={4: 0}, presc=presc)
        data = [0x55, 0x00, 0xFF, 0xA7] if div < 1000 else [0xA7]
        b.push(0, *data)
        b.until(lambda: len(mon.bytes) == len(data), 10 * div * len(data) + 1000)
        assert mon.bytes == data and mon.exact and not mon.errors and not b.chip.u[0].late

def test_uart_rx():
    for div in (4, 16, 521):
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

def test_uart_loopback_through_pin_readback():
    b = Bench()
    image, entry = link({"tx": FW("uart_tx"), "rx": FW("uart_rx")})
    b.load(image)
    setup(b, 0, entry["tx"], 15, oinit=1, pins={4: 0})
    setup(b, 1, entry["rx"], 15, ins=(UO(4), 0, 0, 0))  # RX listens to uo_out[4] inside the chip
    for x in (0x12, 0xFE, 0x80):
        b.push(0, x)
        b.until(lambda: b.chip.u[1].rx)
        assert b.pop(1) == x

def spi_run(mode, period, data, reply):
    tgt = SpiTarget(cs=("uio", 0), sck=("uio", 3), mosi=("uio", 1), miso=("uio", 2), mode=mode, reply=reply)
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
    """Writes work up to SCK = clk/4. Reads need PERIOD >= 2 (clk/6): the two-flop input
    synchroniser plus the peripheral's reaction take three clocks of every half period."""
    for mode in range(4):
        for period in (1, 2, 5):
            data = [random.randrange(256) for _ in range(5)]
            reply = [random.randrange(256) for _ in range(5)]
            tgt, got = spi_run(mode, period, data, list(reply))
            assert tgt.rx == data and tgt.frames == 1, (mode, period, tgt.rx, data)
            assert period < 2 or got == reply, (mode, period, got, reply)

def i2c_bench(period=9, stretch=0):
    tgt = I2cTarget(("uio", 6), ("uio", 7), 0x50, stretch)
    b = Bench(tgt)
    b.load(assemble(FW("i2c_ctrl"))[0])
    setup(b, 0, 0, period, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})
    return b, tgt

def i2c(b, cmd, data=None):
    b.push(0, cmd, *([] if data is None else [data]))
    if cmd & 2:
        b.tick(400); return None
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

if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
