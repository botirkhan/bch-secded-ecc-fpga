// Testbench for the FPGA harness (rtl/ecc_harness.sv): runs both lanes for NCYC cycles
// (with random run gaps), requests a report, decodes the UART output and writes the text
// to OUT. scripts/run_regression.py parses it and compares every counter with the Python
// model of the same random streams (model/ecc.py: harness_model).
//
// Plusargs: SEED=<hex64> MODE=<0..3> NCYC=<cycles> RUNGAP=<percent> OUT=<file>
`timescale 1ns/1ps
module tb_harness;
  localparam int CPB = 4;                    // UART clocks per bit (fast for simulation)

  logic        clk = 1'b0;
  logic        rst_n = 1'b0;
  logic        run = 1'b0;
  logic [63:0] seed;
  logic [1:0]  mode;
  logic        report_req = 1'b0;
  logic        txd, fail_sd, fail_bch, reporting;
  always #5 clk = ~clk;

  ecc_harness #(.CLKS_PER_BIT(CPB), .REPORT_EVERY(0)) dut (
    .clk, .rst_n, .run, .seed, .mode, .report_req,
    .uart_txd(txd), .fail_sd, .fail_bch, .reporting);

  int    fo, ncyc, rungap, m, lines = 0;
  string outf;

  initial begin
    if (!$value$plusargs("SEED=%h", seed))   seed   = 64'd1;
    if (!$value$plusargs("MODE=%d", m))      m      = 0;
    if (!$value$plusargs("NCYC=%d", ncyc))   ncyc   = 20000;
    if (!$value$plusargs("RUNGAP=%d", rungap)) rungap = 0;
    if (!$value$plusargs("OUT=%s", outf))    outf   = "harness_out.txt";
    mode = m[1:0];
`ifdef VERILATOR
    void'($urandom(seed[31:0]));
`else
    process::self().srandom(seed[31:0]);
`endif
    fo = $fopen(outf, "w");
    repeat (3) @(negedge clk);
    rst_n = 1'b1;
    for (int i = 0; i < ncyc; i++) begin
      @(negedge clk);
      run = ($urandom_range(99) >= rungap);
    end
    @(negedge clk);
    run = 1'b0;
    repeat (20) @(negedge clk);               // let the pipelines drain
    report_req = 1'b1;
    @(negedge clk);
    report_req = 1'b0;
  end

  // UART receiver: sample in the middle of each bit
  initial begin
    logic [7:0] ch;
    @(posedge rst_n);
    forever begin
      @(negedge txd);
      repeat (CPB / 2) @(posedge clk);
      if (txd == 1'b0) begin
        for (int b = 0; b < 8; b++) begin
          repeat (CPB) @(posedge clk);
          ch[b] = txd;
        end
        repeat (CPB) @(posedge clk);
        if (txd !== 1'b1) $fdisplay(fo, "FRAMING_ERROR");
        $fwrite(fo, "%c", ch);
        if (ch == 8'h0A) begin
          lines++;
          if (lines == 2) begin
            $fdisplay(fo, "END fail_sd=%0d fail_bch=%0d", fail_sd, fail_bch);
            $fclose(fo);
            $finish;
          end
        end
      end
    end
  end

  initial begin
    #(64'd5_000_000_000);
    $fdisplay(fo, "WATCHDOG");
    $fclose(fo);
    $finish;
  end
endmodule
