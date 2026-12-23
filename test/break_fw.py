#!/usr/bin/env python3
"""Do the firmware tests notice broken firmware?  python3 test/break_fw.py [words of a name]   (3 minutes)

Each entry below is a small, plausible error planted in fw/can_rx.s. For every one of them at
least one of the CAN tests of test_model.py has to fail; an error no test notices is reported
and makes this script fail. It is mutation testing for a program instead of for the RTL
(test/mutate.py does that), and it exists because a test of a receiver can pass for the wrong
reason: this is how the tests were found to miss a dropped byte at three of the four places
where a record can meet a full FIFO.
"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_model as tm

TESTS = ["test_can_receiver_drops_what_is_wrong", "test_can_receiver_when_the_host_does_not_read",
         "test_can_receiver_with_acknowledge", "test_can_receiver_bit_rates_and_senders_off_frequency"]
L = lambda *lines: "".join(l + "\n" for l in lines)
BREAKS = [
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

def main():
    real, missed, t0 = tm.FW, [], time.time()
    for k in TESTS:
        getattr(tm, k)()                                        # the real program passes them all
    for name, old, new in [x for x in BREAKS if " ".join(sys.argv[1:]) in x[0]]:
        src = real("can_rx")
        assert src.count(old) == 1, f"{name}: the text to change occurs {src.count(old)} times"
        tm.FW = lambda n, s=src.replace(old, new): s if n == "can_rx" else real(n)
        for k in TESTS:
            try:
                getattr(tm, k)()
            except Exception:
                print(f"noticed by {k[len('test_can_receiver_'):]:36} {name}", flush=True)
                break
        else:
            print(f"NOT NOTICED {'':36} {name}", flush=True)
            missed.append(name)
    tm.FW = real
    print(f"{len(BREAKS) - len(missed)} of {len(BREAKS)} broken versions of fw/can_rx.s noticed" if len(sys.argv) < 2 else f"missed: {missed}",
          f"({time.time() - t0:.0f} s)")
    sys.exit(bool(missed))

if __name__ == "__main__":
    main()
