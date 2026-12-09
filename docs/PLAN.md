# Plan to win

Deadline: **January 18, 2027, 11:59 pm AoE**. Aim to submit on January 15.
About four designs get fabricated. Nobody can promise a win; this plan is about making the
entry one of the four the judges cannot leave out.

## What the judges said they want

From the competition page and FAQ:

| They said | What we do about it |
|---|---|
| Main criterion: can it be reprogrammed for protocols it was not designed for | Freeze the RTL early, then add protocols as firmware only. The git history is the proof (see "The freeze"). |
| "Most novel designs" get taped out | One clear idea nobody else has in this form: instructions pinned to a re-phasable bit clock, with deadlines checked by the assembler, by a flag in silicon, and by a formal proof. |
| Design and verification quality; new verification techniques and flows | Golden model in lock-step on every test, closed functional coverage, mutation testing, formal proofs of the timing guarantee and of firmware. |
| The write-up is weighted heavily | Start it in week 5, not on the last night. Short, concrete, honest about limits. |
| For USB and Ethernet, more work on-chip is better (line coding, CRC, clock recovery) | `lfsr` (CRC), `thalf`/`tld` (clock recovery), `sho`/`shi` (line coding) are already instructions. Use them in the stretch firmware. |
| Concurrent protocols, controller and target roles are a plus | Four engines already run four protocols at once. Add target roles in week 2. |
| Describe AI usage | Do it openly and in detail. See "AI usage" below. |
| Fewer protocols with strong architecture and verification can still compete | Do not chase protocol count at the cost of proof. |

## Where the entry stands (December 8)

Done and tested (see `docs/verification.md` for the evidence):

* Architecture and instruction set, four engines, any-pin mapping, host port with debug.
* Assembler with static deadline analysis; cycle-accurate golden model.
* Firmware: UART TX, UART RX, SPI controller (all four modes), SPI target, I2C controller
  with clock stretching, I2C target, 1-Wire, WS2812, PS/2 receiver, Manchester transmitter
  and clock-recovering receiver, CRC-16, bidirectional pin turnaround. Four protocols run at the same time in 93 of 128 words.
* RTL passes all tests in simulation, in lock-step with the golden model; 37 of 38 planted
  bugs caught, the last one has no observable effect.
* An independent review (December 8) found eleven problems; all were reproduced, fixed and
  given a test, and one more bug turned up on the way (`docs/verification.md`).
* **GDS: not signed off for the current revision.** Run 3 passed everything at 33 MHz; run 4
  (reset synchroniser added) failed hold at the fast corner; run 5 (hold margin 0.3 ns) did
  not route. Run 6 (margin 0.15 ns plus hold repair after global routing) must pass layout,
  precheck and gate level.
* A MicroPython driver for the demo board (`host/lyrebird.py`), checked against the RTL in
  simulation.

Not done:

* Nothing has run on an FPGA or on real hardware.
* No USB, no Ethernet.
* Program memory is small (128 words) and there is no data memory.
* Max-slew and max-capacitance warnings in the layout (not errors).

## Week by week

### Week 1 (Dec 3 - 9): make it real

1. ~~Create the repository from the template and push the project.~~ Done:
   `alphasafal/ttihp-lyrebird`.
2. ~~Get the `gds` action green.~~ Done on the third run (see `docs/verification.md`). The
   `gds` workflow now only starts on changes to `src/` or `info.yaml`,
   because each run costs about 5 hours of Actions time; start one by hand when you want it.
   **Watch your Actions minutes**: a private repository on GitHub Free gets 2,000 a month.
3. ~~Make `test` and `gl_test` green.~~ Done.
4. Fill in the sign-up form on the competition page (it only adds you to the update list)
   and join the Tiny Tapeout Discord competitions channel.
5. Read `docs/architecture.md`, then `src/lyre_engine.v` (250 lines) with `tools/lyre/sim.py`
   next to it. Run `python3 test/test_model.py`, change a firmware file, break something on
   purpose and watch which test catches it. You must be able to explain every line; the
   judges will read the code, and winners work with Jane Street on fixes.
