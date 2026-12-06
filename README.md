# BCH & SECDED ECC Codecs with an FPGA Error-Injection Harness (SystemVerilog)

![ci](https://github.com/botirkhan/bch-secded-ecc-fpga/actions/workflows/ci.yml/badge.svg)

Two error-correcting codes of the kind used in DRAM and NAND flash controllers, written as
fully pipelined SystemVerilog blocks that take **one codeword per clock**:

* **Hsiao SECDED (72,64)**: single-error correct, double-error detect for 64-bit words
  (8 check bits, odd-weight H columns, every H row has weight 27).
* **Binary BCH(63,51), t = 2**: corrects any 2 bit errors in a 63-bit word. The decoder
  computes syndromes, runs an **inversionless Berlekamp-Massey** solver (one iteration per
  pipeline stage), and does a fully parallel **Chien search** over all 63 positions.

Every block is checked **bit for bit against a Python reference model**
([model/ecc.py](model/ecc.py)), including what it does with patterns it cannot correct.
An FPGA harness for the Artix-7 (Nexys A7) injects random bit errors into both codecs at
full rate, counts corrected, detected and miscorrected words, and reports over UART to a
Python logger.

## Results

| | |
|---|---|
| Correction | **100% of all 1-bit errors** corrected by SECDED and **100% of all 1- and 2-bit errors** by BCH (2,352 + 64,584 exhaustive patterns); **100% of 2-bit errors detected** by SECDED (81,816) |
| Beyond t (measured) | SECDED detects 44.0% of 3-bit and 99.2% of 4-bit errors; BCH detects 52.6% of 3-bit and 51.5% of 4-bit errors (the rest decode to a different codeword, as expected for d = 5) |
| Bit-exact vs Python | **8/8 seeds pass**: 120,192 SECDED + 100,608 BCH vectors with random idle gaps, **1,425,408 checks, 0 mismatches** (codewords, data, flags, BCH error count, latency) |
| FPGA harness (sim) | **8/8 runs pass**: 577,232 words through both lanes in 4 error modes, all 176 UART-reported counters equal the Python model, 0 fails |
| Throughput | 1 word/cycle per block. Fmax (Artix-7, out of context, timing met): SECDED enc 413 MHz / dec 370 MHz, BCH enc 373 MHz / dec **201 MHz** = **10.3 Gb/s** BCH data rate |
| Latency | SECDED encode 1 + decode 2 cycles; BCH encode 1 + decode 9 cycles |
| Size | SECDED decoder 144 LUTs; BCH decoder 901 LUTs / 928 FFs; no DSP or BRAM in the codecs |
| Nexys A7 build | full harness (both lanes + UART) meets **100 MHz** (WNS +1.670 ns, Fmax est. 120 MHz), 2,309 LUTs / 3,355 FFs, bitstream built: 6.4 Gb/s SECDED + 5.1 Gb/s BCH data through the decoders at 100 MHz. **Not yet run on a board.** |
| Mutation testing | **10/10 injected bugs caught** |
| CI (GitHub Actions) | model tests, Verilator lint, Verilator vectors + harness (clean must pass, 10 mutants must fail) |

Full tables: [docs/test_results.md](docs/test_results.md) · [docs/synth_results.md](docs/synth_results.md) · [docs/mutation_results.md](docs/mutation_results.md)

## Block diagram

```
                      SECDED (72,64)                                 BCH(63,51) t=2
data[63:0] -> [XOR trees: 8 check bits] -> cw[71:0]     data[50:0] -> [XOR of x^(12+j) mod g(x)] -> cw[62:0]
                     1 cycle                                              1 cycle

cw[71:0] -> [syndrome] -> [match column / parity class] -> data, corrected, uncorrectable     (2 cycles)

cw[62:0] -> [S1,S3; S2=S1^2, S4=S2^2] -> [iBM r=0] -> [iBM r=1] -> [iBM r=2] -> [iBM r=3]
         -> [Chien: Lambda(alpha^-i)==0, i=0..62] -> [9 x popcount7] -> [sum] -> [L<=2 && roots==L ? fix : flag]
                                                                   data, corrected, uncorrectable, nerr  (9 cycles)
```

* GF(2^6) uses p(x) = x^6 + x + 1. The generator polynomial g(x) = m1(x) m3(x) =
  `0x1539` (degree 12) is derived in Python, and the encoder's per-bit remainders are
  computed at elaboration from it.
* Berlekamp-Massey keeps Lambda(x) and B(x) as 3-coefficient registers. The decoder flags
  a word uncorrectable when deg(Lambda) > 2 or the number of Chien roots differs from
  deg(Lambda). Because the Python model uses the same truncated registers, outputs for 3- and
  4-error patterns (miscorrect vs detect) match exactly too.

## FPGA harness

```
xorshift64 data ─► encoder ─► XOR error mask ─► decoder ─► compare with delayed data ─► counters ─► UART
xorshift64 errors ─► 0..3 distinct positions ─┘                                                  (both lanes)
```

`rtl/ecc_harness.sv` runs a SECDED lane and a BCH lane side by side, each at one word per
cycle. Switches pick the error mode: 0 to 3 errors per word at random, or a fixed 1, 2 or 3.
Every second, or when BTNC is pressed, all counters are latched in one cycle and sent as two
ASCII lines at 115200 baud:

```
S <cycles> <words> <w0> <w1> <w2> <w3> <clean> <corrected> <detected> <miscorrected> <fail>
B ...same for the BCH lane...
```

`fail` counts words with no more than t errors that were not returned correctly; LED0/LED1
light if it is ever nonzero. [scripts/uart_logger.py](scripts/uart_logger.py) reads the port
(or a capture), prints words per cycle, data throughput and error rates, and writes a CSV.
With `--check-seed` it also compares every counter with the Python model of the same random
streams.

**Status:** the harness is implemented for the Nexys A7 (bitstream built, timing in the
Results table) and verified in simulation, where the UART report is decoded and every counter must
equal the model. It has **not been run on a board yet**, so there are no hardware
measurements in this README.

## Verification

* **Codec vectors** ([tb/tb_codec.sv](tb/tb_codec.sv)): per seed, every 1-bit and 2-bit error
  pattern on 4 random words, 3,000 random 3-bit and 1,000 random 4-bit patterns, 500 clean
  words and corner data, for both codes. Inputs have random idle gaps. The script checks each
  encoder codeword, decoded word, the corrected/uncorrectable flags, the BCH error count and
  the latency.
* **Harness** ([tb/tb_harness.sv](tb/tb_harness.sv)): runs both lanes (optionally with random
  `run` gaps), decodes the UART report in the testbench, and compares all 20 counters with
  `harness_model()`.
* **Mutation testing**: 10 bugs injected with `BUG_*` defines (wrong H column, missed
  check-bit error, no DED, wrong generator tap, S3 missing a bit, wrong BM length condition,
  Chien off by one, no root-count check, repeated error position in the harness). Each one
  must make a check fail.
* **Model unit tests** ([tests/test_ecc.py](tests/test_ecc.py)): field axioms, g(x) divides
  x^63+1, Hsiao column properties, all 1/2-bit patterns, and BM against the closed-form
  Peterson locator for all 1,953 double-error patterns.
* **CI** (GitHub Actions): model tests, Verilator `-Wall` lint, and a Verilator matrix where
  the clean design must pass and each of the 10 mutants must fail. The clean job also runs the
  UART logger on the simulated report.

## Run it

Windows with Vivado 2026.1 (the scripts find `settings64.bat`):

```
run_sim.bat                 :: full xsim regression + mutants, then the Vivado builds
python scripts\run_regression.py --seeds 2 --mutate
python scripts\run_synth.py --only ooc_bch_dec
python scripts\uart_logger.py --port COM5          :: live board (pip install pyserial)
```

Linux / CI:

```
pytest -q tests
python scripts/run_regression.py --sim verilator --only clean --seeds 2 --hseeds 1
```

## Layout

| path | what |
|---|---|
| `model/ecc.py` | GF(2^6), Hsiao SECDED, BCH(63,51) encoder / iBM / Chien, vector generator, harness model, report parser |
| `rtl/` | `ecc_pkg`, `secded72_enc/dec`, `bch63_enc/dec`, `ecc_lane`, `ecc_harness`, `uart_tx`, generated `ecc_tables.svh` |
| `fpga/` | Nexys A7 top + XDC, out-of-context timing wrappers |
| `tb/` | codec vector testbench, harness testbench |
| `scripts/` | regression, Vivado builds, table generator, UART logger |
| `docs/`, `reports/` | results tables, Vivado reports, JUnit + JSON |

MIT license.
