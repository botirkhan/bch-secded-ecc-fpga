// Hsiao (72,64) SECDED decoder. One word per cycle, 2-cycle latency.
//   stage 1: syndrome = received check bits ^ check bits recomputed from received data
//   stage 2: syndrome 0          -> clean
//            odd, matches column -> single error corrected (data or check bit)
//            odd, no match       -> uncorrectable (>= 3 errors)
//            even, nonzero       -> double error detected (uncorrectable)
module secded72_dec
  import ecc_pkg::*;
(
  input  logic        clk,
  input  logic        rst_n,
  input  logic        in_valid,
  input  logic [71:0] in_cw,
  output logic        out_valid,
  output logic [63:0] out_data,
  output logic        out_corrected,
  output logic        out_uncorrectable
);
  // H column used by the decoder for data bit i (the BUG_ define corrupts one of them).
  function automatic logic [7:0] dec_col(input int i);
`ifdef BUG_SECDED_HCOL
    dec_col = (i == 37) ? HCOL[38] : HCOL[i];
`else
    dec_col = HCOL[i];
`endif
  endfunction

  // ---- stage 1: syndrome
  logic [7:0]  syn_c;
  logic        v1;
  logic [63:0] d1;
  logic [7:0]  s1;

  always_comb begin
    syn_c = in_cw[71:64];
    for (int i = 0; i < SD_K; i++)
      if (in_cw[i]) syn_c = syn_c ^ dec_col(i);
  end

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) v1 <= 1'b0;
    else        v1 <= in_valid;

  always_ff @(posedge clk)
    if (in_valid) begin
      d1 <= in_cw[63:0];
      s1 <= syn_c;
    end

  // ---- stage 2: classify and correct
  logic [63:0] flip;
  logic        hit, odd, nz, corr_c, unc_c;

  always_comb begin
    flip = '0;
    hit  = 1'b0;
    for (int i = 0; i < SD_K; i++)
      if (s1 == dec_col(i)) begin
        flip[i] = 1'b1;
        hit     = 1'b1;
      end
`ifndef BUG_SECDED_CHKPOS
    for (int j = 0; j < 8; j++)
      if (s1 == (8'd1 << j)) hit = 1'b1;          // error in a check bit: data is fine
`endif
    odd = ^s1;
    nz  = |s1;
`ifdef BUG_SECDED_NOMATCH
    corr_c = odd;                                  // odd syndrome always "corrected"
`else
    corr_c = odd & hit;
`endif
`ifdef BUG_SECDED_DED
    unc_c  = odd & ~corr_c;                        // even syndrome ignored
`else
    unc_c  = nz & ~corr_c;
`endif
  end

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) out_valid <= 1'b0;
    else        out_valid <= v1;

  always_ff @(posedge clk)
    if (v1) begin
      out_data          <= corr_c ? (d1 ^ flip) : d1;
      out_corrected     <= corr_c;
      out_uncorrectable <= unc_c;
    end
endmodule
