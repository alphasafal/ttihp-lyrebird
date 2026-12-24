# Trial report: DMX512 transmitter and Modbus RTU server

Files: `dmx_tx.s`, `run_dmx512.py`, `modbus.s`, `run_modbus.py`, `judge.py` (shared by the two
scripts: calls sigrok-cli), `stress_modbus.py` (an extra test, not judged by sigrok).

Before starting, the writer (an AI agent) had seen the project's name and that it is a
competition entry, but nothing technical about the chip.

## 1. Results

### Task 1, DMX512: done, with two reservations about the decoder

`run_dmx512.py` prints PASS and exits 0 (about 75 s). 40 words on one engine, real timing.

* **512 slots, one uncut recording, one pass of `dmx512`:** break 176.00 us, MAB 16.00 us,
  start code 0 and all 512 values, for two consecutive packets, no errors. The second packet
  differs in exactly the two slots the host changed during the first: 1 (11 to 200) and 300
  (66 to 99). So the program does send the full 512.
* **24 slots:** the same for slots 3 and 20; break to break 1362.62 us (minimum 1204).
  **Reservation 1: this needs two passes of the decoder.** The installed `dmx512` looks for a
  new break only after channel 512. On a shorter universe it reads the next break as more
  channels, whatever the pause (tried on hand-made waveforms up to 600 bits). The script runs
  it on the whole recording, then on the same recording from the end of the last slot, at the
  sample the decoder reported. In one pass, sigrok's `uart` decoder reads all the bytes of
  both packets.
* **Reservation 2: the waveform was adjusted to the decoder.** The first version sent slots
  with exactly two stop bits and nothing between them. sigrok's `uart` read that correctly;
  `dmx512` lost its place after the start code. The program now leaves half a bit (2 us) of
  mark after each slot. That is legal, but costs about 4% of the packet rate.

Done by the host: loading, the slot values, `count` and `gap`. Everything on the wire is the
chip's. Two slots share a memory word, so changing one is a read and a write by the host.
Not covered: alternate start codes, RDM, the RS-485 driver. `gap` is not worked out by the
program: below 21 slots the host must raise it to keep 1204 us (formula in the source). The
timing minimums come from secondary sources (Wikipedia, TeensyDMX notes), not from E1.11.

### Task 2, Modbus RTU server: done

`run_modbus.py` prints PASS and exits 0 (about 70 s). One engine, 240 words up to the end of
the registers. Real timing: 347 clocks a bit, 1.75 ms of silence ends a frame.

| Request | What the `modbus` decoder showed for the server |
|---|---|
| read 3 registers; all 16 (host reading them meanwhile); register 4 after the host wrote 0xBEEF; register 15 | the values, `CRC correct` |
| register 16; registers 15 and 16 | `Error 2: Illegal Data Address`, `CRC correct` |
| function 6; function 16 | `Error 1: Illegal Function`, `CRC correct` |
| wrong CRC (decoder: `CRC should be 166 155`); address 0x12 | nothing |

Every other request shows `CRC correct`. The chip computes and checks the CRC, times the
silences and builds the answers. The script plays the client and its CRC, and compares the
decoder's output with what was due.

Choices the task did not ask for:

