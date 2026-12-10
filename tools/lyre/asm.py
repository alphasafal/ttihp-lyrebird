"""Lyrebird assembler, disassembler and static deadline checker."""
import ast, operator, re
from .isa import OP, OPS, MISC, ALU, SRC, EVT, SACT, AW

class AsmError(Exception):
    pass

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.FloorDiv: operator.floordiv, ast.LShift: operator.lshift, ast.RShift: operator.rshift,
        ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor}

def _eval(expr, sym):
    """Integer expressions over symbols; no eval(), so source files cannot run code."""
    def ev(n):
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in sym:
                raise AsmError(f"undefined symbol '{n.id}'")
            return sym[n.id]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.Invert)):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ~ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        raise AsmError(f"bad expression '{expr}'")
    try:
        return ev(ast.parse(expr.strip(), mode="eval").body)
    except SyntaxError:
        raise AsmError(f"bad expression '{expr}'")

def _encode(mn, a, E):
    """One mnemonic -> list of (opcode name, 11-bit body). E evaluates an expression."""
    def need(lo, hi=None):
        if not lo <= len(a) <= (lo if hi is None else hi):
            raise AsmError(f"'{mn}' takes {lo}{'' if hi in (None, lo) else '-' + str(hi)} operand(s)")
    def R(t):
        if not re.fullmatch(r"r[0-3]", t):
            raise AsmError(f"expected register r0-r3, got '{t}'")
        return int(t[1])
    def N(t, lo, hi):
        v = E(t)
        if not lo <= v <= hi:
            raise AsmError(f"value {v} out of range {lo}..{hi}")
        return v
    def S(t):
        if t not in SRC:
            raise AsmError(f"expected one of {SRC}, got '{t}'")
        return SRC.index(t)
    def EV(t):
        s, _, k = t.partition(".")
        if k not in EVT:
            raise AsmError(f"event must be <src>.<{'|'.join(EVT)}>, got '{t}'")
        return S(s) << 2 | EVT.index(k)
    A = lambda t: N(t, 0, (1 << AW) - 1)
    slot = lambda t: N(t, 0, 3)

    if mn in ("nop", "halt", "thalf"):
        need(0); return [("MISC", MISC.index(mn) << 8)]
    if mn in ("tld", "pld", "trd", "inp"):
        need(1); return [("MISC", MISC.index(mn) << 8 | R(a[0]))]
    if mn in ("clc", "sec"):
        need(0); return [("MISC", 7 << 8 | (mn == "sec"))]
    if mn == "jmp":
        need(1); return [("JMP", A(a[0]))]
    if mn == "djnz":
        need(2); return [("DJNZ", R(a[0]) << 8 | A(a[1]))]
    if mn in ("jz", "jnz"):
        need(2); return [("JZ", (mn == "jnz") << 10 | R(a[0]) << 8 | A(a[1]))]
    if mn in ("jhi", "jlo"):
        need(2); return [(mn.upper(), S(a[0]) << 8 | A(a[1]))]
    if mn in ("jc", "jnc"):
        need(1); return [("JHI" if mn == "jc" else "JLO", 7 << 8 | A(a[0]))]
    if mn in ("ldi", "ldih"):
        need(2); return [("LDI", (mn == "ldih") << 10 | R(a[0]) << 8 | N(a[1], 0, 255))]
    if mn == "ldw":
        need(2); v = N(a[1], 0, 0xFFFF); r = R(a[0])
        return [("LDI", r << 8 | v & 255), ("LDI", 1 << 10 | r << 8 | v >> 8)]
    if mn == "addi":
        need(2); return [("ADDI", R(a[0]) << 8 | N(a[1], -128, 127) & 255)]
    if mn == "cmpi":
        need(2); return [("ADDI", 1 << 10 | R(a[0]) << 8 | N(a[1], 0, 255))]
    if mn in ALU:
        need(1 if mn in ("shl", "shr", "swap", "not") else 2, 2)
        return [("ALU", R(a[0]) << 8 | ALU.index(mn) << 4 | R(a[-1]))]
    if mn == "wait":
        need(1, 2); return [("WAIT", EV(a[0]) << 5 | EV(a[-1]))]
    if mn in ("set", "clr", "tgl", "drv", "rel"):
        need(1); m = 1 << slot(a[0])
        kind = {"set": 0, "clr": 0, "tgl": 2, "drv": 1, "rel": 1}[mn]
        return [("PIN", kind << 8 | m << 4 | (m if mn in ("set", "drv") else 0))]
    if mn in ("outm", "dirm"):
        need(2); return [("PIN", (mn == "dirm") << 8 | N(a[0], 0, 15) << 4 | N(a[1], 0, 15))]
    if mn == "tglm":
        need(1); return [("PIN", 2 << 8 | N(a[0], 0, 15) << 4)]
    if mn == "outr":
        need(2); return [("PIN", 3 << 8 | N(a[0], 0, 15) << 4 | R(a[1]))]
    if mn in ("sho", "shi", "tst"):
        if mn == "tst":
            need(1); a = ["r0", "lsb", a[0], "ns"]
        need(3, 6)
        if a[1] not in ("msb", "lsb"):
            raise AsmError("shift direction must be msb or lsb")
        body = (a[1] == "msb") << 10 | R(a[0]) << 8 | slot(a[2]) << 4
        for o in a[3:]:
            k, _, v = o.partition(" ")
            if o == "w16": body |= 1 << 7
            elif o == "ns": body |= 1 << 6
            elif k in SACT[1:]: body |= SACT.index(k) << 2 | slot(v)
            else: raise AsmError(f"unknown shift option '{o}'")
        return [("SHI" if mn in ("shi", "tst") else "SHO", body)]
    if mn in ("pull", "push"):
        need(1, 2)
        if len(a) == 2 and a[1] != "nb":
            raise AsmError("only option is 'nb'")
        return [("FIFO", (mn == "push") << 10 | R(a[0]) << 8 | (len(a) == 2))]
    if mn in ("clrf", "setf", "tglf"):
        need(1); return [("FLAG", ("clrf", "setf", "tglf").index(mn) << 8 | N(a[0], 0, 7))]
    raise AsmError(f"unknown mnemonic '{mn}'")

