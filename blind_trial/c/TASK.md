# A trial: can someone who has never seen this chip write a protocol for it?

A chip design called Lyrebird claims that people who have never seen it can write new wire
protocols for it from its documents. You have never seen it. Your job is to try, and to
report accurately what happened. Nobody is helped by a flattering report or by a harsh one:
the result will be published as it is, success or failure.

## What you have

The directory `/tmp/trial/c/kit` holds a part of the project's public repository: its documents
(`README.md`, `docs/`), its assembler and its simulator, which the project calls the golden
model (`tools/`), one example program (`fw/uart_tx.s`) and two example scripts
(`examples/`). `docs/first-protocol.md` is the intended starting point. Other files that the
documents mention (more programs, the tests, the RTL) are withheld on purpose.

## Rules

1. Work only inside `/tmp/trial/c/kit`. Do not read any other directory on this machine: other
   directories hold the author's own material, and reading them voids the trial. Put
   everything you write under `/tmp/trial/c/kit/out/`.
2. Change nothing outside `out/`: not the tools, not the documents. If a tool seems wrong,
   write down a minimal reproduction and work around it in your own files.
3. You may use the web for the specifications of the two protocols and for sigrok's
   documentation, and for nothing else. Do not look for this project or for other entries
   of the competition it belongs to.
4. Do the work yourself. Do not start other agents.
5. Python 3 and `sigrok-cli` are installed. The simulator runs about 40,000 chip clocks per
   second and you share two CPU cores with two other participants, so keep runs short while
   you develop. For development you may run a protocol faster than real and tell the decoder
   a correspondingly lower sample rate; the scripts you hand in must use the real timing at
   the chip's real clock, 40 MHz, one sample per clock.

## The tasks

Two protocols that are not in the repository. For each you write a program for the chip (or
several: it has four engines) and a script that runs it on the golden model, records the
pins and has the named sigrok decoder read them. The decoder is the judge, not you: a task
counts as done when the decoder prints what the task asks for.

The chip must do the protocol's work. The script may play the outside world (the other end
of the wire, and the host that loads the program, pushes bytes and reads results), but the
waveform the decoder judges must come from the chip's pins as driven by your program. A
script that computes the waveform itself is not a solution. Say plainly where a part of the
protocol is done by the host script instead of the chip (a checksum computed in Python, for
instance).

### Task 1: an MDIO controller (IEEE 802.3 clause 22)

Two pins: MDC, the clock, at most 2.5 MHz, and MDIO, the data line, used in both
directions. The host pushes the PHY address, the register address and, for a write, the
data. The chip sends the frame: a preamble of 32 ones, start, opcode, the two addresses,
turnaround, 16 data bits. For a read it releases MDIO in the turnaround, samples the 16 bits
the PHY sends and returns them to the host. The PHY is a model in your script with a few
registers; it drives MDIO only while it must.

Judge: sigrok's `mdio` decoder must show one write and one read with the PHY address, the
register and the data you used, and the host must get the value that was read.

### Task 2: a USB Power Delivery message

The chip plays a USB-PD port that sends a GoodCRC message on the CC line: biphase mark coding
at 300 kbit/s, a 64-bit preamble, SOP (Sync-1, Sync-1, Sync-1, Sync-2), the 16-bit header in
4b5b code, the CRC-32 in 4b5b code, EOP, and what the specification asks of a transmitter
before the first and after the last bit. The MessageID in the header comes from the host,
as a byte it pushes. The 4b5b table lives in the engine's memory. The CRC-32 should be
computed by the chip; if you cannot do that, let the host supply it and say so.

Judge: sigrok's `usb_power_delivery` decoder must show a GoodCRC message with the MessageID
you gave and must find its CRC correct, for two different MessageIDs.

## What to hand in

All under `/tmp/trial/c/kit/out/`:

* the programs (`*.s`);
* for each task one script, `run_<task>.py`, that needs no arguments and no network, prints
  what the decoder said, prints a line starting with `PASS` or `FAIL`, and exits with 0 only
  on PASS;
* `REPORT.md` with exactly these sections:
  1. **Results.** Per task: done, partly or not done; what the decoder printed; what is not
     covered (anything you simplified, skipped or left to the host script).
  2. **Effort.** Per task: how many assemble-and-run attempts it took until the first correct
     result, and the mistakes on the way. For each mistake: what you believed, what was
     true, and whether a document led you wrong, said nothing, or said it and you missed it
     (give the file and the section).
  3. **Reading the source.** Every time you had to read the source of the simulator or the
     assembler to find out how the chip behaves (as opposed to how to call a Python
     function): what you needed to know, and where the documents should have said it.
  4. **Defects in the documents.** Wrong, missing or misleading statements, the most harmful
     first, each with file, section and what it should say.
  5. **Defects in the tools.** Anything that looks like a bug in the assembler, the simulator
     or the helpers, each with a minimal reproduction.
  6. **Limits of the chip** that you ran into: what was impossible or awkward, and what you
     did instead.
  7. **Time.** Roughly how your effort split between learning the chip, writing the
     programs, and getting the test bench and the decoder to work.

Report failure as carefully as success. If a task is not finished when you stop, say how far
it got and what stopped you. Do not write PASS for anything the decoder did not confirm.

Your final message should be short: for each task done, partly or not done, and the path of
the report.
