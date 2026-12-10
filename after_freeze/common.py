"""Shared helpers for the 'flex' audit experiments. Uses the repo's assembler and golden
model strictly as black boxes (tools/lyre/asm.py assemble(), tools/lyre/models.py Bench)."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from lyre.isa import *
from lyre.asm import assemble, link, min_period
from lyre.models import Bench

def setup(b, e, entry, period, ins=(0, 0, 0, 0), od=0, oinit=0, presc=0, pins=(), inv=()):
    """Configure engine e and start it (same sequence as test/test_model.py setup()).
    pins: {output pin index (0-7 uo, 8-15 uio): slot}; inv: pin indexes driven inverted."""
    base = e << 4
    b.wr(base | R_ENTRY, entry); b.wr(base | R_PERIOD, period); b.wr(base | R_PRESC, presc)
    b.wr(base | R_INSEL, ins[0] | ins[1] << 5 | ins[2] << 10)
    b.wr(base | R_INSEL2, ins[3] | od << 8 | oinit << 12)
    b.wr(base | R_CTRL, 2)
    for pin, slot in dict(pins).items():
        b.wr(R_PINMAP + pin, pinmap(e, slot, inv=1 if pin in inv else 0))
    b.wr(base | R_CTRL, 1)

def config(b, e, entry, period, ins=(0, 0, 0, 0), od=0, oinit=0, presc=0, pins=(), inv=()):
    """Like setup() but leaves the engine in reset (start it later with start())."""
    base = e << 4
    b.wr(base | R_ENTRY, entry); b.wr(base | R_PERIOD, period); b.wr(base | R_PRESC, presc)
    b.wr(base | R_INSEL, ins[0] | ins[1] << 5 | ins[2] << 10)
    b.wr(base | R_INSEL2, ins[3] | od << 8 | oinit << 12)
    b.wr(base | R_CTRL, 2)
    for pin, slot in dict(pins).items():
        b.wr(R_PINMAP + pin, pinmap(e, slot, inv=1 if pin in inv else 0))

def start(b, e):
    b.wr(e << 4 | R_CTRL, 1)

def regs(b, e):
    return [b.chip.peek(e << 4 | (R_R0 + i)) for i in range(4)]

def late(b, e):
    return b.chip.peek(e << 4 | R_CTRL) >> 4 & 1

def pc(b, e):
    return b.chip.peek(e << 4 | R_CTRL) >> 8

def asm(src):
    """returns (image, labels-ish) from the black-box assembler"""
    return assemble(src)
