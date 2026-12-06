"""Bit-exact Python reference model for the ECC codecs and the FPGA error-injection harness.

Codes
  * Hsiao SECDED (72,64): 64 data bits + 8 check bits, odd-weight H columns.
    Codeword bits [63:0] = data, [71:64] = check bits.
  * Binary BCH(63,51), t = 2, over GF(2^6) with p(x) = x^6 + x + 1.
    Codeword bit i = coefficient of x^i. Parity in bits [11:0], data in bits [62:12]
    (data bit j is the coefficient of x^(12+j)), systematic encoding.
    Decoder: syndromes S1..S4, inversionless Berlekamp-Massey (4 iterations, the same
    truncated 3-coefficient registers as the RTL), Chien search over all 63 positions.

Every function here mirrors the RTL exactly, including what it does on uncorrectable
patterns, so the testbench can compare outputs bit for bit.
"""
from itertools import combinations
import random

# ----------------------------------------------------------------------------- GF(2^6)
M = 6
N_GF = (1 << M) - 1          # 63
PRIM = 0b1000011             # x^6 + x + 1

EXP = [0] * (2 * N_GF)
LOG = [-1] * (1 << M)
_x = 1
for _i in range(N_GF):
    EXP[_i] = _x
    LOG[_x] = _i
    _x <<= 1
    if _x & (1 << M):
        _x ^= PRIM
for _i in range(N_GF, 2 * N_GF):
    EXP[_i] = EXP[_i - N_GF]


def gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return EXP[LOG[a] + LOG[b]]


def gf_mul_shift(a, b):
    """Shift-and-add multiply, written the way the RTL function does it."""
    r = 0
    for i in range(M - 1, -1, -1):
        r <<= 1
        if r & (1 << M):
            r ^= PRIM
        if (b >> i) & 1:
            r ^= a
    return r


def alpha(e):
    return EXP[e % N_GF]


# ----------------------------------------------------------------------------- Hsiao SECDED
SD_K, SD_R, SD_N = 64, 8, 72


def _hsiao_columns():
    """56 weight-3 columns (lexicographic), then 8 weight-5 columns picked greedily so the
    row weights (XOR-tree sizes) stay as even as possible."""
    cols = []
    for c in combinations(range(8), 3):
        cols.append(sum(1 << b for b in c))
    row = [sum((c >> r) & 1 for c in cols) for r in range(8)]
    cand = [sum(1 << b for b in c) for c in combinations(range(8), 5)]
    for _ in range(8):
        best = min(cand, key=lambda c: (sum(row[r] for r in range(8) if (c >> r) & 1), c))
        cand.remove(best)
        cols.append(best)
        for r in range(8):
            row[r] += (best >> r) & 1
    return cols


HCOL = _hsiao_columns()                      # data columns d0..d63
HCOL_ALL = HCOL + [1 << j for j in range(8)]  # plus check-bit columns c0..c7
COL_TO_POS = {c: i for i, c in enumerate(HCOL_ALL)}


def secded_check(data):
    c = 0
    for i in range(SD_K):
        if (data >> i) & 1:
            c ^= HCOL[i]
    return c


def secded_encode(data):
    return data | (secded_check(data) << SD_K)


def secded_decode(cw):
    """Returns (data_out, corrected, uncorrectable, syndrome)."""
    data = cw & ((1 << SD_K) - 1)
    chk = cw >> SD_K
    s = chk ^ secded_check(data)
    if s == 0:
        return data, 0, 0, s
    if bin(s).count("1") & 1:
        pos = COL_TO_POS.get(s)
        if pos is None:
            return data, 0, 1, s          # odd syndrome matching no column: >=3 errors
        if pos < SD_K:
            data ^= 1 << pos
        return data, 1, 0, s              # single error (data or check bit) corrected
    return data, 0, 1, s                  # even, nonzero: double error detected


# ----------------------------------------------------------------------------- BCH(63,51)
BCH_N, BCH_K, BCH_T = 63, 51, 2
BCH_R = BCH_N - BCH_K       # 12


