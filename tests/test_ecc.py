"""Unit tests for the Python reference model (run in CI and locally with pytest)."""
import random
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "model"))
import ecc  # noqa: E402


def test_gf_field():
    assert sorted(ecc.EXP[:63]) == list(range(1, 64))          # alpha is primitive
    rng = random.Random(1)
    for _ in range(2000):
        a, b, c = (rng.randrange(64) for _ in range(3))
        assert ecc.gf_mul(a, b) == ecc.gf_mul_shift(a, b)
        assert ecc.gf_mul(a, b ^ c) == ecc.gf_mul(a, b) ^ ecc.gf_mul(a, c)


def test_bch_generator():
    assert ecc.M1 == 0b1000011
    assert ecc.M3 == 0b1010111
    assert ecc.G == 0x1539
    # g(x) divides x^63 + 1
    assert ecc._poly_mod_gf2((1 << 63) | 1, ecc.G) == 0


def test_hsiao_matrix():
    cols = ecc.HCOL_ALL
    assert len(cols) == 72 and len(set(cols)) == 72
    assert all(bin(c).count("1") % 2 == 1 for c in cols)
    rows = [sum((c >> r) & 1 for c in cols) for r in range(8)]
    assert max(rows) - min(rows) <= 1


def test_encoders_give_zero_syndrome():
    rng = random.Random(2)
    for _ in range(500):
        d = rng.getrandbits(64)
        assert ecc.secded_decode(ecc.secded_encode(d)) == (d, 0, 0, 0)
        d = rng.getrandbits(51)
        cw = ecc.bch_encode(d)
        assert ecc.bch_syndromes(cw) == [0, 0, 0, 0]
        assert ecc._poly_mod_gf2(cw, ecc.G) == 0


def test_secded_all_single_and_double():
    rng = random.Random(3)
    d = rng.getrandbits(64)
    c = ecc.secded_encode(d)
    for p in range(72):
        assert ecc.secded_decode(c ^ (1 << p))[:3] == (d, 1, 0)
    for a, b in combinations(range(72), 2):
        out, corr, unc, _ = ecc.secded_decode(c ^ (1 << a) ^ (1 << b))
        assert (corr, unc) == (0, 1)


def test_bch_all_single_and_double():
    rng = random.Random(4)
    for _ in range(2):
        d = rng.getrandbits(51)
        c = ecc.bch_encode(d)
        for p in range(63):
            assert ecc.bch_decode(c ^ (1 << p)) == (d, 1, 0, 1)
        for a, b in combinations(range(63), 2):
            assert ecc.bch_decode(c ^ (1 << a) ^ (1 << b)) == (d, 1, 0, 2)


def test_bm_matches_peterson():
    """Berlekamp-Massey locator equals the closed-form t=2 locator up to a nonzero scale."""
    c = ecc.bch_encode(0)
    for a, b in combinations(range(63), 2):
        S = ecc.bch_syndromes(c ^ (1 << a) ^ (1 << b))
        lam, L = ecc.bch_ibm(S)
        ref = ecc.peterson_locator(S)
        assert L == 2 and lam[0] != 0
        k = lam[0]
        assert [ecc.gf_mul(k, x) for x in ref] == lam


def test_bch_three_errors_flagged_or_wrong_codeword():
    """With 3 errors (beyond t) the decoder either flags uncorrectable or, since d = 5,
    lands on a different codeword: corrected is set and the data is wrong."""
    rng = random.Random(5)
    for _ in range(2000):
        d = rng.getrandbits(51)
        cw = ecc.flip(ecc.bch_encode(d), rng.sample(range(63), 3))
        out, corr, unc, nerr = ecc.bch_decode(cw)
        assert corr != unc
        if not unc:
            assert out != d and nerr in (1, 2)


def test_harness_positions_distinct():
    rng = random.Random(6)
    for n in (72, 63):
        for _ in range(20000):
            p = ecc.pick_positions(rng.getrandbits(64), n, 3)
            assert len(set(p)) == 3 and all(0 <= x < n for x in p)


def test_harness_model_no_fail():
    for mode in range(4):
        r = ecc.harness_model(7, mode, 1500)
        for code in "SB":
            c = r[code]
            assert c["fail"] == 0
            assert c["clean"] + c["corr"] + c["det"] + c["silent"] == c["words"]
            assert c["w0"] + c["w1"] + c["w2"] + c["w3"] == c["words"]


def test_report_parser():
    line = "S " + " ".join(f"{i:08X}" for i in range(11))
    reps = ecc.parse_report("junk\r\n" + line + "\r\n")
    assert reps == [("S", {f: i for i, f in enumerate(ecc.REPORT_FIELDS)})]
