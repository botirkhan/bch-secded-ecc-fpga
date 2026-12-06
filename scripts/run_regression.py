#!/usr/bin/env python3
"""Regression for the SECDED / BCH codecs and the FPGA error-injection harness.

  python scripts/run_regression.py                         # xsim: 8 codec seeds + 8 harness runs
  python scripts/run_regression.py --mutate                # also every injected bug
  python scripts/run_regression.py --seeds 1 --hwords 5000 --mutate
  python scripts/run_regression.py --sim verilator --only BUG_BCH_BM --expect fail   # CI

Codec runs: model/ecc.py generates vectors (all 1- and 2-bit error patterns over several
random words, random 3- and 4-bit patterns, clean words, corner data). tb/tb_codec.sv
streams them through all four blocks with random idle gaps; every encoder codeword,
decoded word, flag and latency is compared with the Python model.

Harness runs: tb/tb_harness.sv runs rtl/ecc_harness.sv (both lanes, random run gaps),
then decodes its UART report; every counter must equal harness_model() for the same seed.

Writes docs/test_results.md, docs/mutation_results.md, reports/junit.xml,
reports/regression.json (not with --only). Exit 0 only if every clean run passes and
every mutant is caught (or, with --only, if the result matches --expect).
"""
import argparse
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from xml.sax.saxutils import escape

print = functools.partial(print, flush=True)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "model"))
import ecc  # noqa: E402

RTL = ["rtl/ecc_pkg.sv", "rtl/secded72_enc.sv", "rtl/secded72_dec.sv", "rtl/bch63_enc.sv",
       "rtl/bch63_dec.sv", "rtl/uart_tx.sv", "rtl/ecc_lane.sv", "rtl/ecc_harness.sv"]
TBS = {"tb_codec": "tb/tb_codec.sv", "tb_harness": "tb/tb_harness.sv"}
LAT = {"SE": 1, "SD": 2, "BE": 1, "BD": 9}
MUTANTS = {
    "BUG_SECDED_HCOL":    "SECDED decoder uses the wrong H column for data bit 37",
    "BUG_SECDED_CHKPOS":  "SECDED single error in a check bit not recognised (flagged uncorrectable)",
    "BUG_SECDED_NOMATCH": "SECDED odd syndrome with no matching column reported as corrected",
    "BUG_SECDED_DED":     "SECDED even (double-error) syndrome not flagged",
    "BUG_BCH_ENC_G":      "BCH encoder generator polynomial has one wrong tap",
    "BUG_BCH_S3":         "BCH syndrome S3 leaves out codeword bit 62",
    "BUG_BCH_BM":         "Berlekamp-Massey length-change condition uses < instead of <=",
    "BUG_BCH_CHIEN":      "Chien search evaluates alpha^-(i+1) (error positions off by one)",
    "BUG_BCH_ROOTCNT":    "BCH decoder skips the root-count == deg(Lambda) check",
    "BUG_HARN_POS":       "harness: third error position may repeat the second (weight-3 words lose an error)",
}
GAPS = [0, 10, 25, 40, 5, 15, 30, 50]


# ----------------------------------------------------------------------------- tools
def tool(name):
    for cand in (name, name + ".bat", name + ".exe"):
        p = shutil.which(cand)
        if p:
            return p
    sys.exit(f"[run] ERROR: {name} not found on PATH")


def sh(cmd, cwd, log, timeout=None):
    with open(log, "a", encoding="utf-8", errors="replace") as f:
        f.write("\n$ " + " ".join(map(str, cmd)) + "\n")
        f.flush()
        try:
            return subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT,
                                  shell=(os.name == "nt"), timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            f.write("TIMEOUT\n")
            return -1


