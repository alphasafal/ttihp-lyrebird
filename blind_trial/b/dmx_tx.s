; DMX512 transmitter: packets one after the other, for ever, from the engine's own memory.
; One tick is one bit of 4 us: PERIOD = 159 at 40 MHz. Slot 0 is the line; oinit = 1 (mark).
; The host may write `count`, `gap` and the slot table at any time while this runs.
        .equ  BRK, 44             ; break, in bits: 176 us (the standard asks for 92 or more)
        .equ  MAB, 4              ; mark after break, in bits: 16 us (12 or more)
        .equ  TABLE, 256          ; slots 1, 2 in word 256 (slot 1 in the low byte), 3, 4 in 257 ...

        drv   0
packet:
      @ clr   0                   ; break
        ldi   r1, BRK - 1
brk:  @ nop
        djnz  r1, brk
      @ set   0                   ; mark after break
        ldi   r1, MAB - 1
mab:  @ nop
        djnz  r1, mab
        ldi   r2, count
        ldm   r3, [r2]            ; r3 = slots still to send
        ldw   r2, TABLE
        ldi   r0, 0               ; start code 0
        call  byte
pair:   jz    r3, idle
        ldm   r0, [r2]+           ; two slots
        call  byte
        addi  r3, -1
        jz    r3, idle
        call  byte                ; `byte` has shifted the second one down
        addi  r3, -1
        jmp   pair
idle:   ldi   r1, gap             ; mark before the next break, in bits
        ldm   r1, [r1]
        jz    r1, packet
wt:   @ nop
        djnz  r1, wt
        jmp   packet

byte: @ clr   0                   ; start bit
        ldi   r1, 8
bit:  @ sho   r0, lsb, 0, w16
        djnz  r1, bit
      @ set   0                   ; two stop bits
      @ nop
      @ nop                       ; the second one is over
        thalf                     ; half a bit of mark between slots: legal, not required, but
                                  ; sigrok's decoder loses its place without it (REPORT.md)
        ret

count:  .word 24                  ; slots in a packet, 0 to 512
gap:    .word 5                   ; bits of mark before the next break. Break to break must be
                                  ; 1204 us (301 bits) or more: with fewer than 21 slots make
                                  ; this at least 301 - 48 - 11.5 * (count + 1)
