#!/usr/bin/env python3
"""Outside judges: what do decoders the author did not write make of the waveforms?

    python3 test/judge.py [words of a name]      needs sigrok-cli (apt install sigrok-cli)

The models in tools/lyre/models.py and tools/lyre/usb.py that the tests use were written by
the person who wrote the firmware, so a misreading of a protocol can be in both. Here each
program runs on the golden model, the pins are recorded once per clock (40 MHz), and the
recording goes to the protocol decoders of the sigrok project (libsigrokdecode), which know
nothing of this chip. What they decode has to be what was sent.

It is not a proof of conformance: a decoder is lenient where a device may be strict (it
samples once per bit, and most of them do not check minimum times). It answers a narrower
question: is this UART, this I2C, this CAN, this USB, for somebody else's reading of them.
"""
import re, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model as tm
from test_model import *
from lyre import usb

HZ = 40_000_000


class Rec:
    """A model for Bench: one byte per clock, bit k = pin k of `pins`."""
    def __init__(s, *pins):
        s.pins, s.buf = pins, bytearray()

    def step(s, p):
        s.buf.append(sum(p.get(pin) << i for i, pin in enumerate(s.pins)))


def sigrok(rec, decoders, show):
    """Run the recording through a stack of decoders. Returns the annotation lines asked for."""
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(rec.buf); f.flush()
        cmd = ["sigrok-cli", "-i", f.name, "-I", f"binary:numchannels={len(rec.pins)}:samplerate={HZ}",
               "-P", decoders, "-A", show]
        r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 0 and not r.stderr.strip(), r.stderr[:400]
    return [l.split(": ", 1)[1] for l in r.stdout.splitlines() if ": " in l]


def judge_uart():
    """fw/uart_tx.s at 115,200 baud (347 clocks per bit) and at 1 Mbaud; fw/uart_rx.s receives
    what a sender model transmits, and sigrok reads the same line."""
    for div, baud in ((347, 115200), (40, 1000000)):
        rec = Rec(("uo", 4))
        b = Bench(rec)
        b.load(assemble(FW("uart_tx"))[0])
        setup(b, 0, 0, div - 1, oinit=1, pins={4: 0})
        b.tick(4 * div)
        data = [0x55, 0x00, 0xFF, 0xA7, 0x4C, 0x80, 0x01]
        b.push(0, *data)
        b.tick(div * 10 * len(data) + 6 * div)
        got = sigrok(rec, f"uart:baudrate={baud}:rx=0", "uart=rx-data")
        assert [int(x, 16) for x in got] == data, got
    return "7 bytes at 115,200 baud and at 1 Mbaud"


def judge_spi():
    """fw/spi_cpha0.s and fw/spi_cpha1.s as controller, all four modes, SCK = clk/6: both
    directions as sigrok's SPI decoder reads them."""
    for mode in range(4):
        tgt = SpiTarget(cs=("uio", 0), sck=("uio", 3), mosi=("uio", 1), miso=("uio", 2), mode=mode, reply=[0x9A, 0x00, 0xFF, 0x3C], delay=0)
        rec = Rec(("uio", 3), ("uio", 2), ("uio", 1), ("uio", 0))          # clk, miso, mosi, cs
        b = Bench(tgt, rec)
        b.load(assemble(FW("spi_cpha%d" % (mode & 1)))[0])
        setup(b, 0, 0, 2, ins=(UIO(2), 0, 0, 0), oinit=4 | (mode >> 1) << 1, pins={8: 2, 9: 0, 11: 1})
        b.tick(20)
        data = [0xC3, 0x5A, 0x00, 0xFF]
        b.push(0, len(data))
        for x in data:
            b.push(0, x)
            b.until(lambda: b.chip.u[0].rx)
            b.pop(0)
        b.tick(40)
        dec = f"spi:clk=0:miso=1:mosi=2:cs=3:cpol={mode >> 1}:cpha={mode & 1}"
        assert [int(x, 16) for x in sigrok(rec, dec, "spi=mosi-data")] == data, mode
        assert [int(x, 16) for x in sigrok(rec, dec, "spi=miso-data")] == [0x9A, 0x00, 0xFF, 0x3C], mode
    return "4 bytes each way in modes 0 to 3 at 6.7 MHz"


