; 10BASE-T transmitter on two engines, for a 40 MHz clock.
;
;   engine A (entry strm): takes a frame from its own memory and pushes it, byte by byte,
;       with preamble and start byte in front.
;   engine B (entry enc): the engine after A. It takes those bytes and puts them on the
;       pair as Manchester code, 4 clocks per bit, and sends a link pulse every 16 ms
;       while there is nothing to send.
;
;   B's out0 drives both lines: TX+ through a pin map entry with "invert", TX- through a plain
;   one, both on bidirectional pins, so that the pair is released (0 V across it) between
;   frames. B sets its own PERIOD.
;
;   host: write the frame to A's memory at `buf` (first word: length in bytes; then the
;         bytes, two per word, low byte first), including the padding and the 4-byte FCS
;         (tools/lyre/eth.py builds it). Push one byte to A to send it. Flag 0 toggles when
;         the frame has left A; wait 1 ms before changing the buffer.
;
; ---------------------------------------------------------------- engine A: the frame
strm:   pull  r3                 ; the host says go
        ldi   r0, 0x55           ; preamble: 7 bytes 0x55 ...
        ldi   r2, 7
pre:    push  r0
        djnz  r2, pre
        ldi   r0, 0xD5           ; ... and the start byte
        push  r0
        ldi   r1, buf
        ldm   r2, [r1]+          ; length in bytes (at least 1)
body:   ldm   r0, [r1]+
        push  r0                 ; low byte
        djnz  r2, high
        jmp   gap
high:   swap  r0
        push  r0                 ; high byte
        djnz  r2, body
gap:    tglf  0
        ldw   r2, 1000           ; B may still hold 18 bytes (576 clocks); then 9.6 us of silence
gapl:   djnz  r2, gapl
        jmp   strm

; ---------------------------------------------------------------- engine B: the line
enc:    ldw   r2, 3999           ; idle: one tick per 0.1 ms
        pld   r2
        thalf
        ldi   r3, 160            ; a link pulse every 160 ticks = 16 ms
poll: @ take  r0, nb             ; a frame starts when its first byte arrives
        jc    frame
        djnz  r3, poll
        dirm  1, 1               ; link pulse: TX+ high for 4 clocks = 100 ns
        nop
        nop
        nop
        dirm  1, 0
        ldi   r3, 160
        jmp   poll

frame:  ldi   r2, 1              ; half a bit = 2 clocks
        pld   r2
        tld   r2
        outm  1, 1               ; the first half of the first bit (TX+ low) ...
      @ dirm  1, 1               ; ... is on the pair from the moment it is driven
byte: @ sho   r0, lsb, 0         ; bit 0, first half: the pin map turns it into its complement on TX+
        take  r1, nb             ; the next byte; C = there is one
      @ tglm  1                  ; second half: the bit itself
        jnc   last
      @ sho   r0, lsb, 0         ; bit 1
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 2
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 3
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 4
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 5
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 6
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0         ; bit 7
        mov   r0, r1
      @ tglm  1
        jmp   byte

last: @ sho   r0, lsb, 0         ; the last byte: bits 1 to 7
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        nop
      @ sho   r0, lsb, 0
        nop
      @ tglm  1
        ldi   r2, 5
      @ outm  1, 0               ; end of frame: TX+ high for 300 ns ...
hold: @ nop
        djnz  r2, hold
      @ dirm  1, 0               ; ... then the pair is released
        jmp   enc

        .org  128
buf:    .word 0                  ; the frame: length in bytes, then the bytes
