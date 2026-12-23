# Roadmap

Deadline: January 18, 2027, 11:59 pm AoE. State on December 23, 2026: the second version of
the hardware (a memory per engine) is on `main`; the first version, signed off by layout runs
7 and 8, is kept on the `v1` branch. What the layout runs of the second version showed is in
`docs/verification.md`, "Layout runs". Everything below is what is still wrong or missing.

## 1. No hardware change needed

In the order they matter.

1. **An independent review of the second version.** The first version had three rounds and
   each found real problems. The new engine, the USB device, the Ethernet transmitter, the
   SWD host and their models have been checked only by their author.
2. **Run it on a board.** Tang Nano 20K with a Pico as host (`fpga/README.md`), a logic
   analyser on the pins, and captures of UART, SPI, I2C and WS2812 decoded by sigrok. Then
   the USB device against a real host: it needs the FPGA's PLL at 40 MHz (the firmware
   counts 26.67 clocks per bit), a 1.5 kOhm pull-up on D- and 3.3 V signalling. Until then
   every result is simulation.
3. **A person from outside writes one protocol** from the documents, and the time it took is
   recorded. `after_freeze/` was written by a reviewer of the kind described under "AI
   usage" in `docs/verification.md`.
4. **Protocols**: one CAN node out of the two halves that exist (the receiver of
   `fw/can_rx.s` acknowledges; the transmitter with arbitration is a first-version program
   in `after_freeze/`; together the receiver would acknowledge the chip's own frames, and
   neither sends error frames); PS/2 host-to-device; 1-Wire search; Ethernet frames longer
   than one engine's memory, with a second engine's memory behind the first.
5. **Receivers against real senders**: rate error and jitter for the SPI target, I2C target,
   PS/2 and 1-Wire, as now done for the UART, USB and CAN; a tolerance table per protocol.
6. **Firmware**: I2C controller bus-stuck detection and a stretch timeout; PS/2
   resynchronisation; USB suspend.
7. **The assembler's deadline check per section** of a program that changes its PERIOD
   (`fw/eth_tx.s`), instead of one bound for the whole program.
8. **Coverage**: value-sensitive bins, branch conditions per source, memory addresses,
   host-side bins; drop the duplicate shift encodings.
9. **Host port**: frames from a host that is not synchronous to the chip clock, at SCK
   rates up to the limit.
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

## 3. Limits that will stay

Four pins each way per engine; inputs through a two-clock synchroniser; 512 words per
engine; one byte per 128 clocks over the host port.
