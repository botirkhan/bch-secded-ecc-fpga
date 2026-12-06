// One error-injection lane of the FPGA harness: random data -> encoder -> inject 0..3
// bit errors at random distinct positions -> decoder -> compare with the original data
// and count the outcome. One word per cycle while run is high.
//
// IS_BCH = 0: Hsiao SECDED (72,64), t = 1.   IS_BCH = 1: BCH(63,51), t = 2.
// Random numbers come from two xorshift64 generators (data and errors), seeded from
// the seed input exactly like model/ecc.py: harness_seeds().
module ecc_lane
  import ecc_pkg::*;
#(
  parameter bit          IS_BCH  = 0,
  parameter logic [63:0] SEED_XD = 64'h9E3779B97F4A7C15,   // data generator seed xor
  parameter logic [63:0] SEED_XE = 64'hD1B54A32D192ED03    // error generator seed xor
) (
  input  logic        clk,
  input  logic        rst_n,
  input  logic        run,
  input  logic [63:0] seed,
  input  logic [1:0]  mode,          // 0: weight 0..3 random, 1..3: fixed weight
  output logic [31:0] c_words,
  output logic [31:0] c_w [4],
  output logic [31:0] c_clean,
  output logic [31:0] c_corr,
  output logic [31:0] c_det,
  output logic [31:0] c_silent,
  output logic [31:0] c_fail
);
  localparam int N   = IS_BCH ? BCH_N : SD_N;
  localparam int K   = IS_BCH ? BCH_K : SD_K;
  localparam int T   = IS_BCH ? 2 : 1;
  localparam int LAT = 3 + (IS_BCH ? BCH_DEC_LAT : SECDED_DEC_LAT);   // gen->enc->dec

  function automatic logic [63:0] xs64(input logic [63:0] x);
    logic [63:0] y;
    y = x ^ (x << 13);
    y = y ^ (y >> 7);
    y = y ^ (y << 17);
    xs64 = y;
  endfunction

  function automatic logic [6:0] scale(input logic [15:0] r, input int n);
    logic [22:0] p;
    p = 23'(r) * 23'(n);
    scale = p[22:16];
  endfunction

  function automatic logic [6:0] addmod(input logic [6:0] a, input logic [6:0] b);
    logic [7:0] s;
    s = 8'(a) + 8'(b);
    addmod = (s >= 8'(N)) ? 7'(s - 8'(N)) : s[6:0];
  endfunction

  // ---------------------------------------------------------- generators
  logic [63:0] ds, es;
  logic [63:0] seed_d, seed_e;
  assign seed_d = ((seed ^ SEED_XD) == 64'd0) ? 64'd1 : (seed ^ SEED_XD);
  assign seed_e = (({seed[31:0], seed[63:32]} ^ SEED_XE) == 64'd0) ? 64'd1
                : ({seed[31:0], seed[63:32]} ^ SEED_XE);

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ds <= seed_d;
      es <= seed_e;
    end else if (run) begin
      ds <= xs64(ds);
      es <= xs64(es);
    end

  // ---------------------------------------------------------- stage A0: scale randoms
  logic         v0;
  logic [K-1:0] d0;
  logic [6:0]   sc1, sc2, sc3;
  logic [1:0]   w0, w_c;
  assign w_c = (mode == 2'd0) ? es[49:48] : mode;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) v0 <= 1'b0;
    else        v0 <= run;
  always_ff @(posedge clk)
    if (run) begin
      d0  <= ds[K-1:0];
      sc1 <= scale(es[15:0], N);
      sc2 <= scale(es[31:16], N - 1);
      sc3 <= scale(es[47:32], N - 1);
      w0  <= w_c;
    end

  // ---------------------------------------------------------- stage A: distinct positions
  logic [6:0] p2, p3, p3a;
  always_comb begin
    p2  = addmod(sc1, 7'd1 + sc2);
    p3a = addmod(sc1, 7'd1 + sc3);
    p3  = p3a;
`ifndef BUG_HARN_POS
    if (p3a == p2) begin
      p3 = addmod(p3a, 7'd1);
      if (addmod(p3a, 7'd1) == sc1) p3 = addmod(p3a, 7'd2);
    end
`endif
  end

  logic         va;
  logic [K-1:0] da;
  logic [6:0]   pa1, pa2, pa3;
  logic [1:0]   wa;
  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) va <= 1'b0;
    else        va <= v0;
  always_ff @(posedge clk)
    if (v0) begin
      da <= d0;
      pa1 <= sc1; pa2 <= p2; pa3 <= p3;
      wa <= w0;
    end

  // ---------------------------------------------------------- stage B: encode + mask
  logic         vb;
  logic [N-1:0] cw_b, mask_b;
  logic [N-1:0] mask_c;
  always_comb begin
    mask_c = '0;
    if (wa >= 2'd1) mask_c = mask_c | (N'(1) << pa1);
    if (wa >= 2'd2) mask_c = mask_c | (N'(1) << pa2);
    if (wa >= 2'd3) mask_c = mask_c | (N'(1) << pa3);
  end
  always_ff @(posedge clk)
    if (va) mask_b <= mask_c;

  logic [N-1:0] dec_in;
  logic         dv;
  logic [K-1:0] dout;
  logic         dcorr, dunc;

  if (IS_BCH) begin : g_bch
    bch63_enc u_enc (.clk, .rst_n, .in_valid(va), .in_data(da), .out_valid(vb), .out_cw(cw_b));
    logic [1:0] nerr_unused;
    bch63_dec u_dec (.clk, .rst_n, .in_valid(vb), .in_cw(dec_in), .out_valid(dv),
                     .out_data(dout), .out_corrected(dcorr), .out_uncorrectable(dunc),
                     .out_nerr(nerr_unused));
  end else begin : g_sd
    secded72_enc u_enc (.clk, .rst_n, .in_valid(va), .in_data(da), .out_valid(vb), .out_cw(cw_b));
    secded72_dec u_dec (.clk, .rst_n, .in_valid(vb), .in_cw(dec_in), .out_valid(dv),
                        .out_data(dout), .out_corrected(dcorr), .out_uncorrectable(dunc));
  end
  assign dec_in = cw_b ^ mask_b;

  // ---------------------------------------------------------- reference delay line
  logic [K-1:0] dref [LAT];
  logic [1:0]   wref [LAT];
  always_ff @(posedge clk) begin
    if (run) begin
      dref[0] <= ds[K-1:0];
      wref[0] <= w_c;
    end
    for (int i = 1; i < LAT; i++) begin
      dref[i] <= dref[i-1];
      wref[i] <= wref[i-1];
    end
  end
  // Fixed-latency pipeline: the decoder's registers load only on valid but its valid bits
  // shift every cycle, so dref[LAT-1] lines up with the decoder output even with run gaps.

  // ---------------------------------------------------------- counters
  logic [K-1:0] exp_d;
  logic [1:0]   exp_w;
  assign exp_d = dref[LAT-1];
  assign exp_w = wref[LAT-1];

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      c_words <= '0; c_clean <= '0; c_corr <= '0; c_det <= '0; c_silent <= '0; c_fail <= '0;
      for (int i = 0; i < 4; i++) c_w[i] <= '0;
    end else if (dv) begin
      c_words      <= c_words + 1;
      c_w[exp_w]   <= c_w[exp_w] + 1;
      if (dunc)                c_det    <= c_det + 1;
      else if (dout != exp_d)  c_silent <= c_silent + 1;
      else if (dcorr)          c_corr   <= c_corr + 1;
      else                     c_clean  <= c_clean + 1;
      if ((32'(exp_w) <= 32'(T)) && ((dout != exp_d) || dunc || (dcorr != (exp_w != 2'd0))))
        c_fail <= c_fail + 1;
    end
endmodule
