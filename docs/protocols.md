# The three large protocols

The table in the README lists every program. Three of them are too big for one line: the
low-speed USB device, the 10BASE-T transmitter and the CAN receiver. All figures are from
simulation (golden model and RTL); the README's "Limits" and `docs/verification.md` say what
that does and does not show.

## Low-speed USB

The four engines together are a USB device. Engine 0 follows the bus: it recovers the bit
clock from the edges, undoes NRZI and bit stuffing and passes on bytes. Engine 3 checks the
CRC16 of every packet from the bits engine 0 publishes on two flags. Engine 1 is the device:
address and endpoint matching with CRC5, the control transfers of enumeration, the HID
requests, DATA0/DATA1 toggling, an interrupt endpoint that sends the 8-byte reports the host
port delivers. Engine 2 transmits: SYNC, stuffing, CRC16, end of packet, both lines switching
on the same clock.

A host model (`tools/lyre/usb.py`, written against the USB 2.0 specification, sharing no code
with the firmware) enumerates it: bus reset, device descriptor, SET_ADDRESS, the
configuration, HID and string descriptors, SET_CONFIGURATION, then key reports. It checks
that every answer starts 2 to 7.5 bit times after the host's packet, is well formed and sits
on the bit grid. Also tested: a host 1.5% off frequency with 2 clocks (50 ns) of jitter on
every edge, the two lines switching up to 6 clocks (150 ns) apart, a lost ACK (the report is
repeated with the same toggle), an ACK the host sends to another device on the same hub
(not taken for ours), corrupted packets (ignored), packets for other devices (ignored),
GET_STATUS, GET_CONFIGURATION, GET_REPORT and CLEAR_FEATURE answered as the specification
says, an unknown request (STALL), a bus reset in mid-session. The enumeration and the key
reports also run on the RTL, in lock-step with the golden model, and the sigrok
project's USB decoder reads all 168 packets of a session without an error. Four of these
(the stranger's ACK, the data toggle after SET_CONFIGURATION, the refused requests, lines
that do not move together) are errors the review of December 24 found: the host model had
been written by the author of the device and shared its blind spots.

One transaction as the simulation saw it, the host asking for a key report
(`tools/wave_usb.py` draws it):

![A USB transaction: the host's IN packet, the chip's DATA0 answer 2.4 bit times later, the host's ACK](img/usb_key_report.svg)

What this is not: the receiver's tolerance is known only for the
jitter and skew the model generates, the full-speed and high-speed parts of the
specification do not apply, suspend and remote wake-up are not implemented, the halt
feature of the endpoint is refused rather than implemented, and the pins need the usual
1.5 kOhm pull-up on D- and 3.3 V signalling outside the chip. The device logic fills 510 of
its engine's 512 words.

## 10BASE-T

`fw/eth_tx.s` sends Ethernet frames: one engine reads the frame from its memory and feeds
bytes, the next puts them on the pair as Manchester code at 10 Mbit/s (a half bit every two
clocks), with preamble, start byte, the end-of-frame pulse, the gap between frames and a
link pulse every 16 ms. A receiver model (`EthMon`) checks every half bit, the frame check
sequence and the pulse timing, for frames of 64 to 718 bytes, one of them a UDP packet. A
frame can be at most 766 bytes (what is left of the engine's 512 words), not the full 1,518.

What this is not: there is no receiver, and so no carrier sense: the transmitter does not
wait for a quiet line, which is only right on a full-duplex link. At 40 MHz a bit is four clocks, which leaves no room
to tell a mid-bit edge from an edge between bits when the sender's clock differs, so receive
would need a faster clock than this design closes timing at. The output needs a 10BASE-T
transformer and resistors, and a 40 MHz oscillator within 100 ppm.

## CAN

`fw/can_rx.s` receives classic CAN and acknowledges it. One image runs on three engines from
three entry points. The first follows the bus: it takes its bit clock from the start of
frame, moves it on every edge towards dominant, samples each bit, removes the stuff bits and
publishes the rest on two flags. The second runs the CRC-15 on those bits. The third puts
the frame together in its memory (11-bit and 29-bit identifiers, remote frames), and if the
CRC is right it drives the acknowledge slot and then hands the whole frame to the host.
Frames with a wrong CRC, a dominant bit after the CRC or six equal bits are not acknowledged
and are counted in two memory words the host can read. The bit rate is two words of the
image, written by the host, so the same image serves 125 kbit/s to 1 Mbit/s.

One frame as the simulation saw it (`tools/wave_can.py` draws it):

![A CAN frame: the bus, the receiver's sample points with two stuff bits removed, and the chip's acknowledge in its slot](img/can_frame.svg)

A node model that builds its own frames and checks the bus (`CanSender`) sends 40 frames back
to back at 500 kbit/s: each is acknowledged in its slot to the clock, and the chip pulls the
line at no other time. Also tested: senders whose bits are 2% shorter or 3% longer than the
receiver expects (2.5% and 3.5% fail), 125 and 250 kbit/s, 1 Mbit/s with senders 1% off, a
stuff bit after the CRC, glitches on an idle bus, dominant spikes of one and two clocks
inside a frame (ignored), and a host that stops reading (frames that cannot be stored are
not acknowledged, and nothing is torn). Twenty-one deliberately broken versions of the
program each fail a test (`test/break_fw.py`, which does the same to the USB, JTAG and SWD
programs; the first tries found three places where a dropped byte went unnoticed, and the
test was extended). A short run is also on the RTL in lock-step, and the sigrok project's
CAN decoder reads the frames and finds each acknowledged.

With the fourth engine running the UART transmitter, fed by `take` instead of by the host,
the chip is a CAN-to-serial monitor: frames in at 500 kbit/s, records out at 1 Mbaud, and the
host does nothing after loading the programs (`test_can_to_uart_gateway_without_a_host`).

What this is not: a complete node. It sends no error or overload frames; its bit clock
follows an edge all the way, with no limit on the jump (CAN's SJW), so a dominant pulse
longer than two clocks at the wrong place can cost a frame; a frame is handed
to the host once it is acknowledged, so one that its sender repeats because of an error in
the last seven bits arrives twice; and the transmitter
(`after_freeze/can_tx.s`: stuffing, CRC, arbitration, acknowledge check, written for the
first version) has not been joined with it; together the receiver would acknowledge the
chip's own frames.
