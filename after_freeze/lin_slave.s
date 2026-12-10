; lin_slave.s - LIN slave header: break detection, automatic baud rate, frame receive (flex audit)
;   in0 = RX (idle high).  Pushes PID, two data bytes, then status (0 = enhanced checksum
;   good, 1 = bad).  r0 = byte / scratch, r1 = 0xFFFF then bytes left, r2 = low time then
;   bits left, r3 = 8 bit times then sum.
lin:    ldw  r1, 0xFFFF
        wait in0.fall                ; a break, perhaps
        tld  r1
        wait in0.rise
        trd  r2
        wait in0.fall                ; start bit of the sync byte 0x55
        tld  r1
        wait in0.fall
        wait in0.fall
        wait in0.fall
        wait in0.fall                ; 8 bit times after the start bit
        trd  r3
        not  r2                      ; length of the low pulse
        not  r3                      ; 8 bit times
        shr  r0, r3
        shr  r0
        add  r0, r3                  ; 10 bit times
        cmplt r2, r0
        jc   lin                     ; under 10 bit times: not a break
        addi r3, 5
        shr  r3
        shr  r3
        shr  r3                      ; one bit time, rounded
        addi r3, -1
        pld  r3                      ; PERIOD = bit time - 1
        ldi  r1, 4
        ldi  r3, 0
by:     wait in0.fall                ; start bit
        thalf
      @ nop                          ; middle of the start bit
        ldi  r2, 8
rb:   @ shi  r0, lsb, 0
        djnz r2, rb
        ldih r0, 0
        add  r3, r0
        djnz r1, by2
        swap r2, r3                  ; enhanced checksum: fold the carry back in
        ldih r2, 0
        ldih r3, 0
        add  r3, r2
        cmpi r3, 0xFF
        ldi  r0, 1
        jnc  st
        ldi  r0, 0
st:     push r0
        jmp  lin
by2:    push r0
        jmp  by
