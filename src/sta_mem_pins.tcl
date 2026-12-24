# Report only. The flow's timing analysis sources this file in every corner
# (STA_EXTRA_CORNER_TCL_FILE). It writes, for the data, address and control inputs of the four
# memory macros, some of which get edges slower than the macro's timing tables go, what the
# analysis has for them: the slack of the setup and the hold check at each, and the whole path
# to the worst of layout run 16. Nothing is changed, and an error in here does not stop the
# analysis.
puts "%OL_CREATE_REPORT mem_pins.rpt"
if { [catch {
    set pins {}
    foreach pat {A_DIN* A_ADDR* A_BM* A_MEN A_WEN A_REN} {
        catch { set pins [concat $pins [get_pins core.mem*.sram/$pat]] }
    }
    puts "inputs of the memory macros looked at: [llength $pins]"
    foreach kind {max min} {
        puts "--- $kind: slack at the memory inputs, worst first"
        report_checks -path_delay $kind -to $pins -format end -group_path_count 200 -unique_paths_to_endpoint -sort_by_slack -digits 3
    }
    foreach name {core.mem1.sram/A_DIN[9]} {
        foreach kind {max min} {
            puts "--- $kind: the path to $name"
            report_checks -path_delay $kind -to [get_pins $name] -fields {slew cap input fanout} -digits 3
        }
    }
} msg] } {
    puts "the report on the memory pins failed: $msg"
}
puts "%OL_END_REPORT"
