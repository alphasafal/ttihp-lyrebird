#!/usr/bin/env python3
"""Do the firmware tests notice broken firmware?  python3 test/break_fw.py [program: words of a name]   (10 minutes)

Each entry below is a small, plausible error planted in a program (fw/can_rx.s, fw/jtag.s,
fw/swd.s, fw/usb_dev.s or fw/usb_rx.s). The first ones listed for the USB device are the
device as it was before the review of December 24: what that review found, put back one at
a time.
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
                    "test_can_receiver_with_acknowledge", "test_can_receiver_bit_rates_and_senders_off_frequency",
                    "test_can_receiver_with_spikes_and_after_an_error"],
         "jtag": ["test_jtag_host"], "swd": ["test_swd_debug_port", "test_swd_wait_parity_and_silence"],
         "usb_dev": ["test_usb_device_standard_requests_and_another_device_on_the_hub", "test_usb_device_reports_errors_and_reset"],
         "usb_rx": ["test_usb_device_when_the_two_lines_do_not_move_together", "test_usb_device_reports_errors_and_reset"]}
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
    ("the bit clock is not moved by edges", L("        jhi   in0, rec               ; unless the bus is recessive again three clocks later: a spike", "        tld   r1"),
     L("        jhi   in0, rec", "        nop")),
    ("a spike of one clock moves the bit clock", L("        nop", "        jhi   in0, rec               ; unless the bus is recessive again three clocks later: a spike"),
     L("        nop", "        nop")),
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


USB_DEV = [
    ("an ACK for another device's packet is taken for ours", L("tokw:   ldi   r1, sent", "        ldi   r2, 0", "        stm   r2, [r1]", "        take  r0, nb"), L("tokw:   take  r0, nb")),
    ("the data toggle survives SET_CONFIGURATION", L("        jz    r2, eprst", "        setf  6"), L("        jz    r2, zlp", "        setf  6", "        jmp   zlp")),
    ("the data toggle survives CLEAR_FEATURE(ENDPOINT_HALT)", L("        jnc   stl", "        jmp   eprst"), L("        jnc   stl", "        jmp   zlp")),
    ("GET_CONFIGURATION is refused", ".word 8                  ; GET_CONFIGURATION", ".word 0x7F08"),
    ("HID GET_REPORT is refused", ".word 1                  ; HID GET_REPORT: the last report", ".word 0x7F01"),
    ("any request without data is accepted", L("        cmpi  r0, 1              ; what is left that we do: CLEAR_FEATURE ...", "        jnc   stl"),
     L("        cmpi  r0, 1", "        jnc   zlp")),
    ("a configuration that does not exist is accepted", "ldi   r0, 2              ; SET_CONFIGURATION", "ldi   r0, 8"),
    ("SET_CONFIGURATION(0) leaves the device configured", L("        clrf  6", "        jz    r2, eprst"), L("        nop", "        jz    r2, eprst")),
    ("CLEAR_FEATURE of the device is taken for the endpoint's", L("        cmpi  r3, 2              ; ... of an endpoint: it starts again with DATA0 (there is no halt to end)", "        jnc   stl"),
     L("        cmpi  r3, 2", "        nop")),
    ("GET_CONFIGURATION answers with two bytes", L("        .word cfg", "        .word 1"), L("        .word cfg", "        .word 2")),
    ("a bus reset leaves the configuration selected", L("        ldi   r1, cfg", "        stm   r0, [r1]+          ; cfg"), L("        ldi   r1, stage", "        nop")),
    ("a report is sent with the PID of the one before", L("a3:     stm   r3, [r1]+"), L("a3:     addi  r1, 1")),
    ("the address is taken before the status stage is over", L("        ldi   r1, newad", "        stm   r2, [r1]", "        jmp   zlp"),
     L("        ldi   r0, 0x7F", "        and   r0, r2", "        jmp   mkaddr")),
    ("a SETUP with a wrong CRC is acknowledged", "jlo   in1, flush         ; CRC16 wrong: no answer, and the host sends it again", "nop"),
]
USB_RX = [
    ("D+ gets 3 clocks to follow D- at the start of a packet", "ldi   r2, 10                 ; if this is K", "ldi   r2, 1                  ; if this is K"),
    ("a bus reset is not noticed", L("        setf  7                      ; a bus reset"), L("        nop")),
    ("the stuffed bit after six ones is kept", L("uK:   @ nop                          ; its sample point; the bit is dropped"), L("uK:   @ shi   r0, lsb, 1", "        call  bit")),
]
BREAKS = [("usb_dev", *x) for x in USB_DEV] + [("usb_rx", *x) for x in USB_RX] \
    + [("can_rx", *x) for x in CAN] + [("jtag", *x) for x in JTAG] + [("swd", *x) for x in SWD]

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
