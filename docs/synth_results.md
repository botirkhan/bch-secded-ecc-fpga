# Vivado implementation (Artix-7 xc7a100tcsg324-1, Vivado 2026.1)

Placed and routed (opt, place, phys_opt, route). Codec blocks are out of context with registered inputs, so every path is register to register. Fmax estimate = 1 / (period - WNS). Data throughput = data bits per word x Fmax (one word per cycle). LUTs / FFs include the wrapper's input registers.

| block | period | WNS | met | Fmax est. | data throughput at Fmax | LUTs | FFs | DSP | BRAM | logic levels |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| SECDED (72,64) encoder | 2.5 ns | +0.078 ns | yes | 412.9 MHz | 26.43 Gb/s | 45 | 138 | 0 | 0 | 2 |
| SECDED (72,64) encoder | 2.0 ns | -0.535 ns | no | 394.5 MHz | 25.25 Gb/s | 45 | 145 | 0 | 0 | 2 |
| SECDED (72,64) decoder | 3.0 ns | +0.300 ns | yes | 370.4 MHz | 23.71 Gb/s | 144 | 213 | 0 | 0 | 2 |
| SECDED (72,64) decoder | 2.5 ns | -0.096 ns | no | 385.2 MHz | 24.65 Gb/s | 155 | 213 | 0 | 0 | 2 |
| BCH(63,51) encoder | 3.0 ns | +0.318 ns | yes | 372.9 MHz | 19.02 Gb/s | 67 | 116 | 0 | 0 | 3 |
| BCH(63,51) encoder | 2.5 ns | -0.221 ns | no | 367.5 MHz | 18.74 Gb/s | 68 | 120 | 0 | 0 | 3 |
| BCH(63,51) decoder | 5.0 ns | +0.030 ns | yes | 201.2 MHz | 10.26 Gb/s | 901 | 928 | 0 | 0 | 5 |
| BCH(63,51) decoder | 4.0 ns | -0.961 ns | no | 201.6 MHz | 10.28 Gb/s | 970 | 936 | 0 | 0 | 5 |
| Full harness on Nexys A7 (both lanes + UART) | 10.0 ns | +1.670 ns | yes | 120.0 MHz | - | 2,309 | 3,355 | 6 | 0 | 9 |

Critical paths:

- ooc_secded_enc @ 2.5 ns: `d_q_reg[16]/C` -> `u/out_cw_reg[64]/D`
- ooc_secded_enc @ 2.0 ns: `d_q_reg[60]/C` -> `u/out_cw_reg[68]/D`
- ooc_secded_dec @ 3.0 ns: `cw_q_reg[18]/C` -> `dut/s1_reg[5]/D`
- ooc_secded_dec @ 2.5 ns: `cw_q_reg[25]/C` -> `dut/s1_reg[1]/D`
- ooc_bch_enc @ 3.0 ns: `d_q_reg[27]/C` -> `u/out_cw_reg[7]/D`
- ooc_bch_enc @ 2.5 ns: `d_q_reg[27]/C` -> `u/out_cw_reg[0]/D`
- ooc_bch_dec @ 5.0 ns: `dut/g_bm[2].st_reg[3][l1][1]/C` -> `dut/g_bm[3].st_reg[4][l1][5]/D`
- ooc_bch_dec @ 4.0 ns: `dut/g_bm[2].st_reg[3][l2][2]/C` -> `dut/g_bm[3].st_reg[4][l1][5]/D`
- nexys_a7_top @ 10.0 ns: `u_h/u_bch/scale2_return0__0/CLK` -> `u_h/u_bch/pa3_reg[4]/D`
