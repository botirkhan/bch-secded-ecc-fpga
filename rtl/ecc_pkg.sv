// Shared constants and GF(2^6) helpers for the SECDED and BCH codecs.
package ecc_pkg;

  // ---- code parameters
  localparam int SD_K  = 64;
  localparam int SD_N  = 72;
  localparam int BCH_N = 63;
  localparam int BCH_K = 51;
  localparam int BCH_R = 12;

  // ---- pipeline latencies (cycles from in_valid to out_valid)
  localparam int SECDED_ENC_LAT = 1;
  localparam int SECDED_DEC_LAT = 2;
  localparam int BCH_ENC_LAT    = 1;
  localparam int BCH_DEC_LAT    = 9;

`include "ecc_tables.svh"

  // GF(2^6), p(x) = x^6 + x + 1. Multiply by alpha: shift left, reduce with 0x03.
  function automatic logic [5:0] gf_xtime(input logic [5:0] a);
    gf_xtime = {a[4:0], 1'b0} ^ (a[5] ? 6'b000011 : 6'b000000);
  endfunction

  // General multiplier (shift-and-add, MSB first).
  function automatic logic [5:0] gf_mul(input logic [5:0] a, input logic [5:0] b);
    logic [5:0] r;
    r = '0;
    for (int i = 5; i >= 0; i--) begin
      r = gf_xtime(r);
      if (b[i]) r = r ^ a;
    end
    gf_mul = r;
  endfunction

  // alpha^e for any integer e (reduced mod 63). Used with constant arguments only.
  function automatic logic [5:0] alpha_pow(input int e);
    logic [5:0] r;
    int k;
    k = ((e % 63) + 63) % 63;
    r = 6'd1;
    for (int i = 0; i < 63; i++)
      if (i < k) r = gf_xtime(r);
    alpha_pow = r;
  endfunction

  // x^(12+j) mod g(x): parity contribution of BCH data bit j.
  function automatic logic [11:0] bch_par_row(input int j, input logic [12:0] g);
    logic [12:0] r;
    r = 13'd1;
    for (int i = 0; i < 63; i++)
      if (i < 12 + j) begin
        r = {r[11:0], 1'b0};
        if (r[12]) r = r ^ g;
      end
    bch_par_row = r[11:0];
  endfunction

endpackage
