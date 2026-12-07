![](../../workflows/gds/badge.svg) ![](../../workflows/docs/badge.svg) ![](../../workflows/test/badge.svg)

# Lyrebird: a time-triggered protocol emulator

An entry for the [Jane Street Protocol Emulator ASIC Competition](https://blog.janestreet.com/protocol-emulator-asic-competition/),
built on the Tiny Tapeout IHP template (IHP 130 nm CMOS5L, 8x4 tiles).

A lyrebird imitates any sound it hears. This chip imitates any wire protocol it is given:
four small processors read pins, write pins and keep time, so UART, SPI, I2C and whatever
comes next are short programs, loaded after fabrication.

**The idea.** Any instruction can be pinned to the engine's bit clock with `@`. Pinned
instructions run exactly one bit period apart; the code between them is free to branch and
compute without moving an edge. Receivers re-phase the same clock from an input edge with one
instruction. Whether a program can keep up is checked three ways that agree: by the assembler
(static bound), by a LATE flag in the chip, and by a proof that holds for every program.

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

That is a complete UART transmitter. On the golden model it is bit-exact from 200,000 clocks
per bit down to 2; on the RTL it is tested at 115200 baud and at clk/16.

## Status (December 4, 2026)

**The chip passes the Tiny Tapeout layout flow**: placed and routed on 8x4 tiles, timing met
at every corner for 33 MHz, DRC and LVS clean, Tiny Tapeout precheck passed, gate-level test
passing on the real netlist.
Getting there took three layout runs; see `docs/verification.md`, "Layout runs".
**Not yet on hardware.** See `docs/PLAN.md` for what is left.

| | |
|---|---|
| Engines | 4, running concurrently, 128 shared program words |
| Protocols so far | 10 protocols in 14 programs, all firmware for the same chip; see the table below |
| Four at once | UART TX + UART RX + SPI + I2C in 85 of 128 words; WS2812 + 1-Wire + SPI target + PS/2 in 81 |
| Tests | 12 RTL tests and 16 model tests pass; RTL and golden model compared on every clock (about 720,000 per run); 171/171 coverage bins; 35 of 36 planted bugs caught and the other one has no observable effect; timing guarantee proved for all programs |
| Size | 17,258 cells, 3,272 flip-flops, 0.41 mm2 of cells (Yosys estimate) = 33% of the 8x4 tile; 42% utilisation after layout (first run) |
| Speed | 33 MHz signed off at the slow corner (1.08 V, 125 C); the first layout run met 62.5 MHz at the typical corner (1.2 V, 25 C) |

## Protocols

Every one of these is a program for the same four engines; none needed a hardware change.
Each is tested against an independent model of the device on the other end of the wire.

| Program | Role | Words | Tested |
|---|---|---|---|
| `fw/uart_tx.s` | UART transmitter, 8N1 | 8 | every bit exact to the clock, from 200,000 clocks per bit (165 baud at 33 MHz) to 2 (clk/2) |
| `fw/uart_rx.s` | UART receiver, 8N1 | 9 | start-bit re-phasing, framing errors dropped |
| `fw/spi_cpha0.s`, `fw/spi_cpha1.s` | SPI controller, modes 0-3 | 13, 12 | SCK up to clk/4 (writes), clk/6 (reads) |
| `fw/spi_target.s` | SPI target (peripheral), mode 0 | 16 | SCK half period down to 8 clocks |
| `fw/i2c_ctrl.s` | I2C controller | 55 | 100 and 400 kHz, repeated start, NAK, clock stretching |
| `fw/i2c_target.s` | I2C target (peripheral), 7-bit address | 48 | ignores other addresses; repeated start; to 400 kHz at 33 MHz |
| `fw/onewire.s` | 1-Wire controller | 34 | reset/presence, write and read slots, empty bus |
| `fw/ws2812.s` | WS2812 / NeoPixel LED driver | 8 | pulse widths decoded, every bit exactly 3 ticks |
| `fw/ps2_rx.s` | PS/2 keyboard/mouse receiver | 23 | parity and framing errors dropped |
| `fw/manchester_tx.s` | Manchester (IEEE 802.3) transmitter | 10 | every edge on the half-bit grid |
| `fw/manchester_rx.s` | Manchester receiver with clock recovery in firmware | 34 | transmitter clock 10% fast to 30% slow |
| `fw/crc16.s` | CRC-16/USB with the `lfsr` instruction | 17 | check value 0xB4C8 |
| `fw/turnaround.s` | bidirectional pin drive / release | 17 | read-back after each change |

## Try it

```sh
pip install -r test/requirements.txt          # cocotb, pytest
sudo apt-get install iverilog                 # RTL simulator

python3 test/test_model.py                    # firmware on the golden model, under a minute
cd test && make -B && cd ..                   # RTL in lock-step with the golden model, ~2 min
python3 test/mutate.py                        # mutation testing, ~25 min
sh formal/run.sh                              # proofs (needs yosys, yosys-smtbmc, z3), ~20 min
python3 tools/lyre-as fw/i2c_ctrl.s           # assemble: listing and deadline report
sh syn/run.sh <sg13cmos5l typ .lib> 7 4       # area estimate (needs yosys and the IHP PDK)
```

## Where things are

| Path | What |
|---|---|
| `docs/architecture.md` | the design, the host port, the register map, known limits |
| `docs/isa.md` | instruction set and assembler reference |
| `docs/verification.md` | how it is verified, results, what is not verified, AI usage |
| `docs/PLAN.md` | the plan to the January 18 deadline |
| `src/` | RTL (about 650 lines of Verilog) |
| `tools/lyre/` | assembler with deadline analysis, golden model, device models |
| `fw/` | protocol firmware |
| `test/` | cocotb tests, model-only tests, mutation testing |
| `formal/` | proofs |
| `host/lyrebird.py` | MicroPython driver for the Tiny Tapeout demo board (not yet tried on hardware) |
| `syn/` | synthesis script for the area estimate |

## Pins

| Pin | Use |
|---|---|
| `ui[0]`, `ui[1]`, `ui[2]`, `uo[3]` | host port: CSn, SCK, MOSI, MISO (SPI mode 0) |
| `ui[3]`-`ui[7]` | inputs, any engine |
| `uo[0]`-`uo[2]`, `uo[4]`-`uo[7]` | outputs, any engine |
| `uio[0]`-`uio[7]` | bidirectional, any engine; push-pull or open-drain |

By convention the examples use the Tiny Tapeout pinouts: UART RX on `ui[3]`, TX on `uo[4]`;
SPI on `uio[0..3]` (CS, MOSI, MISO, SCK); I2C on `uio[6]` (SCL) and `uio[7]` (SDA).

## What is Tiny Tapeout?

Tiny Tapeout is an educational project that makes it easier and cheaper to get digital and
analog designs manufactured on a real chip. To learn more, visit https://tinytapeout.com.

## License

Apache-2.0, see `LICENSE`.
