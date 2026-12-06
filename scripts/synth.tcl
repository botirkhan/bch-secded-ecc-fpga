# Vivado batch implementation on Artix-7 (Nexys A7 part xc7a100tcsg324-1).
#   vivado -mode batch -source scripts/synth.tcl -tclargs <top> <period_ns> <out_dir>
# top = nexys_a7_top : full design with pins (fpga/nexys_a7.xdc) + bitstream, 100 MHz
# ooc_* wrapper      : out of context, clock <period_ns> on port clk
set top    [lindex $argv 0]
set period [lindex $argv 1]
set out    [lindex $argv 2]
set root   [file normalize [file dirname [info script]]/..]
file mkdir $out

foreach f {ecc_pkg secded72_enc secded72_dec bch63_enc bch63_dec uart_tx ecc_lane ecc_harness} {
  read_verilog -sv $root/rtl/$f.sv
}
set_property include_dirs $root/rtl [current_fileset]
if {$top eq "nexys_a7_top"} {
  read_verilog -sv $root/fpga/nexys_a7_top.sv
  read_xdc $root/fpga/nexys_a7.xdc
  synth_design -top $top -part xc7a100tcsg324-1 -include_dirs $root/rtl
} else {
  read_verilog -sv $root/fpga/ooc_wrappers.sv
  synth_design -top $top -part xc7a100tcsg324-1 -mode out_of_context -include_dirs $root/rtl
  create_clock -name clk -period $period [get_ports clk]
}
opt_design
place_design
phys_opt_design
route_design

report_utilization       -file $out/utilization.rpt
report_timing_summary    -file $out/timing_summary.rpt -max_paths 5
report_timing -max_paths 1 -nworst 1 -file $out/critical_path.rpt
if {$top eq "nexys_a7_top"} {
  write_bitstream -force $out/nexys_a7_top.bit
}

set crit [get_timing_paths -max_paths 1 -setup]
set fp [open $out/summary.txt w]
puts $fp "period_ns $period"
puts $fp "wns_ns [get_property SLACK $crit]"
puts $fp "logic_levels [get_property LOGIC_LEVELS $crit]"
puts $fp "startpoint [get_property STARTPOINT_PIN $crit]"
puts $fp "endpoint [get_property ENDPOINT_PIN $crit]"
puts $fp "bitstream [file exists $out/nexys_a7_top.bit]"
close $fp
