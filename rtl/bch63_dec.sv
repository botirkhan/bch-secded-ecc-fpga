// BCH(63,51) t=2 decoder, fully pipelined: one 63-bit word per cycle, 9-cycle latency.
//
//   stage 1     syndromes S1 = r(alpha), S3 = r(alpha^3)   (S2 = S1^2, S4 = S2^2)
//   stages 2-5  inversionless Berlekamp-Massey, one iteration per stage (2t = 4)
//   stage 6     parallel Chien search: Lambda(alpha^-i) == 0 for all 63 positions
//   stages 7-8  root count: popcount of 9 groups of 7 root flags, then their sum
//   stage 9     correct if deg(Lambda) = L <= 2 and #roots == L, else flag uncorrectable
//
// Lambda and B are kept as 3-coefficient registers (degree <= t), exactly like the
// Python model (model/ecc.py: bch_ibm), so uncorrectable patterns also match bit for bit.
module bch63_dec
  import ecc_pkg::*;
(
  input  logic        clk,
  input  logic        rst_n,
  input  logic        in_valid,
  input  logic [62:0] in_cw,
  output logic        out_valid,
  output logic [50:0] out_data,
  output logic        out_corrected,
  output logic        out_uncorrectable,
  output logic [1:0]  out_nerr
);
  typedef struct packed {
    logic [62:0] cw;
    logic [5:0]  s1, s2, s3, s4;
    logic [5:0]  l0, l1, l2;      // Lambda(x)
    logic [5:0]  b0, b1, b2;      // B(x)
    logic [5:0]  g;               // gamma
    logic [2:0]  L;
  } bm_t;

  // ---------------------------------------------------------------- stage 1: syndromes
  logic [5:0] a1 [BCH_N];
  logic [5:0] a3 [BCH_N];
  for (genvar i = 0; i < BCH_N; i++) begin : g_alpha
    assign a1[i] = alpha_pow(i);
    assign a3[i] = alpha_pow(3 * i);
  end

  logic [5:0] s1_c, s3_c;
  always_comb begin
    s1_c = '0;
    s3_c = '0;
    for (int i = 0; i < BCH_N; i++)
      if (in_cw[i]) s1_c = s1_c ^ a1[i];
`ifdef BUG_BCH_S3
    for (int i = 0; i < BCH_N - 1; i++)           // bit 62 left out of S3
`else
    for (int i = 0; i < BCH_N; i++)
`endif
      if (in_cw[i]) s3_c = s3_c ^ a3[i];
  end

  logic [4:0] v;                 // valid per pipeline register (stages 1..5)
  bm_t        st [5];            // st[0] after syndromes, st[r+1] after BM iteration r

  always_ff @(posedge clk)
    if (in_valid) begin
      st[0].cw <= in_cw;
      st[0].s1 <= s1_c;
      st[0].s2 <= gf_mul(s1_c, s1_c);
      st[0].s3 <= s3_c;
      st[0].s4 <= gf_mul(gf_mul(s1_c, s1_c), gf_mul(s1_c, s1_c));
      st[0].l0 <= 6'd1; st[0].l1 <= '0; st[0].l2 <= '0;
      st[0].b0 <= 6'd1; st[0].b1 <= '0; st[0].b2 <= '0;
      st[0].g  <= 6'd1;
      st[0].L  <= '0;
    end

  // ------------------------------------------------- stages 2-5: Berlekamp-Massey
  function automatic logic [5:0] syn(input bm_t s, input int j);
    case (j)
      1:       syn = s.s1;
      2:       syn = s.s2;
      3:       syn = s.s3;
      4:       syn = s.s4;
      default: syn = 6'd0;
    endcase
  endfunction

  for (genvar r = 0; r < 4; r++) begin : g_bm
    bm_t        cur, nxt;
    logic [5:0] delta;
    logic       upd;
    assign cur = st[r];
    always_comb begin
      delta = gf_mul(cur.l0, syn(cur, r + 1)) ^ gf_mul(cur.l1, syn(cur, r)) ^
              gf_mul(cur.l2, syn(cur, r - 1));
`ifdef BUG_BCH_BM
      upd = (delta != 6'd0) && ({cur.L, 1'b0} < 4'(r));
