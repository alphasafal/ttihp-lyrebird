# Protocols written after the hardware freeze (first version)

These programs were written for the first version of the hardware (128 words shared by the
four engines, 4-byte FIFOs, a 33 MHz clock; the `v1` branch). They are kept as they were:
the present engine runs them unchanged, and CI still does. What "did not fit" at the end of
this page is what the second version was built to remove; `fw/usb_*.s` and `fw/eth_tx.s` are
the result.

The first version was frozen at commit `0b7dd66` (the revision layout runs 7 and 8 signed off). Everything here was written afterwards, as firmware only, by a reviewer who
was given the documents and the tools but no help from the authors (who the reviewers are:
`docs/verification.md`, "AI usage"). It is evidence for one
question: how far does the chip stretch to protocols it was not designed around?

The protocol checks run on the golden model (`tools/lyre/sim.py`): `python3 after_freeze/check.py`
runs every script, requires the nominal results and writes `results.txt`; CI runs it. On the
RTL, `test_after_freeze_programs_lockstep` runs each program with random pins and FIFO
traffic and compares the RTL with the model on every clock (about 118,000 clocks). None of
it has run on hardware.

| Program | Words | Engines | What it does | Measured limit |
|---|---|---|---|---|
| `usb_tx.s` | 58 | 1 | low-speed USB transmit: NRZI, bit stuffing, SE0 end of packet | exact at 22 clocks per bit, works down to 19 |
| `usb_rx.s` | 96 | 3 | low-speed USB receive: clock recovery, unstuffing, CRC16 check and ACK generated on the chip | ACK after 3.18 bit times; tolerates 1.5% rate error with jitter |
| `can_tx.s` | 75 | 1 | CAN frame transmit with stuffing, CRC-15 and arbitration | clean to 550 kbit/s; late at 1 Mbit/s |
| `lin_slave.s` | 49 | 1 | LIN break detection and automatic baud rate | |
| `dht22.s` | 52 | 1 | DHT22 sensor read with pulse-width decoding | |
| `jtag.s` | 11 | 1 | JTAG shift | TCK at clk/6; clk/4 fails on TDO |
| `i2s_tx.s` | 13 | 1 | I2S transmit | |
| `par8080.s` | 33 | 3 | 8-bit parallel bus write (8080 style) | needs three engines for eight data pins |
| `manch_fast.s` | 37 | 1 | Manchester at 8.25 Mbit/s | three bytes, then the FIFO is empty |
| `two_line_rx_ff0f270.s` | 8 | 1 | two-line pulse receiver (an earlier review's version) | fails if edges are 4 clocks apart |

What did not fit, and why: receive plus transmit for USB is 154 words against 128; packets
longer than the 4-byte FIFOs need a host that keeps exact pace; 10BASE-T needs 20 MHz edges
and a 32-bit CRC. Details in `docs/ROADMAP.md`.

Run a test from this directory, for example `python3 test_usb_rx.py`. The longest takes about
a minute and a half.
