# Roadmap

Deadline: January 18, 2027, 11:59 pm AoE. State on December 10, 2026: the hardware is frozen at
tag `rtl-freeze` and signed off by layout run 7; everything below is what is still wrong or
missing. Identifiers refer to the review findings summarised in `docs/verification.md`.

## 1. No hardware change needed

In the order they matter.

1. **Run it on a board.** Tang Nano 20K with a Pico as host (`fpga/README.md`), a logic
   analyser on the pins, and captures of UART, SPI, I2C and WS2812 decoded by sigrok. Until
   then every result is simulation.
2. **Firmware fixes already validated on the model** by the protocol reviewer:
   P-01 I2C target reacts to START and STOP while transmitting (55 words);
   P-02 UART receiver measures the start bit and samples mid-bit;
   P-03 UART receiver drops a byte on overrun instead of delivering a wrong one;
   P-06 SPI controller samples MISO a clock later. Each needs its RTL test.
3. **Receivers against real senders**: device models with rate error, jitter and slow edges;
   publish the tolerance per protocol and clocks per bit (V7, V11, P-15).
4. **Move `after_freeze/` to the RTL suite**, then ask a person from outside to write one
   protocol from the documents and record how long it took.
5. **Timing checks**: make the assembler report programs it cannot judge (no `@`, or
   re-phased at every bit) instead of printing a period (FX-1, J7).
6. **Proofs**: a promptness property and an independent chain definition in a wrapper under
   `formal/`, covers for every antecedent, two frames in the UART proof (V1, V6).
7. **Tests**: directed tests for the seven surviving engine and FIFO mutants, value-sensitive
   coverage bins, a seed matrix, a reset test with the clock stopped (V5, V8, V10).
8. **CI**: formal proofs and lint as jobs, with logs kept.
9. **Host port specification**: frame timing diagram with minimum times (R4, R5).
10. **A final layout run on the final commit**, so the submitted revision itself carries the
    GDS, precheck and gate-level results.

## 2. Needs a hardware change and a new layout run

Run 7 stays as the fallback; none of this goes to `main` unless a run passes.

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
