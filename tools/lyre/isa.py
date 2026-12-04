"""Lyrebird ISA constants: the one place the encoding lives (assembler, simulator, tests)."""

N_ENG = 4          # engines
AW = 7             # program address bits (128 shared words)
FIFO_DEPTH = 4

OPS = "MISC JMP DJNZ JZ JHI JLO LDI ADDI ALU WAIT PIN SHO SHI FIFO FLAG".split()
OP = {n: i for i, n in enumerate(OPS)}
MISC = "nop halt thalf tld pld trd inp ldc".split()
ALU = "mov add sub and or xor shl shr lfsr swap not cmp cmplt".split()
SRC = "in0 in1 in2 in3 tick txne rxnf c".split()     # condition / event sources
EVT = "lo hi fall rise".split()                      # event types
SACT = ["", "clr", "set", "tgl"]                     # side actions on SHO/SHI

# Host register map (REG space). Per engine e: base = e << 4.
R_CTRL, R_ENTRY, R_PERIOD, R_PRESC, R_INSEL, R_INSEL2, R_FIFO, R_FSTAT = range(8)
R_R0, R_T, R_IO = 8, 12, 13
R_PINMAP, R_FLAGS, R_ID, R_PINS = 0x40, 0x50, 0x51, 0x52
ID = 0x4C59        # "LY"
SP_PROG, SP_REG = 0, 1

# Input-slot sources (5 bit): 0-7 ui_in, 8-15 uio_in, 16-23 uo_out readback, 24-31 flags
def UI(k): return k
def UIO(k): return 8 + k
def UO(k): return 16 + k
def FLAG(k): return 24 + k

def pinmap(eng, slot, en=1, idle=0, inv=0):
    """PINMAP value for an output pin (index 0-7 = uo_out, 8-15 = uio).
    inv drives the complement of the slot: two pins on one slot make a differential pair."""
    return inv << 6 | idle << 5 | slot << 3 | eng << 1 | en
