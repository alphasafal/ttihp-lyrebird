; Serial Wire Debug, host side (the debugger): ARM ADIv5, two wires.
;
;   out0 = SWCLK   out1 = SWDIO (a bidirectional pin, push-pull)   in0 = SWDIO
;   PERIOD = half an SWCLK period, minus one clock (lyre-as prints the smallest that keeps the
;   clock even; 9 gives 2 MHz at 40 MHz)
;
;   host -> engine   0x00                       line reset, the JTAG-to-SWD sequence, line reset, idle
;                    request [, 4 data bytes]   one transfer; the request byte is what goes on the wire:
;                                               0x81 | APnDP << 1 | RnW << 2 | A[3:2] << 3 | parity << 5
;                                               (a write is followed by its data, low byte first)
;   engine -> host   after a line reset: 0xFF
;                    after a transfer: the answer, ACK << 5 (0x20 OK, 0x40 WAIT, 0x80 FAULT,
;                    0xE0 nobody answered); after a read that was OK also the 4 data bytes, low
;                    byte first, and one more byte that is 0 if the parity was right
;
; Both sides take SWDIO on the rising edge of SWCLK. The host changes it when SWCLK falls;
; the target changes it when SWCLK rises, so the host reads it just before the next rise.
        .equ  CLK, 0
        .equ  DIO, 1

        ldi   r2, 1                  ; r2 stays 1: the parity step is "lfsr r3, r2"
        outm  0b0011, 0b0010         ; SWCLK low, SWDIO high
        dirm  0b0011, 0b0011
        jmp   cmd
; ---- variables and the reset sequence
req:    .word 0                      ; the request of this transfer
wlo:    .word 0                      ; the data of a write
whi:    .word 0
wpar:   .word 0                      ; ... and its parity
seq:    .word 0xFFFF                 ; 64 clocks with SWDIO high (50 are needed)
        .word 0xFFFF
        .word 0xFFFF
        .word 0xFFFF
        .word 0xE79E                 ; "leave JTAG, speak SWD"
        .word 0xFFFF
        .word 0xFFFF
        .word 0xFFFF
        .word 0xFFFF
seqend: .word 0                      ; 16 idle clocks

; ---- wait for the host
cmd:    pull  r0
        jnz   r0, xfer
        set   DIO
        ldi   r3, seq
rst:    ldm   r0, [r3]+
        ldi   r1, 16
        call  wbits
        cmpi  r3, seqend + 1
        jnc   rst
        ldi   r0, 0xFF
        push  r0
        jmp   cmd

; ---- one transfer
xfer:   ldi   r3, req
        stm   r0, [r3]+
        ldi   r1, 4
        and   r1, r0                 ; RnW
        jnz   r1, go
        pull  r0                     ; a write: take the data now, so that nothing waits for the host later
        pull  r1
        swap  r1
        or    r0, r1
        stm   r0, [r3]+              ; low half
        pull  r0
        pull  r1
        swap  r1
        or    r0, r1
        stm   r0, [r3]+              ; high half; r3 is at wpar now
        ldi   r1, wlo
        ldm   r1, [r1]
        xor   r0, r1                 ; the parity of 32 bits: fold them into one,
        mov   r1, r0                 ; 16 to 8,
        swap  r1
        xor   r0, r1
        mov   r1, r0                 ; 8 to 4,
        shr   r1
        shr   r1
        shr   r1
        shr   r1
        xor   r0, r1
        mov   r1, r0                 ; 4 to 2,
        shr   r1
        shr   r1
        xor   r0, r1
        mov   r1, r0                 ; 2 to 1
        shr   r1
        xor   r0, r1
        stm   r0, [r3]               ; bit 0 is the parity; only that bit is sent
        ldi   r3, req
        ldm   r0, [r3]
go:     ldi   r1, 8
        call  wbits                  ; the request
      @ clr   CLK                    ; turnaround: let go of the line for one clock
        rel   DIO
      @ set   CLK
        ldi   r0, 0
        ldi   r1, 3
        call  rbits                  ; the answer, three bits
        swap  r0
        push  r0
        cmpi  r0, 0x20
        jnc   back                   ; not OK: no data
        ldi   r3, req
        ldm   r0, [r3]+
        ldi   r1, 4
        and   r1, r0
        jz    r1, wdata
        ldi   r3, 0                  ; ---- read: 32 bits and their parity
        ldi   r1, 16
        call  rbits
        push  r0
        swap  r0
        push  r0
        ldi   r1, 16
        call  rbits
        push  r0
        swap  r0
        push  r0
        ldi   r1, 1
        call  rbits
        push  r3                     ; all 33 bits xored: 0 if the parity was right
back: @ clr   CLK                    ; turnaround: the target lets go
      @ set   CLK
        jmp   idle
wdata:@ clr   CLK                    ; ---- write: turnaround, then 32 bits and their parity
      @ set   CLK
        drv   DIO
        ldm   r0, [r3]+
        ldi   r1, 16
        call  wbits
        ldm   r0, [r3]+
        ldi   r1, 16
        call  wbits
        ldm   r0, [r3]
        ldi   r1, 1
        call  wbits
idle:   clr   DIO                    ; eight clocks with SWDIO low end the transfer
        drv   DIO
        ldi   r0, 0
        ldi   r1, 8
        call  wbits
        jmp   cmd

; ---- r1 bits of r0 to the target, low bit first
wbits:@ sho   r0, lsb, DIO, clr CLK  ; the bit goes out as SWCLK falls ...
      @ set   CLK                    ; ... and the target takes it as SWCLK rises
        djnz  r1, wbits
        ret
; ---- r1 bits from the target into r0 from the top (16 of them fill it); r3 collects the parity
rbits:@ clr   CLK
      @ shi   r0, lsb, 0, w16, set CLK   ; read the bit, then SWCLK rises and the target moves on
        lfsr  r3, r2
        djnz  r1, rbits
        ret
