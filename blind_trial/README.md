# A blind trial: six protocols by three participants who had not seen the chip

December 24, 2026. The claim under test: someone who has never seen this design can write a
new wire protocol for it from the documents, with the tools in the repository and no help.

    python3 blind_trial/check.py        # reruns everything they handed in; needs sigrok-cli

## Who, and what they had

Three participants, each alone, each an AI agent on a different model from the one that
wrote the design ("AI usage" in `docs/verification.md` names both). They were started
without the author's conversation. Two of the three wrote in their reports that their context held
the project's name and one line about it before they began (a listing of the entrant's
notes), and the third very likely had the same; none had seen the documents, the tools or a
program.

Each got a directory with a part of this repository at commit `f629709`:

* the documents: `README.md` and `docs/`
* the assembler and the golden model: `tools/lyre/`, `tools/lyre-as`
* one program, `fw/uart_tx.s`, and the two scripts of `examples/`

and nothing else: not the other 23 programs, not `after_freeze/`, not the tests, not the RTL.
The assignment is `TASK.md` in each participant's folder, word for word as it was given. It
asks for an accurate report and says that failure is a valid result.

## The tasks

Six protocols that are not in the repository, chosen by the author's side for two reasons:
each has a decoder in the sigrok project to act as judge, and together they need different
things from the chip. The decoder is the judge, not the participant and not the author.

| | Task | Program | Judge | Result |
|---|---|---|---|---|
| a | infrared remote control, NEC protocol: frames and the repeat code, the chip makes the inverted bytes | `ir_nec_tx.s`, 52 words | `ir_nec` | done. The program was right the first time it ran |
| a | game controller, NES protocol: the chip is the controller's shift register, the script the console | `nes_pad.s`, 16 words | `spi`, `nes_gamepad` | done. The program was never changed; two mistakes in the test script |
| b | DMX512 transmitter: packets from a table in the engine's memory that the host changes while it runs | `dmx_tx.s`, 40 words | `dmx512` | done, with two reservations (below). Three versions of the program |
| b | Modbus RTU server: function 3, CRC-16 computed by the chip, exceptions, silence for a bad CRC or another address | `modbus.s`, 240 words with its registers | `uart`, `modbus` | done. The first version did not assemble (a label called `except`); the second was right in its first run |
| c | MDIO controller, IEEE 802.3 clause 22: write and read with turnaround on a line both sides drive | `mdio.s`, 66 words | `mdio` | done. The program was right the first time it ran |
| c | USB Power Delivery: a GoodCRC message, biphase mark code at 300 kbit/s, 4b5b from a table, CRC-32 computed by the chip | `usb_pd.s`, 165 words with its tables | `usb_power_delivery` | done. The program was right the first time it ran |

All six run on one engine each, at the chip's real clock and the protocol's real timing.
The participants took between 6 and 21 minutes each (the harness's clock, simulations
included).
None of them had to read the source of the golden model to find out how the chip behaves;
all read `tools/lyre/lab.py` and parts of `tools/lyre/models.py` to learn how to call them.

The two reservations about DMX512, both the participant's own:

* The decoder looks for the next break only after channel 512. The 512-slot run is judged
  in one pass over the whole recording; the 24-slot run needs the decoder started a second
  time at the end of the first packet.
* The first version sent slots back to back, which the standard allows and sigrok's `uart`
  decoder read correctly, but `dmx512` lost its place. The program now leaves half a bit of
  idle after each slot. That is the waveform being fitted to the judge.

## What was checked afterwards

By the author's side, and not by the participants:

* No file of any kit outside its `out/` folder was changed (checksums against the commit).
* Every script was run again in a fresh copy of the kit: six times PASS. `check.py` now runs
  them against the tools as they are today, in CI.
