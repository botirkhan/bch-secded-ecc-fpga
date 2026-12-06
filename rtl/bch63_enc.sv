// Systematic BCH(63,51) encoder, fully parallel: parity = (m(x) * x^12) mod g(x),
// built as an XOR of per-bit remainders computed at elaboration. 1-cycle latency.
// out_cw[62:12] = data, out_cw[11:0] = parity.
module bch63_enc
  import ecc_pkg::*;
(
  input  logic        clk,
  input  logic        rst_n,
  input  logic        in_valid,
  input  logic [50:0] in_data,
  output logic        out_valid,
  output logic [62:0] out_cw
);
`ifdef BUG_BCH_ENC_G
  localparam logic [12:0] G_USED = BCH_G ^ 13'h0010;   // one generator tap wrong
`else
  localparam logic [12:0] G_USED = BCH_G;
`endif

  logic [11:0] rows [BCH_K];
  for (genvar j = 0; j < BCH_K; j++) begin : g_rows
    assign rows[j] = bch_par_row(j, G_USED);
  end

  logic [11:0] par;
  always_comb begin
    par = '0;
    for (int j = 0; j < BCH_K; j++)
      if (in_data[j]) par = par ^ rows[j];
  end

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) out_valid <= 1'b0;
    else        out_valid <= in_valid;

  always_ff @(posedge clk)
    if (in_valid) out_cw <= {in_data, par};
endmodule
