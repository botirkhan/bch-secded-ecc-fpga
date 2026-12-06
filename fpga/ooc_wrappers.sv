// Out-of-context timing wrappers: register every input so the block's input logic
// (syndrome / parity XOR trees) is timed register to register. Outputs are already
// registered inside each block.
module ooc_secded_enc (input logic clk, rst_n, iv, input logic [63:0] d,
                       output logic ov, output logic [71:0] cw);
  logic v_q; logic [63:0] d_q;
  always_ff @(posedge clk) begin v_q <= iv; d_q <= d; end
  secded72_enc u (.clk, .rst_n, .in_valid(v_q), .in_data(d_q), .out_valid(ov), .out_cw(cw));
endmodule

module ooc_secded_dec (input logic clk, rst_n, iv, input logic [71:0] cw,
                       output logic ov, output logic [63:0] d, output logic c, u);
  logic v_q; logic [71:0] cw_q;
  always_ff @(posedge clk) begin v_q <= iv; cw_q <= cw; end
  secded72_dec dut (.clk, .rst_n, .in_valid(v_q), .in_cw(cw_q), .out_valid(ov),
                    .out_data(d), .out_corrected(c), .out_uncorrectable(u));
endmodule

module ooc_bch_enc (input logic clk, rst_n, iv, input logic [50:0] d,
                    output logic ov, output logic [62:0] cw);
  logic v_q; logic [50:0] d_q;
  always_ff @(posedge clk) begin v_q <= iv; d_q <= d; end
  bch63_enc u (.clk, .rst_n, .in_valid(v_q), .in_data(d_q), .out_valid(ov), .out_cw(cw));
endmodule

module ooc_bch_dec (input logic clk, rst_n, iv, input logic [62:0] cw,
                    output logic ov, output logic [50:0] d, output logic c, u,
                    output logic [1:0] n);
  logic v_q; logic [62:0] cw_q;
  always_ff @(posedge clk) begin v_q <= iv; cw_q <= cw; end
  bch63_dec dut (.clk, .rst_n, .in_valid(v_q), .in_cw(cw_q), .out_valid(ov),
                 .out_data(d), .out_corrected(c), .out_uncorrectable(u), .out_nerr(n));
endmodule
