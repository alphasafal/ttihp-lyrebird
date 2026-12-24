"""Lyrebird driver for MicroPython: the Tiny Tapeout demo board (RP2350 + Tiny Tapeout SDK), or
a plain Raspberry Pi Pico wired to Lyrebird on a Tang Nano 20K FPGA (fpga/README.md).

NOT YET TRIED ON HARDWARE. Demo-board pins are from the SDK's v3 board map (gpio_map_dbv3.py).

On your computer:   python3 tools/lyre-as fw/uart_tx.s -o uart_tx.hex
Copy this file and uart_tx.hex to the board, then in the REPL:
    import lyrebird
    ly = lyrebird.Lyrebird()                          # select, clock, reset, check the ID
    ly.load(lyrebird.read_hex("uart_tx.hex"))         # into all four engines' memories
    ly.engine(0, period=346, frac=57, oinit=1, pins={4: 0})   # 115200 baud TX on uo_out[4]
    ly.send(0, b"hello\\r\\n")
"""
import time
from machine import Pin, SPI

CTRL, ENTRY, PERIOD, PRESC, INSEL, INSEL2, FIFO, FSTAT = range(8)
LINK, PINMAP, FLAGS, ID = 14, 0x40, 0x50, 0x51
FIFO_DEPTH, RX_OVF, TX_OVF = 16, 1 << 15, 1 << 14

def read_hex(path):
    return [int(l, 16) for l in open(path) if l.strip()]

