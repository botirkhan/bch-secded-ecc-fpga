# Test results (Vivado xsim 2026.1)

## Codec vectors vs Python model

Each seed streams Python-generated vectors through all four blocks with random idle gaps: every 1-bit and 2-bit error pattern on several random words, random 3- and 4-bit patterns, clean words and corner data. Checked per vector: encoder codeword, decoded data, corrected / uncorrectable flags, BCH error count and pipeline latency.

| seed | idle gap % | SECDED vectors | BCH vectors | checks | mismatches | result | sim time |
|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | 0 | 15,024 | 12,576 | 178,176 | 0 | PASS | 5.3 s |
| 2 | 10 | 15,024 | 12,576 | 178,176 | 0 | PASS | 4.1 s |
| 3 | 25 | 15,024 | 12,576 | 178,176 | 0 | PASS | 4.0 s |
| 4 | 40 | 15,024 | 12,576 | 178,176 | 0 | PASS | 3.9 s |
| 5 | 5 | 15,024 | 12,576 | 178,176 | 0 | PASS | 3.9 s |
| 6 | 15 | 15,024 | 12,576 | 178,176 | 0 | PASS | 3.9 s |
| 7 | 30 | 15,024 | 12,576 | 178,176 | 0 | PASS | 3.9 s |
| 8 | 50 | 15,024 | 12,576 | 178,176 | 0 | PASS | 4.1 s |

**Total:** 8/8 seeds pass, 120,192 SECDED + 100,608 BCH vectors, 1,425,408 checks, 0 mismatches.

## Decoder outcome by number of injected errors (all codec seeds, RTL outputs)

| code | errors | words | corrected | detected (uncorrectable) | miscorrected | clean |
|---|---:|---:|---:|---:|---:|---:|
| SECDED | 0 | 4,024 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 4,024 (100.0%) |
| SECDED | 1 | 2,352 | 2,352 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| SECDED | 2 | 81,816 | 0 (0.0%) | 81,816 (100.0%) | 0 (0.0%) | 0 (0.0%) |
| SECDED | 3 | 24,000 | 0 (0.0%) | 10,569 (44.0%) | 13,431 (56.0%) | 0 (0.0%) |
| SECDED | 4 | 8,000 | 0 (0.0%) | 7,932 (99.2%) | 68 (0.8%) | 0 (0.0%) |
| BCH | 0 | 4,024 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 4,024 (100.0%) |
| BCH | 1 | 2,064 | 2,064 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| BCH | 2 | 62,520 | 62,520 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| BCH | 3 | 24,000 | 0 (0.0%) | 12,628 (52.6%) | 11,372 (47.4%) | 0 (0.0%) |
| BCH | 4 | 8,000 | 0 (0.0%) | 4,117 (51.5%) | 3,883 (48.5%) | 0 (0.0%) |

## FPGA harness (UART report vs Python model of the same random streams)

Both lanes run one word per cycle; mode 0 injects 0-3 errors per word at random, modes 1-3 a fixed number. Every counter in the UART report must equal `harness_model()`; `fail` counts words with <= t errors that were not returned correctly and must be 0.

| seed | mode | run gaps % | lane | words | clean | corrected | detected | miscorrected | fail | checks | result |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0123456789abcdef` | 0 | 0 | SECDED | 40,000 | 10,022 | 9,953 | 14,434 | 5,591 | 0 | 22 | PASS |
| `0123456789abcdef` | 0 | 0 | BCH | 40,000 | 9,943 | 19,968 | 5,311 | 4,778 | 0 |  |  |
| `0123456789abcdef` | 1 | 0 | SECDED | 40,000 | 0 | 40,000 | 0 | 0 | 0 | 22 | PASS |
| `0123456789abcdef` | 1 | 0 | BCH | 40,000 | 0 | 40,000 | 0 | 0 | 0 |  |  |
| `0123456789abcdef` | 2 | 0 | SECDED | 40,000 | 0 | 0 | 40,000 | 0 | 0 | 22 | PASS |
| `0123456789abcdef` | 2 | 0 | BCH | 40,000 | 0 | 40,000 | 0 | 0 | 0 |  |  |
| `0123456789abcdef` | 3 | 0 | SECDED | 40,000 | 0 | 0 | 17,509 | 22,491 | 0 | 22 | PASS |
| `0123456789abcdef` | 3 | 0 | BCH | 40,000 | 0 | 0 | 20,923 | 19,077 | 0 |  |  |
| `00c0ffee5eed1234` | 0 | 20 | SECDED | 32,154 | 8,064 | 8,055 | 11,436 | 4,599 | 0 | 22 | PASS |
| `00c0ffee5eed1234` | 0 | 20 | BCH | 32,154 | 8,094 | 16,076 | 4,262 | 3,722 | 0 |  |  |
| `00c0ffee5eed1234` | 1 | 20 | SECDED | 32,154 | 0 | 32,154 | 0 | 0 | 0 | 22 | PASS |
| `00c0ffee5eed1234` | 1 | 20 | BCH | 32,154 | 0 | 32,154 | 0 | 0 | 0 |  |  |
| `00c0ffee5eed1234` | 2 | 20 | SECDED | 32,154 | 0 | 0 | 32,154 | 0 | 0 | 22 | PASS |
| `00c0ffee5eed1234` | 2 | 20 | BCH | 32,154 | 0 | 32,154 | 0 | 0 | 0 |  |  |
| `00c0ffee5eed1234` | 3 | 20 | SECDED | 32,154 | 0 | 0 | 13,945 | 18,209 | 0 | 22 | PASS |
| `00c0ffee5eed1234` | 3 | 20 | BCH | 32,154 | 0 | 0 | 16,986 | 15,168 | 0 |  |  |

**Total:** 8/8 harness runs pass, 577,232 words through the two lanes, 176 counter checks.