def assemble(text, base=0, sym=None):
    """Assemble one source. Returns (words, symbols). Labels are absolute (base + offset)."""
    sym = dict(sym or {})
    lines = []                                   # (lineno, sync, mnemonic, operands, pc)
    pc = base
    for no, raw in enumerate(text.splitlines(), 1):
        s = " ".join(raw.split(";")[0].split())
        try:
            while (m := re.match(r"([A-Za-z_]\w*):\s*", s)):
                if m[1] in sym:
                    raise AsmError(f"duplicate symbol '{m[1]}'")
                sym[m[1]] = pc; s = s[m.end():]
            if not s:
                continue
            sync = s.startswith("@")
            mn, _, rest = s.lstrip("@ ").partition(" ")
            a = [x.strip() for x in rest.split(",")] if rest.strip() else []
            mn = mn.lower()
            if mn == ".equ":
                sym[a[0]] = _eval(a[1], sym); continue
            lines.append((no, sync, mn, a, pc))
            pc += 2 if mn == "ldw" else 1
        except AsmError as e:
            raise AsmError(f"line {no}: {e}") from None
    words = []
    for no, sync, mn, a, at in lines:
        try:
            if mn == ".word":
                words.append(_eval(a[0], sym) & 0xFFFF); continue
            for i, (op, body) in enumerate(_encode(mn, a, lambda t: _eval(t, sym))):
                words.append((sync and i == 0) << 15 | OP[op] << 11 | body)
        except AsmError as e:
            raise AsmError(f"line {no}: {e}") from None
    if base + len(words) > 1 << AW:
        raise AsmError(f"program does not fit: ends at {base + len(words)} > {1 << AW}")
    return words, sym

