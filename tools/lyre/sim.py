"""Cycle-accurate golden model of the Lyrebird chip.

This file is the executable specification. The RTL in src/ is checked against it clock by
clock (test/test.py runs both in lockstep), so every line here mirrors one piece of hardware.
One call to Chip.step() is exactly one rising clock edge.
"""
from .isa import *

M16 = 0xFFFF

class Unit:
    """One engine, its memory, its configuration registers and its two FIFOs."""

    def __init__(s):
        s.run, s.rst, s.entry, s.presc, s.frac, s.insel, s.od, s.oinit, s.p = 0, 1, 0, 0, 0, [0] * 4, 0, 0, 0
        s.pc = s.c = s.t = s.out = s.oe = s.prev = s.link = s.acc = 0
        s.stale = s.chain = s.late = s.cnt = s.step_pend = 0
        s.r, s.tx, s.rx = [0] * 4, [], []
        s.tx_ovf = s.rx_ovf = 0
        # The memory is synchronous: `dout` is the word it read on the previous clock edge.
        # Normally that is the instruction at pc. After any other use of the memory (a load or
        # store of the engine, or an access by the host) it is not, and the engine sits out
        # one clock while the memory reads the instruction again: `bub`.
        s.mem, s.dout, s.bub, s.ldp, s.ldd = [0] * MEM, 0, 0, 0, 0
        s.taken = s.carry = False       # the last executed instruction: jumped; stretched the period (for coverage)
        s.took = s.popped = s.rst_edge = False   # this edge: took a byte from the engine before; the host popped rx; FIFOs cleared

    def state(s):
        return dict(pc=s.pc, r=tuple(s.r), t=s.t, p=s.p, out=s.out, oe=s.oe, c=s.c, late=s.late,
                    stale=s.stale, chain=s.chain, prev=s.prev, cnt=s.cnt, step=s.step_pend,
                    link=s.link, acc=s.acc, bub=s.bub, ldp=s.ldp, ldd=s.ldd,
                    txn=len(s.tx), rxn=len(s.rx), txo=s.tx_ovf, rxo=s.rx_ovf)

    def step(s, insrc, wr, pop, flag, hmem=None, up=()):
        """wr: (reg, data) host write landing on this edge or None; pop: host pops RX fifo;
        flag: [clr, set, tgl] masks, accumulated across engines;
        hmem: host access to this engine's memory on this edge: ('r' | 'w', address, data);
        up: the bytes waiting in the previous engine's output FIFO before this edge (take).
        Returns the instruction word executed on this edge, or None."""
        tx_ne, rx_nf = int(bool(s.tx)), int(len(s.rx) < FIFO_DEPTH)
        inb = sum((insrc >> s.insel[k] & 1) << k for k in range(4))
        tz = int(s.t == 0)
        src = inb | tz << 4 | tx_ne << 5 | rx_nf << 6 | s.c << 7
        ir = s.dout
        sync, op, sub, rd, rs = ir >> 15, ir >> 11 & 15, ir >> 8 & 7, ir >> 8 & 3, ir & 3
        a, b = s.r[rd], s.r[rs]

        def ev(e):
            cur, old = src >> (e >> 2) & 1, s.prev >> (e >> 2) & 1
            return (not cur, cur, old and not cur, cur and not old)[e & 3]
        evA, evB = ev(ir >> 5 & 31), ev(ir & 31)
        fpush, fnb = ir >> 10 & 1, ir & 1
        fup = not fpush and ir >> 1 & 1                       # take: from the previous engine, not the host
        fok = rx_nf if fpush else int(bool(up)) if fup else tx_ne
        s.took, s.popped = False, bool(pop and s.rx and not s.rst)
        ready = (not sync or tz) and (op != 9 or evA or evB) and (op != 13 or fnb or fok)
        # Held: the memory is not showing this engine an instruction. Time still passes.
        hold = hmem is not None or s.bub
        ce = s.cnt == 0
        eclk = ce and (s.run or s.step_pend and not hold) and not s.rst     # an engine clock (a step waits for the memory)
        ex = eclk and not hold and ready
        mem_ex = bool(ex and op == 15)
        w_ctrl = wr[1] if wr and wr[0] == R_CTRL else 0
        do_pop = do_push = halt = False
        push_byte, old_dout = a & 255, s.dout

        s.rst_edge = bool(s.rst)
        if s.rst:
            s.pc, s.r, s.c, s.t, s.out, s.oe, s.prev = s.entry, [0] * 4, 0, 0, s.oinit, 0, src
            s.stale = s.chain = s.late = s.cnt = s.step_pend = s.link = s.acc = s.ldp = s.ldd = 0
            s.tx, s.rx, s.tx_ovf, s.rx_ovf = [], [], 0, 0
        else:
            s.cnt = s.presc if ce else s.cnt - 1
            s.step_pend = int(bool(w_ctrl & 4) or (s.step_pend and not (ce and not hold)))
            if w_ctrl & 8:
                s.late = 0
            if wr and wr[0] == R_FSTAT:                       # write 1 to clear
                if wr[1] & RX_OVF: s.rx_ovf = 0
                if wr[1] & TX_OVF: s.tx_ovf = 0
            if s.ldp:                                         # second clock of a load
                s.r[s.ldd] = old_dout
            s.ldp = 0
            if eclk:
                misc = op == 0
                t_half, t_ld = ex and misc and sub == 2, ex and misc and sub == 3
                reload = t_half or t_ld or (ex and sync)
                brk = op == 9 or (op == 13 and not fnb) or (misc and sub in (2, 3))
                carry = 0
                if ex and sync and not t_half and not t_ld:   # fractional part of the period
                    carry, s.acc = (s.acc + s.frac) >> 8, (s.acc + s.frac) & 255
                    carry &= s.p != M16                       # the longest period takes no extra clock
                    s.carry = bool(carry)
                t_n = (s.p >> 1 if t_half else b if t_ld else (s.p + carry) & M16 if ex and sync
                       else 0 if tz else s.t - 1)
                stale_n = 0 if reload else int(s.stale or tz)
                if ex:
                    wen, wdst, wval, c_n, out_n, oe_n, taken = False, rd, 0, s.c, s.out, s.oe, False
                    pc1, tgt = (s.pc + 1) % MEM, s.pc & 256 | ir & 255   # branches stay in their page
                    if op == 0:
                        if sub == 1: halt = True
                        elif sub == 4: s.p = b
                        elif sub == 5: wen, wdst, wval = True, rs, s.t
                        elif sub == 6: wen, wdst, wval = True, rs, inb
                        elif sub == 7: c_n = ir & 1
                    elif op == 1:
                        k, taken = ir >> 9 & 3, True
                        tgt = (ir & 511, ir & 511, s.link, b & 511)[k]   # jmp, call, ret, jmpr
                        if k == 1: s.link = pc1
                    elif op == 2:
                        wen, wval, taken, tgt = True, (a - 1) & M16, a != 1, (ir >> 10 & 1) << 8 | ir & 255
                    elif op == 3: taken = (a == 0) != bool(ir >> 10 & 1)
                    elif op == 4: taken = bool(src >> sub & 1)
                    elif op == 5: taken = not src >> sub & 1
                    elif op == 6:
                        wen, wval = True, ((ir & 255) << 8 | a & 255) if ir >> 10 & 1 else ir & 255
                    elif op == 7:
                        if ir >> 10 & 1: c_n = int(a == ir & 255)
                        else: wen, wval = True, (a + ((ir & 255) ^ 128) - 128) & M16
                    elif op == 8:
                        f = ir >> 4 & 15
                        if f == 0: wen, wval = True, b
                        elif f == 1: wen, wval, c_n = True, (a + b) & M16, (a + b) >> 16
                        elif f == 2: wen, wval, c_n = True, (a - b) & M16, int(a < b)
                        elif f == 3: wen, wval = True, a & b
                        elif f == 4: wen, wval = True, a | b
                        elif f == 5: wen, wval = True, a ^ b
                        elif f == 6: wen, wval, c_n = True, b << 1 & M16, b >> 15
                        elif f == 7: wen, wval, c_n = True, b >> 1, b & 1
                        elif f == 8: wen, wval = True, a >> 1 ^ (b if (a ^ s.c) & 1 else 0)
                        elif f == 9: wen, wval = True, (b & 255) << 8 | b >> 8
                        elif f == 10: wen, wval = True, ~b & M16
                        elif f == 11: c_n = int(a == b)
                        elif f == 12: c_n = int(a < b)
                    elif op == 9: c_n = int(bool(evB and not evA))
                    elif op == 10:
                        k, m, v = ir >> 8 & 3, ir >> 4 & 15, ir & 15
                        if k == 0: out_n = s.out & ~m | v & m
                        elif k == 1: oe_n = s.oe & ~m | v & m
                        elif k == 2: out_n = s.out ^ m
                        else: out_n = s.out & ~m | b & 15 & m
                    elif op in (11, 12):
                        msb, w16, slot = ir >> 10 & 1, ir >> 7 & 1, ir >> 4 & 3
                        if op == 11:
                            bit = (a >> (15 if w16 else 7) if msb else a) & 1
                            wval = a << 1 & M16 if msb else a >> 1
                            out_n = out_n & ~(1 << slot) | bit << slot
                        else:
                            bit = inb >> slot & 1
                            wval = ((a << 1 | bit) & M16 if msb else bit << 15 | a >> 1 if w16
                                    else a & 0xFF00 | bit << 7 | (a & 255) >> 1)
                        wen, c_n = not ir >> 6 & 1, bit
                        act, ss = ir >> 2 & 3, 1 << (ir & 3)
                        if act == 1: out_n &= ~ss
                        elif act == 2: out_n |= ss
                        elif act == 3: out_n = out_n & ~ss | ~s.out & ss
                    elif op == 13:
                        c_n = fok
                        do_pop, do_push = not fpush and not fup and tx_ne, fpush and rx_nf
                        s.took = bool(fup and fok)
                        if do_pop: wen, wval = True, s.tx[0]
                        if s.took: wen, wval = True, up[0]
                        if fpush and not rx_nf: s.rx_ovf = 1              # a non-blocking push lost its byte
                    elif op == 14:
                        if (ir >> 8 & 3) < 3: flag[ir >> 8 & 3] |= 1 << (ir & 7)
                    elif op == 15:                                        # ldm / stm: the data moves below
                        if ir >> 4 & 1: wen, wdst, wval = True, rs, (b + 1) & M16
                        if not ir >> 10 & 1: s.ldp, s.ldd = 1, rd
                    if sync and s.stale and s.chain: s.late = 1
                    s.chain = 0 if brk else int(sync or s.chain)
                    s.taken = bool(taken)
                    s.pc = tgt if taken else pc1
                    if wen: s.r[wdst] = wval
                    s.c, s.out, s.oe = c_n, out_n, oe_n
                s.t, s.stale = t_n, stale_n
                if not hold:
                    s.prev = src

        # the memory port on this edge: the host first, then the engine's data, else the next instruction
        if hmem is not None:
            if hmem[0] == 'w': s.mem[hmem[1]] = hmem[2]
            else: s.dout = s.mem[hmem[1]]
        elif mem_ex:
            if ir >> 10 & 1: s.mem[b & (MEM - 1)] = a
            else: s.dout = s.mem[b & (MEM - 1)]
        else:
            s.dout = s.mem[s.pc]
        s.bub = int(hmem is not None or mem_ex)

        # host side of this clock edge (host writes win over the engine)
        if not s.rst:                       # FIFOs are held empty while the engine is in reset
            tx_room, rx_any = len(s.tx) < FIFO_DEPTH, bool(s.rx)
            if do_pop: s.tx = s.tx[1:]
            if wr and wr[0] == R_FIFO:
                if tx_room: s.tx = s.tx + [wr[1] & 255]
                else: s.tx_ovf = 1                            # the host wrote to a full FIFO
            if pop and rx_any: s.rx = s.rx[1:]
            if do_push: s.rx = s.rx + [push_byte]
        if halt: s.run = 0
        if wr:
            reg, d = wr
            if reg == R_CTRL: s.run, s.rst = d & 1, d >> 1 & 1
            elif reg == R_ENTRY: s.entry = d & (MEM - 1)
            elif reg == R_PERIOD: s.p = d
            elif reg == R_PRESC: s.presc, s.frac = d & 255, d >> 8
            elif reg == R_INSEL: s.insel[:3] = [d & 31, d >> 5 & 31, d >> 10 & 31]
            elif reg == R_INSEL2: s.insel[3], s.od, s.oinit = d & 31, d >> 8 & 15, d >> 12
        return ir if ex else None

    def read(s, reg, in4=0):
        """Value the host sees when reading a unit register (combinational)."""
        if reg == R_CTRL: return s.pc << 7 | s.c << 5 | s.late << 4 | s.rst << 1 | s.run
        if reg == R_ENTRY: return s.entry
        if reg == R_PERIOD: return s.p
        if reg == R_PRESC: return s.frac << 8 | s.presc
        if reg == R_INSEL: return s.insel[0] | s.insel[1] << 5 | s.insel[2] << 10
        if reg == R_INSEL2: return s.insel[3] | s.od << 8 | s.oinit << 12
        if reg == R_FIFO: return 0x8000 | s.rx[0] if s.rx else 0
        if reg == R_FSTAT: return s.rx_ovf << 15 | s.tx_ovf << 14 | len(s.rx) << 8 | len(s.tx)
        if R_R0 <= reg < R_R0 + 4: return s.r[reg - R_R0]
        if reg == R_T: return s.t
        if reg == R_IO: return in4 << 8 | s.oe << 4 | s.out
        if reg == R_LINK: return s.link
        return 0


