// Nexys A7-100T top level for the ECC error-injection harness.
//   SW[1:0]  error mode (0: 0-3 random errors per word, 1..3: fixed number of errors)
//   SW[2]    run (stream one word per cycle through each lane)
//   BTNC     send a report now (one is also sent every second)
//   LED[0]   SECDED lane fail (a <= 1-bit error was mishandled; should stay off)
//   LED[1]   BCH lane fail    (a <= 2-bit error was mishandled; should stay off)
//   LED[2]   UART report in progress
//   LED[3]   run
//   UART_RXD_OUT  115200 8N1 report lines -> scripts/uart_logger.py
module nexys_a7_top #(
  parameter logic [63:0] SEED = 64'h0123456789ABCDEF
) (
  input  logic       CLK100MHZ,
  input  logic       CPU_RESETN,
  input  logic [3:0] SW,
  input  logic       BTNC,
  output logic [3:0] LED,
  output logic       UART_RXD_OUT
);
  logic       clk;
  logic [2:0] rst_sync;
  logic       rst_n;
  assign clk = CLK100MHZ;

  always_ff @(posedge clk or negedge CPU_RESETN)
    if (!CPU_RESETN) rst_sync <= '0;
    else             rst_sync <= {rst_sync[1:0], 1'b1};
  assign rst_n = rst_sync[2];

  // synchronise the switches and the button; one report per button press edge
  logic [3:0] sw_s1, sw_s2;
  logic [2:0] btn_s;
  always_ff @(posedge clk) begin
    sw_s1 <= SW;
    sw_s2 <= sw_s1;
    btn_s <= {btn_s[1:0], BTNC};
  end

  logic fail_sd, fail_bch, reporting;
  ecc_harness #(.CLKS_PER_BIT(868), .REPORT_EVERY(100_000_000)) u_h (
    .clk, .rst_n,
    .run(sw_s2[2]), .seed(SEED), .mode(sw_s2[1:0]),
    .report_req(btn_s[1] & ~btn_s[2]),
    .uart_txd(UART_RXD_OUT), .fail_sd, .fail_bch, .reporting);

  assign LED = {sw_s2[2], reporting, fail_bch, fail_sd};
endmodule
