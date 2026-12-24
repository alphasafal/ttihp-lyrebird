; Low-speed USB device, part 4 of 4: the device itself (engine 1).
;
; Takes the bytes of every received packet from the receiver (engine 0), decides what the
; device answers and pushes the answer for the transmitter (engine 2) to take: a handshake,
; or a PID followed by up to 8 payload bytes. It handles the control endpoint (SETUP, the
; standard requests of enumeration, HID requests) and one interrupt IN endpoint that sends
; 8-byte reports. The descriptors at the end make it a HID keyboard; they are data.
;
;   in0 = flag 3 (a packet has ended)   in1 = flag 4 (its CRC16 was right)   in2 = flag 7 (bus reset)
;   flag 6 is set once the host has configured the device
;   host: push 8-byte reports to this engine; each is sent when the host polls endpoint 1
;
; Every answer starts within about 35 clocks of the end of the packet; the bus allows 200.
        jmp   dev
; ---- variables (the order of neighbours matters where the code steps through them)
tok0:   .word 0                  ; the 16 bits a token for us carries: address | endpoint << 7 | CRC5 << 11
tok1:   .word 0                  ; ... for endpoint 1
cfg:    .word 0                  ; the configuration the host has selected: 0 none, 1 the one there is
stage:  .word 0                  ; the next DATA packet is ours: 1 after a SETUP token, 2 after an OUT token
txst:   .word 0                  ; endpoint 0, IN: 0 nothing ready (NAK), 1 data or an empty packet, 2 STALL
txptr:  .word 0                  ; where the next byte to send is
txleft: .word 0                  ; bytes still to send
txpid:  .word 0                  ; PID of the next data packet: DATA1 0x4B, DATA0 0xC3
txzlp:  .word 0                  ; 1: there is less than the host asked for, so a full last packet needs an empty one after it
sent:   .word 0                  ; sent and not yet acknowledged: 0 nothing, n + 1 = n bytes on endpoint 0, 0xFF a report
newad:  .word 0                  ; 0x80 | the address to take when the status stage is over
r1pid:  .word 0xC3               ; PID of the next report
rptn:   .word 0                  ; bytes of the next report that have come from the host (8 = ready)
rpt:    .word 0                  ; the report
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
setup:  .word 0                  ; the last SETUP packet: bmRequestType, bRequest, wValue, wIndex, wLength
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
        .word 0
zeros:  .word 0                  ; the answer to GET_STATUS
        .word 0

; ---- the main loop
dev:    ldi   r0, 0
        jmp   mkaddr             ; address 0 until the host gives us one
main:   wait  in0.hi, txne.hi    ; a packet has ended (or the bus was reset), or the host has a report byte
        jc    hostb
        clrf  3
        jhi   in2, tobus
        take  r0, nb             ; the PID
        jnc   main
        cmpi  r0, 0x69
        jc    t_in
        cmpi  r0, 0xC3
        jc    data
        cmpi  r0, 0x4B
        jc    data
        cmpi  r0, 0xD2
        jc    ack
        cmpi  r0, 0x2D
        jc    t_setup
        cmpi  r0, 0xE1
        jc    t_out
flush:  take  r0, nb             ; anything else, and whatever is left of a packet: dropped
        jc    flush
        jmp   main
tobus:  jmp   busrst

; ---- IN: the host asks for data
t_in:   call  tokw
        ldm   r2, [r1]+
        cmp   r0, r2
        jc    in0
        ldm   r2, [r1]
        cmp   r0, r2
        jc    in1
        jmp   flush              ; another device's
in0:    ldi   r1, txst           ; endpoint 0
        ldm   r2, [r1]+
        jz    r2, nak
        cmpi  r2, 2
        jc    stall
        ldm   r3, [r1]+          ; txptr
        ldm   r2, [r1]+          ; txleft
        ldm   r0, [r1]           ; txpid
        push  r0                 ; the PID first: the transmitter starts on it
        ldi   r0, 8
        cmplt r2, r0
        jc    in0a
        mov   r2, r0             ; at most 8 bytes in a packet
in0a:   ldi   r1, sent
        mov   r0, r2
        addi  r0, 1
        stm   r0, [r1]
        jz    r2, main
in0b:   ldm   r0, [r3]+
        push  r0
        djnz  r2, in0b
        jmp   main
nak:    ldi   r0, 0x5A
        jmp   hs
stall:  ldi   r0, 0x1E
hs:     push  r0
        jmp   main
in1:    ldi   r1, r1pid          ; endpoint 1: a report, if a whole one has come from the host
        ldm   r0, [r1]+
        ldm   r2, [r1]+          ; rptn; r1 -> rpt
        cmpi  r2, 8
        jnc   nak
        push  r0