class Chip:
    def __init__(s):
        s.u = [Unit() for _ in range(N_ENG)]
        s.pinmap = [0] * 16
        s.flags = s.ui_s1 = s.ui_s = s.uio_s1 = s.uio_s = 0
        s.mdata, s.mcap = 0, None       # host read of a memory word: register, and whose word is due
        s.cycle, s.executed = 0, [None] * N_ENG

    # ------------------------------------------------------------ outputs
    def pads(s):
        """(uo_out, uio_out, uio_oe) as functions of the current registers. uo_out[3] is the
        host port's MISO and is not modelled here (reads 0)."""
        uo = uio = oe = 0
        for k, m in enumerate(s.pinmap):
            en, e, slot, idle, inv = m & 1, m >> 1 & 3, m >> 3 & 3, m >> 5 & 1, m >> 6 & 1
            u = s.u[e]
            o, d, od = (u.out >> slot & 1) ^ inv, u.oe >> slot & 1, u.od >> slot & 1
            if k < 8:
                uo |= (o if en else idle) << k
            elif en:
                uio |= (0 if od else o) << (k - 8)
                oe |= ((1 - o) if od else d) << (k - 8)
        return uo & ~8, uio, oe

    def _insrc(s, miso):
        return s.ui_s | s.uio_s << 8 | (s.pads()[0] | miso << 3) << 16 | s.flags << 24

    # --------------------------------------------------------------- clock
    def step(s, ui=0, uio=0xFF, wr=None, pop=None, miso=0, mrd=None, claim=None):
        """One rising clock edge. ui/uio: pad values sampled by this edge.
        wr: (space, addr, data[, broadcast]) host write landing on this edge. In the memory
        space addr = engine << 9 | word, and broadcast writes the word to all four engines.
        pop: REG address whose read was committed on this edge (FIFO pop).
        mrd: memory address the host reads on this edge; the word is in `mdata` two edges later.
        claim: REG address of a FIFO the host is in the middle of reading on this edge: its
        byte is the host's, and the next engine sees that FIFO as empty."""
        insrc, flag = s._insrc(miso), [0, 0, 0]
        ups = [tuple(u.rx) for u in s.u]            # every output FIFO as it stands before this edge
        if s.mcap is not None:
            s.mdata = s.u[s.mcap].dout
        s.mcap = mrd >> AW if mrd is not None else None
        for e, u in enumerate(s.u):
            mine = lambda ad: ad is not None and ad >> 4 == e
            uwr = (wr[1] & 15, wr[2]) if wr and wr[0] == SP_REG and mine(wr[1]) else None
            hmem = None
            if wr and wr[0] == SP_PROG and (len(wr) > 3 and wr[3] or wr[1] >> AW == e):
                hmem = ('w', wr[1] & (MEM - 1), wr[2])
            elif mrd is not None and mrd >> AW == e:
                hmem = ('r', mrd & (MEM - 1), 0)
            up = () if claim is not None and claim == ((e - 1) % N_ENG) << 4 | R_FIFO else ups[e - 1]
            s.executed[e] = u.step(insrc, uwr, mine(pop) and pop & 15 == R_FIFO, flag, hmem, up)
        for e, u in enumerate(s.u):                 # a taken byte leaves the FIFO it came from
            src = s.u[e - 1]                        # (once, if the host popped the same byte on this edge)
            if u.took and not src.popped and not src.rst_edge:
                src.rx = src.rx[1:]
        s.flags = (s.flags & ~flag[0] | flag[1]) ^ flag[2]
        if wr and wr[0] == SP_REG:
            ad, d = wr[1], wr[2]
            if ad >> 4 == R_PINMAP >> 4: s.pinmap[ad & 15] = d & 127
            elif ad == R_FLAGS: s.flags = d & 255
        s.ui_s, s.ui_s1, s.uio_s, s.uio_s1 = s.ui_s1, ui & 255, s.uio_s1, uio & 255
        s.cycle += 1

    def peek(s, addr):
        """What the host reads at a REG address right now (no side effects)."""
        if addr >> 4 < N_ENG:
            u = s.u[addr >> 4]
            in4 = sum((s._insrc(0) >> u.insel[k] & 1) << k for k in range(4))
            return u.read(addr & 15, in4)
        if addr >> 4 == R_PINMAP >> 4: return s.pinmap[addr & 15]
        return {R_FLAGS: s.flags, R_ID: ID, R_PINS: s.uio_s << 8 | s.ui_s}.get(addr, 0)
