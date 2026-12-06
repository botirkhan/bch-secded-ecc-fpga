#!/usr/bin/env python3
"""Reads the harness UART reports and turns them into throughput and error-rate numbers.

  python scripts/uart_logger.py --port COM5                  # live from the Nexys A7 (pip install pyserial)
  python scripts/uart_logger.py --file capture.txt           # a saved capture or a simulation output
  python scripts/uart_logger.py --file out.txt --check-seed 0123456789abcdef --mode 0

Per report line it prints words, words per cycle, data throughput at --fclk, and the
corrected / detected / miscorrected / fail rates, and appends a row to --csv.
With --check-seed every counter is also compared with the Python model of the same random
streams (valid when the harness ran from reset in one mode, which is what the testbench does).
"""
import argparse
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "model"))
import ecc  # noqa: E402

BITS = {"S": ecc.SD_K, "B": ecc.BCH_K}
NAME = {"S": "SECDED(72,64)", "B": "BCH(63,51)"}


def summarize(code, c, fclk):
    w = max(c["words"], 1)
    wpc = c["words"] / max(c["cyc"], 1)
    return {
        "lane": NAME[code], "cycles": c["cyc"], "words": c["words"],
        "words_per_cycle": round(wpc, 4),
        "data_gbps": round(wpc * fclk * BITS[code] / 1e9, 3),
        "corrected_pct": round(100 * c["corr"] / w, 3),
        "detected_pct": round(100 * c["det"] / w, 3),
        "miscorrected_pct": round(100 * c["silent"] / w, 3),
        "fail": c["fail"],
    }


def lines_from(args):
    if args.file:
        yield from Path(args.file).read_text(errors="replace").splitlines()
        return
    import serial  # pyserial, only needed for a live board
    with serial.Serial(args.port, args.baud, timeout=1) as s:
        t_end = time.time() + args.seconds if args.seconds else None
        while t_end is None or time.time() < t_end:
            line = s.readline().decode(errors="replace").strip()
            if line:
                yield line


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--file")
    ap.add_argument("--seconds", type=float, default=0, help="stop after this long (live mode)")
    ap.add_argument("--fclk", type=float, default=100e6, help="harness clock in Hz")
    ap.add_argument("--csv", default="ecc_log.csv")
    ap.add_argument("--check-seed", type=lambda x: int(x, 16))
    ap.add_argument("--mode", type=int, default=0)
    a = ap.parse_args()
    if not (a.port or a.file):
        ap.error("give --port or --file")

    bad = 0
    n = 0
    with open(a.csv, "a", newline="") as fh:
        wr = None
        for line in lines_from(a):
            for code, c in ecc.parse_report(line):
                row = summarize(code, c, a.fclk)
                n += 1
                if a.check_seed is not None:
                    model = ecc.harness_model(a.check_seed, a.mode, c["words"])[code]
                    diff = [f for f in ecc.REPORT_FIELDS[1:] if c[f] != model[f]]
                    row["model_match"] = not diff
                    bad += bool(diff)
                if wr is None:
                    wr = csv.DictWriter(fh, fieldnames=list(row))
                    if fh.tell() == 0:
                        wr.writeheader()
                wr.writerow(row)
                print("  ".join(f"{k}={v}" for k, v in row.items()))
    if n == 0:
        print("no report lines found")
        sys.exit(1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
