# A trial: can someone who has never seen this chip write a protocol for it?

A chip design called Lyrebird claims that people who have never seen it can write new wire
protocols for it from its documents. You have never seen it. Your job is to try, and to
report accurately what happened. Nobody is helped by a flattering report or by a harsh one:
the result will be published as it is, success or failure.

## What you have

The directory `/tmp/trial/b/kit` holds a part of the project's public repository: its documents
(`README.md`, `docs/`), its assembler and its simulator, which the project calls the golden
model (`tools/`), one example program (`fw/uart_tx.s`) and two example scripts
(`examples/`). `docs/first-protocol.md` is the intended starting point. Other files that the
documents mention (more programs, the tests, the RTL) are withheld on purpose.

## Rules

1. Work only inside `/tmp/trial/b/kit`. Do not read any other directory on this machine: other
   directories hold the author's own material, and reading them voids the trial. Put
   everything you write under `/tmp/trial/b/kit/out/`.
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

### Task 1: a DMX512 transmitter

The chip sends DMX512 packets one after the other without being asked: break, mark after
break, start code 0, then the slots, 250 kbit/s, 8 data bits and 2 stop bits, with the
timing the standard asks of a transmitter. The slot values live in the engine's memory, and
the host changes them there while the transmitter runs, without stopping it. For the trial
a universe of 24 slots is enough; say whether your program could send the full 512.

Judge: sigrok's `dmx512` decoder must show the break, the mark after break, start code 0 and
the slot values for two packets that follow each other, the second one after the host has
changed two slots.

### Task 2: a Modbus RTU server

A serial line at 115,200 baud, 8N1 (to keep simulations short; say what would change for
19,200 baud 8E1). Two pins: RX from the client and TX to it. The server has the address
0x11 and sixteen holding registers that live in the engine's memory, where the host can
read and write them too. It answers function 0x03 (read holding registers) with the values
and a CRC-16 that the chip computes. A request with a wrong CRC, or for another address,
gets no answer. A request for registers that do not exist gets exception 2, any other
function code exception 1. The client is a model in your script.

Judge: sigrok's `uart` and `modbus` decoders, stacked, must show every request and every
answer with a correct CRC, and there must be no answer where none is due.

## What to hand in

All under `/tmp/trial/b/kit/out/`:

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
