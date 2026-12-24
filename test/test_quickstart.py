"""The first demos of fpga/README.md, run literally: the Python blocks of that file are executed
with host/lyrebird.py's own methods against the golden model. The SPI object advances the model
by each frame's duration at the driver's 1 MHz default plus 150 us of host software time, and
applies writes, reads and FIFO pops where src/lyre_host.v does.

    python3 test/test_quickstart.py        (from the repository root)
"""
import importlib.util, os, re, sys, tempfile, types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from lyre.isa import *
from lyre.asm import assemble
from lyre.models import Bench, BusPads, UartMon, Ws2812Mon, I2cTarget, I2cTiming, CanSender
from lyre.usb import UsbPort, UsbHost

CLK = 27_000_000


class Edges:
    def __init__(s, pin): s.pin, s.last, s.n = pin, None, 0
    def step(s, p):
        v = p.get(s.pin)
        s.n += v != s.last and s.last is not None
        s.last = v


class Host:
    def __init__(s, bench, sck_hz=1_000_000, overhead_us=150, clk=CLK):
        s.b, s.clk, s.bit, s.ovh = bench, clk, round(clk / sck_hz), round(overhead_us * clk / 1e6)

    def tick(s, n=1, **kw):
        for _ in range(n):
            s.b.tick(**kw)
            kw = {}

    def frame(s, out):
        """One host frame, with the chip model stepped at the clocks where src/lyre_host.v acts:
        a write lands on the last rising SCK edge of its word; a register is sampled on the
        falling edge before its word, a memory word is asked for on the rising edge before that
        (and once more after the last word, as the hardware does); a FIFO is popped on the last
        rising edge of the word that carried a byte."""
        chip, bit, half = s.b.chip, s.bit, s.bit // 2
        write, bcast, space = out[0] >> 7, out[0] >> 4 & 1, out[0] & 1
        addr = (out[0] >> 1 & 7) << 8 | out[1]
        rx = bytearray(len(out))
        s.tick(16 * bit - half)                                 # the last rising edge of the address byte
        for k in range((len(out) - 2) // 2):
            if write:
                s.tick(16 * bit - 1)
                s.tick(wr=(space, addr, out[2 + 2 * k] << 8 | out[3 + 2 * k], bcast))
            else:
                if space:
                    s.tick(half)
                    v = chip.peek(addr)
                else:
                    s.tick(mrd=addr)
                    s.tick(half - 1)
                    v = chip.mdata
                fifo = space and addr >> 4 < 4 and addr & 15 == R_FIFO and v >> 15
                s.tick(16 * bit - half - 1)
                s.tick(pop=addr if fifo else None)
                rx[2 + 2 * k], rx[3 + 2 * k] = v >> 8, v & 255
            if not space:
                addr = (addr + 1) & 0x7FF
        if not write and not space:
            s.tick(mrd=addr)
        s.tick(half + s.ovh)
        return rx


def driver(host):
    m = types.ModuleType("machine")
    class Pin:
        OUT = 1
        def __init__(self, n, mode=None, value=None): pass
        def __call__(self, v=None): return 1
    class SPI:
        def __init__(self, *a, **k): pass
        def write_readinto(self, out, buf): buf[:] = host.frame(bytes(out))
    m.Pin, m.SPI = Pin, SPI
    sys.modules["machine"] = m
    spec = importlib.util.spec_from_file_location("lyrebird", ROOT / "host" / "lyrebird.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    class T:
        ticks_ms = staticmethod(lambda: host.b.chip.cycle * 1000 // host.clk)
        ticks_diff = staticmethod(lambda a, b: a - b)
        sleep_ms = staticmethod(lambda ms: host.tick(ms * host.clk // 1000))
    mod.time = T
    sys.modules["lyrebird"] = mod                              # the demo code says "import lyrebird"
    return mod


def main():
    blocks = re.findall(r"```python\n(.*?)```", (ROOT / "fpga" / "README.md").read_text(), re.S)
    assert len(blocks) == 4, "fpga/README.md should have four demo blocks"
    os.chdir(tempfile.mkdtemp())
    for n in ("uart_tx", "ws2812", "i2c_ctrl", "usb_rx", "usb_dev", "usb_tx", "usb_crc"):
        Path(f"{n}.hex").write_text("".join(f"{w:04x}\n" for w in assemble((ROOT / "fw" / f"{n}.s").read_text())[0]))
    uart, led = UartMon(("uo", 4), 234), Ws2812Mon(("uo", 7), thr=16, latch=round(50e-6 * CLK))
    e4, e7 = Edges(("uo", 4)), Edges(("uo", 7))
    tgt, tm = I2cTarget(("uio", 6), ("uio", 7), 0x50), I2cTiming(("uio", 6), ("uio", 7), CLK, "sm")
    b = Bench(uart, led, e4, e7, tgt, tm)
    host = Host(b)
    host.tick(200)
    ns = {"lyrebird": driver(host)}

    exec(blocks[0], ns)                                         # 1. UART to the PC
    host.tick(234 * 10 * 8)
    assert bytes(uart.bytes) == b"hello from Lyrebird\r\n" and uart.exact and not uart.errors
    print("demo 1: UART message exact at 234 clocks per bit")

    n4 = e4.n
    exec(blocks[1], ns)                                         # 2. RGB LED
    host.tick(round(700e-6 * CLK))
    assert [f.hex() for f in led.frames] == ["100000"], led.frames
    assert e4.n == n4 and b.pads.get(("uo", 4)) == 1, "the PC serial line must stay idle high"
    print("demo 2: one 24-bit LED frame; the serial line stayed idle")

    n4, n7, ly = e4.n, e7.n, ns["ly"]
    exec(blocks[2], ns)                                         # 3. I2C
    def i2c(cmd, data=None):
        ly.send(0, bytes([cmd] + ([] if data is None else [data])))
        return (ly.recv(0, 1, timeout_ms=50) or [None])[0]
    r = [i2c(1, 0xA0), i2c(0, 0x10), i2c(0, 0xDE), i2c(16, 0xAD), i2c(1, 0xA0), i2c(0, 0x10), i2c(1, 0xA1), i2c(4), i2c(4 | 8 | 16)]
    host.tick(round(700e-6 * CLK))
    assert r == [0, 0, 0, 0, 0, 0, 0, 0xDE, 0xAD] and tgt.mem == {0x10: 0xDE, 0x11: 0xAD} and not tm.bad, (r, tm.bad[:2])
    assert e4.n == n4 and e7.n == n7, "I2C must not leak onto the serial line or the LED pin"
    print("demo 3: I2C write and read back, timing within the Standard-mode minimums, no leak to other pins")

    ns2 = {"lyrebird": driver(host)}                            # a restarted host starts clean
    exec(blocks[0], ns2)
    host.tick(234 * 10 * 8)
    assert bytes(uart.bytes[-21:]) == b"hello from Lyrebird\r\n"
    print("demo 1 again after a host restart: ok")

    # 4. The USB keyboard, on the 40.5 MHz bitstream: the driver sets the chip up and queues a
    #    key; the host model of the test suite then does what a PC does.
    clk = 40_500_000
    port = UsbPort(("uio", 0), ("uio", 1), tbit=clk / 1.5e6, dev_tbit=clk / 1.5e6)
    b = Bench(port, pads=BusPads(pull=0xFD))                    # 1.5 kOhm on D-
    host = Host(b, clk=clk)
    host.tick(200)
    ns = {"lyrebird": driver(host)}
    assert not b.pads.get(("uo", 5))                            # the pull-up is off: not plugged in yet
    exec(blocks[3], ns)
    assert b.pads.get(("uo", 5))                                # ... and on once the programs run
    ly, pc = ns["ly"], UsbHost(port, b.tick)
    assert not ly.usb_configured()
    d = pc.enumerate()
    assert d["product"][2:].decode("utf-16-le") == "Lyrebird" and ly.usb_configured()
    keys = [pc.in_(5, 1) for _ in range(3)]
    assert [(k.name, k.payload[2]) for k in keys[:2]] == [("DATA0", 0x0F), ("DATA1", 0)] and keys[2].name == "NAK", keys
    assert not port.errors and not b.pads.clash and max(pk.grid for pk in port.packets) <= 1.0
    assert not any(ly.status(e)["late"] for e in range(4)) and ly.overflow(1) == (False, False)
    print("demo 4: enumerated as a USB keyboard at 40.5 MHz; a key press and its release reached the host")

    # 5. The driver's CAN functions have no demo in the README (a demo would need a transceiver
    #    and a second node), so they are called here, against the sending node of the test suite.
    clk = 40_000_000
    node = CanSender(("uio", 3), clk / 250_000)
    b = Bench(node)
    host = Host(b, clk=clk)
    host.tick(200)
    ly = driver(host).Lyrebird(clock_hz=clk, fpga=True)
    ly.can_receiver(assemble((ROOT / "fw" / "can_rx.s").read_text())[0], bitrate=250_000)
    host.tick(13 * 160)                                         # the bus has been free for 11 bits
    node.send(0x123, b"\x11\x22")
    node.send(0x1ABCDEF0, bytes(range(8)), ext=True)
    node.send(0x101, b"\x02", bad_crc=True)
    node.send(0x321, rtr=True, dlc=2)
    got = [ly.can_read(timeout_ms=5) for _ in range(4)]
    assert got == [(0x123, b"\x11\x22", False, False), (0x1ABCDEF0, bytes(range(8)), True, False), (0x321, b"", False, True), None], got
    assert [f["acked"] for f in node.frames] == [True, True, False, True] and not node.errors
    assert ly.can_dropped() == (1, 0) and not any(ly.status(e)["late"] for e in range(3))
    print("driver: CAN at 250 kbit/s received and acknowledged through can_receiver() and can_read()")

    # 6. First power-up (docs/bringup.md): the memory test and the self-test that needs no wires.
    #    The memory test has to find faults, so three are planted in the model's memories.
    b = Bench()
    host = Host(b, sck_hz=5_000_000, overhead_us=0, clk=clk)    # SCK = clk/8: the test is long enough as it is
    host.tick(200)
    ly = driver(host).Lyrebird(clock_hz=clk, fpga=True)
    assert ly.memtest(engines=(1,)) == {} and ly.memtest(quick=True) == {}      # all four patterns on one engine; the address pattern on all
    class Faulty(list):
        """A memory with a fault. stuck: (word, bit) reads as 1; short: address bit that is
        ignored on writes; leak: every write also lands in this other memory."""
        stuck = short = leak = None
        def __getitem__(s, a):
            v = list.__getitem__(s, a)
            return v | 1 << s.stuck[1] if s.stuck and a == s.stuck[0] else v
        def __setitem__(s, a, v):
            list.__setitem__(s, a, v)
            if s.short is not None:
                list.__setitem__(s, a & ~(1 << s.short), v)
            if s.leak is not None:
                list.__setitem__(s.leak, a, v)
    for e, fault in ((2, dict(stuck=(300, 7))), (1, dict(short=6)), (3, dict(leak=0))):
        good = b.chip.u[e].mem
        bad = Faulty(good)
        for k, v in fault.items():
            setattr(bad, k, b.chip.u[v].mem if k == "leak" else v)
        b.chip.u[e].mem = bad
        found = ly.memtest(quick=True)                          # the address pattern alone finds each of them
        assert found and (e in found or fault.get("leak") in found), (e, fault, found)
        b.chip.u[e].mem = good
    assert ly.memtest(quick=True) == {}
    tx, rx = (assemble((ROOT / "fw" / f"{n}.s").read_text())[0] for n in ("uart_tx", "uart_rx"))
    assert ly.selftest(tx, rx) == b"Lyrebird\x00\xff\x55\xaa"
    assert not any(ly.status(e)["late"] for e in range(2)) and ly.overflow(1) == (False, False)
    print("driver: memory test passes, finds a stuck bit, a shorted address line and a write that lands in two memories;"
          " UART self-test inside the chip, no wires")


if __name__ == "__main__":
    main()