def _poly_mul_gf2(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a <<= 1
        b >>= 1
    return r


def _minimal_poly(e):
    """Minimal polynomial of alpha^e over GF(2), as an int bitmask."""
    conj = []
    x = e % N_GF
    while x not in conj:
        conj.append(x)
        x = (2 * x) % N_GF
    poly = [1]                     # coefficients in GF(2^6), low first
    for c in conj:
        root = alpha(c)
        new = [0] * (len(poly) + 1)
        for i, p in enumerate(poly):
            new[i + 1] ^= p
            new[i] ^= gf_mul(p, root)
        poly = new
    assert all(p in (0, 1) for p in poly)
    return sum(p << i for i, p in enumerate(poly))


M1 = _minimal_poly(1)
M3 = _minimal_poly(3)
G = _poly_mul_gf2(M1, M3)          # generator polynomial, degree 12
assert G.bit_length() - 1 == BCH_R


def _poly_mod_gf2(a, m):
    dm = m.bit_length() - 1
    while a.bit_length() - 1 >= dm:
        a ^= m << (a.bit_length() - 1 - dm)
    return a


BCH_PAR_ROWS = [_poly_mod_gf2(1 << (BCH_R + j), G) for j in range(BCH_K)]


def bch_encode(data):
    par = 0
    for j in range(BCH_K):
        if (data >> j) & 1:
            par ^= BCH_PAR_ROWS[j]
    return (data << BCH_R) | par


def bch_syndromes(cw):
    s1 = s3 = 0
    for i in range(BCH_N):
        if (cw >> i) & 1:
            s1 ^= alpha(i)
            s3 ^= alpha(3 * i)
    s2 = gf_mul(s1, s1)
    s4 = gf_mul(s2, s2)
    return [s1, s2, s3, s4]


def bch_ibm(S):
    """Inversionless Berlekamp-Massey, 2t = 4 iterations, 3-coefficient registers.
    Returns (Lambda[0..2], L). Mirrors rtl/bch63_dec.sv stage for stage."""
    lam = [1, 0, 0]
    b = [1, 0, 0]
    L = 0
    gamma = 1
    for r in range(2 * BCH_T):
        # discrepancy delta = sum_i lam_i * S_{r+1-i}   (S index 1-based)
        delta = 0
        for i in range(BCH_T + 1):
            j = r + 1 - i
            if 1 <= j <= 2 * BCH_T:
                delta ^= gf_mul(lam[i], S[j - 1])
        xb = [0, b[0], b[1]]
        new = [gf_mul(gamma, lam[i]) ^ gf_mul(delta, xb[i]) for i in range(3)]
        if delta != 0 and 2 * L <= r:
            b = lam[:]
            L = r + 1 - L
            gamma = delta
        else:
            b = xb
        lam = new
    return lam, L


def bch_chien(lam):
    """Error mask over all 63 positions: position i is in error iff Lambda(alpha^-i) == 0."""
    mask = 0
    roots = 0
    for i in range(BCH_N):
        v = lam[0] ^ gf_mul(lam[1], alpha(-i)) ^ gf_mul(lam[2], alpha(-2 * i))
        if v == 0:
            mask |= 1 << i
            roots += 1
    return mask, roots


def bch_decode(cw):
    """Returns (data_out, corrected, uncorrectable, nerr).
    corrected = 1 when 1..2 errors were found and fixed; uncorrectable = 1 when the
    syndromes are nonzero but the locator degree is > 2 or its root count != degree."""
    S = bch_syndromes(cw)
    data = cw >> BCH_R
    if S[0] == 0 and S[2] == 0:
        return data, 0, 0, 0
    lam, L = bch_ibm(S)
    mask, roots = bch_chien(lam)
    if L <= BCH_T and roots == L:
        return (cw ^ mask) >> BCH_R, 1, 0, L
    return data, 0, 1, 0


def peterson_locator(S):
    """Closed-form t=2 locator, used only as an independent cross-check in tests."""
    s1, _, s3, _ = S
    if s1 == 0:
        return None
    if s3 == gf_mul(s1, gf_mul(s1, s1)):
        return [1, s1, 0]
    inv_s1 = EXP[(N_GF - LOG[s1]) % N_GF]
    return [1, s1, gf_mul(s3 ^ gf_mul(s1, gf_mul(s1, s1)), inv_s1)]


# ----------------------------------------------------------------------------- vectors
def flip(cw, positions):
    for p in positions:
        cw ^= 1 << p
    return cw


def make_vectors(seed, exhaustive_words=2, n_rand3=3000, n_rand4=1000, n_clean=500):
    """Decoder test vectors: exhaustive 1- and 2-bit errors over a few random words,
    plus random 3- and 4-bit errors and clean words. Returns dict code -> list of
    (data, codeword_in, nerr_injected)."""
    rng = random.Random(seed)
    out = {}
    for code, k, n, enc in (("secded", SD_K, SD_N, secded_encode),
                            ("bch", BCH_K, BCH_N, bch_encode)):
        v = []
        for _ in range(n_clean):
            d = rng.getrandbits(k)
            v.append((d, enc(d), 0))
        for _ in range(exhaustive_words):
            d = rng.getrandbits(k)
            c = enc(d)
            for p in range(n):
                v.append((d, flip(c, [p]), 1))
            for p in combinations(range(n), 2):
                v.append((d, flip(c, p), 2))
        for w, cnt in ((3, n_rand3), (4, n_rand4)):
            for _ in range(cnt):
                d = rng.getrandbits(k)
                v.append((d, flip(enc(d), rng.sample(range(n), w)), w))
        # corner data patterns
        for d in (0, (1 << k) - 1, int("01" * (k // 2 + 1), 2) & ((1 << k) - 1)):
            c = enc(d)
            v.append((d, c, 0))
            v.append((d, flip(c, [0]), 1))
            v.append((d, flip(c, [n - 1]), 1))
            v.append((d, flip(c, [0, n - 1]), 2))
        rng.shuffle(v)
        out[code] = v
    return out


# ----------------------------------------------------------------------------- harness model
MASK64 = (1 << 64) - 1
SEED_XOR = {"S": (0x9E3779B97F4A7C15, 0xD1B54A32D192ED03),
            "B": (0xC2B2AE3D27D4EB4F, 0x94D049BB133111EB)}


def xorshift64(x):
    """Marsaglia xorshift64 (13, 7, 17). Same as ecc_harness.sv."""
    x ^= (x << 13) & MASK64
    x ^= x >> 7
    x ^= (x << 17) & MASK64
    return x


def rotl32(x):
    return ((x << 32) | (x >> 32)) & MASK64


def harness_seeds(seed):
    """Initial (data, error) generator states per codec from a 64-bit seed. Zero -> 1."""
    out = {}
    for code, (cd, ce) in SEED_XOR.items():
        out[code] = ((seed ^ cd) or 1, (rotl32(seed) ^ ce) or 1)
    return out


def scale(r16, n):
    """(r16 * n) >> 16: maps a 16-bit random number to 0..n-1 without a divider."""
    return (r16 * n) >> 16


def pick_positions(r, n, weight):
    """Up to 3 distinct error positions from a 64-bit random word (same as RTL)."""
    p1 = scale(r & 0xFFFF, n)
    p2 = (p1 + 1 + scale((r >> 16) & 0xFFFF, n - 1)) % n
    p3 = (p1 + 1 + scale((r >> 32) & 0xFFFF, n - 1)) % n
    if p3 == p2:
        p3 = (p3 + 1) % n
        if p3 == p1:
            p3 = (p3 + 1) % n
    return [p1, p2, p3][:weight]


def harness_weight(mode, r):
    """mode 0: weight = r[49:48] (0..3 uniformly); modes 1..3: fixed weight."""
    return (r >> 48) & 3 if mode == 0 else mode


def harness_model(seed, mode, nwords):
    """Counters the harness must report after nwords words, for both codecs.
    Each codec has its own data LFSR and error LFSR so the streams are independent."""
    res = {}
    for code, k, n, enc, dec, t in (("S", SD_K, SD_N, secded_encode, secded_decode, 1),
                                    ("B", BCH_K, BCH_N, bch_encode, bch_decode, 2)):
        dseed, eseed = harness_seeds(seed)[code]
        ds, es = dseed, eseed
        cnt = {k_: 0 for k_ in ("words", "w0", "w1", "w2", "w3", "clean", "corr", "det", "silent", "fail")}
        for _ in range(nwords):
            data = ds & ((1 << k) - 1)
            r = es
            w = harness_weight(mode, r)
            cw = flip(enc(data), pick_positions(r, n, w))
            out, corr, unc = dec(cw)[:3]
            cnt["words"] += 1
            cnt[f"w{w}"] += 1
            if unc:
                cnt["det"] += 1
            elif out != data:
                cnt["silent"] += 1
            elif corr:
                cnt["corr"] += 1
            else:
                cnt["clean"] += 1
            if w <= t and (out != data or unc or (corr != (w > 0))):
                cnt["fail"] += 1
            ds = xorshift64(ds)
            es = xorshift64(es)
        res[code] = cnt
    return res


REPORT_FIELDS = ["cyc", "words", "w0", "w1", "w2", "w3", "clean", "corr", "det", "silent", "fail"]


def parse_report(text):
    """Parse harness UART report lines 'S|B <11 hex fields>'. Returns list of (code, dict)."""
    reps = []
    for line in text.splitlines():
        p = line.strip().split()
        if len(p) == 1 + len(REPORT_FIELDS) and p[0] in ("S", "B"):
            try:
                reps.append((p[0], {f: int(x, 16) for f, x in zip(REPORT_FIELDS, p[1:])}))
            except ValueError:
                pass
    return reps
