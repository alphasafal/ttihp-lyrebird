; Low-speed USB device, part 2 of 4: the CRC16 of every received packet (engine 3).
;
; Listens to the bits the receiver decodes (flags 0, 1, 2 of usb_rx.s) and sets flag 4 when
; the 16 bits after the data are the CRC16 of the data. Tokens and handshakes leave flag 4
; clear; the device logic checks tokens by value instead.
;
;   in0 = flag 0 (the bit), in1 = flag 1 (toggles per bit), in2 = flag 2 (inside a packet)
;   r1 = the polynomial, r2 = what a correct packet leaves in r3, r3 = the CRC
crc:    ldw   r1, 0xA001
        ldw   r2, 0xB001
c0:     wait  in2.rise               ; a packet starts
        clrf  4
        ldi   r0, 8
cp:     wait  in1.rise, in1.fall     ; the 8 bits of the PID are not part of the CRC
        jlo   in2, c0
        djnz  r0, cp
        ldw   r3, 0xFFFF
cd:     wait  in1.rise, in1.fall     ; every bit after that is
        jlo   in2, cf                ; ... until the packet ends
        tst   0
        lfsr  r3, r1
        jmp   cd
cf:     cmp   r3, r2
        jnc   c0
        setf  4
        jmp   c0
