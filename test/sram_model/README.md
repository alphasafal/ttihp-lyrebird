# Simulation model of the memory macro

IHP's behavioural model of `RM_IHPSG13_1P_512x16_c2_bm_bist`, copied unchanged from
`ihp-sg13g2/libs.ref/sg13g2_sram/verilog/` of https://github.com/IHP-GmbH/IHP-Open-PDK
(commit e73adb4, Apache-2.0). The cmos5l PDK uses the same macro: its `sg13cmos5l_sram`
library is a link to this one.

`test/Makefile` compiles both files with `-DFUNCTIONAL` for RTL and gate-level simulation;
`src/sram_bb.v`, the black box the layout flow reads, is skipped when `SIM` is defined.