`else
      upd = (delta != 6'd0) && ({cur.L, 1'b0} <= 4'(r));
`endif
      nxt    = cur;
      nxt.l0 = gf_mul(cur.g, cur.l0);
      nxt.l1 = gf_mul(cur.g, cur.l1) ^ gf_mul(delta, cur.b0);
      nxt.l2 = gf_mul(cur.g, cur.l2) ^ gf_mul(delta, cur.b1);
      if (upd) begin
        nxt.b0 = cur.l0; nxt.b1 = cur.l1; nxt.b2 = cur.l2;
        nxt.L  = 3'(r + 1) - cur.L;
        nxt.g  = delta;
      end else begin
        nxt.b0 = '0; nxt.b1 = cur.b0; nxt.b2 = cur.b1;
      end
    end
    always_ff @(posedge clk)
      if (v[r]) st[r+1] <= nxt;
  end

  // ---------------------------------------------------- stage 6: Chien search
  logic [5:0] an1 [BCH_N];
  logic [5:0] an2 [BCH_N];
  for (genvar i = 0; i < BCH_N; i++) begin : g_chien_const
`ifdef BUG_BCH_CHIEN
    assign an1[i] = alpha_pow(-(i + 1));
    assign an2[i] = alpha_pow(-2 * (i + 1));
`else
    assign an1[i] = alpha_pow(-i);
    assign an2[i] = alpha_pow(-2 * i);
`endif
  end

  bm_t        f;
  logic [62:0] mask_c;
  assign f = st[4];

  always_comb
    for (int i = 0; i < BCH_N; i++)
      mask_c[i] = ((f.l0 ^ gf_mul(f.l1, an1[i]) ^ gf_mul(f.l2, an2[i])) == 6'd0);

  logic        v6, v7, v8;
  logic [62:0] cw6, mask6, cw7, mask7, cw8, mask8;
  logic [2:0]  grp_c [9];
  logic [2:0]  grp7 [9];
  logic [5:0]  roots_c, roots8;
  logic [2:0]  L6, L7, L8;
  logic        nz6, nz7, nz8;

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      v   <= '0;
      v6  <= 1'b0;
      v7  <= 1'b0;
      v8  <= 1'b0;
      out_valid <= 1'b0;
    end else begin
      v         <= {v[3:0], in_valid};
      v6        <= v[4];
      v7        <= v6;
      v8        <= v7;
      out_valid <= v8;
    end

  always_ff @(posedge clk)
    if (v[4]) begin
      cw6    <= f.cw;
      mask6  <= mask_c;
      L6     <= f.L;
      nz6    <= (f.s1 != 6'd0) || (f.s3 != 6'd0);
    end

  // ------------------------------------- stages 7-8: root count (9 groups of 7, then sum)
  always_comb
    for (int g = 0; g < 9; g++) begin
      grp_c[g] = '0;
      for (int i = 0; i < 7; i++)
        grp_c[g] = grp_c[g] + 3'(mask6[7*g + i]);
    end

  always_ff @(posedge clk)
    if (v6) begin
      cw7   <= cw6;
      mask7 <= mask6;
      grp7  <= grp_c;
      L7    <= L6;
      nz7   <= nz6;
    end

  always_comb begin
    roots_c = '0;
    for (int g = 0; g < 9; g++)
      roots_c = roots_c + 6'(grp7[g]);
  end

  always_ff @(posedge clk)
    if (v7) begin
      cw8    <= cw7;
      mask8  <= mask7;
      roots8 <= roots_c;
      L8     <= L7;
      nz8    <= nz7;
    end

  // ---------------------------------------------------- stage 9: correct / flag
  logic ok_c;
`ifdef BUG_BCH_ROOTCNT
  assign ok_c = (L8 <= 3'd2);
`else
  assign ok_c = (L8 <= 3'd2) && (roots8 == {3'b000, L8});
`endif

  always_ff @(posedge clk)
    if (v8) begin
      if (!nz8) begin
        out_data <= cw8[62:12]; out_corrected <= 1'b0; out_uncorrectable <= 1'b0; out_nerr <= 2'd0;
      end else if (ok_c) begin
        out_data <= cw8[62:12] ^ mask8[62:12];
        out_corrected <= 1'b1; out_uncorrectable <= 1'b0; out_nerr <= L8[1:0];
      end else begin
        out_data <= cw8[62:12]; out_corrected <= 1'b0; out_uncorrectable <= 1'b1; out_nerr <= 2'd0;
      end
    end
endmodule
