"""A small bench for trying a program on the golden model. docs/first-protocol.md walks
through it; examples/first.py is the shortest complete use.

    start(b, engine, ...)       configure one engine and let it run
    Rec(pin, ...)               a model that records pins, one sample per chip clock
    wave(rec, channel, ...)     the recording as a line of text
    sigrok(rec, decoders, ...)  the recording as a decoder of the sigrok project reads it
"""
import shutil, subprocess, tempfile
from .isa import *

HZ = 40_000_000                 # the chip clock: the model counts in clocks, this turns them into time


def start(b, engine, entry=0, period=0, presc=0, frac=0, ins=(), od=0, oinit=0, pins=()):
    """Configure one engine of the Bench `b` the way a host does over SPI, and let it run.

    entry    address of the first instruction
    period   clocks per tick of the bit timer, minus one (register PERIOD)
    presc    the engine runs on every (presc + 1)-th chip clock
    frac     fraction of the period in 1/256 clocks (docs/isa.md, "Fractional periods")
    ins      what the input slots in0..in3 listen to: UI(k), UIO(k), UO(k) or FLAG(k)
    od       bit k set: output slot k is open drain (set releases the pin, clr pulls it low)
    oinit    bit k: the level of output slot k while the engine is in reset
    pins     {pin: slot}: which output slot each chip pin shows; pin 0-7 = uo_out, 8-15 = uio
    """
    base, ins = engine << 4, tuple(ins) + (0,) * (4 - len(ins))
    b.wr(base | R_ENTRY, entry); b.wr(base | R_PERIOD, period); b.wr(base | R_PRESC, presc | frac << 8)
    b.wr(base | R_INSEL, ins[0] | ins[1] << 5 | ins[2] << 10)
    b.wr(base | R_INSEL2, ins[3] | od << 8 | oinit << 12)
    b.wr(base | R_CTRL, 2)                              # stay in reset: this latches ENTRY and the reset levels
    for pin, slot in dict(pins).items():
        b.wr(R_PINMAP + pin, pinmap(engine, slot))
    b.wr(base | R_CTRL, 1)                              # run


class Rec:
    """A model for Bench that records pins: one byte per chip clock, bit k = the k-th pin
    given. A pin is ("ui", n), ("uo", n) or ("uio", n)."""
    def __init__(s, *pins):
        s.pins, s.buf = pins, bytearray()

    def step(s, p):
        s.buf.append(sum(p.get(pin) << i for i, pin in enumerate(s.pins)))

    def levels(s, channel=0):
        return [x >> channel & 1 for x in s.buf]


def wave(rec, channel=0, per_char=1, start=0, width=100):
    """One channel of a recording as text: a character for every `per_char` clocks, taken in
    the middle of them."""
    lv = rec.levels(channel)[start + per_char // 2::per_char][:width]
    return "".join("\u2580" if x else "\u2584" for x in lv)


def sigrok(rec, decoders, show, hz=HZ, where=False):
    """Hand a recording to protocol decoders of the sigrok project and return what they print.

    decoders  as for sigrok-cli -P, channels by their number in the recording:
              "uart:baudrate=115200:rx=0", or a stack: "uart:baudrate=19200:rx=0,modbus"
    show      as for sigrok-cli -A: which annotations to print, "uart=rx-data"
    Returns the text after the first ": " of every line sigrok-cli prints; with `where`,
    (first sample, last sample, text) for each, a sample being a chip clock of the recording.
    `sigrok-cli -L` lists the decoders, `sigrok-cli -P <decoder> --show` describes one."""
    if not shutil.which("sigrok-cli"):
        raise RuntimeError("sigrok-cli is not installed (Debian and Ubuntu: apt install sigrok-cli)")
    with tempfile.NamedTemporaryFile(suffix=".bin") as f:
        f.write(rec.buf); f.flush()
        r = subprocess.run(["sigrok-cli", "-i", f.name, "-I", f"binary:numchannels={len(rec.pins)}:samplerate={hz}",
                            "-P", decoders, "-A", show] + ["--protocol-decoder-samplenum"] * where, capture_output=True, text=True)
    if r.returncode or r.stderr.strip():
        raise RuntimeError("sigrok-cli: " + r.stderr.strip()[:600])
    lines = [l for l in r.stdout.splitlines() if ": " in l]
    if not where:
        return [l.split(": ", 1)[1] for l in lines]
    return [(int(a), int(z), l.split(": ", 1)[1]) for l in lines for a, z in [l.split(" ", 1)[0].split("-")]]
