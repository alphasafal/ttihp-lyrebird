; Modbus RTU server, function 3, on one engine. in0 = RX, output slot 0 = TX (oinit = 1).
; One tick is one bit: PERIOD = 346 for 115,200 baud at 40 MHz.
; The host may read and write the holding registers (REGS .. REGS + 15) at any time.
        .equ  ADDR, 0x11
        .equ  NREG, 16
        .equ  POLY, 0xA001
        .equ  REGS, 0xE0

        drv   0
; Line in an unknown state, or a broken frame: wait for a silence of 3.5 characters.
drain:  wait  in0.hi
        ldi   r1, t15
        ldm   r0, [r1]+
        tld   r0
        wait  in0.lo, tick.hi
        jnc   drain
        ldm   r0, [r1]
        tld   r0
        wait  in0.lo, tick.hi
        jnc   drain

idle:   ldw   r2, 0xFFFF          ; r2 = CRC of the frame, from here to its end
        ldi   r0, buf
        ldi   r1, ptr
        stm   r0, [r1]
        wait  in0.lo              ; a level, so that a start bit cannot slip by

rxbyte: thalf
        ldw   r3, POLY
        ldi   r0, 0
        ldi   r1, 8
      @ tst   0                   ; the middle of the start bit
        jc    idle                ; a glitch
rxbit:@ shi   r0, lsb, 0
        lfsr  r2, r3
        djnz  r1, rxbit
      @ tst   0                   ; the stop bit
        jnc   drain
        ldi   r1, ptr             ; keep the first nine bytes: nine means "more than eight"
        ldm   r3, [r1]
        cmpi  r3, buf + 9
        jc    full
        stm   r0, [r3]+
        stm   r3, [r1]
full:   ldi   r1, t15
        ldm   r0, [r1]+
        tld   r0
        wait  in0.lo, tick.hi
        jnc   rxbyte              ; the next character
        ldm   r0, [r1]
        tld   r0
        wait  in0.lo, tick.hi
        jnc   drain               ; a character after 1.5 but before 3.5 characters: broken

; 3.5 characters of silence: the frame is complete. A right CRC leaves 0.
        jnz   r2, idle
        ldi   r1, ptr
        ldm   r3, [r1]            ; r3 = end of the frame in buf
        ldi   r0, buf + 4
        cmplt r3, r0
        jc    idle                ; too short to be a frame
        ldi   r1, buf
        ldm   r0, [r1]+
        cmpi  r0, ADDR
        jnc   idle                ; for somebody else, or a broadcast
        ldm   r0, [r1]+
        cmpi  r0, 3
        jc    read
        ldi   r3, 1               ; exception 1: no such function
        jmp   fail

read:   cmpi  r3, buf + 8
        ldi   r3, 3               ; exception 3: wrong length, or a count not in 1..125
        jnc   fail
        ldm   r0, [r1]+
        swap  r0
        ldm   r2, [r1]+
        or    r0, r2              ; r0 = first register
        ldm   r2, [r1]+
        swap  r2
        ldm   r3, [r1]
        or    r2, r3              ; r2 = how many
        ldi   r3, 3
        jz    r2, fail
        ldi   r1, 126
        cmplt r2, r1
        jnc   fail
        ldi   r3, 2               ; exception 2: no such register
        ldi   r1, NREG
        cmplt r0, r1
        jnc   fail
        sub   r1, r0              ; registers from the first one to the last there is
        cmplt r1, r2
        jc    fail

        ldi   r1, REGS
        add   r0, r1
        ldi   r1, rp
        stm   r0, [r1]+
        stm   r2, [r1]
        ldw   r2, 0xFFFF
        ldi   r0, ADDR
        call  send
        ldi   r0, 3
        call  send
        ldi   r1, rn
        ldm   r0, [r1]
        shl   r0
        call  send                ; byte count
value:  ldi   r1, rp
        ldm   r3, [r1]
        ldm   r0, [r3]+           ; one load, so a value is never half old, half new
        stm   r3, [r1]
        swap  r0
        call  send                ; high byte
        call  send                ; low byte
        ldi   r1, rn
        ldm   r0, [r1]
        addi  r0, -1
        stm   r0, [r1]
        jnz   r0, value
crc:    mov   r0, r2
        call  send
        call  send
        jmp   idle

fail: swap  r3                  ; code in the high byte, function | 0x80 in the low byte
        ldi   r1, buf + 1
        ldm   r0, [r1]
        or    r3, r0
        ldi   r0, 0x80
        or    r3, r0
        ldi   r1, rp
        stm   r3, [r1]
        ldw   r2, 0xFFFF
        ldi   r0, ADDR
        call  send
        ldi   r1, rp
        ldm   r0, [r1]
        call  send
        call  send
        jmp   crc

; Send the low byte of r0 and add it to the CRC in r2; the high byte moves down.
send:   ldw   r3, POLY
      @ clr   0
        ldi   r1, 8
txbit:@ sho   r0, lsb, 0, w16
        lfsr  r2, r3
        djnz  r1, txbit
      @ set   0
        ret

t15:    .word 30174               ; 750 us, from the middle of a stop bit
t35:    .word 40000               ; and 1 ms more: 1.75 ms
ptr:    .word 0
rp:     .word 0                   ; next register to send (or the exception)
rn:     .word 0                   ; registers left; must follow rp
buf:    .word 0, 0, 0, 0, 0, 0, 0, 0, 0

        .org  REGS
        .word 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