class Sim:
    def __init__(self, kind, build_root):
        self.kind = kind
        self.build_root = build_root

    def build(self, variant):
        d = self.build_root / variant
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
        log = d / "build.log"
        defs = [] if variant == "clean" else [variant]
        srcs = [str(ROOT / s) for s in RTL]
        if self.kind == "xsim":
            cmd = [tool("xvlog"), "-sv", "-i", str(ROOT / "rtl")]
            for x in defs:
                cmd += ["-d", x]
            cmd += srcs + [str(ROOT / t) for t in TBS.values()]
            if sh(cmd, d, log) != 0:
                return None, log
            for top in TBS:
                if sh([tool("xelab"), top, "-s", f"snap_{top}", "-timescale", "1ns/1ps"], d, log) != 0:
                    return None, log
        else:
            for top, tb in TBS.items():
                cmd = ["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style",
                       "-O2", f"-I{ROOT / 'rtl'}", "--top-module", top, "--Mdir", f"obj_{top}",
                       "-o", f"V{top}"] + [f"-D{x}" for x in defs] + srcs + [str(ROOT / tb)]
                if sh(cmd, d, log) != 0:
                    return None, log
        return d, log

    def run(self, d, top, args, tag):
        log = d / f"{tag}.log"
        if log.exists():
            log.unlink()
        t0 = time.time()
        if self.kind == "xsim":
            opts = d / f"{tag}.opts"
            lines = ["-R"]
            for a in args:
                lines += ["-testplusarg", a]
            opts.write_text("\n".join(lines) + "\n")
            sh([tool("xsim"), f"snap_{top}", "-f", opts.name], d, log, timeout=3600)
        else:
            sh([str(d / f"obj_{top}" / f"V{top}")] + [f"+{a}" for a in args], d, log, timeout=3600)
        return log, time.time() - t0


# ----------------------------------------------------------------------------- codec runs
def write_vectors(d, seed, words):
    vec = ecc.make_vectors(seed, exhaustive_words=words)
    sd = d / f"vec_sd_s{seed}.txt"
    bc = d / f"vec_bch_s{seed}.txt"
    sd.write_text("".join(f"{x:016x} {c:018x}\n" for x, c, _ in vec["secded"]))
    bc.write_text("".join(f"{x:013x} {c:016x}\n" for x, c, _ in vec["bch"]))
    return vec, sd, bc


def check_codec(vec, out_path):
    errors = []
    rows = defaultdict(dict)
    ended, bad_flags, cycles = False, 0, 0
    if out_path.exists():
        for line in out_path.read_text().splitlines():
            p = line.split()
            if not p:
                continue
            if p[0] in ("SE", "SD", "BE", "BD"):
                rows[p[0]][int(p[1])] = p[2:]
            elif p[0] == "END":
                ended, cycles, bad_flags = True, int(p[1]), int(p[2])
            elif p[0] == "WATCHDOG":
                errors.append("watchdog")
    if not ended:
        errors.append("simulation did not finish (no END line)")
    if bad_flags:
        errors.append(f"{bad_flags} outputs with corrected and uncorrectable both set")
    checks, mism = 0, Counter()
    outcome = {"secded": Counter(), "bch": Counter()}
    lat_bad = Counter()

    def err(kind, i, msg):
        mism[kind] += 1
        if sum(mism.values()) <= 8:
            errors.append(f"{kind} vector {i}: {msg}")

    for code, ek, dk in (("secded", "SE", "SD"), ("bch", "BE", "BD")):
        enc = ecc.secded_encode if code == "secded" else ecc.bch_encode
        dec = ecc.secded_decode if code == "secded" else ecc.bch_decode
        V = vec[code]
        for kind in (ek, dk):
            if len(rows[kind]) != len(V):
                errors.append(f"{kind}: {len(rows[kind])} outputs for {len(V)} vectors")
        for i, (data, cw, w) in enumerate(V):
            e = rows[ek].get(i)
            if e is not None:
                checks += 2
                if int(e[0]) != LAT[ek]:
                    lat_bad[ek] += 1
                if int(e[1], 16) != enc(data):
                    err(ek, i, f"codeword {e[1]} != {enc(data):x}")
            r = rows[dk].get(i)
            if r is None:
                continue
            exp = dec(cw)
            got_d, got_c, got_u = int(r[1], 16), int(r[2]), int(r[3])
            checks += 4
            if int(r[0]) != LAT[dk]:
                lat_bad[dk] += 1
            if (got_d, got_c, got_u) != tuple(exp[:3]):
                err(dk, i, f"(data,corr,unc)=({got_d:x},{got_c},{got_u}) != "
                           f"({exp[0]:x},{exp[1]},{exp[2]}) [{w} errors]")
            if code == "bch":
                checks += 1
                if int(r[4]) != exp[3]:
                    err(dk, i, f"nerr {r[4]} != {exp[3]}")
            # outcome by injected weight (from the RTL output)
            if got_u:
                o = "detected"
            elif got_d != data:
                o = "miscorrected"
            elif got_c:
                o = "corrected"
            else:
                o = "clean"
            outcome[code][(w, o)] += 1
    for k, n in lat_bad.items():
        errors.append(f"{k}: {n} outputs with latency != {LAT[k]}")
    return errors, checks, sum(mism.values()), outcome, cycles