in1a:   ldm   r0, [r1]+
        push  r0
        djnz  r2, in1a
        ldi   r1, sent
        ldi   r0, 0xFF
        stm   r0, [r1]
        jmp   main

; ---- SETUP and OUT: the DATA packet that follows is for us, or is not
t_setup: call tokw
        ldi   r3, 1
        jmp   t_so
t_out:  call  tokw
        ldi   r3, 2
t_so:   ldm   r2, [r1]
        cmp   r0, r2
        jc    t_s2
        ldi   r3, 0
t_s2:   ldi   r1, stage
        stm   r3, [r1]
        jmp   main

; ---- DATA from the host
data:   ldi   r1, stage
        ldm   r2, [r1]
        jz    r2, flush          ; not ours
        ldi   r3, 0
        stm   r3, [r1]
        jlo   in1, flush         ; CRC16 wrong: no answer, and the host sends it again
        ldi   r0, 0xD2
        push  r0                 ; ACK
        cmpi  r2, 1
        jnc   flush              ; the data of an OUT transfer: accepted, not used
        ldi   r1, setup          ; the 8 bytes of a SETUP
        ldi   r2, 8
d1:     take  r0, nb
        stm   r0, [r1]+
        djnz  r2, d1
        take  r0, nb             ; its CRC
        take  r0, nb
        jmp   parse

; ---- ACK from the host: what we sent has arrived
ack:    ldi   r1, sent
        ldm   r2, [r1]
        jz    r2, main           ; we were not waiting for one
        ldi   r0, 0
        stm   r0, [r1]
        cmpi  r2, 0xFF
        jc    ack1
        addi  r2, -1             ; n bytes of endpoint 0
        ldi   r1, txptr
        ldm   r0, [r1]
        add   r0, r2
        stm   r0, [r1]+          ; txptr += n
        ldm   r0, [r1]
        sub   r0, r2
        stm   r0, [r1]+          ; txleft -= n
        ldm   r3, [r1]           ; DATA0 and DATA1 take turns
        cmpi  r3, 0x4B
        ldi   r3, 0x4B
        jnc   a2
        ldi   r3, 0xC3
a2:     stm   r3, [r1]
        ldi   r3, 8
        cmplt r2, r3
        jc    done               ; a short packet ends the transfer
        jnz   r0, main           ; more to send
        ldi   r1, txzlp
        ldm   r2, [r1]
        stm   r0, [r1]
        jnz   r2, main           ; nothing left, but the host expects more: an empty packet comes next
done:   ldi   r1, txst
        ldi   r0, 0
        stm   r0, [r1]
        ldi   r1, newad
        ldm   r2, [r1]
        jz    r2, main
        stm   r0, [r1]           ; the status stage of SET_ADDRESS is over: take the address
        ldi   r0, 0x7F
        and   r0, r2
        jmp   mkaddr
ack1:   ldi   r1, r1pid          ; the report has arrived: the next one uses the other PID
        ldm   r3, [r1]
        cmpi  r3, 0x4B
        ldi   r3, 0x4B
        jnc   a3
        ldi   r3, 0xC3
a3:     stm   r3, [r1]+
        ldi   r0, 0
        stm   r0, [r1]           ; and the buffer is free
        jmp   main

; ---- a report byte from the host
hostb:  ldi   r1, rptn
        ldm   r2, [r1]+          ; r1 -> rpt
        cmpi  r2, 8
        jc    main               ; the last report has not gone out yet: the byte waits
        pull  r0, nb
        jnc   main
        add   r1, r2
        stm   r0, [r1]
        addi  r2, 1
        ldi   r1, rptn
        stm   r2, [r1]
        jmp   main

; ---- what the host can ask for: a key, where it is, how long it is; one byte per word.
; Descriptors under wValue of GET_DESCRIPTOR (type << 8 | index), other data under bRequest.
dtab:   .word 0x0100
        .word ddev
        .word 18
        .word 0x0200
        .word dcfg
        .word 34
        .word 0x2200
        .word drep
        .word 45
        .word 0x2100
        .word dcfg + 18
        .word 9
        .word 0x0300
        .word dlang
        .word 4
        .word 0x0301
        .word dman
        .word 16
        .word 0x0302
        .word dprod
        .word 18
        .word 8                  ; GET_CONFIGURATION
        .word cfg
        .word 1
        .word 10                 ; GET_INTERFACE: there is only setting 0
        .word zeros
        .word 1
        .word 1                  ; HID GET_REPORT: the last report
        .word rpt
        .word 8
        .word 2                  ; HID GET_IDLE: 0, a report only when one is pushed
        .word zeros
        .word 1
        .word 0
