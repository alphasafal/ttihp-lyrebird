# Report only. The flow's timing analysis sources this file in every corner
# (STA_EXTRA_CORNER_TCL_FILE). It writes, for the data inputs of the four memory macros, whose
# slew is over the limit of the macro's timing tables, what the analysis has for them: the slack
# of the setup and the hold check at each, and the whole path to the three worst of layout run
# 16. Nothing is changed, and an error in here does not stop the analysis.
puts "%OL_CREATE_REPORT mem_pins.rpt"
if { [catch {
    set din [get_pins core.mem*.sram/A_DIN*]
    puts "data inputs of the memory macros: [llength $din]"
    foreach kind {max min} {
        puts "--- $kind: slack at the data inputs, worst first"
        report_checks -path_delay $kind -to $din -format end -group_path_count 64 -unique_paths_to_endpoint -sort_by_slack -digits 3
    }
    foreach name {core.mem1.sram/A_DIN[9] core.mem1.sram/A_DIN[8] core.mem3.sram/A_DIN[13]} {
        foreach kind {max min} {
            puts "--- $kind: the path to $name"
            report_checks -path_delay $kind -to [get_pins $name] -fields {slew cap input fanout} -digits 3
        }
    }
} msg] } {
    puts "the report on the memory pins failed: $msg"
}
puts "%OL_END_REPORT"
