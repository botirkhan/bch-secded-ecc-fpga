// Vector testbench for all four codec blocks (xsim and Verilator --timing).
// Reads Python-generated vectors (one "<data_hex> <codeword_hex>" line each), drives
// the encoder with data and the decoder with the (possibly corrupted) codeword in the
// same cycle, with random idle gaps, and writes every output with its latency.
// scripts/run_regression.py compares those outputs with model/ecc.py bit for bit.
//
// Plusargs: SD=<file> BCH=<file> OUT=<file> SEED=<n> GAP=<percent idle cycles>
// Inputs are driven and outputs sampled on the falling edge.
`timescale 1ns/1ps
module tb_codec;
  logic clk = 1'b0;
  logic rst_n = 1'b0;
  always #5 clk = ~clk;

  // ---------------- DUTs
  logic        sd_iv;  logic [63:0] sd_d;  logic [71:0] sd_cw;
  logic        sde_v;  logic [71:0] sde_cw;
  logic        sdd_v;  logic [63:0] sdd_d; logic sdd_c, sdd_u;
  logic        bc_iv;  logic [50:0] bc_d;  logic [62:0] bc_cw;
  logic        bce_v;  logic [62:0] bce_cw;
  logic        bcd_v;  logic [50:0] bcd_d; logic bcd_c, bcd_u; logic [1:0] bcd_n;

  secded72_enc u_sde (.clk, .rst_n, .in_valid(sd_iv), .in_data(sd_d), .out_valid(sde_v), .out_cw(sde_cw));
  secded72_dec u_sdd (.clk, .rst_n, .in_valid(sd_iv), .in_cw(sd_cw), .out_valid(sdd_v),
                      .out_data(sdd_d), .out_corrected(sdd_c), .out_uncorrectable(sdd_u));
  bch63_enc    u_bce (.clk, .rst_n, .in_valid(bc_iv), .in_data(bc_d), .out_valid(bce_v), .out_cw(bce_cw));
  bch63_dec    u_bcd (.clk, .rst_n, .in_valid(bc_iv), .in_cw(bc_cw), .out_valid(bcd_v),
                      .out_data(bcd_d), .out_corrected(bcd_c), .out_uncorrectable(bcd_u), .out_nerr(bcd_n));

  // ---------------- vectors
  logic [63:0] sdv_d [$];  logic [71:0] sdv_c [$];
  logic [50:0] bcv_d [$];  logic [62:0] bcv_c [$];

  int unsigned cyc = 0;
  int unsigned sd_in_cyc [$];
  int unsigned bc_in_cyc [$];
  int          fo;
  int          gap, seed;
  int          sd_ne = 0, sd_nd = 0, bc_ne = 0, bc_nd = 0;   // outputs seen
  int          bad_flags = 0;

  task automatic load(input string fn, input bit is_bch);
    int fd, n;
    logic [71:0] d, c;
    fd = $fopen(fn, "r");
    if (fd == 0) begin
      $display("TB_ERROR cannot open %s", fn);
      $finish;
    end
    while (!$feof(fd)) begin
      n = $fscanf(fd, "%h %h\n", d, c);
      if (n == 2) begin
        if (is_bch) begin bcv_d.push_back(d[50:0]); bcv_c.push_back(c[62:0]); end
        else        begin sdv_d.push_back(d[63:0]); sdv_c.push_back(c);       end
      end
    end
    $fclose(fd);
  endtask

  initial begin
    string sdf, bcf, outf;
    if (!$value$plusargs("SD=%s", sdf))   sdf  = "vec_sd.txt";
    if (!$value$plusargs("BCH=%s", bcf))  bcf  = "vec_bch.txt";
    if (!$value$plusargs("OUT=%s", outf)) outf = "out.txt";
    if (!$value$plusargs("SEED=%d", seed)) seed = 1;
    if (!$value$plusargs("GAP=%d", gap))   gap  = 0;
`ifdef VERILATOR
    void'($urandom(seed));
`else
    process::self().srandom(seed);
`endif
    load(sdf, 0);
    load(bcf, 1);
    fo = $fopen(outf, "w");
    $fdisplay(fo, "N %0d %0d", sdv_d.size(), bcv_d.size());
  end

  always @(posedge clk) cyc <= cyc + 1;

  // ---------------- drive (falling edge)
  int sd_i = 0, bc_i = 0;
  initial begin
    sd_iv = 0; bc_iv = 0; sd_d = '0; sd_cw = '0; bc_d = '0; bc_cw = '0;
    repeat (3) @(negedge clk);
    rst_n = 1'b1;
    repeat (2) @(negedge clk);
    while (sd_i < sdv_d.size() || bc_i < bcv_d.size()) begin
      @(negedge clk);
      sd_iv = 1'b0;
      bc_iv = 1'b0;
      if (sd_i < sdv_d.size() && ($urandom_range(99) >= gap)) begin
        sd_iv = 1'b1; sd_d = sdv_d[sd_i]; sd_cw = sdv_c[sd_i];
        sd_in_cyc.push_back(cyc);
        sd_i++;
      end
      if (bc_i < bcv_d.size() && ($urandom_range(99) >= gap)) begin
        bc_iv = 1'b1; bc_d = bcv_d[bc_i]; bc_cw = bcv_c[bc_i];
        bc_in_cyc.push_back(cyc);
        bc_i++;
      end
    end
    @(negedge clk);
    sd_iv = 1'b0;
    bc_iv = 1'b0;
  end

  // ---------------- monitor (falling edge)
  always @(negedge clk) if (rst_n) begin
    if (sde_v) begin
      $fdisplay(fo, "SE %0d %0d %h", sd_ne, cyc - sd_in_cyc[sd_ne], sde_cw);
      sd_ne++;
    end
    if (sdd_v) begin
      $fdisplay(fo, "SD %0d %0d %h %0d %0d", sd_nd, cyc - sd_in_cyc[sd_nd], sdd_d, sdd_c, sdd_u);
      if (sdd_c && sdd_u) bad_flags++;
      sd_nd++;
    end
    if (bce_v) begin
      $fdisplay(fo, "BE %0d %0d %h", bc_ne, cyc - bc_in_cyc[bc_ne], bce_cw);
      bc_ne++;
    end
    if (bcd_v) begin
      $fdisplay(fo, "BD %0d %0d %h %0d %0d %0d", bc_nd, cyc - bc_in_cyc[bc_nd], bcd_d, bcd_c, bcd_u, bcd_n);
      if (bcd_c && bcd_u) bad_flags++;
      bc_nd++;
    end
    if (sd_ne == sdv_d.size() && sd_nd == sdv_d.size() &&
        bc_ne == bcv_d.size() && bc_nd == bcv_d.size() && sdv_d.size() > 0) begin
      $fdisplay(fo, "END %0d %0d", cyc, bad_flags);
      $fclose(fo);
      $finish;
    end
  end

  // watchdog
  initial begin
    #(64'd2_000_000_000);
    $display("TB_ERROR watchdog");
    $fdisplay(fo, "WATCHDOG");
    $fclose(fo);
    $finish;
  end
endmodule
