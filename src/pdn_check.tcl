# Report only: does the power grid, with the SRAM macros connected by Project.ExtendPowerStripes,
# pass OpenROAD's check (nothing open, nothing shorted)? The same check stops the flow in
# OpenROAD.IRDropReport, after routing; here its verdict is in the log a few minutes into the run.
# Nothing in the design is changed and a failure does not stop the run.
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
source $::env(SCRIPTS_DIR)/openroad/common/set_power_nets.tcl

foreach net [concat $::env(VDD_NETS) $::env(GND_NETS)] {
    if { [catch { check_power_grid -floorplanning -net $net } msg] } {
        puts "\[INFO\] Power grid report, net $net: FAILED ($msg)"
    } else {
        puts "\[INFO\] Power grid report, net $net: connected, nothing shorted"
    }
}
