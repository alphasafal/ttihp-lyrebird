# Tests

Three entry points. See `docs/verification.md` for what each layer is for.

```sh
# from the repository root
python3 test/test_model.py       # firmware on the golden model against device models (Python only)
python3 test/test_quickstart.py  # the code blocks of fpga/README.md, host driver against the model
(cd test && make -B)             # the same firmware on the RTL, golden model in lock-step (needs iverilog, cocotb)
python3 test/mutate.py           # mutation testing: plant bugs in the RTL, the suite must fail (about 30 minutes)
```

Useful variations:

```sh
# in test/
COCOTB_TEST_FILTER=test_i2c make -B          # one test
LYRE_SEED=7 LYRE_ROUNDS=20 COCOTB_TEST_FILTER=test_random make -B   # another seed, longer
```

`test.py` in short:

| Test | Checks |
|---|---|
| `test_host_port` | ID, register and program-memory read-back, read-back while engine 0 runs |
| `test_host_port_corner_cases` | a single step falling due during a program read-back; FIFO reads abandoned part-way |
| `test_uart` | TX and RX at 115200 baud and at clk/16, exact bit timing, framing error, back-to-back frames, a sender 2% off frequency, overrun |
| `test_spi` | SPI controller, modes 0-3, against an SPI peripheral model |
| `test_i2c` | write, repeated start, read, NAK, clock stretching, absent device; every interval on the wires within the Fast-mode minimums |
| `test_all_protocols_at_once` | UART TX + UART RX + SPI + I2C on four engines concurrently |
| `test_four_more_protocols` | WS2812 + 1-Wire + SPI target + PS/2 on four engines concurrently; SPI target MISO stable while SCK is high |
| `test_i2c_target` | the chip as an I2C peripheral for an independent controller model; NAK when its FIFO is full, and recovery; STOP and repeated START while it transmits |
| `test_manchester_clock_recovery` | Manchester out, and in from a transmitter 7% off frequency |
| `test_deadline_monitor_and_debug` | LATE flag against the assembler's bound; single step; halt |
| `test_pin_turnaround` | one bidirectional pin driven, released and driven again |
| `test_host_races` | host and engines touching FIFOs, flags and PERIOD on the same clock |
| `test_two_line_receiver` | a two-line pulse receiver (`fw/two_line_rx.s`), written after the hardware freeze |
| `test_corner_values_and_collisions` | compare operands, host and engine on the same clock (LATE, halt, a full FIFO), a step requested in reset: each once hid a planted bug |
| `test_reset_without_clock` | reset reaches the pins with the clock stopped |
| `test_after_freeze_programs_lockstep` | every program of `after_freeze/` on the RTL with random pins and FIFO traffic |
| `test_host_frame_timing` | host frames at the documented minimum chip-select and SCK times |
| `test_fifo_read_burst` | several FIFO words in one read frame, including past empty |
| `test_readback_all` | every readable register against the golden model |
| `test_miso_is_reserved` | the pin map cannot take the host port's MISO |
| `test_random_programs_lockstep` | random programs, RTL against golden model, functional coverage |

In every test the golden model runs beside the RTL and all engine state, the flags and the
output pins (except the host port's MISO) are compared after every clock.

## Gate level

The `gl_test` GitHub action copies the hardened netlist to `gate_level_netlist.v` and runs
`make -B GATES=yes`. Internals are not visible there, so lock-step is skipped automatically
and the device models check behaviour at the pins.

## Waveforms

`make` writes `tb.fst`; open it with `gtkwave tb.fst` or `surfer tb.fst`.
