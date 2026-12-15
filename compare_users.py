#!/usr/bin/env python3
"""Compare sysbench results of root vs non-root ("bench") runs.

Usage: compare_users.py <results dir>
  e.g. compare_users.py benchmark_logs_rootuser/mysql/26.7.0

Reads run<N>_<ROWS>_Tier<S>G_<TP>_<user>_RW_<T>th.sysbench.txt files written by
run_metrics.sh --bench-user=both and prints, per configuration and thread count,
mean TPS / QPS / p95 latency for each user (with min..max over runs) and the
bench-vs-root difference in percent.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

NAME_RE = re.compile(
    r"^run(?P<run>\d+)_(?P<rows>[^_]+)_(?P<tier>Tier\d+G)_(?P<tp>tp[^_]+(?:_os\d+)?(?:_bpi[0-9a-z]+)?)"
    r"_(?P<user>root|bench)_RW_(?P<threads>\d+)th\.sysbench\.txt$")


def parse(path):
    text = path.read_text(errors="replace")
    tps = re.search(r"transactions:\s+\d+\s+\(([\d.]+) per sec", text)
    qps = re.search(r"queries:\s+\d+\s+\(([\d.]+) per sec", text)
    p95 = re.search(r"95th percentile:\s+([\d.]+)", text)
    if not (tps and qps and p95):
        return None
    return float(tps.group(1)), float(qps.group(1)), float(p95.group(1))


def fmt(vals, prec):
    m = mean(vals)
    if len(vals) == 1:
        return f"{m:.{prec}f}"
    return f"{m:.{prec}f} ({min(vals):.{prec}f}..{max(vals):.{prec}f})"


def pct(new, base):
    return f"{(new - base) / base * 100:+.2f}%" if base else "n/a"


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    data = defaultdict(lambda: defaultdict(list))  # (rows,tier,tp,threads) -> user -> [(tps,qps,p95)]
    skipped = []
    for f in sorted(Path(sys.argv[1]).glob("run*_*.sysbench.txt")):
        m = NAME_RE.match(f.name)
        if not m:
            continue
        r = parse(f)
        if r is None:
            skipped.append(f.name)
            continue
        key = (m["rows"], m["tier"], m["tp"], int(m["threads"]))
        data[key][m["user"]].append(r)

    if not data:
        sys.exit("No root/bench sysbench result files found.")

    hdr = (f"{'config':<24} {'thr':>5} {'n':>3}  {'TPS root':>24} {'TPS bench':>24} {'dTPS':>8}"
           f"  {'QPS root':>12} {'QPS bench':>12} {'dQPS':>8}"
           f"  {'p95 root':>8} {'p95 bench':>9} {'dp95':>8}")
    print(hdr)
    print("-" * len(hdr))
    for key in sorted(data):
        rows, tier, tp, thr = key
        root, bench = data[key].get("root", []), data[key].get("bench", [])
        n = f"{len(root)}/{len(bench)}"
        cfg = f"{rows}_{tier}_{tp}"
        if not root or not bench:
            print(f"{cfg:<24} {thr:>5} {n:>5}  (incomplete)")
            continue
        rt, rq, rp = zip(*root)
        bt, bq, bp = zip(*bench)
        print(f"{cfg:<24} {thr:>5} {n:>3}  {fmt(rt, 1):>24} {fmt(bt, 1):>24} {pct(mean(bt), mean(rt)):>8}"
              f"  {mean(rq):>12.1f} {mean(bq):>12.1f} {pct(mean(bq), mean(rq)):>8}"
              f"  {mean(rp):>8.2f} {mean(bp):>9.2f} {pct(mean(bp), mean(rp)):>8}")
    print("\nn = runs root/bench; TPS shows mean (min..max); d* = bench vs root "
          "(positive dTPS = bench faster, positive dp95 = bench slower)")
    if skipped:
        print(f"Skipped (incomplete output): {', '.join(skipped)}")


if __name__ == "__main__":
    main()
