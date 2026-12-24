"""Lyrebird assembler, disassembler and static deadline checker."""
import ast, keyword, operator, re
from .isa import OP, OPS, MISC, JMP, ALU, SRC, EVT, SACT, AW, MEM, PAGE

import sys
sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))   # the analyses below follow a program word by word

class AsmError(Exception):
    pass

class Image(list):
    """The words of a program, and which of them are data: the addresses of its `.word`s and
    of the gaps `.org` left. The deadline analysis does not read data as instructions."""
    data = frozenset()

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.FloorDiv: operator.floordiv, ast.LShift: operator.lshift, ast.RShift: operator.rshift,
        ast.BitAnd: operator.and_, ast.BitOr: operator.or_, ast.BitXor: operator.xor}

_WORD = re.compile(r"\b[A-Za-z_]\w*\b")

def _eval(expr, sym):
    """Integer expressions over symbols; no eval(), so source files cannot run code.
    Expressions are parsed as Python's are, so a name that is a word of Python (or, in, is,
    pass, except ...) is spelled differently on the way in: any name can be a label."""
    def ev(n):
        if isinstance(n, ast.Constant) and type(n.value) is int:
            return n.value
        if isinstance(n, ast.Name):
            name = n.id[4:] if n.id.startswith("_kw_") else n.id
            if name not in sym:
                raise AsmError(f"undefined symbol '{name}'")
            return sym[name]
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.Invert)):
            return -ev(n.operand) if isinstance(n.op, ast.USub) else ~ev(n.operand)
        if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        raise AsmError(f"bad expression '{expr}'")
    try:
        text = _WORD.sub(lambda m: "_kw_" + m[0] if keyword.iskeyword(m[0]) else m[0], expr.strip())
        return ev(ast.parse(text, mode="eval").body)
    except SyntaxError:
        raise AsmError(f"bad expression '{expr}'")

def _encode(mn, a, E, at=0):
    """One mnemonic -> list of (opcode name, 11-bit body). E evaluates an expression; `at` is
    the address of the instruction (conditional branches reach only their own page)."""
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
    A = lambda t: N(t, 0, MEM - 1)                 # jmp, call: anywhere
    def AP(t):                                      # conditional branches: 8 bits, same page
        v = A(t)
        if v // PAGE != at // PAGE:
            raise AsmError(f"'{mn}' at {at} cannot reach {v}: conditional branches stay inside their "
                           f"{PAGE}-word page (use the opposite condition around a jmp)")
        return v % PAGE
    def MA(t):                                      # memory operand: [r] or [r]+
        m = re.fullmatch(r"\[\s*(r[0-3])\s*\](\+?)", t)
        if not m:
            raise AsmError(f"expected [r] or [r]+, got '{t}'")
        return (m[2] == "+") << 4 | R(m[1])
    slot = lambda t: N(t, 0, 3)

    if mn in ("nop", "halt", "thalf"):
        need(0); return [("MISC", MISC.index(mn) << 8)]
    if mn in ("tld", "pld", "trd", "inp"):
        need(1); return [("MISC", MISC.index(mn) << 8 | R(a[0]))]
    if mn in ("clc", "sec"):
        need(0); return [("MISC", 7 << 8 | (mn == "sec"))]
    if mn in ("jmp", "call"):
        need(1); return [("JMP", JMP.index(mn) << 9 | A(a[0]))]
    if mn == "ret":
        need(0); return [("JMP", 2 << 9)]
    if mn == "jmpr":
        need(1); return [("JMP", 3 << 9 | R(a[0]))]
    if mn == "djnz":
        need(2); v = A(a[1]); return [("DJNZ", (v >> 8) << 10 | R(a[0]) << 8 | v & 255)]
    if mn in ("jz", "jnz"):
        need(2); return [("JZ", (mn == "jnz") << 10 | R(a[0]) << 8 | AP(a[1]))]
    if mn in ("jhi", "jlo"):
        need(2); return [(mn.upper(), S(a[0]) << 8 | AP(a[1]))]
    if mn in ("jc", "jnc"):
        need(1); return [("JHI" if mn == "jc" else "JLO", 7 << 8 | AP(a[0]))]
    if mn in ("ldm", "stm"):
        need(2); return [("MEM", (mn == "stm") << 10 | R(a[0]) << 8 | MA(a[1]))]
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
    if mn in ("pull", "push", "take"):
        need(1, 2)
        if len(a) == 2 and a[1] != "nb":
            raise AsmError("only option is 'nb'")
        return [("FIFO", (mn == "push") << 10 | R(a[0]) << 8 | (mn == "take") << 1 | (len(a) == 2))]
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
            if mn == ".org":                     # continue at a later address; the gap is zeros
                to = _eval(a[0], sym)
                if to < pc:
                    raise AsmError(f".org {to} is behind the current address {pc}")
                lines += [(no, False, ".word", ["0"], k) for k in range(pc, to)]
                pc = to; continue
            if mn == ".word":                    # one word for every value
                if not a or sync:
                    raise AsmError("'.word' takes one or more values" if not a else "'.word' is data: it cannot be pinned")
                lines += [(no, False, mn, [x], pc + k) for k, x in enumerate(a)]
                pc += len(a); continue
            lines.append((no, sync, mn, a, pc))
            pc += 2 if mn == "ldw" else 1
        except AsmError as e:
            raise AsmError(f"line {no}: {e}") from None
    words = Image()
    words.data = frozenset(at for _, _, mn, _, at in lines if mn == ".word")
    for no, sync, mn, a, at in lines:
        try:
            if mn == ".word":
                v = _eval(a[0], sym)
                if not -0x8000 <= v <= 0xFFFF:
                    raise AsmError(f"value {v} does not fit a 16-bit word")
                words.append(v & 0xFFFF); continue
            for i, (op, body) in enumerate(_encode(mn, a, lambda t: _eval(t, sym), at)):
                words.append((sync and i == 0) << 15 | OP[op] << 11 | body)
        except AsmError as e:
            raise AsmError(f"line {no}: {e}") from None
    if base + len(words) > MEM:
        raise AsmError(f"program does not fit: ends at {base + len(words)} > {MEM}")
    return words, sym

