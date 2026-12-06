#!/usr/bin/env python3
"""Vivado implementation runs on Artix-7 (xc7a100tcsg324-1, Vivado 2026.1).

  python scripts/run_synth.py                  # all blocks out of context + full Nexys A7 build
  python scripts/run_synth.py --only ooc_bch_dec
  python scripts/run_synth.py --report-only    # rebuild docs from reports/synth.json

Each codec block is wrapped with input registers (fpga/ooc_wrappers.sv) and placed and
routed out of context at a few clock periods; Fmax estimate = 1 / (period - WNS).
nexys_a7_top is the full harness with pins at 100 MHz and writes a bitstream.
Writes docs/synth_results.md, reports/synth.json, reports/<top>_p<period>_*.rpt.
"""
import argparse
import functools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

print = functools.partial(print, flush=True)
ROOT = Path(__file__).resolve().parent.parent
RUNS = {
    "ooc_secded_enc": ("SECDED (72,64) encoder", 64, [2.5, 2.0]),
    "ooc_secded_dec": ("SECDED (72,64) decoder", 64, [3.0, 2.5]),
    "ooc_bch_enc":    ("BCH(63,51) encoder", 51, [3.0, 2.5]),
    "ooc_bch_dec":    ("BCH(63,51) decoder", 51, [5.0, 4.0]),
    "nexys_a7_top":   ("Full harness on Nexys A7 (both lanes + UART)", None, [10.0]),
}


def util(rpt):
    t = Path(rpt).read_text()

    def get(name):
        m = re.search(r"^\| " + re.escape(name) + r"\s*\|\s*(\d+)", t, re.M)
        return int(m.group(1)) if m else 0
    return {"luts": get("Slice LUTs"), "ffs": get("Slice Registers"), "dsps": get("DSPs"),
            "bram": get("Block RAM Tile")}


def write_doc(rows):
    (ROOT / "reports" / "synth.json").write_text(json.dumps(rows, indent=1))
    L = ["# Vivado implementation (Artix-7 xc7a100tcsg324-1, Vivado 2026.1)", "",
         "Placed and routed (opt, place, phys_opt, route). Codec blocks are out of context with "
         "registered inputs, so every path is register to register. Fmax estimate = "
         "1 / (period - WNS). Data throughput = data bits per word x Fmax (one word per cycle). "
         "LUTs / FFs include the wrapper's input registers.", "",
         "| block | period | WNS | met | Fmax est. | data throughput at Fmax | LUTs | FFs | DSP | BRAM | logic levels |",
         "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        thr = f"{r['k'] * r['fmax_mhz'] / 1000:.2f} Gb/s" if r["k"] else "-"
        L.append(f"| {r['desc']} | {r['period_ns']} ns | {r['wns_ns']:+.3f} ns | {'yes' if r['met'] else 'no'} | "
                 f"{r['fmax_mhz']} MHz | {thr} | {r['luts']:,} | {r['ffs']:,} | {r['dsps']} | {r['bram']} | "
                 f"{r['logic_levels']} |")
    L += ["", "Critical paths:", ""]
    for r in rows:
        L.append(f"- {r['top']} @ {r['period_ns']} ns: `{r['startpoint']}` -> `{r['endpoint']}`")
    (ROOT / "docs" / "synth_results.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    (ROOT / "reports").mkdir(exist_ok=True)
    jf = ROOT / "reports" / "synth.json"
    if a.report_only:
        write_doc(json.loads(jf.read_text()))
        return
    viv = shutil.which("vivado") or shutil.which("vivado.bat")
    if not viv:
        sys.exit("vivado not on PATH - run settings64.bat first")
    old = json.loads(jf.read_text()) if (a.only and jf.exists()) else []
    rows = [r for r in old if r["top"] not in (a.only or [])]
    for top, (desc, k, periods) in RUNS.items():
        if a.only and top not in a.only:
            continue
        for p in periods:
            out = Path(tempfile.gettempdir()) / "ecc_synth" / f"{top}_p{p}"
            for attempt in range(2):                     # Vivado sometimes dies on a temp-file race
                shutil.rmtree(out, ignore_errors=True)
                out.mkdir(parents=True)
                print(f"[synth] {top} period {p} ns (attempt {attempt + 1}) ...")
                with open(out / "vivado.log", "w") as f:
                    subprocess.run([viv, "-mode", "batch", "-nojournal", "-nolog", "-source",
                                    str(ROOT / "scripts" / "synth.tcl"), "-tclargs", top, str(p), str(out)],
                                   cwd=out, stdout=f, stderr=subprocess.STDOUT, shell=(os.name == "nt"))
                if (out / "summary.txt").exists():
                    break
            if not (out / "summary.txt").exists():
                print(f"[synth] FAILED, see {out / 'vivado.log'}")
                continue
            s = dict(line.split(" ", 1) for line in (out / "summary.txt").read_text().splitlines())
            wns = float(s["wns_ns"])
            r = {"top": top, "desc": desc, "k": k, "period_ns": p, "target_mhz": round(1000 / p, 1),
                 "wns_ns": wns, "met": wns >= 0, "fmax_mhz": round(1000 / (p - wns), 1),
                 **util(out / "utilization.rpt"), "logic_levels": int(s["logic_levels"]),
                 "startpoint": s["startpoint"], "endpoint": s["endpoint"],
                 "bitstream": s.get("bitstream", "0").strip() == "1"}
            for rpt in ("utilization.rpt", "timing_summary.rpt", "critical_path.rpt"):
                text = (out / rpt).read_text()
                for tmp in {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}:
                    text = text.replace(tmp, "%TEMP%")
                (ROOT / "reports" / f"{top}_p{p}_{rpt}").write_text(text)
            if r["bitstream"]:
                (ROOT / "build").mkdir(exist_ok=True)
                shutil.copy(out / "nexys_a7_top.bit", ROOT / "build" / "nexys_a7_top.bit")
            rows.append(r)
            print(f"[synth] {top} {p} ns: WNS {wns:+.3f} ns {'MET' if wns >= 0 else 'NOT met'}, "
                  f"~{r['fmax_mhz']} MHz, {r['luts']} LUTs, {r['ffs']} FFs, {r['logic_levels']} levels")
    order = list(RUNS)
    rows.sort(key=lambda r: (order.index(r["top"]), -r["period_ns"]))
    write_doc(rows)


if __name__ == "__main__":
    main()