def judge_i2c():
    """fw/i2c_ctrl.s in Fast mode: a write of two bytes, a repeated START, a read of two bytes
    with the controller's own ACK and NAK, STOP; and an address nobody answers."""
    tgt = I2cTarget(("uio", 6), ("uio", 7), 0x50, 0)
    rec = Rec(("uio", 6), ("uio", 7))                                       # scl, sda
    b = Bench(tgt, rec)
    b.load(assemble(FW("i2c_ctrl"))[0])
    setup(b, 0, 0, 26, ins=(UIO(7), UIO(6), 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})
    b.tick(200)
    tgt.mem.update({0x10: 0xDE, 0x11: 0xAD})
    r = [i2c(b, START, 0xA0), i2c(b, 0, 0x10), i2c(b, START, 0xA1), i2c(b, READ), i2c(b, READ | NAK | STOP)]
    assert r == [0, 0, 0, 0xDE, 0xAD]
    b.tick(600)
    r.append(i2c(b, START | STOP, 0x42 << 1))
    b.tick(600)
    got = sigrok(rec, "i2c:scl=0:sda=1", "i2c=start:repeat-start:stop:ack:nack:address-read:address-write:data-read:data-write")
    got = [l for l in got if l not in ("Write", "Read")]                    # the direction bit, which the address lines repeat
    want = ["Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Start repeat", "Address read: 50", "ACK",
            "Data read: DE", "ACK", "Data read: AD", "NACK", "Stop",
            "Start", "Address write: 42", "NACK", "Stop"]
    assert got == want, got
    return "write, repeated START, read with ACK and NAK, STOP, and an address without a device (357 kHz)"


def judge_can():
    """fw/can_rx.s on a bus with a sending node: sigrok's CAN decoder reads the same line and
    has to find each frame whole, with the acknowledge slot dominant: our bit, in the right
    place. 500 kbit/s and 1 Mbit/s, 11-bit and 29-bit identifiers, a remote frame.
    (The remote frame has length code 0. With any other length code this decoder goes on to
    read that many data bytes, which a remote frame does not have (ISO 11898-1, 10.4.3); the
    receiver here follows the standard, and test_model.py tests it with length codes 4 and 8.)"""
    out = 0
    for n, at, rate in ((80, 0.7, 500000), (40, 0.6, 1000000)):
        b, node, sym = can_bench(n, at=at)
        rec = Rec(("uio", 3))
        b.models.append(rec)
        frames = [dict(ident=0x123, data=b"\x11\x22\x33"), dict(ident=0x7FF, data=b"\xff" * 8), dict(ident=0x000),
                  dict(ident=0x1ABCDEF0, data=b"\xde\xad\xbe\xef", ext=True), dict(ident=0x321, rtr=True, dlc=0), dict(ident=0x555, data=b"\xaa\x55")]
        for f in frames:
            node.send(gap=4, **f)
        raw = can_run(b, node)
        b.tick(20 * n)
        assert can_records(raw) == [can_expect(**f) for f in frames]
        got = sigrok(rec, f"can:can_rx=0:nominal_bitrate={rate}:sample_point={at * 100:.0f}", "can")
        ids = []
        for l in got:
            if l.startswith("Identifier:"):
                ids.append(int(re.search(r"\((0x[0-9a-f]+)\)", l)[1], 16))
            elif l.startswith("Full Identifier:"):              # a 29-bit identifier: it replaces its first 11 bits
                ids[-1] = int(re.search(r"\((0x[0-9a-f]+)\)", l)[1], 16)
        assert ids == [f["ident"] for f in frames], ids
        data = [int(l.split()[-1], 16) for l in got if l.startswith("Data byte")]
        assert data == [x for f in frames if not f.get("rtr") for x in f.get("data", b"")], data
        acks = [l for l in got if l.startswith("ACK slot")]
        assert len(acks) == len(frames) and all("ACK" in l and "NACK" not in l for l in acks), acks
        assert not [l for l in got if "error" in l.lower() or "warning" in l.lower()], got
        out += len(frames)
    return f"{out} frames at 500 kbit/s and 1 Mbit/s, each with its acknowledge where the decoder looks for it"


