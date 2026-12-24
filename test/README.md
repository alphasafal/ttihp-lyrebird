# Tests

The entry points. See `docs/verification.md` for what each layer is for.

```sh
# from the repository root
python3 test/test_model.py       # 44 firmware tests on the golden model against device models (Python only, 8 minutes)
python3 test/test_model.py usb   # only the tests whose name has all the words given
python3 test/judge.py            # the sigrok project's decoders read nine programs' pins (needs sigrok-cli, 25 s)
python3 test/test_quickstart.py  # the code blocks of fpga/README.md and docs/bringup.md, host driver against the model
python3 test/break_fw.py         # 50 broken versions of the USB, CAN, JTAG and SWD programs: each has to fail a test (10 minutes)
python3 blind_trial/check.py     # six protocols written by participants who had not seen the chip, as handed in (7 minutes; --quick: 2)
python3 examples/first.py        # the two walk-throughs of docs/first-protocol.md
python3 examples/second.py
(cd test && make -B)             # the same firmware on the RTL, golden model in lock-step (needs iverilog, cocotb)
python3 test/mutate.py           # mutation testing: plant bugs in the RTL, the suite must fail (about 2 hours)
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
| `test_host_port` | ID, register and memory read-back for all four engines, also while they run |
| `test_host_port_corner_cases` | a single step falling due during a memory read-back, also on the exact clock of the access and the clock after (the step is seen on a pin, and the timer shows that it was one engine clock); FIFO reads abandoned part-way |
| `test_uart` | TX and RX at 115200 baud and at clk/16, exact bit timing, framing error, back-to-back frames, a sender 2% off frequency, overrun |
| `test_spi` | SPI controller, modes 0-3, against an SPI peripheral model |
| `test_i2c` | write, repeated start, read, NAK, clock stretching, absent device; every interval on the wires within the Fast-mode minimums at 40 MHz |
| `test_all_protocols_at_once` | UART TX + UART RX + SPI + I2C on four engines concurrently |
| `test_four_more_protocols` | WS2812 + 1-Wire + SPI target + PS/2 on four engines concurrently; SPI target MISO stable while SCK is high |
| `test_i2c_target` | the chip as an I2C peripheral for an independent controller model; NAK when its FIFO is full, and recovery; STOP and repeated START while it transmits |
| `test_manchester_clock_recovery` | Manchester out, and in from a transmitter 7% off frequency |
| `test_deadline_monitor_and_debug` | LATE flag against the assembler's bound; single step, also through loads and stores; halt |
| `test_pin_turnaround` | one bidirectional pin driven, released and driven again |
| `test_host_races` | host and engines touching FIFOs, flags and PERIOD on the same clock; a host write into a full FIFO on the clock the engine takes a byte out |
| `test_memory_calls_and_pages` | loads and stores, tables, call and return, a computed jump, both pages, broadcast loads, host reads while the engine runs, and what a host access costs the engine, measured |
| `test_fractional_period` | the average period and every single period with a fraction; the longest period, which no fraction may lengthen |
| `test_fifo_depth_and_overflow` | 16 bytes each way, the two overflow bits and how they are cleared, also on the clock a byte is dropped |
| `test_engine_to_engine_bytes` | `take` round the ring of engines; a slow stage; the host and the next engine reading the same FIFO, with the engine's request moved over every clock of the host's read: each byte goes to exactly one of them |
| `test_ethernet_transmit` | `fw/eth_tx.s`: frames and link pulses checked by a 10BASE-T receiver model |
| `test_usb_device` | `fw/usb_*.s`: a low-speed USB host model enumerates the chip and polls key reports; a lost ACK, another device's transaction on the same hub, GET_CONFIGURATION |
| `test_swd` | `fw/swd.s`: the chip as a debugger on a Serial Wire Debug target model |
| `test_jtag` | `fw/jtag.s`: the chip as a JTAG host on a TAP model that checks setup and hold of TMS and TDI |
| `test_can_receiver` | `fw/can_rx.s` on three engines: frames from a CAN node model are acknowledged in their slot and handed to the host; a wrong CRC and six equal bits are not |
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
and the device models check behaviour at the pins. The memories are IHP's simulation model of
the SRAM macro (`sram_model/`) in both cases; its contents are unknown until written.

## Waveforms

`make` writes `tb.fst`; open it with `gtkwave tb.fst` or `surfer tb.fst`.