* **Exception 3** answers a count of 0 or above 125, as the Modbus specification has it, and
  a function 3 request of the wrong length. A strict reading of the task ("registers that do
  not exist gets exception 2") would want 2 for a count above 125.
* A silence of 750 us to 1.75 ms inside a frame discards it.

`stress_modbus.py` compares the server with one written in Python: random requests, flipped
bits, bad stop bits, spikes, silences inside a frame, sender exact, 2% slow and 2% fast.
180 frames at 120 clocks a bit and 60 at 347: none wrong. **At 40 clocks a bit (1 Mbaud) the
2% fast, back-to-back sender breaks it**: 36 of the 180 checks were wrong, all with that
sender. The likely cause is that the work after a stop bit no longer fits in what is left of
it. This does not affect 115,200 baud.

Not covered: frames over 256 bytes are not rejected (with a right CRC they get an exception);
several registers in one answer are not a snapshot (each value is whole, but the host may
write between two); no RS-485 driver-enable; requests sent while the server answers are lost.

**19,200 baud, 8E1** (not written or tried): `PERIOD` 2082 with `FRAC` 85; `t15` 35417 and
`t35` 45833 clocks (1.5 and 3.5 characters of 11 bits; both fit the 16-bit timer). The
receiver needs one more pinned sample and a parity check, the sender one more pinned bit.
There is no parity instruction and all four registers are busy, so parity has to be computed
from the byte between two ticks. There is ample time and memory for that.

## 2. Effort

**Task 1: three versions of the program.** The first assembled at once and was right on the
wire according to sigrok's `uart`, but `dmx512` could not read it. The third gave the first
correct packet from `dmx512`.

| Mistake | Believed | True | Documents |
|---|---|---|---|
| zero mark between slots | the decoder accepts back-to-back slots | it needs some mark | not about the chip; sigrok's bug 1442 describes similar trouble |
| `@ nop`, `thalf`, `ret` to add half a bit | `thalf` adds half a period to the running one | it replaces it, so the second stop bit became half a bit; one more `@ nop` was needed | `docs/isa.md`, Instructions, says it (`T = PERIOD / 2`); I missed it |
| one pass over 24-slot packets | the decoder finds every break | only after channel 512 | not about the chip |

**Task 2: two versions.** The first did not assemble. The second answered correctly in its
first simulation and was not changed afterwards.

| Mistake | Believed | True | Documents |
|---|---|---|---|
| a label called `except` | any word is a label | Python's keywords are refused | they say nothing (`docs/isa.md`, Assembler syntax) |
| a sigrok-cli option that prints the annotation class | it exists | not in 0.7.2; cost two failed bench runs | not about the chip |
| first stress run at 40 clocks a bit | the program would keep up | not with a 2% fast sender (section 1) | they warn (`docs/isa.md`, Easy to get wrong), and the assembler said it could give no bound here |

Both scripts were also run once with a broken program (Modbus: CRC check removed; DMX: break
of 80 us) and exited with 1. The DMX one stopped with a Python error instead of printing
`FAIL`; `judge.py` now prints `FAIL` in that case.

## 3. Reading the source

**The simulator (`tools/lyre/sim.py`) was never opened**, and no source was read to learn how
the chip behaves. Read to learn how to call Python: `lab.py`, `isa.py`, in `models.py`
`Pads`, `BusPads`, `UartMon`, `UartDrv` and `Bench`, and in `asm.py` the head of `assemble()`
(it returns the words and a dictionary of labels, which `docs/first-protocol.md` does not
say).

One question about the chip was settled by an experiment: what `shi`/`sho` do to the high
byte (section 4, item 2).

## 4. Defects in the documents

1. `docs/isa.md`, Assembler syntax: does not say which names are allowed. Should say that
   Python's keywords (`or`, `in`, `is`, `if`, `pass`, `except` ...) cannot be labels, unless
   the assembler is fixed.
2. `docs/isa.md`, Shifts: the high byte is unclear. Should say that `shi r, lsb` without `w16`
   keeps it (0xABCD became 0xABE6 with a 1 coming in), and that `sho r, lsb` shifts all 16
   bits with or without `w16` (0xABCD became 0x55E6), so two bytes can be sent from one word.
3. `docs/isa.md`, Easy to get wrong, "Inputs that are faster than the program": says an edge
   can be missed but not the remedy. Should say: to catch a start bit after other work, wait
   for the level (`wait in0.lo`), not the edge.
4. `docs/first-protocol.md`, section 6: should show how to reach a variable by its label:
   `words, sym = assemble(text)`, then `b.wr(maddr(e, sym["count"]), n, space=SP_PROG)`.
   The examples only show `assemble(...)[0]`.
5. `docs/first-protocol.md`, section 5: should warn that a sigrok decoder can be wrong too,
   and suggest a second one (`uart` under a UART-based protocol) to tell the two cases apart.
6. `docs/isa.md`, `thalf`: "next tick in half a bit" is right, but a line "it replaces what is
   left of the period, it does not add to it" would have saved me one attempt.

No statement about the chip that I relied on turned out to be false.

## 5. Defects in the tools

1. **Assembler: Python keywords fail as labels, with a misleading message.** The file
   `or: jmp or` gives `line 1: bad expression 'or'`. The label is accepted; its use is refused.
2. **Assembler: a "not checked: the wait at N can end on the tick" note for a path that cannot
   happen.** For

   ```
   a:      ldi   r0, 200
           tld   r0
           wait  in0.lo, tick.hi
           jnc   b
           jmp   a
   b:      thalf
         @ set   0
         @ clr   0
           jmp   a
   ```

   it says that after the tick "the next '@' then runs 3 clocks after the tick ... spacing
   PERIOD + 4". `b` is reached only when the input fired, and `thalf` re-phases the timer
   before the `@`. `modbus.s` gets four such notes; the one for its wait at 38 is of this kind (I did not trace
   them all). The note
   seems to ignore `C` and `thalf`. Harmless, but it buries the useful lines.
3. **`lab.sigrok()` drops the sample numbers**, so a script cannot tell when something was
   decoded, or that an answer belongs to a request. An option would do; I wrote my own call.

No bug was seen in the simulator.

## 6. Limits of the chip

* **Four registers.** Receiving with a CRC uses all four (data, bit count, CRC, polynomial),
  so the buffer pointer, register pointer and count live in memory, at a load and a store
  per byte.
* **One level of `call`.** `send` could not be split further; the reply code is written inline.
* **No parity help**, which matters for 8E1 (section 1).
* **The 16-bit timer** holds 1.6 ms, less than the 1.75 ms of silence. The wait is in two
  parts, which the 1.5-character rule needs anyway. Below about 10,500 baud 1.5 characters no
  longer fit either and a prescaler is needed.
* **Work after a stop bit** limits the baud rate of a one-engine receiver (section 1). A
  second engine for the protocol would lift that; it was not needed here.
* **512 words** hold 512 DMX slots only packed two to a word.

## 7. Time

Estimated shares of the effort, not measured: learning the chip 25%, writing the two programs
25%, test bench and decoders 50%. Most of the last part was finding out what sigrok's `dmx512`
accepts, and waiting for simulations.
