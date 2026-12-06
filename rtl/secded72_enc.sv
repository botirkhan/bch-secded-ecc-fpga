// Hsiao (72,64) SECDED encoder. One word per cycle, 1-cycle latency.
// out_cw[63:0] = data, out_cw[71:64] = check bits.
module secded72_enc
  import ecc_pkg::*;
(
  input  logic        clk,
  input  logic        rst_n,
  input  logic        in_valid,
  input  logic [63:0] in_data,
  output logic        out_valid,
  output logic [71:0] out_cw
);
  logic [7:0] chk;

  always_comb begin
    chk = '0;
    for (int i = 0; i < SD_K; i++)
      if (in_data[i]) chk = chk ^ HCOL[i];
  end

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) out_valid <= 1'b0;
    else        out_valid <= in_valid;

  always_ff @(posedge clk)
    if (in_valid) out_cw <= {chk, in_data};
endmodule
