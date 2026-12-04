; CRC-16/USB of a message, one instruction per bit with the lfsr instruction.
;   host: push N, then N bytes; pop CRC low byte, CRC high byte
; (polynomial x^16 + x^15 + x^2 + 1, reflected 0xA001, initial value 0xFFFF, result inverted)
        ldw   r3, 0xA001
        ldw   r2, 0xFFFF
        pull  r1              ; number of bytes
next:   pull  r0
        ldih  r0, 1           ; sentinel bit above the eight data bits
bit:    shr   r0              ; C = next data bit, LSB first
        lfsr  r2, r3          ; one CRC step
        cmpi  r0, 1           ; only the sentinel left?
        jnc   bit
        djnz  r1, next
        not   r2
        push  r2
        swap  r2
        push  r2
        halt
