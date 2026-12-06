# Mutation results

Each bug is injected with a `BUG_*` define, then run on one codec seed (20% idle gaps) and one harness run (mode 0). Caught = any check fails.

| mutant | bug | caught | first failing check |
|---|---|---|---|
| `BUG_SECDED_HCOL` | SECDED decoder uses the wrong H column for data bit 37 | yes | codec: SD vector 27: (data,corr,unc)=(2b2915e2a02823ec,1,0) != (2b2925e2a02823ec,1,0) [3 errors] |
| `BUG_SECDED_CHKPOS` | SECDED single error in a check bit not recognised (flagged uncorrectable) | yes | codec: SD vector 33: (data,corr,unc)=(68216f2b532135b6,0,1) != (68216f2b532135b6,1,0) [3 errors] |
| `BUG_SECDED_NOMATCH` | SECDED odd syndrome with no matching column reported as corrected | yes | codec: SD vector 1: (data,corr,unc)=(18d7900918bff073,1,0) != (18d7900918bff073,0,1) [3 errors] |
| `BUG_SECDED_DED` | SECDED even (double-error) syndrome not flagged | yes | codec: SD vector 0: (data,corr,unc)=(1fb7f62900375c0c,0,0) != (1fb7f62900375c0c,0,1) [2 errors] |
| `BUG_BCH_ENC_G` | BCH encoder generator polynomial has one wrong tap | yes | codec: BE vector 0: codeword 58b01a01d0120739 != 58b01a01d012041a |
| `BUG_BCH_S3` | BCH syndrome S3 leaves out codeword bit 62 | yes | codec: BD vector 0: (data,corr,unc)=(58b43a01901a0,1,0) != (58b01a01d0120,1,0) [2 errors] |
| `BUG_BCH_BM` | Berlekamp-Massey length-change condition uses < instead of <= | yes | codec: BD vector 0: (data,corr,unc)=(58b01a01901a0,0,1) != (58b01a01d0120,1,0) [2 errors] |
| `BUG_BCH_CHIEN` | Chien search evaluates alpha^-(i+1) (error positions off by one) | yes | codec: BD vector 0: (data,corr,unc)=(58b01a01b01e0,1,0) != (58b01a01d0120,1,0) [2 errors] |
| `BUG_BCH_ROOTCNT` | BCH decoder skips the root-count == deg(Lambda) check | yes | codec: BD vector 9: (data,corr,unc)=(6f44fb1b784e2,1,0) != (6f44fb1b784e2,0,1) [3 errors] |
| `BUG_HARN_POS` | harness: third error position may repeat the second (weight-3 words lose an error) | yes | harness: S.det: rtl 2364 != model 2354 |

**10/10 injected bugs caught.**
