// 8N1 UART transmitter.
module uart_tx #(
  parameter int CLKS_PER_BIT = 868          // 100 MHz / 115200
) (
  input  logic       clk,
  input  logic       rst_n,
  input  logic       start,
  input  logic [7:0] data,
  output logic       busy,
  output logic       txd
);
  logic [9:0]  sh;
  logic [3:0]  nbits;
  localparam int CW = $clog2(CLKS_PER_BIT + 1);
  logic [CW-1:0] cnt;

  assign busy = (nbits != 0);

  always_ff @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      sh <= '1; nbits <= '0; cnt <= '0; txd <= 1'b1;
    end else if (nbits == 0) begin
      txd <= 1'b1;
      if (start) begin
        sh    <= {1'b1, data, 1'b0};
        nbits <= 4'd10;
        cnt   <= '0;
      end
    end else begin
      txd <= sh[0];
      if (cnt == CW'(CLKS_PER_BIT - 1)) begin
        cnt   <= '0;
        sh    <= {1'b1, sh[9:1]};
        nbits <= nbits - 4'd1;
      end else begin
        cnt <= cnt + 1'b1;
      end
    end
endmodule
