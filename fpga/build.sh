#!/bin/sh
# Lyrebird for the Tang Nano 20K with the open-source Gowin flow (Yosys, nextpnr-himbaechel,
# apicula): sh fpga/build.sh  ->  fpga/build/lyrebird.fs  (flash: openFPGALoader -b tangnano20k)
set -e
cd "$(dirname "$0")"
mkdir -p build
S=../src
yosys -q -l build/yosys.log -p "read_verilog $S/project.v $S/lyre_top.v $S/lyre_unit.v $S/lyre_engine.v \
  $S/lyre_fifo.v $S/lyre_host.v tangnano20k/top.v; synth_gowin -family gw2a -top lyrebird_tn20k -json build/lyrebird.json; stat"
grep -E "^ +(IBUF|OBUF|IOBUF|TBUF) " build/yosys.log | tail -4   # pad buffers: 9 in, 9 out, 8 both ways
nextpnr-himbaechel -l build/nextpnr.log --json build/lyrebird.json --write build/lyrebird_pnr.json \
  --device GW2AR-LV18QN88C8/I7 --vopt family=GW2A-18C --vopt cst=tangnano20k/tangnano20k.cst --freq 27 >/dev/null 2>&1 \
  || { tail -30 build/nextpnr.log; exit 1; }
gowin_pack -d GW2A-18C -o build/lyrebird.fs build/lyrebird_pnr.json
sed -n '/Device utilisation/,/^$/p' build/nextpnr.log | tail -n +1 | head -20
grep "Max frequency" build/nextpnr.log | tail -1
