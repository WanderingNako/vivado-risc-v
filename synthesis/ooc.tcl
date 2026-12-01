# Arguments: top part RTL period_ns Vivado_threads has_clock
lassign $argv top part rtl period threads has_clock
set_param general.maxThreads $threads
read_verilog -sv $rtl

# Read constraints before synthesis. A virtual clock covers combinational tops.
set xdc [open constraints.xdc w]
if {$has_clock} {
    puts $xdc "create_clock -name ooc -period $period \[get_ports clock\]"
} else {
    puts $xdc "create_clock -name ooc -period $period"
}
puts $xdc {set_input_delay -clock ooc 0.0 [get_ports -filter {DIRECTION == IN && NAME != clock}]}
puts $xdc {set_output_delay -clock ooc 0.0 [all_outputs]}
close $xdc
read_xdc constraints.xdc
synth_design -top $top -part $part -mode out_of_context

report_utilization -file utilization.rpt
report_timing_summary -report_unconstrained -file timing_summary.rpt
report_timing -delay_type max -max_paths 5 -file critical_paths.rpt
set path [get_timing_paths -delay_type max -max_paths 1]
if {[llength $path] != 1} {error "No constrained setup path for $top"}
set out [open path.tsv w]
puts $out "delay_ns\tslack_ns\tstartpoint\tendpoint"
puts $out "[get_property DATAPATH_DELAY $path]\t[get_property SLACK $path]\t[get_property STARTPOINT_PIN $path]\t[get_property ENDPOINT_PIN $path]"
close $out