def link(sources):
    """Place several programs back to back. sources: {name: text}. Returns (image, {name: entry})."""
    image, entry = [], {}
    for name, text in sources.items():
        entry[name] = len(image)
        image += assemble(text, base=len(image))[0]
    return image, entry

# ---------------------------------------------------------------- disassembler
def disasm(w):
    op, b, r, rs = w >> 11 & 15, w & 0x7FF, f"r{w >> 8 & 3}", f"r{w & 3}"
    sub, adr = b >> 8, b & 255
    def shift(n):
        o = [f"r{b >> 8 & 3}", "msb" if b >> 10 else "lsb", str(b >> 4 & 3)]
        o += ["w16"] * (b >> 7 & 1) + ["ns"] * (b >> 6 & 1)
        o += [f"{SACT[b >> 2 & 3]} {b & 3}"] * bool(b >> 2 & 3)
        return f"{n} " + ", ".join(o)
    ev = lambda e: f"{SRC[e >> 2]}.{EVT[e & 3]}"
    s = {
        0: lambda: MISC[sub] + (f" {rs}" if 3 <= sub <= 6 else f" {b & 1}" if sub == 7 else ""),
        1: lambda: f"jmp {adr}",
        2: lambda: f"djnz {r}, {adr}",
        3: lambda: f"{'jnz' if b >> 10 else 'jz'} {r}, {adr}",
        4: lambda: f"jhi {SRC[sub]}, {adr}",
        5: lambda: f"jlo {SRC[sub]}, {adr}",
        6: lambda: f"{'ldih' if b >> 10 else 'ldi'} {r}, {adr}",
        7: lambda: f"cmpi {r}, {adr}" if b >> 10 else f"addi {r}, {(adr ^ 128) - 128}",
        8: lambda: f"{ALU[b >> 4 & 15] if (b >> 4 & 15) < len(ALU) else 'alu?'} {r}, {rs}",
        9: lambda: f"wait {ev(b >> 5 & 31)}, {ev(b & 31)}",
        10: lambda: f"{('outm', 'dirm', 'tglm', 'outr')[b >> 8 & 3]} {b >> 4 & 15:#06b}, {b & 15:#06b}",
        11: lambda: shift("sho"), 12: lambda: shift("shi"),
        13: lambda: f"{'push' if b >> 10 else 'pull'} {r}" + (", nb" if b & 1 else ""),
        14: lambda: f"{('clrf', 'setf', 'tglf', 'flag?')[b >> 8 & 3]} {b & 7}",
        15: lambda: "rsvd",
    }[op]()
    return ("@ " if w >> 15 else "  ") + s

# ------------------------------------------------- static deadline analysis
def _succ(pc, w):
    op, t = w >> 11 & 15, w & ((1 << AW) - 1)
    nxt = (pc + 1) & ((1 << AW) - 1)
    if op == OP["JMP"]: return [t]
    if op in (OP["DJNZ"], OP["JZ"], OP["JHI"], OP["JLO"]): return [nxt, t]
    if op == OP["MISC"] and (w >> 8 & 7) == 1: return []          # halt
    return [nxt]

def _breaks(w):
    """Instructions that re-phase or block: they end a timing chain (see docs/architecture.md)."""
    op = w >> 11 & 15
    return (op == OP["WAIT"] or (op == OP["FIFO"] and not w & 1)
            or (op == OP["MISC"] and (w >> 8 & 7) in (2, 3)))

def _fifo_blocks(w):
    return w >> 11 & 15 == OP["FIFO"] and not w & 1