def codec_run(sim, d, seed, gap, words):
    vec, sd, bc = write_vectors(d, seed, words)
    out = d / f"codec_s{seed}_g{gap}.txt"
    if out.exists():
        out.unlink()
    log, dt = sim.run(d, "tb_codec", [f"SD={sd.name}", f"BCH={bc.name}", f"OUT={out.name}",
                                      f"SEED={seed}", f"GAP={gap}"], f"codec_s{seed}_g{gap}")
    errors, checks, mism, outcome, cycles = check_codec(vec, out)
    return {"kind": "codec", "seed": seed, "gap": gap, "n_secded": len(vec["secded"]),
            "n_bch": len(vec["bch"]), "checks": checks, "mismatches": mism, "cycles": cycles,
            "outcome": {c: {f"{w}:{o}": n for (w, o), n in v.items()} for c, v in outcome.items()},
            "errors": errors, "pass": not errors, "time_s": round(dt, 1), "log": log.name}


# ----------------------------------------------------------------------------- harness runs
def harness_run(sim, d, seed, mode, ncyc, rungap):
    tag = f"harness_s{seed:x}_m{mode}_g{rungap}"
    out = d / f"{tag}.txt"
    if out.exists():
        out.unlink()
    log, dt = sim.run(d, "tb_harness", [f"SEED={seed:016x}", f"MODE={mode}", f"NCYC={ncyc}",
                                        f"RUNGAP={rungap}", f"OUT={out.name}"], tag)
    text = out.read_text(errors="replace") if out.exists() else ""
    errors = []
    reps = dict(ecc.parse_report(text))
    if "END" not in text:
        errors.append("no END line (report not received)")
    if "FRAMING_ERROR" in text:
        errors.append("UART framing error")
    checks = 0
    res = {}
    if "S" not in reps or "B" not in reps:
        errors.append(f"report lines missing: got {sorted(reps)}")
    else:
        words = reps["S"]["words"]
        if reps["B"]["words"] != words:
            errors.append(f"lane word counts differ: S {words} B {reps['B']['words']}")
        model = ecc.harness_model(seed, mode, words)
        for code in ("S", "B"):
            got = reps[code]
            res[code] = got
            for f in ecc.REPORT_FIELDS[1:]:
                checks += 1
                if got[f] != model[code][f]:
                    errors.append(f"{code}.{f}: rtl {got[f]} != model {model[code][f]}")
            checks += 1
            if got["fail"] != 0:
                errors.append(f"{code}: {got['fail']} words with <= t errors mishandled")
        if words < ncyc * (100 - rungap) // 100 // 2:
            errors.append(f"only {words} words in {ncyc} cycles")
    return {"kind": "harness", "seed": seed, "mode": mode, "ncyc": ncyc, "rungap": rungap,
            "counters": res, "checks": checks, "errors": errors, "pass": not errors,
            "time_s": round(dt, 1), "log": log.name}


# ----------------------------------------------------------------------------- main
def plan_clean(a):
    codec = [(s, GAPS[(s - 1) % len(GAPS)]) for s in range(1, a.seeds + 1)]
    hseeds = [0x0123456789ABCDEF, 0x00C0FFEE5EED1234][:max(1, a.hseeds)]
    harness = [(hs, m, a.hwords, 0 if i == 0 else 20) for i, hs in enumerate(hseeds) for m in range(4)]
    return codec, harness