6. Find one or two teammates (teams are strongly recommended): one who knows digital design
   or VLSI, one who will own the write-up and the demo.

### Week 2 (Dec 7 - 16): finish the hardware

Last week for RTL features. Done on December 7: SPI and I2C targets (the first target roles),
1-Wire, WS2812, PS/2 receiver, Manchester with clock recovery in firmware, all as firmware; a reset synchroniser; the Pages viewer skipped while
the repository is private. Still open, in order of value:

1. **Memory.** More program space is more flexibility, and USB needs it. The figures
   (IHP sg13cmos5l typical library, Yosys; flip-flop 49 um2, latch 31 um2, 4:1 mux 38 um2):

   | Option | Memory cells (estimate) | Design | Risk |
   |---|---|---|---|
   | today: 128 x 16 flip-flops, 4 read ports | about 0.21 mm2 | 0.41 mm2, 65% routing demand, routes | none, it passes |
   | 192 x 16 flip-flops | about 0.31 mm2 | about 0.51 mm2 | routing demand near 85-90%; maybe |
   | 256 x 16 latches | about 0.33 mm2 | about 0.53 mm2 | latch timing in the flow, routing near 100%; run 2 failed at 116% |
   | SRAM macro | one access per clock | needs a per-engine macro or a new fetch scheme | a redesign |

   The memory's read wiring is what limits both speed and routing (layout runs 1 and 2), so
   more words cost more than their area suggests. Recommendation: keep 128 words for the
   entry, and win flexibility in firmware (engines can cooperate through flags and pins) and
   in the write-up. Revisit only with a teammate who has done physical design.
   **Every layout run costs about 5 hours of Actions minutes: batch hardware changes.**
2. **Data memory instructions** (`ldm`/`stm`): program memory doubles as data memory for
   tables, descriptors and packet buffers. Note the lesson of layout run 2: an extra memory
   read port per engine did not route. This has to reuse the existing port.
3. Try the board driver on a real demo board if you can borrow one (any Tiny Tapeout board
   with an RP2350 runs the MicroPython SDK), or put the design on an iCE40/ECP5 FPGA.
4. Decide what an illegal opcode should do (today it is a `nop`).

Every RTL change must keep `make`, `test/mutate.py` and `formal/run.sh` green, and the golden
model changes in the same commit as the RTL.

Added after the review, in order of value (no layout run needed):

5. After the freeze, a diagnostic firmware nobody planned for: a pulse-width decoder that
   uses `trd` to measure each pulse and classifies it as valid, marginal or bad. It shows the
   main criterion directly and is useful to anyone debugging a bus.
6. Ask someone outside the project to write a protocol from `docs/isa.md` and the register
   map alone, and publish their program, trace and the questions they had to ask.
7. ~~One measured waveform on the README's first screen.~~ Done: `docs/img/i2c_fast_mode.svg`.
8. ~~**The engine in Hardcaml**~~ **Done (December 9)**: `hardcaml/`, proved equal to the
   Verilog engine by `formal/equiv.sh`, in CI. Original plan: Write `lyre_engine` in Hardcaml (`hardcaml/`), generate its Verilog, and prove with
   Yosys and Z3 that it matches `src/lyre_engine.v` on every clock: every register of the
   engine is visible on its ports, so "all outputs equal" is an inductive invariant and the
   proof holds forever, not just for a bounded number of clocks. The chip keeps the verified
   Verilog; the write-up gains Hardcaml code that is proved to be the same circuit. About 3-5
   days, most of it learning OCaml; Safal must be able to explain every line.
9. **Lyrebird on an FPGA** (Tang Nano 20K) talking to real UART, I2C and SPI parts. The last
   Jane Street hardware challenge singled out entries with results on real hardware. The
   build is ready (`fpga/`, bitstream from CI, timing met at 27 MHz); what is left needs the
   board: flash it, wire a Pico, run the demos in `fpga/README.md`, record what works.

### Week 3 (Dec 17 - 23): stretch goals, then freeze

