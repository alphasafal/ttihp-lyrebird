# Report

## 1. Results

### Task 1, MDIO controller: done

`mdio.s` (66 words, one engine), `run_mdio.py`. MDC is 2.5 MHz (16 clocks). The decoder printed, the
same with a PHY that answers 25 ns and 300 ns after the rising edge of MDC:

    WRITE: A5C3 PHYAD: 21 REGAD: 04
    READ:  0141 PHYAD: 21 REGAD: 02
    READ:  A5C3 PHYAD: 21 REGAD: 04
    TA invalid (bit2)
    READ:  FFFF PHYAD: 10 REGAD: 02 ERROR

The host got 0x0141, 0xA5C3, and 0xFFFF with status 1. The last read, and the decoder's two complaints
about it, are deliberate: no PHY has address 10. The PHY model found no error in MDC period, high and low
time or in changes of MDIO on the rising edge; the chip and the PHY never drove against each other; LATE
stayed 0.

* Done by the chip: the whole frame (preamble, start, opcode, addresses, turnaround), releasing MDIO,
  sampling, and noticing that no PHY answered.
* Done by the host script: pushing the address, register and data bytes, with bit 7 of the first byte
  set for a read, and joining the two bytes that come back.
* Not covered: clause 45, preamble suppression. MDC stops low between frames. The pull-up is the
  bench's.

### Task 2, USB-PD GoodCRC: done

`usb_pd.s` (165 words with tables, one engine), `run_usb_pd.py`. For MessageID 2 and 5 the decoder printed:

    CRC:afd6a8a2
    #1    (0.039500ms): (r2) SNK[2]: GOOD CRC
    CRC:486e85a5
    #2    (0.576975ms): (r2) SNK[5]: GOOD CRC

and no warning. All eight MessageIDs pass, as do 2 and 5 with a source's header and with CC idling high or
low. The decoder prints nothing when a CRC is right, so the script also runs a control: with one bit of
the CRC polynomial in the program changed, it prints `Bad CRC afd648de != afd6a8a2`.

* Done by the chip: header, CRC-32, 4b5b from a table in its memory, SOP, EOP, BMC, the start (first
  bit a driven low level), the end (an edge ends the last bit; if that leaves the line high, one bit time
  high, then low; low is held 3.3 us, then the line is released) and at least 25 us between messages.
  Both kinds of ending occurred and were measured.
* Done by the host script: only the MessageID byte. The other header fields are a constant word (`base`)
  in the program.
* Not covered: receiving the message that a GoodCRC answers, and checking that CC is idle before sending.
  Signal level and slew rate need a circuit outside the chip. The levels a real CC line has while idle
  lie between logic levels; the bench can only try both.
* The decoder prints a message only once the next one begins. Every recording therefore holds one more
  message than is judged.

Sources: for USB-PD, the PD 3.0 V1.1 specification, read through a tool that summarises pages, not
word by word; for MDIO, Wikipedia and a Microchip data sheet, not IEEE 802.3 itself.

## 2. Effort

Both programs were right the first time they ran, and neither changed after that except for one comment.
Every mistake was in a script.

**MDIO**: 1 assembly; the decoder was right on run 1, the script on run 2.

* I believed the pins are low before the chip is set up. True: released `uio` pins read high, so my PHY
  model saw a false MDC edge at clock 1 and reported a setup error. `docs/first-protocol.md` section 3
  says so; I missed it.
* A leftover placeholder in my own pass condition printed FAIL. Nothing to do with the documents.

**USB-PD**: 1 assembly; first correct decoder output on run 2.

* I believed the decoder would print a message when it ends. True: it needs the start of another. Run 1,
  with one message per recording, printed nothing. No document mentions this
  (`docs/first-protocol.md` section 5 would be the place).

## 3. Reading the source

Never to find out how the chip behaves: `docs/isa.md` and `docs/architecture.md` answered every question.
To call the Python helpers I read:

* `tools/lyre/lab.py`, whole.
* `tools/lyre/isa.py`, whole.
* `tools/lyre/models.py`: `Pads`, `BusPads` and `Bench`. Needed for `Bench(..., pads=BusPads())`,
  `release(pin)`, `clash` and `driven(pin)`, which `docs/first-protocol.md` section 4 should show.

For section 5 I searched `tools/lyre/asm.py` for a few words, and saw the line that explains the first
defect. I did not open `tools/lyre/sim.py`.

## 4. Defects in the documents

Nothing here made a program wrong.

1. `docs/first-protocol.md` section 5: does not say that a decoder may print a message only when the next
   one begins. It should say: if a decoder prints nothing, record a second message.
2. `docs/first-protocol.md` sections 3 and 4: `BusPads` is one clause. A line that both sides drive in turn
   needs three things that are not there: `Bench(model, pads=BusPads(pull=...))`, `pads.release(pin)`,
   and `pads.clash`, which lists the clocks on which both sides drove.
3. `docs/architecture.md`, "Numbers" (input latency 2 clocks): does not say when a program sees its own
   output. Measured: `tst` sees a change made by `set`/`clr` if at least 2 instructions lie between them,
   not with 0 or 1.
4. `docs/architecture.md`, "Deadlines": says "cannot bound" is reported for a loop without `@`. It is also
   reported for programs without such a loop (section 5, first item).
5. Word counts disagree. `docs/isa.md`, "Examples": USB 73 + 487 + 63 + 21, CAN 192, I2C controller 62.
   `README.md`, "Protocols": USB 75, 510, 63, 21, CAN 200, I2C controller 63.

## 5. Defects in the tools

1. **`tools/lyre-as` gives up on programs that have a bound, and names a loop that does not exist.** A
   `ret` is taken to go back to every `call` in the program. This has no loop without `@`:

       a:  pull r0
           call q
           call q
         @ set 0
           call p
           jmp a
       p:
         @ nop
           ret
       q:  nop
           nop
           nop
           nop
           ret

   Output: `cannot bound the path after the '@' at 6 (a loop with no '@', ...)`. With a single `call q` it
   prints a bound. `usb_pd.s` gets the same message and so no figure at all; I relied on LATE and on
   measuring the edges.
2. **The same message when the loop is followed by a blocking `pull`**, which ends the chain, so no pinned
   instruction can be late:

       a:  pull r0
         @ set 0
           ldi r1, 9
       q:  djnz r1, q
           jmp a

3. **The listing shows absolute branch targets as if they were relative.** `x: jc x` is listed as
   `jhi c, +0`; in `mdio.s` a branch at address 8 to address 21 is listed as `jhi c, +21`. `jmp`, `call` and
   `djnz` have no plus sign.

I found no fault in the simulator. The bound printed for `mdio.s` (PERIOD >= 4) is right: LATE is 0 at 4 and
1 at 3.

## 6. Limits of the chip

* **Four registers.** The CRC-32 step needs all of them (two for the CRC, one for constants, one to count), and
  so does the 4b5b conversion. I computed the CRC and all symbols before the frame starts and kept them in
  memory. The message starts about 15 us after the MessageID is pushed.
* **`lfsr` is 16 bits wide and there is no rotate through carry**, so a CRC-32 step takes 6 to 14
  instructions instead of 1.
* **An engine cannot read its own output level.** To choose the right ending of a USB-PD message I used an
  input slot on the same pin.
* **One level of `call`**: no obstacle here, but it shaped the code.

For MDIO nothing was awkward; `sho`/`shi` with a side action fit it exactly.

## 7. Time

An estimate, not a measurement: learning the chip about 30%, the two protocols' specifications 20%, writing
the programs 20%, the test bench and the decoder 20%, reducing the tool defects 10%.
