// FPGA error-injection harness: a SECDED lane and a BCH lane run side by side at one word
// per cycle each. On report_req (or every REPORT_EVERY cycles) all counters are latched
// in the same cycle and sent over the UART as two ASCII lines:
//
//   S <cyc> <words> <w0> <w1> <w2> <w3> <clean> <corr> <det> <silent> <fail>\r\n
//   B <same fields for the BCH lane>\r\n
//
// (8 uppercase hex digits per field). scripts/uart_logger.py turns them into throughput
// and error-rate numbers and can check them against the Python model bit for bit.
module ecc_harness #(
  parameter int CLKS_PER_BIT = 868,
  parameter int REPORT_EVERY = 0           // cycles between automatic reports, 0 = off
) (
  input  logic        clk,
  input  logic        rst_n,
  input  logic        run,
  input  logic [63:0] seed,
  input  logic [1:0]  mode,
  input  logic        report_req,          // single-cycle pulse
  output logic        uart_txd,
  output logic        fail_sd,             // sticky: a <= t error pattern was mishandled
  output logic        fail_bch,
  output logic        reporting
);
  localparam int NF = 11;

  logic [31:0] cyc;
  logic [31:0] sd_words, sd_clean, sd_corr, sd_det, sd_silent, sd_fail;
  logic [31:0] sd_w [4];
  logic [31:0] bc_words, bc_clean, bc_corr, bc_det, bc_silent, bc_fail;
  logic [31:0] bc_w [4];

  ecc_lane #(.IS_BCH(1'b0), .SEED_XD(64'h9E3779B97F4A7C15), .SEED_XE(64'hD1B54A32D192ED03)) u_sd (
    .clk, .rst_n, .run, .seed, .mode,
    .c_words(sd_words), .c_w(sd_w), .c_clean(sd_clean), .c_corr(sd_corr),
    .c_det(sd_det), .c_silent(sd_silent), .c_fail(sd_fail));

  ecc_lane #(.IS_BCH(1'b1), .SEED_XD(64'hC2B2AE3D27D4EB4F), .SEED_XE(64'h94D049BB133111EB)) u_bch (
    .clk, .rst_n, .run, .seed, .mode,
    .c_words(bc_words), .c_w(bc_w), .c_clean(bc_clean), .c_corr(bc_corr),
    .c_det(bc_det), .c_silent(bc_silent), .c_fail(bc_fail));

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) cyc <= '0;
    else        cyc <= cyc + 1;

  assign fail_sd  = (sd_fail != 0);
  assign fail_bch = (bc_fail != 0);

  // ---------------------------------------------------------- report trigger + snapshot
  logic [31:0] auto_cnt;
  logic        auto_hit;
  if (REPORT_EVERY > 0) begin : g_auto
    always_ff @(posedge clk or negedge rst_n)
      if (!rst_n)                              auto_cnt <= '0;
      else if (auto_cnt == REPORT_EVERY - 1)   auto_cnt <= '0;
      else                                     auto_cnt <= auto_cnt + 1;
    assign auto_hit = (auto_cnt == REPORT_EVERY - 1);
  end else begin : g_noauto
    assign auto_cnt = '0;
    assign auto_hit = 1'b0;
  end

  logic [31:0] snap [2][NF];
  logic        go;
  assign go = (report_req || auto_hit) && !reporting;

  always_ff @(posedge clk)
    if (go) begin
      snap[0][0] <= cyc;       snap[1][0] <= cyc;
      snap[0][1] <= sd_words;  snap[1][1] <= bc_words;
      for (int i = 0; i < 4; i++) begin
        snap[0][2+i] <= sd_w[i];
        snap[1][2+i] <= bc_w[i];
      end
      snap[0][6]  <= sd_clean;  snap[1][6]  <= bc_clean;
      snap[0][7]  <= sd_corr;   snap[1][7]  <= bc_corr;
      snap[0][8]  <= sd_det;    snap[1][8]  <= bc_det;
      snap[0][9]  <= sd_silent; snap[1][9]  <= bc_silent;
      snap[0][10] <= sd_fail;   snap[1][10] <= bc_fail;
    end

  // ---------------------------------------------------------- character sequencer
  // Per line: letter, then NF x (space + 8 hex digits), then CR, LF.
  typedef enum logic [2:0] {IDLE, LETTER, SPACE, HEX, CR, LF} ph_t;
  ph_t        ph;
  logic       line;          // 0 = S, 1 = B
  logic [3:0] fld;
  logic [2:0] nib;
  logic       tx_start, tx_busy, tx_wait;
  logic [7:0] tx_char;

  function automatic logic [7:0] hexc(input logic [3:0] n);
    hexc = (n < 4'd10) ? (8'h30 + 8'(n)) : (8'h37 + 8'(n));
  endfunction

  logic [31:0] cur_field;
  logic [3:0]  cur_nib;
  assign cur_field = snap[line][fld];
  assign cur_nib   = cur_field[4*(7-nib) +: 4];

  always_comb begin
    case (ph)
      LETTER:  tx_char = line ? 8'h42 : 8'h53;   // 'B' : 'S'
      SPACE:   tx_char = 8'h20;
      HEX:     tx_char = hexc(cur_nib);
      CR:      tx_char = 8'h0D;
      LF:      tx_char = 8'h0A;
      default: tx_char = 8'h00;
    endcase
  end

  assign reporting = (ph != IDLE);
  assign tx_start  = reporting && !tx_busy && !tx_wait;

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      ph <= IDLE; line <= 1'b0; fld <= '0; nib <= '0; tx_wait <= 1'b0;
    end else begin
      tx_wait <= 1'b0;
      if (ph == IDLE) begin
        if (go) begin
          ph <= LETTER; line <= 1'b0; fld <= '0; nib <= '0;
        end
      end else if (tx_start) begin
        tx_wait <= 1'b1;                       // give uart_tx a cycle to raise busy
        case (ph)
          LETTER: ph <= SPACE;
          SPACE:  begin ph <= HEX; nib <= '0; end
          HEX:    if (nib == 3'd7) begin
                    if (fld == 4'(NF - 1)) ph <= CR;
                    else begin fld <= fld + 4'd1; ph <= SPACE; end
                  end else nib <= nib + 3'd1;
          CR:     ph <= LF;
          LF:     if (line) ph <= IDLE;
                  else begin line <= 1'b1; fld <= '0; ph <= LETTER; end
          default: ph <= IDLE;
        endcase
      end
    end

  uart_tx #(.CLKS_PER_BIT(CLKS_PER_BIT)) u_tx (
    .clk, .rst_n, .start(tx_start), .data(tx_char), .busy(tx_busy), .txd(uart_txd));
endmodule
