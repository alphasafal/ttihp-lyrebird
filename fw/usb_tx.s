; Low-speed USB device, part 3 of 4: the transmitter (engine 2).
;
; Takes a PID and then payload bytes from the engine before it (usb_dev.s) and sends them as
; one packet: SYNC, NRZI, bit stuffing, the CRC16 after a DATA0 or DATA1 packet, end of
; packet. The packet ends when no further byte is waiting at a byte boundary. The first edge
; leaves two bit times after the bus has returned to idle, as the bus requires.
; For a 40 MHz clock: PERIOD = 25, FRAC = 171 (a bit is 26.67 clocks).
;
;   in0 = D-        out0 = D-, out1 = D+ (two bidirectional pins; released between packets)
;   flag 5 is set while the transmitter owns the bus, so that usb_rx.s ignores our own packet
;   r0 = shift register (bit 8 marks the end of a byte)    r1 = CRC polynomial, or a bit count
;   r2 = ones left before a stuffed bit                    r3 = the CRC16
tx:     outm  0b0011, 0b0001         ; the levels of J, behind released pads
idle:   take  r0                     ; the PID
        setf  5
        ldw   r3, 0xFFFF             ; CRC start value; not zero also means "PID still to send"
        shr   r1, r0                 ; a DATA PID ends in binary 11: it gets a CRC16
        jnc   nd
        shr   r1
        jc    isd
nd:     ldih  r3, 0                  ; 0x00FF: no CRC16 for this packet
isd:    wait  in0.hi                 ; the bus is idle again after the host's packet
        ldi   r2, 26
        tld   r2
      @ dirm  0b0011, 0b0011         ; one bit time later: drive J for another bit time
        ldi   r2, 7
sync: @ tglm  0b0011                 ; K J K J K J K
        djnz  r2, sync
      @ nop                          ; K again: the 1 that ends SYNC
        ldi   r2, 5                  ; ... and it counts towards stuffing
        ldi   r1, 8
wloop:  shr   r0                     ; bits sent as they are: the PID (8) or the CRC16 (16)
        jc    w1
      @ tglm  0b0011                 ; a 0 is a change of state
        ldi   r2, 6
        jmp   wn
w1:   @ nop                          ; a 1 is none
        djnz  r2, wn
      @ tglm  0b0011                 ; after six ones: a stuffed 0
        ldi   r2, 6
wn:     djnz  r1, wloop
        jz    r3, eop                ; that was the CRC
        ldi   r1, 0
        cmpi  r3, 0xFF
        jc    nextb                  ; no CRC16: with r1 = 0, lfsr only shifts r3
        ldw   r1, 0xA001
nextb:  take  r0, nb                 ; the next payload byte, if there is one
        jnc   endp
        ldih  r0, 1                  ; a marker above the byte
tb:     shr   r0
        lfsr  r3, r1
        jc    t1
      @ tglm  0b0011
        ldi   r2, 6
        jmp   tn
t1:   @ nop
        djnz  r2, tn
      @ tglm  0b0011                 ; a stuffed 0
        ldi   r2, 6
tn:     cmpi  r0, 1
        jnc   tb
        jmp   nextb
endp:   jz    r1, eop
        not   r0, r3                 ; the CRC16 goes out inverted, low bit first
        ldi   r3, 0
        ldi   r1, 16
        jmp   wloop
eop:  @ outm  0b0011, 0b0000         ; SE0 for two bit times
      @ nop
      @ outm  0b0011, 0b0001         ; J for one
      @ dirm  0b0011, 0b0000         ; and let go
        clrf  5
        jmp   idle