ddev:   .word 0x12            ; device: USB 1.1, 8-byte endpoint 0, 1209:0001 (pid.codes test ID), strings 1 and 2
        .word 0x01
        .word 0x10
        .word 0x01
        .word 0x00
        .word 0x00
        .word 0x00
        .word 0x08
        .word 0x09
        .word 0x12
        .word 0x01
        .word 0x00
        .word 0x00
        .word 0x02
        .word 0x01
        .word 0x02
        .word 0x00
        .word 0x01
dlang:  .word 0x04            ; string 0: the language, US English
        .word 0x03
        .word 0x09
        .word 0x04

        .org  256
; ---- a SETUP packet has come (and has been acknowledged): prepare the answer
parse:  ldi   r0, 0
        ldi   r1, txst
        stm   r0, [r1]           ; until it is ready, IN gets NAK
        ldi   r1, txpid
        ldi   r2, 0x4B
        stm   r2, [r1]+          ; data and status stages start with DATA1
        stm   r0, [r1]           ; txzlp ("sent" went with the SETUP token)
        ldi   r1, setup
        ldm   r3, [r1]+          ; bmRequestType
        ldm   r0, [r1]+          ; bRequest; r1 -> wValue
        cmpi  r0, 6
        jc    getdesc
        ldi   r2, 0x80
        and   r2, r3
        jz    r2, h2d            ; a request without data from us
        jnz   r0, gd0            ; one that asks for data: in the table under its bRequest, or refused
        ldi   r2, zeros          ; GET_STATUS: two zero bytes
        ldi   r3, 2
        jmp   setlen
stl:    ldi   r0, 2              ; a request we do not know, or cannot do: STALL
        jmp   arm
h2d:    cmpi  r0, 5
        jnc   h2
        ldm   r2, [r1]           ; SET_ADDRESS: remember it; it counts after the status stage
        ldi   r0, 0x80
        or    r2, r0
        ldi   r1, newad
        stm   r2, [r1]
        jmp   zlp
h2:     cmpi  r3, 0x21
        jc    zlp                ; HID requests to the interface (SET_REPORT, SET_IDLE, SET_PROTOCOL): accepted
        ldm   r2, [r1]           ; wValue
        cmpi  r0, 9
        jc    setcfg
        cmpi  r0, 1              ; what is left that we do: CLEAR_FEATURE ...
        jnc   stl
        cmpi  r3, 2              ; ... of an endpoint: it starts again with DATA0 (there is no halt to end)
        jnc   stl
        jmp   eprst
setcfg: ldi   r0, 2              ; SET_CONFIGURATION
        cmplt r2, r0
        jnc   stl                ; there is one configuration: 0 selects none, 1 selects it
        ldi   r1, cfg
        stm   r2, [r1]
        clrf  6
        jz    r2, eprst
        setf  6
eprst:  ldi   r1, r1pid          ; endpoint 1 starts again with DATA0 (USB 2.0, 9.1.1.5 and 9.4.5)
        ldi   r0, 0xC3
        stm   r0, [r1]
zlp:    ldi   r1, txleft
        ldi   r0, 0
        stm   r0, [r1]           ; the status stage: an empty packet
        ldi   r0, 1
arm:    ldi   r1, txst
        stm   r0, [r1]
        jmp   main
getdesc: ldm  r0, [r1]+          ; wValue: descriptor index and type
        ldm   r2, [r1]
        swap  r2
        or    r0, r2
gd0:    ldi   r1, dtab
gd1:    ldm   r2, [r1]+
        jz    r2, stl            ; not in the table
        cmp   r2, r0
        jc    gd2
        addi  r1, 2
        jmp   gd1
gd2:    ldm   r2, [r1]+          ; where it is
        ldm   r3, [r1]           ; how long it is
setlen: ldi   r1, setup + 6      ; r2 = address, r3 = length: send min(length, wLength)
        ldm   r0, [r1]+
        ldm   r1, [r1]
        swap  r1
        or    r0, r1             ; wLength
        cmplt r3, r0
        jc    sl1
        mov   r3, r0             ; only what was asked for
        jmp   sl2
sl1:    ldi   r0, 1              ; less than was asked for
        ldi   r1, txzlp
        stm   r0, [r1]
sl2:    ldi   r1, txptr
        stm   r2, [r1]+
        stm   r3, [r1]
        ldi   r0, 1
        jmp   arm