def judge_usb():
    """fw/usb_*.s: a host enumerates the device, reads the report descriptor and polls a
    report. sigrok's low-speed signalling and packet decoders read the two lines: every
    packet of host and device, their CRCs, and no error."""
    b, port, host = usb_bench()
    rec = Rec(("uio", 1), ("uio", 0))                                       # D+, D-
    b.models.append(rec)
    d = host.enumerate()
    host.hid_setup(d["config"])
    key = bytes([2, 0, 0x0F, 0, 0, 0, 0, 0])
    b.push(1, *key)
    b.tick(60)
    pk = host.in_(5, 1)
    assert (pk.name, pk.payload) == ("DATA0", key)
    b.tick(200)
    stack = "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet:signalling=low-speed"
    names = sigrok(rec, stack, "usb_packet=packet-out:packet-in:packet-setup:packet-data0:packet-data1:packet-ack:packet-nak:packet-stall")
    bad = sigrok(rec, stack, "usb_packet=sync-err:crc5-err:crc16-err") + sigrok(rec, stack, "usb_signalling=error:sym-se1")
    assert not bad, bad[:5]
    ours = [p for p in port.packets]                                        # what the host model saw the device send
    count = lambda kind: sum(l.split()[0] == kind for l in names)
    said = lambda kind: sum(l.startswith(kind) for l in host.log)           # the host model's own account, one line per transaction
    assert (count("SETUP"), count("IN"), count("OUT")) == (said("SETUP"), said("IN "), said("OUT ")), (count("SETUP"), count("IN"), count("OUT"))
    assert count("SETUP") >= 12 and count("NAK") == sum(p.name == "NAK" for p in ours) and count("STALL") == 0
    # every data packet the device sent is in sigrok's list with the same bytes
    seen = [l for l in names if l.startswith(("DATA0", "DATA1"))]
    for p in ours:
        if p.name.startswith("DATA"):
            want = " ".join(f"{x:02X}" for x in p.payload)
            assert any(l.startswith(p.name) and want in l for l in seen), (p, seen[:3])
    assert any("12 01 10 01 00 00 00 08" in l for l in seen) and any("02 00 0F 00 00 00 00 00" in l for l in seen)
    return f"{len(names)} packets of an enumeration and a key report, no SYNC, CRC5, CRC16 or signalling error"


def judge_jtag():
    """fw/jtag.s: reset, IDCODE, an instruction scan and a data scan. sigrok's JTAG decoder
    follows the state machine from TCK and TMS and reports the bits of every scan."""
    tap = JtagTap(("uo", 0), ("uo", 1), ("uo", 2), ("ui", 4))
    rec = Rec(("uo", 2), ("ui", 4), ("uo", 0), ("uo", 1))                   # tdi, tdo, tck, tms
    b = Bench(tap, rec)
    b.load(assemble(FW("jtag"))[0], eng=0)
    setup(b, 0, 0, 3, ins=(UI(4), 0, 0, 0), pins={0: 0, 1: 1, 2: 2})
    jtag(b, [1] * 5 + [0])
    assert jtag_scan(b, 0, 32) == 0x4BA00477
    assert jtag_scan(b, 0x8, 4, ir=True) == 0b0001
    assert jtag_scan(b, 0xBEEF, 16) == 0
    assert jtag_scan(b, 0x1234, 16) == 0xBEEF
    b.tick(50)
    got = sigrok(rec, "jtag:tdi=0:tdo=1:tck=2:tms=3", "jtag")
    bits = lambda v, n: format(v, f"0{n}b")
    scans = [l for l in got if l.startswith(("IR TDI:", "IR TDO:", "DR TDI:", "DR TDO:"))]
    val = lambda kind: [l.split(": ")[1].split()[0] for l in scans if l.startswith(kind)]
    assert val("DR TDO") == [bits(0x4BA00477, 32), bits(0, 16), bits(0xBEEF, 16)], scans
    assert val("IR TDI") == [bits(0x8, 4)] and val("IR TDO") == [bits(0b0001, 4)], scans
    assert val("DR TDI") == [bits(0, 32), bits(0xBEEF, 16), bits(0x1234, 16)], scans
    assert "TEST-LOGIC-RESET" in got and "RUN-TEST/IDLE" in got
    return "IDCODE 4BA00477, an instruction scan and two data scans, bit for bit"