* For each task one deliberately broken program (buttons not inverted, a wrong CRC
  polynomial, a mark after break that is too short, a wrong opcode, a wrong table entry, a
  leader that is a unit short; that last one at a hundredth of the real time) was put
  through the same script: six times the script ended with an error or printed FAIL.
* The programs and scripts were read: in each the waveform that is judged comes from the
  chip's pins as the program drives them, and the script only loads, pushes bytes and plays
  the other end of the wire.
* The two CRC-32 values the chip computed for USB-PD were compared with Python's `zlib`.

## What they found wrong, and what was done

Everything in this list was corrected in the commit that added this folder.

| Found by | What | Now |
|---|---|---|
| a, c | the assembler's listing printed a conditional branch's target as `+n`, which reads as an offset and is an address | the listing shows the address |
| c | the deadline analysis took a `ret` to go back behind every `call` of a program, so a subroutine called twice looked like a loop: "cannot bound" for programs that have a bound, `usb_pd.s` among them | a `ret` is followed to its own call. `usb_pd.s` gets its bound; the bound of `fw/swd.s` came down from 9 to 8, and 8 is exact on the model |
| c | "cannot bound" for a loop that only a blocking `pull` can follow, where no pinned instruction can be late | not reported any more |
| b | a label that is a word of Python (`except`, `or`, `in`) was refused with a misleading message | any name can be a label |
| b | a note about a `wait` that can end on the tick, for a path on which `thalf` sets the timer anew | no note for such a path |
| b | `lab.sigrok()` dropped the positions of what the decoder found | `where=True` returns them |
| a | `docs/isa.md`: `pull` clears the high byte of its register and the document did not say so | said, in two places |
| a, c | `docs/isa.md`, "Examples": program sizes that were out of date | corrected |
| b | `docs/isa.md`: what `shi` and `sho` do to the high byte; that `thalf` replaces the running period and does not add to it; which names a label may have; that a level, not an edge, catches a start bit after other work | all said |
| a, b, c | `docs/first-protocol.md`: a decoder may print a message only when the next one begins; its description may name a channel wrongly; its words are its own; it may be wrong itself; how to wait many ticks; how to use `BusPads`; how to find a variable by its label | all added |
| c | `docs/architecture.md`: when a program sees its own output through an input slot | said, with the two measured cases |

## What they found limiting about the chip

In their words, shortened; nothing here was changed.

* Four registers: receiving with a CRC uses all of them, so pointers and counts live in
  memory at a load and a store per byte (b); a CRC-32 step needs all four, so it is computed
  before the frame starts (c).
* `lfsr` is 16 bits wide and there is no rotate through carry: a CRC-32 step takes 6 to 14
  instructions (c). No parity instruction, which 8E1 would need (b).
* One level of `call` (a, b, c). A `wait` takes two events; a third would not have fitted (a).
* The FIFO carries bytes without a frame mark: a program cannot tell "no third byte" from
  the first byte of the next frame (a).
* An engine cannot read its own output except through an input slot (c).
* The 16-bit timer holds 1.6 ms: longer times are counted in ticks or need the prescaler (a, b).
* The Modbus server, one engine, fails at 1 Mbaud with a sender that is 2% fast and sends
  frames back to back: the work after a stop bit no longer fits. At 115,200 baud a stress
  test of 240 frames found nothing (b).

## What this does not show

* The participants are AI agents, of one vendor, and they share much of their training with
  the model that wrote the design. A person may stumble where they did not.
* It ran on the golden model. None of the six programs has run on the RTL or on hardware.
* A decoder is a lenient judge: it reads a waveform that is roughly right. The participants
  added their own measurements of timing; those are theirs, not an outside judge's.
* The tasks were picked by the author's side. A protocol that does not fit the chip would
  not have been picked by somebody who wanted the trial to say something.
* The figures for attempts are the participants' own account.
* Not asked and not done: the 38 kHz carrier of the remote, receiving the USB-PD message
  that a GoodCRC answers, Modbus at 19,200 baud 8E1.
