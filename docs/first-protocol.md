# Your first protocol

How to write a program for the chip and try it on your own computer, with nothing but
Python 3. The chip's golden model (`tools/lyre/sim.py`) is the executable specification the
RTL is compared with on every clock, so a program that works here does the same on the RTL.
Two complete examples are in `examples/`; this page walks through them.

    python3 examples/first.py        # a UART transmitter, read back by somebody else's decoder
    python3 examples/second.py       # a program that answers an input

`docs/isa.md` is the reference for the instructions; read its section "Easy to get wrong"
before your first receiver.

## 1. Write and assemble

A program is a text file. `fw/uart_tx.s` is the transmitter from the README:

```
        drv   0
loop:   pull  r0              ; wait for a byte from the host
      @ clr   0               ; start bit, on the tick
        ldi   r1, 8
bit:  @ sho   r0, lsb, 0      ; one data bit per tick
        djnz  r1, bit
      @ set   0               ; stop bit
        jmp   loop
```

    python3 tools/lyre-as fw/uart_tx.s

prints the listing and what the assembler can say about timing: the shortest PERIOD the code
between pinned (`@`) instructions allows, and how long the program is away from its inputs
between two waits. Read those lines every time; they are the cheapest check there is.

## 2. Run it on the model

`examples/first.py`, in full:

```python
words = assemble((ROOT / "fw" / "uart_tx.s").read_text())[0]    # the program as 16-bit words

rec = Rec(("uo", 4))                 # record the pin uo_out[4], one sample per chip clock
b = Bench(rec)                       # the chip, with the recorder looking at its pins
b.load(words, eng=0)                 # the host writes the program into engine 0's memory
start(b, 0,
      period=347 - 1,                # 40 MHz / 115,200 baud = 347 clocks per bit
      oinit=1,                       # output slot 0 is high while in reset: a UART idles high
      pins={4: 0})                   # the pin uo_out[4] shows output slot 0 of this engine
b.tick(1000)                         # 1,000 clocks pass
b.push(0, *b"Hi")                    # the host pushes two bytes into engine 0's FIFO
b.tick(347 * 22)                     # two frames of ten bits each, and a little more

print(wave(rec, per_char=347, start=1000 - 347))                # one character per bit
print("late:", b.chip.u[0].late)                                # did a pinned instruction miss its tick?
got = sigrok(rec, "uart:baudrate=115200:rx=0", "uart=rx-data")
```

`Bench` (in `tools/lyre/models.py`) is the chip plus whatever you connect to its pins.
`start`, `Rec`, `wave` and `sigrok` are in `tools/lyre/lab.py`. The model counts in chip
clocks; the chip's clock is 40 MHz, so a clock is 25 ns. It simulates about 40,000 clocks a
second, which is worth remembering before you simulate a protocol whose frame lasts 100 ms.

## 3. Pins and slots

An engine does not know pins. It has four **output slots** (0 to 3: `set 0`, `clr 2`,
`sho r0, lsb, 1` ...) and four **input slots** (`in0` to `in3`), and the host connects them:

* `pins={4: 0, 9: 1}`: the pin `uo_out[4]` shows output slot 0 and the pin `uio[1]` shows
  slot 1. Pins 0 to 7 are `uo_out`, 8 to 15 are `uio`.
* `ins=[UI(4), UIO(1)]`: `in0` listens to the pin `ui_in[4]` and `in1` to `uio[1]`. Also
  possible: `UO(k)`, an output pin as it is driven (to watch yourself or another engine), and
  `FLAG(k)`, one of the eight flags all engines share.
* `od=0b0010`: output slot 1 is open drain: `set` releases the pin, `clr` pulls it low. That
  is what a line needs that the other side may pull low too.
* `oinit=0b0001`: output slot 0 is high while the engine is in reset.

`ui_in[0]`, `ui_in[1]`, `ui_in[2]` and `uo_out[3]` are the host's SPI port on the chip; leave
them alone. An input passes a two-flop synchroniser before a program sees it, and so does a
program's own output when it reads it back from a `uio` pin.

In the model a `uio` line reads low if the chip or anything outside pulls it low and high
otherwise: a pull-up, which is right for open-drain buses. Note that every `uio` pin
therefore reads high before anything drives it. For a push-pull line that two sides drive
in turn, give the bench other pads:

```python
pads = BusPads(pull=0xFF)                # one bit per uio line: where it rests when nobody drives
b = Bench(model, rec, pads=pads)
# in a model's step():  pads.put(pin, v) drives the line, pads.release(pin) lets go of it,
#                       pads.driven(pin) says whether the chip drives it right now
# afterwards:           pads.clash lists (clock, pin) where both sides drove different levels
```

## 4. Something for your program to talk to

A model of the outside world is any object with a method `step(pads)`. The bench calls it
once per clock, before the chip's own step. `pads.get(("uo", 5))` reads a pin,
`pads.put(("ui", 4), 1)` drives one. From `examples/second.py`:

