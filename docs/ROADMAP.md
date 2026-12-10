# Roadmap

Deadline: January 18, 2027, 11:59 pm AoE. State on December 10, 2026: the hardware is frozen at
commit `0b7dd66` and signed off by layout runs 7 and 8; everything below is what is still wrong or
missing. Identifiers refer to the review findings summarised in `docs/verification.md`.

## 1. No hardware change needed

In the order they matter.

1. **Run it on a board.** Tang Nano 20K with a Pico as host (`fpga/README.md`), a logic
   analyser on the pins, and captures of UART, SPI, I2C and WS2812 decoded by sigrok. Until
   then every result is simulation.
2. **A person from outside writes one protocol** from the documents, and the time it took is
   recorded. `after_freeze/` was written by a reviewer of the kind described under "AI usage".
3. **Receivers against real senders**: rate error and jitter for the SPI target, I2C target,
   PS/2 and 1-Wire, as now done for the UART; a tolerance table per protocol (V11, P-15).
4. **Protocol-level tests of `after_freeze/` on the RTL** (today: protocol checks on the
   model, lock-step on the RTL), starting with low-speed USB.
5. **Firmware**: I2C controller bus-stuck detection and a stretch timeout (P-07); PS/2
   resynchronisation and host-to-device direction (P-05); 1-Wire search (P-11).
6. **Coverage**: value-sensitive bins, branch conditions per source, host-side bins; drop
   the duplicate shift encodings (V8).
7. **Host port**: frames from a host that is not synchronous to the chip clock, at SCK rates
   up to the limit (R5).
8. **A layout run on the commit that is submitted**, if anything the gate-level test uses
   changes after run 8 (commit `f0679d9`).

## 2. Needs a hardware change and a new layout run

Runs 7 and 8 stay as the fallback; none of this goes to `main` unless a run passes.

| Change | Why | Risk |
|---|---|---|
| Program memory as latches, clock-gated words or an SRAM macro, 512 words or more | 128 words is the main limit on what can be loaded (a USB device needs more than 150); the flip-flop memory is 60% of the logic and sets the clock | large; new verification of the memory |
| FIFOs of 16 bytes or a small data memory | packets longer than 4 bytes without a host that keeps exact pace (FX-2) | medium |
| Overflow and underrun flags on the FIFOs | silent data loss today (R2, FX-7) | small |
| Call and return, shift through C, a 32-bit or left-shifting CRC step | code size; CRC-32 (FX-4) | medium |
| Fractional PERIOD | exact baud rates (2 Mbaud is 3% off today) | small |
| Design-specific timing constraints with a smaller hold uncertainty | removes most of 3,600 delay cells (PD-3) | none to the logic; needs a run |
| Reset values for unwritten program words | defined behaviour on the chip (R7) | small |

## 3. Limits that will stay

Four pins each way per engine; inputs through a two-clock synchroniser; 10BASE-T; a full USB
device with the present memory.
