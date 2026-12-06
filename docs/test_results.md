# Test results (Vivado xsim 2026.1)

## Codec vectors vs Python model

Each seed streams Python-generated vectors through all four blocks with random idle gaps: every 1-bit and 2-bit error pattern on several random words, random 3- and 4-bit patterns, clean words and corner data. Checked per vector: encoder codeword, decoded data, corrected / uncorrectable flags, BCH error count and pipeline latency.

| seed | idle gap % | SECDED vectors | BCH vectors | checks | mismatches | result | sim time |
|---:|---:|---:|---:|---:|---:|---|---:|
| 1 | 0 | 15,024 | 12,576 | 178,176 | 0 | PASS | 4.5 s |

**Total:** 1/1 seeds pass, 15,024 SECDED + 12,576 BCH vectors, 178,176 checks, 0 mismatches.

## Decoder outcome by number of injected errors (all codec seeds, RTL outputs)

| code | errors | words | corrected | detected (uncorrectable) | miscorrected | clean |
|---|---:|---:|---:|---:|---:|---:|
| SECDED | 0 | 503 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 503 (100.0%) |
| SECDED | 1 | 294 | 294 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| SECDED | 2 | 10,227 | 0 (0.0%) | 10,227 (100.0%) | 0 (0.0%) | 0 (0.0%) |
| SECDED | 3 | 3,000 | 0 (0.0%) | 1,331 (44.4%) | 1,669 (55.6%) | 0 (0.0%) |
| SECDED | 4 | 1,000 | 0 (0.0%) | 996 (99.6%) | 4 (0.4%) | 0 (0.0%) |
| BCH | 0 | 503 | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 503 (100.0%) |
| BCH | 1 | 258 | 258 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| BCH | 2 | 7,815 | 7,815 (100.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| BCH | 3 | 3,000 | 0 (0.0%) | 1,619 (54.0%) | 1,381 (46.0%) | 0 (0.0%) |
| BCH | 4 | 1,000 | 0 (0.0%) | 492 (49.2%) | 508 (50.8%) | 0 (0.0%) |

## FPGA harness (UART report vs Python model of the same random streams)

Both lanes run one word per cycle; mode 0 injects 0-3 errors per word at random, modes 1-3 a fixed number. Every counter in the UART report must equal `harness_model()`; `fail` counts words with <= t errors that were not returned correctly and must be 0.

| seed | mode | run gaps % | lane | words | clean | corrected | detected | miscorrected | fail | checks | result |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| `0123456789abcdef` | 0 | 0 | SECDED | 5,000 | 1,190 | 1,294 | 1,859 | 657 | 0 | 22 | PASS |
| `0123456789abcdef` | 0 | 0 | BCH | 5,000 | 1,261 | 2,470 | 678 | 591 | 0 |  |  |
| `0123456789abcdef` | 1 | 0 | SECDED | 5,000 | 0 | 5,000 | 0 | 0 | 0 | 22 | PASS |
| `0123456789abcdef` | 1 | 0 | BCH | 5,000 | 0 | 5,000 | 0 | 0 | 0 |  |  |
| `0123456789abcdef` | 2 | 0 | SECDED | 5,000 | 0 | 0 | 5,000 | 0 | 0 | 22 | PASS |
| `0123456789abcdef` | 2 | 0 | BCH | 5,000 | 0 | 5,000 | 0 | 0 | 0 |  |  |
| `0123456789abcdef` | 3 | 0 | SECDED | 5,000 | 0 | 0 | 2,187 | 2,813 | 0 | 22 | PASS |
| `0123456789abcdef` | 3 | 0 | BCH | 5,000 | 0 | 0 | 2,641 | 2,359 | 0 |  |  |

**Total:** 4/4 harness runs pass, 40,000 words through the two lanes, 88 counter checks.