```python
class Knock:
    """The outside world: raises the chip input `pin` for 10 clocks, every `every` clocks,
    the first time after 100 clocks."""
    def __init__(s, pin, every):
        s.pin, s.every, s.t = pin, every, 0

    def step(s, pads):                   # called once per chip clock, before the chip's own step
        pads.put(s.pin, 1 if 100 <= s.t % s.every < 110 else 0)
        s.t += 1
```

The program (`examples/answer.s`) waits for the edge, restarts the bit timer with `thalf`
and makes a pulse with two pinned instructions. The example prints both pins and measures:
the pulse starts 24 clocks after the edge on the pin (20 are the half period; 4 are the way
through the synchroniser and the two instructions before the first `@`) and lasts 40.

`tools/lyre/models.py` has models for the protocols that exist (a UART sender and receiver,
SPI and I2C at either end, and more). They were written by the author of the programs they
test, which is why the next step matters.

## 5. Let somebody else judge

`sigrok(rec, decoders, show)` hands a recording to the protocol decoders of the
[sigrok](https://sigrok.org) project (`apt install sigrok-cli`), which know nothing of this
chip. Channels are numbered in the order you gave the pins to `Rec`:

    sigrok(rec, "uart:baudrate=115200:rx=0", "uart=rx-data")        ->  ['48', '69']

`sigrok-cli -L` lists more than a hundred decoders, `sigrok-cli -P <name> --show` says what one needs
and what it can print. If the decoder reads what you meant to send, your reading of the
protocol agrees with one other person's. `test/judge.py` does this for nine programs.

Three things that cost the first people who tried this a run each:

* Some decoders print a message only when the next one begins. If a decoder prints nothing,
  record a second message before you doubt your program.
* `sigrok()` raises an error when the decoder crashes or warns, with sigrok's own text. A
  decoder that is stacked on another (`spi,nes_gamepad`) may want a channel that its
  description names wrongly; try the other data channel.
* A decoder's names are its own (the NES decoder says North where you say Up). Print what
  it says before you compare.

A decoder can be wrong or narrow too. When one that is stacked on another loses its place
(`dmx512` did, on slots sent back to back, which the standard allows), look at the same
recording with the one underneath it (`uart`): that tells you whose mistake it is.
`sigrok(..., where=True)` also returns where in the recording each line was decoded.

## 6. The host's side

| | |
|---|---|
| `b.push(e, 0x12, 0x34)` | bytes into engine e's FIFO; the program takes them with `pull` |
| `b.pop(e)` | a byte the program pushed, or `None` if there is none |
| `b.mem(e, addr, n)` | n words of engine e's memory, read while it runs |
| `b.wr(maddr(e, addr), w0, w1, space=SP_PROG)` | write words of its memory while it runs (`maddr`, `SP_PROG` from `lyre.isa`) |
| `words, sym = assemble(text)` | `sym["count"]` is the address of the label `count`: `b.wr(maddr(e, sym["count"]), 24, space=SP_PROG)` sets that variable |
| `b.rd(e << 4 \| R_R0 + k)`, `b.rd(e << 4 \| R_T)` | a register of the engine, its timer (`docs/architecture.md`, "Registers") |
| `b.chip.flags` | the eight shared flags |
| `b.chip.u[e].late` | 1 after a pinned instruction came late in a chain |
| `b.until(lambda: cond, limit)` | let clocks pass until something is true |

Everything the bench does to the chip goes the way the host's SPI port does it on the real
chip (`host/lyrebird.py` is the driver for that).

## 7. Time

* `period` is clocks per tick minus one. A tick is when a pinned instruction runs.
* `presc=n` lets the engine run on every (n + 1)-th clock only: everything, the timer
  included, is then n + 1 times slower. The timer has 16 bits, so without a prescaler a tick
  is at most 65,536 clocks (1.6 ms) away.
* To wait many ticks, count them: a subroutine of two instructions keeps the grid and the
  LATE check, however long the wait (`ldi r3, 70` and `call idle` is 70 ticks):

  ```
  idle: @ nop
          djnz  r3, idle
          ret
  ```
* `frac=f` adds f/256 of a clock to the period on average (`docs/isa.md`, "Fractional
  periods"): 26.67 clocks per bit is `period=25, frac=171`.
* An instruction that does not wait takes one engine clock, whether or not a branch is
  taken. A load or store from memory takes two chip clocks (with a prescaler that is still
  one engine clock). `tools/lyre-as` counts for you.

## 8. Then

* Break it on purpose: change a constant and see whether your test notices.
* On the RTL: `test/test.py` runs programs on the Verilog with the golden model in lock-step
  (`cd test && make -B COCOTB_TEST_FILTER=<part of a test's name>`).
* On hardware: `fpga/README.md` and `docs/bringup.md`.
