#!/usr/bin/env python3
"""Lyrebird in fifteen seconds, on the golden model (needs only Python 3).

    python3 demo.py

1. The 8-word UART transmitter of the README, at 4 clocks per bit, as a waveform.
2. The USB keyboard (four programs on the four engines) plugged into a host: the host model
   resets the bus, reads the descriptors, sets an address, configures the device and polls a
   key press. Every line is one transaction on the two wires.
"""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "test")]
import test_model as tm
from lyre.asm import assemble
from lyre.models import Bench, UartMon


class Trace:
    def __init__(s, pin):
        s.pin, s.levels = pin, []

    def step(s, p):
        s.levels.append(p.get(s.pin))


def uart():
    print("1. fw/uart_tx.s: 8 words. PERIOD = 3, so a bit is 4 clocks: 10 Mbaud at 40 MHz.\n")
    src = tm.FW("uart_tx")
    print("".join("      " + l + "\n" for l in src.splitlines() if l.strip() and not l.startswith(";")))
    mon, tr = UartMon(("uo", 4), 4), Trace(("uo", 4))
    b = Bench(mon, tr)
    b.load(assemble(src)[0])
    tm.setup(b, 0, 0, 3, oinit=1, pins={4: 0})
    data = b"Hi"
    b.tick(6)
    start = len(tr.levels)
    b.push(0, *data)
    b.until(lambda: len(mon.bytes) == len(data), 400)
    b.tick(6)
    lv = tr.levels[start:]
    print("   pin  " + "".join("\u2580" if x else "\u2584" for x in lv))
    print("   one character is one clock (25 ns). The host pushed", repr(data.decode()), "and a UART receiver model read",
          repr(bytes(mon.bytes).decode()) + ";")
    print("   every edge is on its clock:", "yes" if mon.exact and not mon.errors else "NO", "\n")


def usb():
    print("2. fw/usb_rx.s + usb_crc.s + usb_dev.s + usb_tx.s: a low-speed USB keyboard, one program per engine.\n")
    t0 = time.time()
    b, port, host = tm.usb_bench()
    d = host.enumerate()
    host.hid_setup(d["config"])
    key = bytes([2, 0, 0x0F, 0, 0, 0, 0, 0])                    # left shift + L
    b.push(1, *key)
    b.tick(60)
    pk = host.in_(5, 1)
    text = lambda x: x[2:].decode("utf-16-le")
    dev = d["device"]
    print(f"   device descriptor: USB {dev[3]}.{dev[2] >> 4}, vendor {dev[9]:02x}{dev[8]:02x}, product {dev[11]:02x}{dev[10]:02x},"
          f" \"{text(d['manufacturer'])}\" \"{text(d['product'])}\"")
    print(f"   configuration: {len(d['config'])} bytes, a HID interface with one interrupt endpoint; address 5; configured")
    print(f"   key report polled from endpoint 1: {pk.name} {pk.payload.hex(' ')}  (shift + L)")
    print(f"   {len(host.log)} transactions, {len(port.packets)} packets from the device, each answered"
          f" {min(host.turnaround):.2f} to {max(host.turnaround):.2f} bit times after the host's packet (the bus allows 2 to 7.5);")
    print(f"   no edge more than {max(p.grid for p in port.packets):.2f} clocks from the 1.5 Mbit/s grid, which is 26.67 clocks per bit.")
    print("   the last transactions:")
    for line in host.log[-5:]:
        print("      " + line)
    print(f"\n   ({b.chip.cycle:,} clocks of the chip simulated in {time.time() - t0:.0f} s; no host computer takes part in the timing:"
          " the model of the PC side only pushed 8 bytes.)")


if __name__ == "__main__":
    uart()
    usb()
    print("\nMore: python3 test/judge.py (decoders from the sigrok project read the same wires), tools/lyre-as fw/uart_tx.s"
          " (listing and timing bounds), docs/isa.md, docs/verification.md.")
