"""Lyrebird driver for MicroPython: the Tiny Tapeout demo board (RP2350 + Tiny Tapeout SDK), or
a plain Raspberry Pi Pico wired to Lyrebird on a Tang Nano 20K FPGA (fpga/README.md).

NOT YET TRIED ON HARDWARE. Demo-board pins are from the SDK's v3 board map (gpio_map_dbv3.py).

On your computer:   python3 tools/lyre-as fw/uart_tx.s -o uart_tx.hex
Copy this file and uart_tx.hex to the board, then in the REPL:
    import lyrebird
    ly = lyrebird.Lyrebird()                          # select, clock, reset, check the ID
    ly.load(lyrebird.read_hex("uart_tx.hex"))
    ly.engine(0, period=285, oinit=1, pins={4: 0})    # 115200 baud TX on uo_out[4]
    ly.send(0, b"hello\\r\\n")
"""
import time
from machine import Pin, SPI

CTRL, ENTRY, PERIOD, PRESC, INSEL, INSEL2, FIFO, FSTAT = range(8)
PINMAP, FLAGS, ID = 0x40, 0x50, 0x51

def read_hex(path):
    return [int(l, 16) for l in open(path) if l.strip()]

class Lyrebird:
    def __init__(s, clock_hz=33_000_000, sck_hz=1_000_000, fpga=False):
        """fpga=True: a Pico wired to the Tang Nano 20K (27 MHz clock and reset come from the FPGA)."""
        if not fpga:
            from ttboard.demoboard import DemoBoard
            s.tt = DemoBoard.get()
            s.tt.shuttle.tt_um_alphasafal_lyrebird.enable()
            s.tt.ui_in.value = 0b1001                 # host CSn and UART RX (ui_in[3]) idle high
            s.tt.clock_project_PWM(clock_hz)
            s.tt.reset_project(True); time.sleep_ms(2); s.tt.reset_project(False)
        # host port: ui_in[0] CSn = GP17, ui_in[1] SCK = GP18, ui_in[2] MOSI = GP19,
        # uo_out[3] MISO = GP36 on the demo board, GP16 on a Pico
        s.cs = Pin(17, Pin.OUT, value=1)
        s.spi = SPI(0, baudrate=sck_hz, polarity=0, phase=0, sck=Pin(18), mosi=Pin(19), miso=Pin(16 if fpga else 36))
        assert s.rd(ID) == 0x4C59, "no Lyrebird on the host port (check clock, reset, project select)"
        s.reset()

    def reset(s):
        """Put all four engines in reset and disconnect every output pin (the FPGA build has
        no reset pin, so a restarted host would otherwise find the last program still running)."""
        for e in range(4):
            s.wr(e << 4 | CTRL, 2)
        for pin in range(16):
            s.wr(PINMAP + pin, 0)

    def _frame(s, cmd, addr, words=(), n=0):
        out = bytes([cmd, addr]) + bytes(b for w in words for b in (w >> 8 & 255, w & 255)) + bytes(2 * n)
        buf = bytearray(len(out))
        s.cs(0); s.spi.write_readinto(out, buf); s.cs(1)
        return [buf[i] << 8 | buf[i + 1] for i in range(2, len(buf), 2)]

    def wr(s, addr, *words, prog=False):
        s._frame(0x80 | (not prog), addr, words)

    def rd(s, addr, n=1, prog=False):
        r = s._frame(int(not prog), addr, n=n)
        return r if n > 1 else r[0]

    def load(s, image, base=0, verify=True):
        """Write a program and read it back. Read-back borrows engine 0's fetch port, so engine 0
        must be stopped (stop(0)); pass verify=False to load while it runs."""
        s.wr(base, *image, prog=True)
        if verify:
            assert not s.rd(CTRL) & 1, "engine 0 is running: stop(0) first, or load(..., verify=False)"
            assert [s.rd(base + i, prog=True) for i in range(len(image))] == list(image), "read-back differs"

    def engine(s, e, entry=0, period=0, presc=0, ins=(0, 0, 0, 0), od=0, oinit=0, pins={}, inv=()):
        """Configure engine e and start it. pins: {output pin (0-7 uo_out, 8-15 uio): slot};
        inv: pins that drive the complement of their slot. Pins the engine drove before and
        does not drive now are disconnected, and each new pin gets its idle level (the slot's
        OINIT bit) before it is connected, so an idle-high line sees no false edge."""
        b = e << 4
        for pin in range(16):
            m = s.rd(PINMAP + pin)
            if m & 1 and m >> 1 & 3 == e and pin not in pins:
                s.wr(PINMAP + pin, m & 0x20)
        for pin, slot in pins.items():
            s.wr(PINMAP + pin, (oinit >> slot & 1) << 5)
        for r, v in ((ENTRY, entry), (PERIOD, period), (PRESC, presc),
                     (INSEL, ins[0] | ins[1] << 5 | ins[2] << 10), (INSEL2, ins[3] | od << 8 | oinit << 12), (CTRL, 2)):
            s.wr(b | r, v)
        for pin, slot in pins.items():
            s.wr(PINMAP + pin, (pin in inv) << 6 | (oinit >> slot & 1) << 5 | slot << 3 | e << 1 | 1)
        s.wr(b | CTRL, 1)

    def stop(s, e):
        """Pause engine e. Its state and FIFOs are kept; start() continues where it stopped."""
        s.wr(e << 4 | CTRL, 0)

    def start(s, e):
        s.wr(e << 4 | CTRL, 1)

    def unmap(s, pin, level=0):
        """Disconnect an output pin from its engine (a pin map entry outlives the program that
        used it). A uo_out pin then drives `level`; a uio pin becomes an input."""
        s.wr(PINMAP + pin, level << 5)

    def stream(s, e, data):
        """Push bytes in ONE host frame, 16 SCK cycles per byte, with no flow control: a byte
        that finds the 4-byte FIFO full is dropped, so the engine must take bytes at least as
        fast as the host clocks them in. Use it when gaps between bytes matter (LED strips)."""
        s.wr(e << 4 | FIFO, *data)

    def send(s, e, data):
        for x in data:
            while s.rd(e << 4 | FSTAT) & 7 == 4:          # FIFO to the engine is full
                pass
            s.wr(e << 4 | FIFO, x)

    def recv(s, e, n, timeout_ms=1000):
        out, t0 = bytearray(), time.ticks_ms()
        while len(out) < n and time.ticks_diff(time.ticks_ms(), t0) < timeout_ms:
            v = s.rd(e << 4 | FIFO)
            if v >> 15:
                out.append(v & 255)
        return bytes(out)

    def status(s, e):
        c = s.rd(e << 4 | CTRL)
        return {"run": c & 1, "late": c >> 4 & 1, "pc": c >> 8, "regs": [s.rd(e << 4 | 8 + k) for k in range(4)]}
