# Trial report: two protocols for Lyrebird

The writer is an AI agent (Claude), not a person. Before the trial it had seen the project's
name in a list of its user's notes, with a one-line summary; it opened none of those notes.
It had not seen the chip's documents, tools or programs.

## 1. Results

**Task 1, NEC remote control: done.** `ir_nec_tx.s` (52 words, one engine), `run_ir_nec.py`.
At the real timing (22,500 clocks = 562.5 us per unit) sigrok's `ir_nec` printed:

    Leader code / Address: 0x59 / Address#: 0xA6 / Command: 0x16 / Command#: 0xE9 / Unknown device: Unknown
    Leader code / Address: 0x04 / Address#: 0xFB / Command: 0x08 / Command#: 0xF7 / Unknown device: Unknown
    Repeat code

The run took 4 min 25 s. "Unknown device" only means the address is not in sigrok's list of
devices. The script also measures the edges: all lie on the unit grid to the clock, the second
frame starts 192 units (108 ms) after the first, and the repeat code 192 units after the start
of its frame.

* The chip does all of it: inverted bytes, bit coding, final burst, repeat, minimum spacing
  between frames. The host script only pushes bytes.
* Sources differ on the repeat interval: 108 ms (the NEC datasheet text on the CoreELEC wiki)
  or 110 ms (sbprojects.net). 108 ms is used. That is 39.9 ms after the final burst, where
  the CoreELEC text says about 40.
* The third byte is looked at once, during the final burst. A host that queues several frames
  must therefore push three bytes for each, with 0 for "no repeat"; otherwise the next address
  is taken for the flag. With two-byte frames the next frame must be pushed after the final
  burst. That works (`corners.py`, at a hundredth of the real time).
* Not covered: the 38 kHz carrier (not asked for), 16-bit addresses, more than one repeat.

**Task 2, NES controller: done.** `nes_pad.s` (16 words, one engine), `run_nes_pad.py`, real
timing, about 2 s. sigrok's `spi` + `nes_gamepad` printed:

    A + East                    (pushed: A, Right)
    B + Start + North           (pushed: B, Start, Up)
    Select + South + West       (pushed: Select, Down, Left)

The decoder calls the directions North, South, West and East; the script translates them with
a fixed table before it compares.

* The chip does the shift register's work: load while LATCH is high, shift on rising CLK,
  inversion (pressed = low), low after the eighth button. The script plays the console and the
  host. The order of the bits in the host's byte (bit 0 = A ... bit 7 = Right) is my choice.
* `corners.py` prints, without a judge: DATA follows the buttons while LATCH is held, CLK during
  LATCH does not shift, clocks 9 and 10 read low, the newest of 16 queued bytes counts.
* Not covered: a push that arrives between LATCH pulses shows only at the next LATCH (as asked);
  CLK or LATCH edges closer together than a few clocks; other controllers or sigrok variants.

For each task one deliberately broken program (no shift; command not inverted) was run through
the same script: both print FAIL and exit with 1.

## 2. Effort

**Task 1: first attempt correct** (assembled first time; first run, at a hundredth of the real
time, passed; the real-time run passed). No mistakes to report.

**Task 2: third run passed.** The program was not changed after it was first written; both
mistakes were in the test bench.

1. Believed: the gamepad's data goes to the SPI decoder's MOSI. True: `nes_gamepad` reads MISO
   and crashes without it. Led wrong by sigrok's own text (`sigrok-cli -P nes_gamepad --show`:
   "D1 - Gamepad data (MOSI)"), not by a Lyrebird document. The crash's traceback showed the cause.
2. Believed: the decoder prints Up, Down, Left, Right. True: North, South, West, East. sigrok's
   `--show` text does not say. The script printed FAIL on correct output until the names were mapped.

## 3. Reading the source

Never to find out how the chip behaves. Read as Python interface: `tools/lyre/lab.py` (all) and
the class `Bench` in `tools/lyre/models.py`. In `tools/lyre/asm.py` only the lines that print
branch targets were searched for, to locate the defect in section 5.

## 4. Defects in the documents

None of these cost a run. `docs/verification.md` and `docs/ROADMAP.md` were not read, and
`docs/bringup.md` only in part.

1. `docs/first-protocol.md`, section 5: a decoder that crashes or prints a warning makes
   `sigrok()` raise an error. It should say so, and that the text of `--show` can be wrong about
   channels, so try the other SPI data channel.
2. `docs/isa.md`, "Instructions": `pull r` says "`r` = next byte from the host" but not what
   happens to the high byte. It is cleared (seen in a run: `r1` still held 16 bits of the last
   frame). It should say `r` = 0..255.
3. `docs/isa.md`, "Examples": program sizes disagree with README, "Protocols": USB 73 + 487 + 63
   + 21 against 75, 510, 63, 21; I2C controller 62 against 63; CAN 192 against 200. The programs
   are withheld, so which is right was not checked. "Known limits" in
   `docs/architecture.md` also says 510 for the USB device.
4. `docs/first-protocol.md`, section 7: "without a prescaler a tick is at most 65,536 clocks
   away" could add the usual way to wait longer, a loop of `@ nop` and `djnz`. It keeps the time
   grid and the LATE check, and all of task 1 rests on it. No document shows it.

## 5. Defects in the tools

1. Listing of `tools/lyre-as`: a conditional branch prints its target as `+n`, which reads as a
   relative offset. It is the address within the page. The words are right; only the text misleads.

        printf '        nop\nl:      nop\n        jnc l\n' | python3 tools/lyre-as /dev/stdin

   prints `2  2f01    jlo c, +1` for a jump back to address 1. On page 1 a branch to 261 prints
   `+5`, while `djnz` prints 261.

Nothing wrong was found in the simulator or the helpers.

## 6. Limits of the chip

* A program cannot tell "no third byte" from "the next frame's first byte": the FIFO carries bytes
  without a frame mark. Hence the rule for hosts in section 1.
* One level of `call`: enough here (`idle` and `send` do not call each other).
* `wait` takes two events, exactly what the NES program needs (LATCH or CLK). A third would not
  have fitted. The host's byte is therefore polled while LATCH is high, not waited for.
* Neither the assembler nor LATE checks the NES program, because it has no `@`. The assembler
  says so. By count, 5 clocks or fewer pass from one CLK edge to the next `wait`.

## 7. Time

About seven minutes of wall time in all, 4 min 25 s of it the real-time run of task 1. No finer
clock was kept; by feel, of the rest about half went into reading, a quarter into the programs, and
a quarter into bench and decoder.

**Rule 2, one exception.** Running Python created the cache directory `tools/lyre/__pycache__`,
outside `out/`. No file of the kit was edited. It was left in place. sigrok's crash (section 2) also
printed two lines of its decoder's source, which lies outside the kit; no file there was opened.
