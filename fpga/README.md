# Lyrebird on a Tang Nano 20K

The chip's RTL, unchanged, on a Sipeed Tang Nano 20K FPGA board (Gowin GW2AR-18) at the board's
27 MHz clock, or at 40.5 MHz from the FPGA's PLL. It lets the firmware talk to real devices
before the silicon exists. (The memories are block RAM here, not the SRAM macros of the chip.)

**Not yet tried on the board.** The bitstream is built by CI with the open-source Gowin flow;
pin numbers come from Sipeed's example constraints and the board schematic. Check them against
the pinout card in the box before wiring anything.

## Get the bitstream

* From CI: the `tangnano20k` workflow builds it on every change to `src/` or `fpga/`. Open the
  run on GitHub and download the `lyrebird-tangnano20k` artifact (`lyrebird.fs`). The run's
  summary shows the resources used and the maximum clock frequency.
* Or locally, with [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) installed:
  `sh fpga/build.sh` writes `fpga/build/lyrebird.fs`.

Flash it over the board's USB-C port with
[openFPGALoader](https://github.com/trabucayre/openFPGALoader):
`openFPGALoader -b tangnano20k lyrebird.fs` (add `-f` to keep it after power-off).
LED5 lights when Lyrebird is out of reset.

## Wiring

The chip loads its programs over its host port, so a host is needed: a Raspberry Pi Pico (any
model) running MicroPython and `host/lyrebird.py`. Four wires and ground:

| Pico | Tang Nano 20K pin | Lyrebird |
|---|---|---|
| GP17 | 25 | `ui[0]` HOST_CSN |
| GP18 | 26 | `ui[1]` HOST_SCK |
| GP19 | 27 | `ui[2]` HOST_MOSI |
| GP16 | 28 | `uo[3]` HOST_MISO |
| GND | GND | |

The other pins:

| Lyrebird | Board pin | What is there |
|---|---|---|
| `ui[3]` | 70 | USB serial from the PC (through the on-board BL616) |
| `uo[4]` | 69 | USB serial to the PC: a UART on `uo[4]` appears as a serial port on the PC |
| `uo[7]` | 79 | the on-board WS2812 RGB LED (also on the header) |
| `uo[0]`, `uo[1]`, `uo[2]`, `uo[5]`, `uo[6]` | 15, 16, 17, 18, 19 | LED0-LED4 (lit while the output is low), also on the header |
| `ui[4]`, `ui[5]`, `ui[6]` | 29, 30, 31 | header |
| `ui[7]` | 88 | button S1 |
| `uio[0]` - `uio[5]` | 41, 42, 48, 49, 52, 53 | header (52 and 53 are also the HDMI DDC lines) |
| `uio[6]`, `uio[7]` | 80, 85 | header; I2C SCL and SDA by convention. Shared with the micro-SD slot: leave it empty |

All pins are 3.3 V. Several header pins are shared with on-board connectors, so leave those
connectors empty: pins 25-31, 41, 42, 48 and 49 go to the RGB-LCD connector, pins 52 and 53
are the HDMI connector's DDC lines, pins 80 and 85 the micro-SD slot. Pin 51 enables the audio
amplifier and is not used.

## First demos

On the PC, assemble the programs: `python3 tools/lyre-as fw/uart_tx.s -o uart_tx.hex` (and the
same for `ws2812.s` and `i2c_ctrl.s`). Copy them and `host/lyrebird.py` to the Pico. In its
REPL:

```python
import lyrebird
ly = lyrebird.Lyrebird(fpga=True)          # checks the ID over the host port

# 1. UART to the PC over the same USB cable: open the board's serial port at 115200 baud
ly.load(lyrebird.read_hex("uart_tx.hex"))        # into all four engines; eng=0 would load only engine 0
ly.engine(0, period=233, oinit=1, pins={4: 0})   # 27 MHz / 234 = 115,385 baud on uo[4]
ly.send(0, b"hello from Lyrebird\r\n")
```

```python
# 2. The on-board RGB LED
ly.stop(0)                                 # stop the old program before replacing it
ly.load(lyrebird.read_hex("ws2812.hex"))
ly.engine(0, period=10, pins={7: 0})       # 0.41 us ticks on uo[7]; engine 0's old pin (uo[4]) is released
ly.stream(0, bytes([0x10, 0x00, 0x00]))    # G, R, B: dim green, in one host frame
```

`send()` polls and writes one byte per host frame: 64 us per byte at the default 1 MHz host
clock, longer than the LED's 50 us latch time, so the LED would see three separate bytes.
`stream()` sends the bytes in one frame (16 us per byte). It has no flow control: for a long
strip the engine must drain the 16-byte FIFO as fast as the host fills it.

```python
# 3. An I2C device (EEPROM, sensor module with pull-ups) on pins 80 (SCL) and 85 (SDA)
ly.stop(0)
ly.load(lyrebird.read_hex("i2c_ctrl.hex"))
ly.engine(0, period=67, ins=(15, 14, 0, 0), od=3, oinit=3, pins={15: 0, 14: 1})   # 98 kHz
# then push commands as described at the top of fw/i2c_ctrl.s; PERIOD 17 gives Fast mode (355 kHz)
```

The I2C settings for 27 MHz were checked on the golden model with the same wire-timing monitor
as the tests: PERIOD 67 and 17 meet every specification minimum, PERIOD 16 does not.

## A USB keyboard

Low-speed USB counts 26.67 clocks per bit at the chip's 40 MHz. The board's 27 MHz does not
suit the firmware (18 clocks per bit are too few for it), so there is a second bitstream,
`lyrebird_pll.fs` (`sh fpga/build.sh pll`, or the same CI artifact), in which the FPGA's PLL
makes 40.5 MHz: exactly 27 clocks per bit. Demos 1 to 3 run on it too, with every PERIOD
scaled by 1.5.

Wiring, on a USB cable or breakout whose other end goes to a PC:

| USB | Tang Nano 20K pin | Lyrebird | |
|---|---|---|---|
| D- (white) | 41 | `uio[0]` | |
| D+ (green) | 42 | `uio[1]` | |
| | 18 | `uo[5]` | 1.5 kOhm from this pin to D-: a pull-up on D- is what says "low-speed device", and the driver switches it on only when the programs are running (LED3 goes dark then) |
| GND (black) | GND | | |
| VBUS (red) | not connected | | the board is powered from its own USB-C port |

The FPGA's pins are 3.3 V, which is what USB signalling uses. A series resistor of about 27 Ohm
in each data line is usual and protects the pins.

Assemble the four programs (`for n in usb_rx usb_dev usb_tx usb_crc; do python3 tools/lyre-as
fw/$n.s -o $n.hex; done`), copy them to the Pico, and:

```python
# 4. A USB keyboard on the PC
ly = lyrebird.Lyrebird(fpga=True, clock_hz=40_500_000)
ly.usb_keyboard(*[lyrebird.read_hex(n + ".hex") for n in ("usb_rx", "usb_dev", "usb_tx", "usb_crc")])
ly.usb_key(0x0F)                           # the letter l, once the PC has found the keyboard
```

The PC should list a keyboard called "Lyrebird" (`lsusb` shows 1209:0001), and `usb_key` types.
`ly.usb_configured()` tells whether the PC has got as far as configuring it; `ly.status(e)`
shows where each of the four engines is if it has not.

This has been run only against the host model of the test suite (`test/test_quickstart.py`
runs the block above against it, at 40.5 MHz). A real PC has not seen it yet.