def min_period(words, base=0, through_fifo=False):
    """A PERIOD at which every '@' instruction of a chain is reached before its tick.
    With through_fifo, a blocking pull/push counts as one ordinary instruction: the bound then
    says what keeps the bit grid across it when the FIFO is ready (LATE does not watch that).

    Between two consecutive '@' instructions there may be at most P free-running instructions.
    This is a safe bound, not always the exact minimum. Returns (P, addr_of_worst_@); P is None
    when the analysis cannot bound a path: a loop with no '@', wait or blocking FIFO access
    (it does not count loop iterations, so a short djnz loop also gives None).
    Being reached in time is all it promises: see pinned_blocking()."""
    n, memo = len(words), {}
    INF = float("inf")
    def cost(j, stack):
        """Longest run of non-sync instructions from j up to the next '@' (-1: chain ends)."""
        if not 0 <= j - base < n: return -1
        w = words[j - base]
        if w >> 15: return 0
        if (_breaks(w) and not (through_fifo and _fifo_blocks(w))) or not _succ(j, w): return -1
        if j in stack: return INF
        if j not in memo:
            sub = [cost(k, stack | {j}) for k in _succ(j, w)]
            memo[j] = max(-1 if c < 0 else c + 1 for c in sub)
        return memo[j]
    worst, at = 0, None
    for i, w in enumerate(words):
        if w >> 15 and not _breaks(w):
            c = max((cost(k, frozenset()) for k in _succ(base + i, w)), default=-1)
            if c > worst: worst, at = c, base + i
    return (None if worst == INF else worst), at

def unchecked(words, base=0):
    """What the deadline bound and the LATE flag do not cover, as a list of sentences.

    * a program with no '@' at all;
    * a blocking pull/push between two '@': the chain ends there, so the grid across it is
      kept only if the FIFO is ready and PERIOD is at least the bound given;
    * a wait with a timer event (`tick`) followed by an '@': when the wait ends on the tick,
      that '@' runs after the instructions in between, not on the tick, and reloads the timer
      there, so the spacing is PERIOD + 1 plus those instructions."""
    notes, n = [], len(words)
    if not any(w >> 15 for w in words):
        return ["no '@' instruction: nothing in this program is timed by the bit clock"]
    plain, across = min_period(words, base)[0], min_period(words, base, True)
    if across[0] != plain:
        fifos = [base + i for i, w in enumerate(words) if _fifo_blocks(w)]
        notes.append(f"a blocking pull/push (at {', '.join(map(str, fifos))}) sits between '@' instructions: the bit grid "
                     + ("cannot be bounded across it" if across[0] is None else
                        f"continues across it only if the FIFO is ready and PERIOD >= {across[0]}")
                     + "; LATE does not report a slip there")
    def gap(j, seen):
        """Fewest instructions from j to the next '@' (None: none follows)."""
        if not 0 <= j - base < n or j in seen: return None
        w = words[j - base]
        if w >> 15: return 0
        sub = [g for k in _succ(j, w) if (g := gap(k, seen | {j})) is not None]
        return min(sub) + 1 if sub else None
    for i, w in enumerate(words):
        if w >> 11 & 15 == OP["WAIT"] and 4 in (w >> 7 & 7, w >> 2 & 7):
            g = [x for k in _succ(base + i, w) if (x := gap(k, frozenset())) is not None]
            if g and min(g) + (w >> 15) > 0:
                notes.append(f"the wait at {base + i} can end on the tick; the next '@' then runs {min(g)} instruction"
                             f"{'s' * (min(g) != 1)} after the tick and restarts the timer there: spacing PERIOD + 1 + {min(g)},"
                             " to be counted by hand")
    return notes

def pinned_blocking(words, base=0):
    """Addresses of '@' instructions that also wait for the outside world (wait, blocking
    pull/push). They run late, and inside a chain raise LATE, if what they wait for is not
    ready at their tick, whatever PERIOD is."""
    return [base + i for i, w in enumerate(words) if w >> 15 and _breaks(w) and w >> 11 & 15 != OP["MISC"]]

def listing(words, base=0):
    return "\n".join(f"{base + i:3d}  {w:04x}  {disasm(w)}" for i, w in enumerate(words))
