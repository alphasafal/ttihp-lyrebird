#!/bin/sh
# Synthesise Lyrebird with Yosys to the IHP standard cells and print cell count and area.
#   syn/run.sh /path/to/sg13cmos5l_stdcell_typ_1p20V_25C.lib
# The four memory macros stay black boxes (236.8 x 191.34 um each, not in the area printed).
# This is an estimate only: the real numbers come from the Tiny Tapeout GDS action.
set -e
LIB=${1:?path to liberty file}
cd "$(dirname "$0")/.."
yosys -q -l syn/synth.log -p "
  read_verilog src/project.v src/lyre_top.v src/lyre_unit.v src/lyre_engine.v src/lyre_fifo.v src/lyre_host.v src/lyre_mem.v src/sram_bb.v;
  synth -top tt_um_alphasafal_lyrebird -flatten;
  dfflibmap -liberty $LIB; abc -liberty $LIB; opt_clean -purge;
  tee -o syn/stat.txt stat -liberty $LIB;
  write_verilog -noattr -noexpr syn/netlist.v"
grep -E "Number of cells|Chip area|dfrbpq|RM_IHP" syn/stat.txt
