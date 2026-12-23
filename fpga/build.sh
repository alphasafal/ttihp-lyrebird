#!/bin/sh
# Lyrebird for the Tang Nano 20K with the open-source Gowin flow (Yosys, nextpnr-himbaechel,
# apicula): sh fpga/build.sh      ->  fpga/build/lyrebird.fs      27 MHz, the board's crystal
#           sh fpga/build.sh pll  ->  fpga/build/lyrebird_pll.fs  40.5 MHz from the PLL (for USB)
# (flash: openFPGALoader -b tangnano20k <file>)
set -e
cd "$(dirname "$0")"
mkdir -p build
S=../src
if [ "$1" = pll ]; then DEF="-DLYRE_PLL"; FREQ=40.5; OUT=lyrebird_pll; else DEF=""; FREQ=27; OUT=lyrebird; fi
# LYRE_GENERIC_MEM: each engine's memory is a plain array here, which the FPGA maps to block RAM
yosys -q -l build/yosys.log -p "read_verilog -DLYRE_GENERIC_MEM $DEF $S/project.v $S/lyre_top.v $S/lyre_unit.v $S/lyre_engine.v \
  $S/lyre_fifo.v $S/lyre_host.v $S/lyre_mem.v tangnano20k/top.v; synth_gowin -family gw2a -top lyrebird_tn20k -json build/lyrebird.json; stat"
grep -E "[0-9] +(IBUF|OBUF|IOBUF|TBUF)$|^ +(IBUF|OBUF|IOBUF|TBUF) +[0-9]" build/yosys.log | tail -3   # 9 in, 9 out, 8 both ways
nextpnr-himbaechel -l build/nextpnr.log --json build/lyrebird.json --write build/lyrebird_pnr.json \
  --device GW2AR-LV18QN88C8/I7 --vopt family=GW2A-18C --vopt cst=tangnano20k/tangnano20k.cst --freq $FREQ >/dev/null 2>&1 \
  || { tail -30 build/nextpnr.log; exit 1; }
gowin_pack -d GW2A-18C -o build/$OUT.fs build/lyrebird_pnr.json
sed -n '/Device utilisation/,/^$/p' build/nextpnr.log | tail -n +1 | head -20
python3 - <<'PY'      # every pad cell and where it was placed: all 26 pins must be listed
import json
cells = next(iter(json.load(open("build/lyrebird_pnr.json"))["modules"].values()))["cells"]
io = sorted((c["attributes"].get("NEXTPNR_BEL", "?"), n) for n, c in cells.items() if "BUF" in c["type"] or c["type"].startswith("IOB"))
print(len(io), "pad cells:", ", ".join(f"{n} @ {b}" for b, n in io))
PY
grep "Max frequency" build/nextpnr.log | tail -1