def link(sources):
    """Place several programs back to back. sources: {name: text}. Returns (image, {name: entry})."""
    image, entry, data = Image(), {}, set()
    for name, text in sources.items():
        entry[name] = len(image)
        words = assemble(text, base=len(image))[0]
        data |= words.data
        image += words
    image.data = frozenset(data)
    return image, entry

# ---------------------------------------------------------------- disassembler
def disasm(w, pc=None):
    """One instruction as text. With `pc`, the address it stands at, a conditional branch is
    shown with the address it goes to; without, with the 8 bits it holds (+n: the place in
    the page of the branch)."""
    op, b, r, rs = w >> 11 & 15, w & 0x7FF, f"r{w >> 8 & 3}", f"r{w & 3}"
    sub, adr = b >> 8, b & 255
    to = f"+{adr}" if pc is None else str(pc // PAGE * PAGE | adr)
    jmp = (f"jmp {b & 511}", f"call {b & 511}", "ret", f"jmpr {rs}")[b >> 9]
    def shift(n):
        o = [f"r{b >> 8 & 3}", "msb" if b >> 10 else "lsb", str(b >> 4 & 3)]
        o += ["w16"] * (b >> 7 & 1) + ["ns"] * (b >> 6 & 1)
        o += [f"{SACT[b >> 2 & 3]} {b & 3}"] * bool(b >> 2 & 3)
        return f"{n} " + ", ".join(o)
    ev = lambda e: f"{SRC[e >> 2]}.{EVT[e & 3]}"
    s = {
        0: lambda: MISC[sub] + (f" {rs}" if 3 <= sub <= 6 else f" {b & 1}" if sub == 7 else ""),
        1: lambda: jmp,
        2: lambda: f"djnz {r}, {(b >> 10) << 8 | adr}",
        3: lambda: f"{'jnz' if b >> 10 else 'jz'} {r}, {to}",
        4: lambda: f"jhi {SRC[sub]}, {to}",
        5: lambda: f"jlo {SRC[sub]}, {to}",
        6: lambda: f"{'ldih' if b >> 10 else 'ldi'} {r}, {adr}",
        7: lambda: f"cmpi {r}, {adr}" if b >> 10 else f"addi {r}, {(adr ^ 128) - 128}",
        8: lambda: f"{ALU[b >> 4 & 15] if (b >> 4 & 15) < len(ALU) else 'alu?'} {r}, {rs}",
        9: lambda: f"wait {ev(b >> 5 & 31)}, {ev(b & 31)}",
        10: lambda: f"{('outm', 'dirm', 'tglm', 'outr')[b >> 8 & 3]} {b >> 4 & 15:#06b}, {b & 15:#06b}",
        11: lambda: shift("sho"), 12: lambda: shift("shi"),
        13: lambda: f"{'push' if b >> 10 else 'take' if b & 2 else 'pull'} {r}" + (", nb" if b & 1 else ""),
        14: lambda: f"{('clrf', 'setf', 'tglf', 'flag?')[b >> 8 & 3]} {b & 7}",
        15: lambda: f"{'stm' if b >> 10 else 'ldm'} {r}, [{rs}]{'+' * (b >> 4 & 1)}",
    }[op]()
    return ("@ " if w >> 15 else "  ") + s

# ------------------------------------------------- static deadline analysis
def _succ(pc, w, rets=()):
    """Addresses that can follow the instruction w at pc; None when they cannot be known
    (jmpr). `rets`: the addresses after every call, which is where a ret may go."""
    op, nxt = w >> 11 & 15, (pc + 1) % MEM
    if op == OP["JMP"]:
        k = w >> 9 & 3
        return [w & (MEM - 1)] if k < 2 else list(rets) if k == 2 else None
    if op == OP["DJNZ"]: return [nxt, (w >> 10 & 1) << 8 | w & 255]
    if op in (OP["JZ"], OP["JHI"], OP["JLO"]): return [nxt, pc // PAGE * PAGE | w & 255]
    if op == OP["MISC"] and (w >> 8 & 7) == 1: return []          # halt
    return [nxt]

def _nexts(pc, w, link, rets):
    """What can follow the instruction w at pc, as (address, link) pairs; None when it cannot
    be known (jmpr). `link` is the return address the engine holds: a call sets it, a ret
    goes there and nowhere else. None means it is not known; a ret may then go to the address
    after any call of the program (`rets`)."""
    if w >> 11 & 15 == OP["JMP"]:
        k = w >> 9 & 3
        if k == 1: return [(w & (MEM - 1), (pc + 1) % MEM)]
        if k == 2: return [(link, link)] if link is not None else [(r, None) for r in rets]
    nxt = _succ(pc, w, rets)
    return None if nxt is None else [(a, link) for a in nxt]

def _links(words, base=0):
    """For every address, the return addresses the engine can hold when it gets there: the
    address after each call from whose target the place is reached with no other call in
    between (a ret leads back behind that call, where its return address still holds).
    An address that is in no such set (code before the first call, or behind a jmpr) is
    left out: the analyses then take a ret from there to go behind any call. A ret that is
    reached before any call jumps to address 0 on the chip; that is not followed here."""
    n, data, out = len(words), getattr(words, "data", ()), {}
    rets = [base + i + 1 for i, w in enumerate(words) if w >> 9 & 0x3F == OP["JMP"] << 2 | 1 and base + i not in data]
    for r in rets:
        todo, seen = [words[r - 1 - base] & (MEM - 1)], set()
        while todo:
            j = todo.pop()
            if j in seen or not 0 <= j - base < n or j in data: continue
            seen.add(j)
            w = words[j - base]
            if w >> 9 & 0x3F == OP["JMP"] << 2 | 1: continue             # another call: another return address
            todo += [a for a, _ in _nexts(j, w, r, rets) or []]
        for j in seen: out.setdefault(j, set()).add(r)
    return out

def _clocks(w):
    """Chip clocks an instruction takes: a load or store has a second clock."""
    return 2 if w >> 11 & 15 == OP["MEM"] else 1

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

    Between two consecutive '@' instructions there may be at most P clocks of free-running
    instructions (one each; two for ldm and stm).
    This is a safe bound, not always the exact minimum. Returns (P, addr_of_worst_@); P is None
    when the analysis cannot bound a path: a loop with no '@', wait or blocking FIFO access
    that a pinned instruction can follow (it does not count loop iterations, so a short djnz
    loop before an '@' also gives None). A ret is followed back to its own call.
    Being reached in time is all it promises: see pinned_blocking()."""
    n, memo, data = len(words), {}, getattr(words, "data", ())
    INF = float("inf")
    rets = [base + i + 1 for i, w in enumerate(words) if w >> 9 & 0x3F == OP["JMP"] << 2 | 1 and base + i not in data]
    ends = lambda w: _breaks(w) and not (through_fifo and _fifo_blocks(w))
    ahead = {}
    def sync_ahead(key):
        """Whether a pinned instruction can be reached from here before the chain ends."""
        if key not in ahead:
            seen, todo, found = set(), [key], False
            while todo and not found:
                k = todo.pop()
                j, link = k
                if k in seen or not 0 <= j - base < n or j in data: continue
                seen.add(k)
                w = words[j - base]
                nxt = _nexts(j, w, link, rets)
                if w >> 15 or nxt is None: found = True               # jmpr: assume the worst
                elif not ends(w): todo += nxt
            ahead[key] = found
        return ahead[key]
    stack = set()
    def cost(j, link):
        """Most clocks of non-sync instructions from j up to the next '@' (-1: chain ends).
        A loop without an '@' makes it unbounded only if an '@' can follow the loop: one
        that leads nowhere but to a wait or a blocking FIFO access ends the chain."""
        if not 0 <= j - base < n or j in data: return -1
        w = words[j - base]
        if w >> 15: return 0
        nxt = _nexts(j, w, link, rets)
        if nxt is None: return INF                                   # jmpr: target unknown
        if ends(w) or not nxt: return -1
        key = (j, link)
        if key in stack: return INF if sync_ahead(key) else -1
        if key not in memo:
            stack.add(key)
            sub = [cost(k, l) for k, l in nxt]
            stack.discard(key)
            memo[key] = max(-1 if c < 0 else c + _clocks(w) for c in sub)
        return memo[key]
    worst, at, links = 0, None, _links(words, base)
    for i, w in enumerate(words):
        if w >> 15 and not _breaks(w) and base + i not in data:
            for link in sorted(links.get(base + i, ())) or [None]:
                nxt = _nexts(base + i, w, link, rets)
                c = INF if nxt is None else max((cost(k, l) for k, l in nxt), default=-1)
                if c >= 0: c += _clocks(w) - 1                       # the second clock of a pinned ldm/stm
                if c > worst: worst, at = c, base + i
    return (None if worst == INF else worst), at

def unchecked(words, base=0):
    """What the deadline bound and the LATE flag do not cover, as a list of sentences.

    * a program with no '@' at all;
    * a blocking pull/push between two '@': the chain ends there, so the grid across it is
      kept only if the FIFO is ready and PERIOD is at least the bound given;
    * a wait with a timer event (`tick`) followed by an '@': when the wait ends on the tick,
      that '@' runs after the wait's own clock and the instructions in between, not on the
      tick, and reloads the timer there, so the spacing is PERIOD + 2 plus those instructions.
      (A pinned wait is itself the '@' that restarts the timer: it changes no spacing.)"""
    notes, n, data = [], len(words), getattr(words, "data", ())
    code = [(base + i, w) for i, w in enumerate(words) if base + i not in data]
    if not any(w >> 15 for _, w in code):
        return ["no '@' instruction: nothing in this program is timed by the bit clock"]
    plain, across = min_period(words, base)[0], min_period(words, base, True)
    if across[0] != plain:
        fifos = [j for j, w in code if _fifo_blocks(w)]
        notes.append(f"a blocking pull/push (at {', '.join(map(str, fifos))}) sits between '@' instructions: the bit grid "
                     + ("cannot be bounded across it" if across[0] is None else
                        f"continues across it only if the FIFO is ready and PERIOD >= {across[0]}")
                     + "; LATE does not report a slip there")
    def gap(start):
        """Fewest clocks of instructions from any of `start` to the next '@' (None: none follows).
        A shortest path: the graph is walked once, nearest first."""
        todo, best = [(0, j) for j in start], {}
        while todo:
            d, j = min(todo)
            todo.remove((d, j))
            if not 0 <= j - base < n or j in data or best.get(j, d + 1) <= d: continue
            best[j] = d
            w = words[j - base]
            if w >> 15: return d
            if _breaks(w): continue                 # the timer is set anew, or the program waits: no spacing to speak of
            todo += [(d + _clocks(w), k) for k in (_succ(j, w) or [])]
        return None
    for j, w in code:
        if w >> 11 & 15 == OP["WAIT"] and 4 in (w >> 7 & 7, w >> 2 & 7) and not w >> 15:
            g = gap(_succ(j, w) or [])
            if g is not None:
                notes.append(f"the wait at {j} can end on the tick; the next '@' then runs {g + 1} clock"
                             f"{'s' * (g > 0)} after the tick and restarts the timer there: spacing PERIOD + {g + 2},"
                             " not PERIOD + 1")
    return notes

def input_reach(words, base=0):
    """How fast the inputs may change that a program waits for.

    A `wait` sees an edge only on the clock of the edge, and a level only while it lasts.
    While the program does something else an edge goes by, or a short pulse comes and goes;
    the next `wait` then waits for the one after, and no flag says so: this is how a receiver
    fails silently when its input is too fast. For every wait that looks at an input slot this
    gives the longest stretch of instructions from that wait to the next wait of any kind.

    Returns [(address, clocks, hazards, least)]. clocks: what the next wait waits for is seen
    if it comes, or still lasts, that many clocks after this wait ended; None when a loop
    without a wait makes the stretch unbounded. least: the shortest way from this wait to a
    wait, in clocks: nothing that comes sooner than that is ever seen. hazards: what can make it longer than the count: "tick" (an '@' on
    the way waits for the bit clock: how long depends on PERIOD), "fifo" (a blocking
    pull/take/push on the way waits for the host or the next engine: any time at all)."""
    n, data, memo = len(words), getattr(words, "data", ()), {}
    rets = [base + i + 1 for i, w in enumerate(words) if w >> 9 & 0x3F == OP["JMP"] << 2 | 1 and base + i not in data]
    INF = float("inf")
    stack = set()
    def away(j, link):
        if not 0 <= j - base < n or j in data: return 0, frozenset()
        w = words[j - base]
        if w >> 11 & 15 == OP["WAIT"]: return 0, frozenset()
        key = (j, link)
        if key in stack: return INF, frozenset()
        if key not in memo:
            nxt = _nexts(j, w, link, rets)
            if nxt is None: memo[key] = (INF, frozenset())              # jmpr: target unknown
            else:
                stack.add(key)
                sub = [away(k, l) for k, l in nxt] or [(0, frozenset())]
                stack.discard(key)
                h = frozenset().union(*(x[1] for x in sub)) | ({"tick"} if w >> 15 else set()) | ({"fifo"} if _fifo_blocks(w) else set())
                memo[key] = (max(x[0] for x in sub) + _clocks(w), h)
        return memo[key]
    def least(start):
        todo, best = [(0, j, l) for j, l in start], {}
        while todo:
            d, j, link = min(todo, key=lambda x: x[0])
            todo.remove((d, j, link))
            if not 0 <= j - base < n or j in data or best.get((j, link), d + 1) <= d: continue
            best[(j, link)] = d
            w = words[j - base]
            if w >> 11 & 15 == OP["WAIT"]: return d + 1
            todo += [(d + _clocks(w), k, l) for k, l in (_nexts(j, w, link, rets) or [])]
        return None
    out, links = [], _links(words, base)
    for i, w in enumerate(words):
        if w >> 11 & 15 == OP["WAIT"] and base + i not in data and (w >> 7 & 7 < 4 or w >> 2 & 7 < 4):
            nxt = [x for link in sorted(links.get(base + i, ())) or [None] for x in _nexts(base + i, w, link, rets)]
            sub = [away(k, l) for k, l in nxt]
            c = max(x[0] for x in sub)
            out.append((base + i, None if c == INF else c + 1, sorted(frozenset().union(*(x[1] for x in sub))), least(nxt)))
    return out

def pinned_blocking(words, base=0):
    """Addresses of '@' instructions that also wait for the outside world (wait, blocking
    pull/push). They run late, and inside a chain raise LATE, if what they wait for is not
    ready at their tick, whatever PERIOD is."""
    data = getattr(words, "data", ())
    return [base + i for i, w in enumerate(words)
            if w >> 15 and _breaks(w) and w >> 11 & 15 != OP["MISC"] and base + i not in data]

def listing(words, base=0):
    data = getattr(words, "data", ())
    return "\n".join(f"{base + i:3d}  {w:04x}  {'.word ' + hex(w) if base + i in data else disasm(w, base + i)}" for i, w in enumerate(words))
