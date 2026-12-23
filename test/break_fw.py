#!/usr/bin/env python3
"""Do the firmware tests notice broken firmware?  python3 test/break_fw.py [program: words of a name]   (3 minutes)

Each entry below is a small, plausible error planted in a program (fw/can_rx.s, fw/jtag.s or
fw/swd.s).
For every one of them at least one test of that program in test_model.py has to fail; an
error no test notices is reported and makes this script fail. It is mutation testing for a
program instead of for the RTL (test/mutate.py does that), and it exists because a test of a
protocol can pass for the wrong reason. This is how the CAN tests were found to miss a dropped
byte at three of the four places where a record can meet a full FIFO, and the JTAG test to
say nothing about the unused bits of a reply or the level TCK rests at.
"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model as tm

TESTS = {"can_rx": ["test_can_receiver_drops_what_is_wrong", "test_can_receiver_when_the_host_does_not_read",
                    "test_can_receiver_with_acknowledge", "test_can_receiver_bit_rates_and_senders_off_frequency"],
         "jtag": ["test_jtag_host"], "swd": ["test_swd_debug_port", "test_swd_wait_parity_and_silence"]}
L = lambda *lines: "".join(l + "\n" for l in lines)
JTAG = [
    ("TDI changes as TCK rises", L("        sho   r0, lsb, 2             ; TDI out", "      @ shi   r3, lsb, 0, set 0      ; TCK high: the target takes TMS and TDI, we take TDO"),
     L("      @ shi   r3, lsb, 0, set 0", "        sho   r0, lsb, 2")),
    ("TMS changes as TCK rises", L("bit:  @ sho   r1, lsb, 1, clr 0      ; TMS out, TCK low", "        sho   r0, lsb, 2             ; TDI out",
                                   "      @ shi   r3, lsb, 0, set 0      ; TCK high: the target takes TMS and TDI, we take TDO"),
     L("bit:  @ clr   0", "        sho   r0, lsb, 2", "      @ shi   r3, lsb, 0, set 0", "        sho   r1, lsb, 1")),
    ("TMS and TDI on each other's pins", "sho   r1, lsb, 1, clr 0", "sho   r1, lsb, 2, clr 0"),
    ("TDO bits put in at the wrong end", "shi   r3, lsb, 0, set 0", "shi   r3, msb, 0, set 0"),
    ("a reply keeps bits of the command before", L("        ldi   r3, 0"), L("        nop")),
    ("TCK is left high between commands", L("      @ clr   0", "        push  r3"), L("      @ nop", "        push  r3")),
]
SWD = [
    ("the line reset has 48 ones, not 50", "seq:    .word 0xFFFF                 ; 64 clocks with SWDIO high (50 are needed)", "seq:    .word 0x0000"),
    ("the code that leaves JTAG is wrong", ".word 0xE79E", ".word 0xE79F"),
    ("the line is not released for the answer", L("      @ clr   CLK                    ; turnaround: let go of the line for one clock", "        rel   DIO"),
     L("      @ clr   CLK", "        nop")),
    ("the parity of a write is inverted", L("        xor   r0, r1", "        stm   r0, [r3]               ; bit 0 is the parity; only that bit is sent"),
     L("        xor   r0, r1", "        not   r0", "        stm   r0, [r3]")),
    ("the answer is read as two bits", L("        ldi   r1, 3", "        call  rbits                  ; the answer, three bits"), L("        ldi   r1, 2", "        call  rbits")),
    ("the parity of a read is not checked", L("        push  r3                     ; all 33 bits xored: 0 if the parity was right"), L("        ldi   r3, 0", "        push  r3")),
]
CAN = [
    ("acknowledges without looking at the CRC", L("        jlo   in3, bad               ; and the CRC right: only then"), ""),
    ("accepts a dominant bit after the CRC", L("        jlo   in0, bad               ; it has to be recessive,"), L("        nop")),
    ("wrong CRC polynomial", "0x4CD1", "0x4CD3"),
    ("the bit clock is not moved by edges", L("        jc    rs", "        tld   r1"), L("        jc    rs", "        nop")),
    ("a glitch makes it wait for 11 idle bits", "        jc    glitch ", "        jc    integ  "),
    ("the acknowledge starts three clocks late", L("        tld   r0"), L("        nop", "        nop", "        nop", "        tld   r0")),
    ("the acknowledge lasts two bits", L("      @ set   0"), L("      @ nop", "      @ set   0")),
    ("six recessive bits are accepted", L("        jc    integ                  ; six recessive bits"), L("        nop")),
    ("six dominant bits are accepted", L("        jnc   integ                  ; a sixth: the frame is broken off"), L("        nop")),
    ("length codes above 8 are not limited", L("        ldi   r3, 8                  ; ... is 8 for any length code above 8 ..."), L("        nop")),
    ("remote frames are given data", L("        ldi   r3, 0                  ; ... and none in a remote frame"), L("        nop")),
    ("29-bit identifiers lose their low word", L("        call  bits                   ; ... and its other 16", "        stm   r0, [r2]+"), L("        call  bits", "        stm   r1, [r2]+")),
    ("the CRC engine keeps its state after a broken frame", L("c1:     wait  in1.rise, in2.lo       ; a bit, or the end of the stuffed part", "        jc    c0"), L("c1:     wait  in1.rise", "        jlo   in2, c0")),
    ("a data byte is dropped when the FIFO is full", L("        ldm   r0, [r2]+", "        push  r0", "        jmp   h2"), L("        ldm   r0, [r2]+", "        push  r0, nb", "        jmp   h2")),
    ("an identifier byte is dropped when the FIFO is full (low)", L("        swap  r0", "        push  r0", "        djnz  r1, h1"), L("        swap  r0", "        push  r0, nb", "        djnz  r1, h1")),
    ("an identifier byte is dropped when the FIFO is full (high)", L("        swap  r0", "        push  r0", "        swap  r0"), L("        swap  r0", "        push  r0, nb", "        swap  r0")),
    ("the first byte of a record is dropped when the FIFO is full", L("        push  r0                     ; kind and length code"), L("        push  r0, nb")),
    ("a frame that broke off is not counted", L("cut:    ldi   r1, ncut               ; the frame broke off", "        call  count"), L("cut:    ldi   r1, ncut", "        nop")),
    ("a recessive stuff bit after the CRC is taken for the bit after it",
     L("      @ tst   0", "        jnc   integ                  ; a sixth: the frame is broken off"), L("      @ tst   0", "        jlo   in2, tail", "        jnc   integ")),
    ("a dominant stuff bit after the CRC is taken for the bit after it",
     L("rs2:  @ tst   0", "        jc    integ                  ; six recessive bits"), L("rs2:  @ tst   0", "        jlo   in2, tail", "        jc    integ")),
]

BREAKS = [("can_rx", *x) for x in CAN] + [("jtag", *x) for x in JTAG] + [("swd", *x) for x in SWD]

def main():
    real, missed, t0 = tm.FW, [], time.time()
    for tests in TESTS.values():
        for k in tests:
            getattr(tm, k)()                                    # the real programs pass them all
    chosen = [x for x in BREAKS if " ".join(sys.argv[1:]) in f"{x[0]}: {x[1]}"]
    for prog, name, old, new in chosen:
        src = real(prog)
        assert src.count(old) == 1, f"{name}: the text to change occurs {src.count(old)} times"
        tm.FW = lambda n, s=src.replace(old, new), p=prog: s if n == p else real(n)
        for k in TESTS[prog]:
            try:
                getattr(tm, k)()
            except Exception:
                print(f"noticed by {k[5:]:54} {prog}: {name}", flush=True)
                break
        else:
            print(f"NOT NOTICED {'':53} {prog}: {name}", flush=True)
            missed.append(name)
    tm.FW = real
    print(f"{len(chosen) - len(missed)} of {len(chosen)} broken programs noticed ({time.time() - t0:.0f} s)")
    sys.exit(bool(missed))

if __name__ == "__main__":
    main()