def run_variant(sim, variant, a, clean):
    d, blog = sim.build(variant)
    if d is None:
        print(blog.read_text(errors="replace")[-3000:])
        return None
    runs = []
    if clean:
        codec, harness = plan_clean(a)
    else:
        codec = [(1, 20)]
        harness = [(0x0123456789ABCDEF, 0, min(a.hwords, 8000), 20)]
    for seed, gap in codec:
        r = codec_run(sim, d, seed, gap, a.words)
        runs.append(r)
        print(f"[run] {variant:18} codec   seed={seed} gap={gap:2}%  vectors={r['n_secded']}+{r['n_bch']} "
              f"checks={r['checks']} mism={r['mismatches']} {'PASS' if r['pass'] else 'FAIL'} ({r['time_s']}s)")
        for e in r["errors"][:4 if clean else 1]:
            print("        ", e)
    for hs, m, n, g in harness:
        r = harness_run(sim, d, hs, m, n, g)
        runs.append(r)
        w = r["counters"].get("S", {}).get("words", 0)
        print(f"[run] {variant:18} harness seed={hs:016x} mode={m} rungap={g:2}%  words={w} "
              f"checks={r['checks']} {'PASS' if r['pass'] else 'FAIL'} ({r['time_s']}s)")
        for e in r["errors"][:4 if clean else 1]:
            print("        ", e)
    return runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", choices=["xsim", "verilator"], default="xsim")
    ap.add_argument("--seeds", type=int, default=8, help="codec vector seeds")
    ap.add_argument("--words", type=int, default=4, help="words with exhaustive 1/2-bit errors per seed")
    ap.add_argument("--hseeds", type=int, default=2, help="harness seeds (x 4 modes)")
    ap.add_argument("--hwords", type=int, default=40000, help="harness cycles per run")
    ap.add_argument("--mutate", action="store_true")
    ap.add_argument("--only", help="run one variant (clean or BUG_*) and exit")
    ap.add_argument("--expect", choices=["pass", "fail"], default="pass")
    a = ap.parse_args()

    build_root = Path(tempfile.gettempdir()) / f"ecc_build_{a.sim}"
    build_root.mkdir(exist_ok=True)
    sim = Sim(a.sim, build_root)

    if a.only:
        runs = run_variant(sim, a.only, a, a.only == "clean")
        got = "pass" if runs and all(r["pass"] for r in runs) else "fail"
        print(f"[run] {a.only}: {got} (expected {a.expect})")
        sys.exit(0 if got == a.expect else 1)

    results = {"sim": a.sim, "config": vars(a), "clean": [], "mutants": {}}
    print(f"[run] building clean ({a.sim})")
    runs = run_variant(sim, "clean", a, True)
    if runs is None:
        sys.exit("[run] clean build failed")
    results["clean"] = runs
    ok = all(r["pass"] for r in runs)

    if a.mutate:
        for mut, desc in MUTANTS.items():
            runs = run_variant(sim, mut, a, False)
            if runs is None:
                results["mutants"][mut] = {"desc": desc, "caught": False, "build_failed": True,
                                           "runs": []}
                ok = False
                continue
            caught = any(not r["pass"] for r in runs)
            first = next((f"{r['kind']}: {r['errors'][0]}" for r in runs if r["errors"]), "")
            results["mutants"][mut] = {"desc": desc, "caught": caught, "first": first,
                                       "runs": [{k: r[k] for k in ("kind", "pass", "errors")} for r in runs]}
            ok &= caught
            print(f"[run] {mut:18} {'CAUGHT' if caught else 'MISSED'}  {first[:110]}")

    write_reports(results)
    print(f"[run] overall: {'PASS' if ok else 'FAIL'}")
    sys.exit(0 if ok else 1)