class Lyrebird:
    def __init__(s, clock_hz=40_000_000, sck_hz=1_000_000, fpga=False):
        """fpga=True: a Pico wired to the Tang Nano 20K (clock and reset come from the FPGA; give
        its clock_hz, 27 MHz or 40.5 MHz with the PLL, if you use anything that depends on it)."""
        s.clock_hz = clock_hz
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
        assert s.rd(ID) == 0x4C32, "no Lyrebird on the host port (check clock, reset, project select)"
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

    def wr(s, addr, *words):
        """Write registers (a FIFO address takes one byte per word)."""
        s._frame(0x81, addr, words)

    def rd(s, addr, n=1):
        r = s._frame(0x01, addr, n=n)
        return r if n > 1 else r[0]

    def mem_wr(s, eng, word, *data):
        """Write words into engine eng's memory from address `word` on; eng=None writes the
        same words into all four engines. An engine that is running loses one clock per word."""
        a = (eng or 0) << 9 | word
        s._frame(0x80 | (eng is None) << 4 | (a >> 8) << 1, a & 255, data)

    def mem_rd(s, eng, word, n=1):
        """Read n words of engine eng's memory (a running engine loses two clocks per word)."""
        a = eng << 9 | word
        return s._frame((a >> 8) << 1, a & 255, n=n)

    def load(s, image, base=0, eng=None, verify=True):
        """Write a program (or data) and read it back. eng=None loads all four engines with the
        same image, which suits one program run by several engines; eng=2 loads only engine 2."""
        for i in range(0, len(image), 64):
            s.mem_wr(eng, base + i, *image[i:i + 64])
        if verify:
            for e in range(4) if eng is None else (eng,):
                got = [w for i in range(0, len(image), 64) for w in s.mem_rd(e, base + i, len(image[i:i + 64]))]
                assert got == list(image), "engine %d: read-back differs" % e

    def engine(s, e, entry=0, period=0, presc=0, frac=0, ins=(0, 0, 0, 0), od=0, oinit=0, pins={}, inv=()):
        """Configure engine e and start it. A bit time is period + 1 + frac/256 clocks.
        pins: {output pin (0-7 uo_out, 8-15 uio): slot};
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
        for r, v in ((ENTRY, entry), (PERIOD, period), (PRESC, frac << 8 | presc),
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
        that finds the 16-byte FIFO full is dropped (overflow() then says so), so the engine must
        take bytes at least as fast as the host clocks them in once 16 are waiting. Use it when
        gaps between bytes matter (LED strips)."""
        s.wr(e << 4 | FIFO, *data)

    def send(s, e, data):
        for x in data:
            while s.rd(e << 4 | FSTAT) & 31 == FIFO_DEPTH:    # FIFO to the engine is full
                pass
            s.wr(e << 4 | FIFO, x)

    def recv(s, e, n, timeout_ms=1000):
        out, t0 = bytearray(), time.ticks_ms()
        while len(out) < n and time.ticks_diff(time.ticks_ms(), t0) < timeout_ms:
            v = s.rd(e << 4 | FIFO)
            if v >> 15:
                out.append(v & 255)
        return bytes(out)

    def overflow(s, e, clear=True):
        """(a byte from the host was dropped, a byte from the engine was dropped) since the last call."""
        f = s.rd(e << 4 | FSTAT)
        if clear and f & (RX_OVF | TX_OVF):
            s.wr(e << 4 | FSTAT, f & (RX_OVF | TX_OVF))
        return bool(f & TX_OVF), bool(f & RX_OVF)

    def usb_keyboard(s, rx, dev, tx, crc):
        """Become a low-speed USB keyboard: the four programs fw/usb_rx.s, usb_dev.s, usb_tx.s and
        usb_crc.s (their word lists, in that order) on engines 0, 1, 2 and 3. D- is uio[0], D+ is
        uio[1], and the 1.5 kOhm pull-up of D- goes to uo_out[5]: that pin is low while the
        programs are loaded (to the PC: nothing plugged in) and goes high when they run. The
        clock must make a bit (1/1.5 Mbit/s) close to 27 clocks: 40 MHz or 40.5 MHz."""
        bit = s.clock_hz / 1_500_000
        per = lambda x: (int(x) - 1, round((x - int(x)) * 256) & 255)
        s.reset()
        for e, image in enumerate((rx, dev, tx, crc)):
            s.load(image, eng=e)
        s.engine(3, ins=(24, 25, 26, 0))                          # flags 0, 1, 2
        p, f = per(bit)
        s.engine(2, period=p, frac=f, ins=(8, 0, 0, 0), pins={8: 0, 9: 1})
        s.engine(1, ins=(27, 28, 31, 0))                          # flags 3, 4, 7
        p, f = per(bit - 2)                                       # the receiver spends two clocks a bit outside its timer
        s.engine(0, period=p, frac=f, ins=(8, 9, 29, 0))          # D-, D+, flag 5
        s.unmap(5, 1)                                             # pull D- up: the PC sees a low-speed device

    def usb_configured(s):
        """Whether the PC has enumerated and configured the keyboard (flag 6)."""
        return bool(s.rd(FLAGS) >> 6 & 1)

    def usb_key(s, code, modifiers=0):
        """Press and release one key (a USB HID usage code: 4 is 'a', 0x28 is Enter). Each of the
        two reports leaves when the PC next polls the keyboard, every 10 ms."""
        s.send(1, bytes([modifiers, 0, code, 0, 0, 0, 0, 0]) + bytes(8))

    def can_receiver(s, image, bitrate=500_000, sample=0.7, rx=11, tx=11):
        """Receive classic CAN and acknowledge it: fw/can_rx.s (its word list) on engines 0, 1
        and 2. rx is where the bus is read (an input source: 0-7 ui_in, 8-15 uio) and tx the
        output pin that pulls it low (0-7 uo_out, 8-15 uio). With rx == tx that pin is the bus
        itself, open drain with a pull-up; with a transceiver, tx is its TXD and rx its RXD.
        The clock has to be a whole number of clocks per bit; 1 Mbit/s at 40 MHz needs
        sample=0.6."""
        n = round(s.clock_hz / bitrate)
        at = round(sample * n)
        assert n - at >= 14, "too few clocks after the sample point for the acknowledge"
        s.reset()
        s.load(image)                                             # the same image in every engine
        s.mem_wr(0, 3, at - 5)                                    # where in the bit to sample
        s.mem_wr(2, 4, n - at - 14)                               # when the acknowledge starts
        s.engine(2, entry=2, period=n - 1, ins=(24, 25, 26, 28), od=int(rx == tx), oinit=1, pins={tx: 0})
        s.engine(1, entry=1, ins=(24, 25, 26, 0))                 # flags 0, 1, 2 (and 4 above)
        s.engine(0, entry=0, period=n - 3, ins=(rx, 0, 26, 0))

    def can_read(s, timeout_ms=1000):
        """The next frame the receiver has stored, as (identifier, data, 29-bit identifier,
        remote frame), or None if none came in time. A record is read several bytes to a host
        frame. Every frame returned here was acknowledged on the bus."""
        got, need, t0 = [], 5, time.ticks_ms()
        while len(got) < need:
            new = [w & 255 for w in s._frame(0x01, 2 << 4 | FIFO, n=need - len(got)) if w >> 15]
            got += new
            if len(got) >= 5:
                need = 5 + (0 if got[0] & 0x40 else min(got[0] & 15, 8))
            if new:
                t0 = time.ticks_ms()
            elif time.ticks_diff(time.ticks_ms(), t0) >= timeout_ms:
                assert not got, "the receiver stopped in the middle of a record"
                return None
        return int.from_bytes(bytes(got[1:5]), "big"), bytes(got[5:]), bool(got[0] & 0x80), bool(got[0] & 0x40)

    def can_dropped(s):
        """Frames seen on the bus and not acknowledged: (wrong CRC or a dominant bit after it,
        broken off by six equal bits or a start bit that did not last). 16-bit counters."""
        return tuple(s.mem_rd(2, 5, 2))

    # ---- first power-up: is the chip alive, are its memories good (docs/bringup.md)
    def memtest(s, engines=(0, 1, 2, 3), quick=False):
        """Test the memories through the host port, with every engine in reset. For each
        engine: four patterns over all 512 words (all zeros, all ones, 0xAAAA/0x5555 on
        alternating words, and each word's own address with the engine number above it, which
        finds address bits that are stuck or shorted, and a write that lands in two engines).
        Returns {engine: [(word, written, read), ...]} with up to eight entries per bad engine;
        an empty dict means every word of every engine tested read back what was written.
        quick=True tests the address pattern only. The memories are IHP's 512x16 macros and
        this is their first use on a Tiny Tapeout shuttle: run this before anything else."""
        s.reset()
        n, bad = 512, {}
        pats = [lambda e, a: 0, lambda e, a: 0xFFFF, lambda e, a: 0xAAAA if a & 1 else 0x5555][:0 if quick else 3]
        pats.append(lambda e, a: (e << 9 | a) ^ (0xA000 if a & 0x100 else 0))
        for pat in pats:
            for e in engines:
                for i in range(0, n, 64):
                    s.mem_wr(e, i, *[pat(e, a) for a in range(i, i + 64)])
            for e in engines:                                  # read after every engine is written: a write must stay where it was put
                for i in range(0, n, 64):
                    got = s.mem_rd(e, i, 64)
                    for k, v in enumerate(got):
                        if v != pat(e, i + k) and len(bad.setdefault(e, [])) < 8:
                            bad[e].append((i + k, pat(e, i + k), v))
        return bad

    def selftest(s, tx_hex, rx_hex, data=b"Lyrebird\x00\xff\x55\xaa"):
        """A UART inside the chip, with nothing connected: engine 0 sends on uo_out[4], engine 1
        receives from that same pin (input sources 16 to 23 are the chip's own uo_out pins).
        tx_hex, rx_hex: fw/uart_tx.s and fw/uart_rx.s assembled (lists of words). 16 clocks per
        bit. Returns the bytes that came back; they must equal `data`. It exercises both
        engines, both memories, both FIFOs each way, the bit timer and a pin."""
        s.reset()
        s.load(tx_hex, eng=0); s.load(rx_hex, eng=1)
        s.engine(1, period=15, ins=(16 + 4, 0, 0, 0))
        s.engine(0, period=15, oinit=1, pins={4: 0})
        out = b""
        for i in range(0, len(data), 8):
            s.send(0, data[i:i + 8])
            out += bytes(s.recv(1, len(data[i:i + 8])))
        return out

    def status(s, e):
        c = s.rd(e << 4 | CTRL)
        return {"run": c & 1, "late": c >> 4 & 1, "carry": c >> 5 & 1, "pc": c >> 7, "link": s.rd(e << 4 | LINK),
                "regs": [s.rd(e << 4 | 8 + k) for k in range(4)]}