; ---- the bus was reset: address 0, nothing in progress
busrst: clrf  7
        clrf  6
        ldi   r0, 0
        ldi   r1, cfg
        stm   r0, [r1]+          ; cfg
        stm   r0, [r1]+          ; stage
        stm   r0, [r1]           ; txst
        ldi   r1, sent
        stm   r0, [r1]+          ; sent
        stm   r0, [r1]+          ; newad
        ldi   r2, 0xC3
        stm   r2, [r1]           ; r1pid
br1:    take  r2, nb
        jc    br1
; ---- r0 = our address: work out the two token words (tok0, tok1), then go to main
mkaddr: ldi   r1, tok0
        stm   r0, [r1]+
        ldi   r2, 0x80
        or    r0, r2
        stm   r0, [r1]           ; tok1 = address | endpoint 1; both still without their CRC5
        ldi   r0, tok0
        call  crc5
        ldi   r0, tok1
        call  crc5
        jmp   main
crc5:   ldm   r1, [r0]           ; [r0] |= CRC5 of its low 11 bits, placed in the top 5
        ldi   r2, 8
        swap  r2
        or    r1, r2             ; a marker above the 11 bits
        ldi   r2, 0x1F
        ldi   r3, 0x14           ; x^5 + x^2 + 1, low bit first
c5:     shr   r1
        lfsr  r2, r3
        cmpi  r1, 1
        jnc   c5
        not   r2
        ldi   r3, 0x1F
        and   r2, r3
        swap  r2
        shl   r2
        shl   r2
        shl   r2                 ; << 11
        ldm   r1, [r0]
        or    r1, r2
        stm   r1, [r0]
        ret
; ---- a token: r0 = the 16 bits after its PID, r1 -> tok0. What we sent before it will not be
; acknowledged any more: an ACK that comes later is for somebody else's packet.
tokw:   ldi   r1, sent
        ldi   r2, 0
        stm   r2, [r1]
        take  r0, nb
        take  r2, nb
        swap  r2
        or    r0, r2
        ldi   r1, tok0
        ret

; ---- the other descriptors
dcfg:   .word 0x09            ; configuration (9), interface: HID (9), HID (9), endpoint 1 IN: interrupt, 8 bytes, 10 ms (7)
        .word 0x02
        .word 0x22
        .word 0x00
        .word 0x01
        .word 0x01
        .word 0x00
        .word 0x80
        .word 0x32
        .word 0x09
        .word 0x04
        .word 0x00
        .word 0x00
        .word 0x01
        .word 0x03
        .word 0x00
        .word 0x00
        .word 0x00
        .word 0x09
        .word 0x21
        .word 0x11
        .word 0x01
        .word 0x00
        .word 0x01
        .word 0x22
        .word 0x2d
        .word 0x00
        .word 0x07
        .word 0x05
        .word 0x81
        .word 0x03
        .word 0x08
        .word 0x00
        .word 0x0a
drep:   .word 0x05            ; HID report: 8 modifier bits, a reserved byte, 6 key codes
        .word 0x01
        .word 0x09
        .word 0x06
        .word 0xa1
        .word 0x01
        .word 0x05
        .word 0x07
        .word 0x19
        .word 0xe0
        .word 0x29
        .word 0xe7
        .word 0x15
        .word 0x00
        .word 0x25
        .word 0x01
        .word 0x75
        .word 0x01
        .word 0x95
        .word 0x08
        .word 0x81
        .word 0x02
        .word 0x95
        .word 0x01
        .word 0x75
        .word 0x08
        .word 0x81
        .word 0x01
        .word 0x95
        .word 0x06
        .word 0x75
        .word 0x08
        .word 0x15
        .word 0x00
        .word 0x25
        .word 0x65
        .word 0x05
        .word 0x07
        .word 0x19
        .word 0x00
        .word 0x29
        .word 0x65
        .word 0x81
        .word 0x00
        .word 0xc0
dman:   .word 0x10            ; string 1: "S Gupta" (16 bytes: a multiple of 8, so an empty packet must end it)
        .word 0x03
        .word 0x53
        .word 0x00
        .word 0x20
        .word 0x00
        .word 0x47
        .word 0x00
        .word 0x75
        .word 0x00
        .word 0x70
        .word 0x00
        .word 0x74
        .word 0x00
        .word 0x61
        .word 0x00
dprod:  .word 0x12            ; string 2: "Lyrebird"
        .word 0x03
        .word 0x4c
        .word 0x00
        .word 0x79
        .word 0x00
        .word 0x72
        .word 0x00
        .word 0x65
        .word 0x00
        .word 0x62
        .word 0x00
        .word 0x69
        .word 0x00
        .word 0x72
        .word 0x00
        .word 0x64
        .word 0x00