1. USB low-speed device (a HID keyboard is the classic demo): NRZI and bit stuffing in
   firmware, CRC with `lfsr`, clock recovery by re-phasing on every edge, differential pair
   with the pin-invert bit.
2. 10BASE-T transmit of one UDP packet. Manchester is done (`fw/manchester_tx.s`), but it
   needs PERIOD >= 5 between bytes and 10 Mbit/s at 40 MHz needs PERIOD = 1. At PERIOD = 1
   every half bit has room for one free instruction, so the loop must fetch and complement
   the next byte while the current one is going out, instead of between bytes. The CRC-32
   is another `lfsr` loop, and probably needs a second engine (flags hand data over).
3. More firmware proofs in `formal/` (UART RX, SPI).
4. **December 23: tag `rtl-freeze`.** After this tag `src/` does not change except for bugs.

### Week 4 (Dec 24 - 30): the freeze pays off

Add protocols touching only `fw/` and `test/`: JTAG, SWD, CAN, Manchester/IR, anything a
friend asks for. Each needs a test against an independent model. Then add the table
"protocols written after the RTL was frozen" to the write-up. Also write two or three
fault-injection programs (a UART frame with a bad stop bit, an I2C NAK on demand, a short
clock pulse): the competition page says the chip is for hardware debugging and reverse
engineering, and deliberately wrong waveforms are something a fixed peripheral cannot do.

### Week 5 (Dec 31 - Jan 6): write-up and demo

Architecture and ISA documentation, verification write-up, AI usage, limits. One diagram per
idea. A short video (optional but worth it): waveforms of four protocols at once, the LATE
flag catching a deliberately too-fast program, a protocol added in five minutes.

### Week 6 (Jan 7 - 13): polish, buffer

Final hardening of the frozen RTL, precheck clean, README, repository public, a friend follows
the README on a clean machine. Submit by January 15.

## The freeze

The single most convincing evidence for "can be reprogrammed for protocols it was not designed
for" is a repository where `git log rtl-freeze..HEAD -- src/` is empty and
`git log rtl-freeze..HEAD -- fw/` is long. Plan for it from the start.

## Risks

| Risk | What to do |
|---|---|
| GDS or precheck fails late | Run the flow in week 1 and on every push. Never leave it for the end. |
| Timing does not close | It did not, at first: 16 ns failed at the slow corner, and a prefetch stage that fixed the logic depth could not be routed. Target now 30 ns. Room to win back speed in week 2: an SRAM or latch memory with shorter wires. Check the slack in every run. |
| Scope creep | The freeze date. Features that are not in by December 23 are not in. |
| USB firmware does not fit | Decide the memory size in week 2. |
| A bug the tests do not see | Mutation testing: every new feature gets mutants; a surviving mutant is a missing test. |
| You cannot explain the design | Week 1, item 5. Rewrite the documentation in your own words as you learn it. |

## AI usage

The rules allow AI tools and require that the write-up describes how they were used. Say it
plainly: the first version of the RTL, golden model, tests and documents in this repository
was generated with an AI assistant (Claude) on December 3, 2026, and list what you and your
team changed afterwards. Then show why the result can be trusted anyway: the RTL is never
taken on faith, it is checked clock by clock against an independent model, by mutation
testing and by proof. Jane Street's page lists "AI-assisted verification" among the things
they are excited to see, so a careful account of this is a strength of the entry. Hiding it
would break the rules and, if noticed, sink the entry.

## Submission checklist

- [ ] Started from the Tiny Tapeout IHP Verilog template, main branch
- [ ] `info.yaml`: tiles `8x4`, top module, source files, pinout
- [ ] GDS action and precheck pass; gate-level test passes
- [ ] RTL and tests in the repository, tests run with one command
- [ ] Architecture and instruction set documentation
- [ ] Assembler and example programs
- [ ] Verification write-up
- [ ] AI usage described
- [ ] External hardware (pull-ups, transceivers, Pmods) documented
- [ ] Repository public; submission form sent before the deadline
