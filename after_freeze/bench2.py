"""A bench with a more general bus model than tools/lyre/models.py Pads (which only has
wired-AND lines with pull-ups).  Each uio line resolves as: chip value if the chip drives it,
else the external driver's value if one is enabled, else the line's pull level.  Contention
(chip and external both driving opposite levels) is recorded.  The chip model itself
(lyre.sim.Chip) is used strictly through its public pads()/step()/peek() interface."""
from common import *
from lyre.sim import Chip

class Pads2:
    def __init__(s, pull=0xFF, od_mask=0):
        s.od_mask = od_mask
        s.ui = 0x09
        s.uo = 0
        s.pull = pull                 # per-uio pull level when nobody drives
        s.ext_v, s.ext_en = 0, 0      # external drivers on uio
        s._o = s._oe = 0
        s.cycle = 0
        s.contention = []
        s.uio = s.uio_in()

    def update(s, uo, uio_out, uio_oe):
        s.uo, s._o, s._oe = uo, uio_out, uio_oe
        s.uio = s.uio_in()
        s.cycle += 1

    def uio_in(s):
        v = 0
        for k in range(8):
            m = 1 << k
            if s.od_mask & m:      # wired-AND line with a pull-up
                bit = m if ((s._o | ~s._oe) & (s.ext_v | ~s.ext_en) & m) else 0
            elif s._oe & m:
                bit = s._o & m
                if s.ext_en & m and (s.ext_v & m) != bit:
                    s.contention.append((s.cycle, k))
            elif s.ext_en & m:
                bit = s.ext_v & m
            else:
                bit = s.pull & m
            v |= bit
        return v

    def get(s, pin):
        return getattr(s, pin[0]) >> pin[1] & 1

    def put(s, pin, v):               # ui pins: plain level; uio: enable an external driver
        if pin[0] == "ui":
            s.ui = s.ui & ~(1 << pin[1]) | (v & 1) << pin[1]
        else:
            s.ext_en |= 1 << pin[1]
            s.ext_v = s.ext_v & ~(1 << pin[1]) | (v & 1) << pin[1]

    def release(s, pin):
        s.ext_en &= ~(1 << pin[1])

    def chip_drives(s, pin):
        return s._oe >> pin[1] & 1

class Bench2(Bench):
    """Bench with Pads2, an open-drain-friendly resolution, and a host-port rate limiter."""
    def __init__(s, *models, pull=0xFF, od_mask=0):
        s.chip, s.pads, s.models = Chip(), Pads2(pull, od_mask), list(models)
    def tick(s, n=1, wr=None, pop=None):
        for _ in range(n):
            s.pads.update(*s.chip.pads())
            for m in s.models:
                m.step(s.pads)
            s.chip.step(s.pads.ui, s.pads.uio_in(), wr, pop)
            wr = pop = None
