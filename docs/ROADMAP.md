# Roadmap

Deadline: January 18, 2027, 11:59 pm AoE. State on December 24, 2026: the second version of
the hardware (a memory per engine), with the three corrections the review of that day led
to, is signed off by layout run 16; the first version, signed off by layout runs 7 and 8,
is kept on the `v1` branch. What the reviews found and what became of each finding is in
`docs/verification.md`, "Reviews". Everything below is what is still wrong or missing.

## 1. No hardware change needed

In the order they matter.

1. **Run it on a board.** Tang Nano 20K with a Pico as host (`fpga/README.md`), a logic
   analyser on the pins, and captures of UART, SPI, I2C and WS2812 decoded by sigrok, as
   `test/judge.py` already does with the simulated pins. Then the USB device against a real
   host: it needs the FPGA's PLL at 40 MHz (the firmware counts 26.67 clocks per bit), a
   1.5 kOhm pull-up on D- and 3.3 V signalling. Until then every result is simulation, and
   the strongest other entries are past this point.
2. **A person from outside writes one protocol** from `docs/first-protocol.md`, and the time
   it took and what confused them is recorded. Agents have done it (`blind_trial/`: six
   protocols, four right at the first run); a person has not, and a person will stumble in
   other places.
3. **The slow edges at the memories' inputs** (`docs/verification.md`, "Layout runs"): 33
   data inputs, two address inputs and one write enable get edges slower than the macro's
   tables go, because unit-strength gates drive them. The hold and setup checks there have
   several times the room that could be at stake, so nothing is known to be wrong; what is
   left is to make the flow buffer those nets, which needs a layout run.
4. **Timing at the pins**: constraints of this design's own for inputs and outputs (the
   flow's generic ones are used), the skew between two pins of one engine (the USB pair),
   and the host port at SCK rates near the limit with a host that is not synchronous to the
   chip clock.
5. **Protocols**: one CAN node out of the two halves that exist (the receiver of
   `fw/can_rx.s` acknowledges; the transmitter with arbitration is a first-version program
   in `after_freeze/`; neither sends error frames) and a limit on how far the receiver's bit
   clock may jump; SWD target selection and the wake-up from dormant, for multidrop targets
   such as the RP2040; USB suspend and the endpoint's halt feature; PS/2 host-to-device and
   resynchronisation after a cut frame; 1-Wire search; Ethernet frames longer than one
   engine's memory.
6. **Receivers against real senders**: rate error and jitter for the SPI target, I2C target,
   PS/2 and 1-Wire, as now done for the UART, USB and CAN; a tolerance table per protocol.
7. **The assembler**: loop counts, so that a short delay loop before a pinned instruction
   no longer means "cannot bound"; the deadline check per section of a program that changes its PERIOD
   (`fw/eth_tx.s`); constants that are instruction counts (`fw/can_rx.s`) derived instead
   of written by hand.
8. **Proofs**: the unit around the engine (registers, FIFOs, flags) and the rest of the host
   port, which today rest on lock-step, coverage and planted errors.
9. **Coverage**: value-sensitive bins, branch conditions per source, memory addresses,
   host-side bins; drop the duplicate shift encodings.
10. **A layout run on the commit that is submitted**, if anything under `src/` or anything
    the gate-level test uses changes.

## 2. Would need a hardware change and a new layout run

None of this is planned before the deadline.

| Change | Why | Risk |
|---|---|---|
| A faster clock (60 MHz or more) | a 10BASE-T receiver needs more than four clocks per bit to tell the edges apart | the clock is set by the memory's access time plus the decode; it would take a pipeline stage |
| A return stack | subroutines that call subroutines | small |
| A second memory port, or a host buffer | host accesses that do not take clocks from the engine | medium; the macro has one port |
| Design-specific timing constraints with a smaller hold uncertainty | fewer hold buffers | none to the logic; needs a run |
| An interrupt or ready pin to the host | the host polls today | small |
| A flag for an input edge nobody waited for | a receiver that is too slow for its input fails silently today; the assembler's figure is the only warning | small; one flip-flop per input and engine |

## 3. Limits that will stay

Four pins each way per engine; inputs through a two-clock synchroniser; 512 words per
engine; one byte per 128 clocks over the host port.