# ----------------------------------------------------------------------------- reports
def write_reports(results):
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "reports").mkdir(exist_ok=True)
    codec = [r for r in results["clean"] if r["kind"] == "codec"]
    harn = [r for r in results["clean"] if r["kind"] == "harness"]
    L = [f"# Test results ({'Vivado xsim 2026.1' if results['sim'] == 'xsim' else 'Verilator'})", ""]
    if codec:
        L += ["## Codec vectors vs Python model", "",
              "Each seed streams Python-generated vectors through all four blocks with random idle "
              "gaps: every 1-bit and 2-bit error pattern on several random words, random 3- and "
              "4-bit patterns, clean words and corner data. Checked per vector: encoder codeword, "
              "decoded data, corrected / uncorrectable flags, BCH error count and pipeline latency.",
              "",
              "| seed | idle gap % | SECDED vectors | BCH vectors | checks | mismatches | result | sim time |",
              "|---:|---:|---:|---:|---:|---:|---|---:|"]
        for r in codec:
            L.append(f"| {r['seed']} | {r['gap']} | {r['n_secded']:,} | {r['n_bch']:,} | {r['checks']:,} | "
                     f"{r['mismatches']} | {'PASS' if r['pass'] else 'FAIL'} | {r['time_s']} s |")
        tot = {k: sum(r[k] for r in codec) for k in ("n_secded", "n_bch", "checks", "mismatches")}
        L += ["", f"**Total:** {sum(r['pass'] for r in codec)}/{len(codec)} seeds pass, "
              f"{tot['n_secded']:,} SECDED + {tot['n_bch']:,} BCH vectors, {tot['checks']:,} checks, "
              f"{tot['mismatches']} mismatches.", ""]
        L += ["## Decoder outcome by number of injected errors (all codec seeds, RTL outputs)", "",
              "| code | errors | words | corrected | detected (uncorrectable) | miscorrected | clean |",
              "|---|---:|---:|---:|---:|---:|---:|"]
        for code in ("secded", "bch"):
            agg = Counter()
            for r in codec:
                for k, n in r["outcome"][code].items():
                    agg[k] += n
            for w in range(5):
                n = {o: agg.get(f"{w}:{o}", 0) for o in ("corrected", "detected", "miscorrected", "clean")}
                tot_w = sum(n.values())
                if not tot_w:
                    continue
                pct = lambda x: f"{x:,} ({100 * x / tot_w:.1f}%)"
                L.append(f"| {code.upper()} | {w} | {tot_w:,} | {pct(n['corrected'])} | {pct(n['detected'])} | "
                         f"{pct(n['miscorrected'])} | {pct(n['clean'])} |")
        L.append("")
    if harn:
        L += ["## FPGA harness (UART report vs Python model of the same random streams)", "",
              "Both lanes run one word per cycle; mode 0 injects 0-3 errors per word at random, "
              "modes 1-3 a fixed number. Every counter in the UART report must equal "
              "`harness_model()`; `fail` counts words with <= t errors that were not returned "
              "correctly and must be 0.", "",
              "| seed | mode | run gaps % | lane | words | clean | corrected | detected | miscorrected | fail | checks | result |",
              "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for r in harn:
            for code in ("S", "B"):
                c = r["counters"].get(code)
                if not c:
                    continue
                L.append(f"| `{r['seed']:016x}` | {r['mode']} | {r['rungap']} | {'SECDED' if code == 'S' else 'BCH'} | "
                         f"{c['words']:,} | {c['clean']:,} | {c['corr']:,} | {c['det']:,} | {c['silent']:,} | "
                         f"{c['fail']} | {r['checks'] if code == 'S' else ''} | "
                         f"{('PASS' if r['pass'] else 'FAIL') if code == 'S' else ''} |")
        tw = sum(r["counters"].get(c, {}).get("words", 0) for r in harn for c in ("S", "B"))
        L += ["", f"**Total:** {sum(r['pass'] for r in harn)}/{len(harn)} harness runs pass, "
              f"{tw:,} words through the two lanes, {sum(r['checks'] for r in harn):,} counter checks.", ""]
    (ROOT / "docs" / "test_results.md").write_text("\n".join(L) + "\n", encoding="utf-8")

    if results["mutants"]:
        M = ["# Mutation results", "",
             "Each bug is injected with a `BUG_*` define, then run on one codec seed (20% idle "
             "gaps) and one harness run (mode 0). Caught = any check fails.", "",
             "| mutant | bug | caught | first failing check |", "|---|---|---|---|"]
        for m, r in results["mutants"].items():
            M.append(f"| `{m}` | {r['desc']} | {'yes' if r['caught'] else '**no**'} | "
                     f"{r.get('first', 'build failed').replace('|', '/')[:140]} |")
        caught = sum(r["caught"] for r in results["mutants"].values())
        M += ["", f"**{caught}/{len(results['mutants'])} injected bugs caught.**"]
        (ROOT / "docs" / "mutation_results.md").write_text("\n".join(M) + "\n", encoding="utf-8")

    cases = []
    for r in results["clean"]:
        name = (f"codec_seed{r['seed']}_gap{r['gap']}" if r["kind"] == "codec"
                else f"harness_{r['seed']:x}_mode{r['mode']}_gap{r['rungap']}")
        body = "" if r["pass"] else f"<failure message=\"{escape('; '.join(r['errors'])[:500])}\"/>"
        cases.append(f'  <testcase classname="{r["kind"]}" name="{name}" time="{r["time_s"]}">{body}</testcase>')
    for m, r in results["mutants"].items():
        body = "" if r["caught"] else "<failure message=\"mutant not caught\"/>"
        cases.append(f'  <testcase classname="mutants" name="{m}">{body}</testcase>')
    fails = sum("<failure" in c for c in cases)
    (ROOT / "reports" / "junit.xml").write_text(
        f'<?xml version="1.0"?>\n<testsuite name="ecc" tests="{len(cases)}" failures="{fails}">\n'
        + "\n".join(cases) + "\n</testsuite>\n")
    (ROOT / "reports" / "regression.json").write_text(json.dumps(results, indent=1, default=str))


if __name__ == "__main__":
    main()
