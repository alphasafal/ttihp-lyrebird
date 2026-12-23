"""Lyrebird ISA constants: the one place the encoding lives (assembler, simulator, tests)."""

N_ENG = 4          # engines
AW = 9             # address bits of an engine's memory (512 words each, code and data)
MEM = 1 << AW
PAGE = 256         # conditional branches stay inside the 256-word page of the branch itself
FIFO_DEPTH = 16

OPS = "MISC JMP DJNZ JZ JHI JLO LDI ADDI ALU WAIT PIN SHO SHI FIFO FLAG MEM".split()
OP = {n: i for i, n in enumerate(OPS)}
MISC = "nop halt thalf tld pld trd inp ldc".split()
JMP = "jmp call ret jmpr".split()                    # op 1, selected by bits 10:9
ALU = "mov add sub and or xor shl shr lfsr swap not cmp cmplt".split()
SRC = "in0 in1 in2 in3 tick txne rxnf c".split()     # condition / event sources
EVT = "lo hi fall rise".split()                      # event types
SACT = ["", "clr", "set", "tgl"]                     # side actions on SHO/SHI

# Host register map (REG space). Per engine e: base = e << 4.
R_CTRL, R_ENTRY, R_PERIOD, R_PRESC, R_INSEL, R_INSEL2, R_FIFO, R_FSTAT = range(8)
R_R0, R_T, R_IO, R_LINK = 8, 12, 13, 14
R_PINMAP, R_FLAGS, R_ID, R_PINS = 0x40, 0x50, 0x51, 0x52
ID = 0x4C32        # "L2"
SP_PROG, SP_REG = 0, 1
RX_OVF, TX_OVF = 1 << 15, 1 << 14                    # FSTAT: a byte was dropped (write 1 to clear)

def maddr(eng, word):
    """Host address of a word of an engine's memory."""
    return eng << AW | word

# Input-slot sources (5 bit): 0-7 ui_in, 8-15 uio_in, 16-23 uo_out readback, 24-31 flags
def UI(k): return k
def UIO(k): return 8 + k
def UO(k): return 16 + k
def FLAG(k): return 24 + k

def pinmap(eng, slot, en=1, idle=0, inv=0):
    """PINMAP value for an output pin (index 0-7 = uo_out, 8-15 = uio).
    inv drives the complement of the slot: two pins on one slot make a differential pair."""
    return inv << 6 | idle << 5 | slot << 3 | eng << 1 | en