def judge_swd():
    """fw/swd.s: line reset, DPIDR, power-up, a posted read of the access port's ID. sigrok's
    SWD decoder reads SWCLK and SWDIO."""
    tgt = SwdTarget(("uo", 5), ("uio", 4))
    rec = Rec(("uo", 5), ("uio", 4))                                        # swclk, swdio
    b = Bench(tgt, rec, pads=BusPads(pull=0xFF))
    b.load(assemble(FW("swd"))[0])
    setup(b, 0, 0, 9, ins=(UIO(4), 0, 0, 0), pins={5: 0, 12: 1})
    b.push(0, 0)
    b.until(lambda: b.chip.u[0].rx)
    assert b.pop(0) == 0xFF
    assert swd(b, 0, 1, 0x0) == (1, 0x2BA01477, 0)
    assert swd(b, 0, 0, 0x4, 0x50000000) == (1, None, 0)
    assert swd(b, 0, 1, 0x4) == (1, 0xF0000000, 0)
    assert swd(b, 0, 0, 0x8, 0x000000F0) == (1, None, 0)
    assert swd(b, 1, 1, 0xC)[0] == 1
    assert swd(b, 0, 1, 0xC) == (1, 0x24770011, 0)
    b.tick(100)
    got = sigrok(rec, "swd:swclk=0:swdio=1", "swd")
    text = " | ".join(got)
    for want in ("2ba01477", "50000000", "f0000000", "24770011"):
        assert want in text.lower(), (want, got[:40])
    assert "OK" in text and "FAULT" not in text and "error" not in text.lower(), got[:40]
    return "line reset, DPIDR 2BA01477, power-up, SELECT and a posted read of the access port's ID"


def judge_onewire():
    """fw/onewire.s at standard speed: reset and presence, SKIP ROM, a command byte, a byte
    read. sigrok's 1-Wire link decoder reads the one line."""
    us = 40
    dev = OneWireDev(("uio", 5), us, nwrite=2, reply=(0x5A,))
    rec = Rec(("uio", 5))
    b = Bench(dev, rec)
    b.load(assemble(FW("onewire"))[0])
    setup(b, 0, 0, us - 1, ins=(UIO(5), 0, 0, 0), od=1, oinit=1, pins={13: 0})
    b.tick(200 * us)
    b.push(0, 0)
    b.until(lambda: b.chip.u[0].rx, 2000 * us)
    assert b.pop(0) == 0
    for x in (0xCC, 0x44, 0xFF):
        b.push(0, 1, x)
        b.until(lambda: b.chip.u[0].rx, 1000 * us)
        got = b.pop(0)
        assert got == (0x5A if x == 0xFF else x)
    b.tick(500 * us)
    lines = sigrok(rec, "onewire_link:owr=0", "onewire_link")
    assert any("Reset/presence: true" in l or "presence: true" in l.lower() for l in lines), lines[:6]
    bits = [int(l.split()[-1]) for l in lines if l.startswith("Bit:")]
    byte = lambda k: sum(x << i for i, x in enumerate(bits[8 * k:8 * k + 8]))
    assert len(bits) == 24 and [byte(k) for k in range(3)] == [0xCC, 0x44, 0x5A], (bits, lines[:8])
    return "reset with presence, then CC, 44 and a byte read as 5A, at standard speed"


def judge_ws2812():
    """fw/ws2812.s at 800 kHz: two LEDs. sigrok's WS281x decoder reads the colours."""
    period = 16                                                             # a bit is 3 ticks of 17 clocks: 1.275 us
    rec = Rec(("uo", 5))
    b = Bench(rec)
    b.load(assemble(FW("ws2812"))[0])
    setup(b, 0, 0, period, pins={5: 0})
    b.tick(4000)
    leds = [0x12, 0xFF, 0x00, 0xA5, 0x3C, 0x81]                             # G R B, G R B
    for x in leds:
        b.until(lambda: len(b.chip.u[0].tx) < 4)
        b.push(0, x)
    b.tick(40000)
    got = sigrok(rec, "rgb_led_ws281x:din=0", "rgb_led_ws281x=rgb")
    want = ["#%02x%02x%02x" % (leds[i + 1], leds[i], leds[i + 2]) for i in (0, 3)]
    assert [g.lower() for g in got] == want, (got, want)
    return "two LEDs, the colours as sent"


JUDGES = {k[6:]: v for k, v in list(globals().items()) if k.startswith("judge_")}

if __name__ == "__main__":
    try:
        subprocess.run(["sigrok-cli", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("sigrok-cli is not installed (apt install sigrok-cli)")
    failed = 0
    for name, f in JUDGES.items():
        if all(w in name for w in sys.argv[1:]):
            try:
                print(f"agrees  {name:8} {f()}", flush=True)
            except AssertionError as e:
                failed += 1
                print(f"DIFFERS {name:8} {str(e)[:300]}", flush=True)
    sys.exit(bool(failed))
