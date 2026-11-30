"""Render median, MAD and paired wins from a complete Darwin comparison."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

from benchmark import SHORT


def render(receipt):
    if receipt["status"] != "PASS":
        raise ValueError("benchmark status is not PASS")
    cases = ("stock", "safe", "numeric", "x64")
    records = defaultdict(dict)
    for row in receipt["samples"]:
        table = records[row["word"], row["case"]]
        if row["round"] in table:
            raise ValueError(f"duplicate sample: {row}")
        table[row["round"]] = row["ms"]

    def samples(work, case):
        table = records[work, case]
        if set(table) != set(range(-1, 7)):
            raise ValueError(f"incomplete samples for {work} ({case})")
        return [table[i] for i in range(7)]

    def fmt(samples):
        center = median(samples)
        mad = median(abs(value - center) for value in samples)
        return f"{center:g} ± {mad:g}"

    lines = [
        "### Darwin iForth comparison (VM timing)",
        "",
        "Forth body, milliseconds (median ± MAD). "
        "Every case passed its correctness checks.",
        "",
        "| Workload | Stock A64 | Safe A64 | Numeric A64 | Rosetta x64 | Safe / numeric ≤ x64 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for work in (*SHORT, "sieve", "fannkuch"):
        values = [samples(work, case) for case in (cases if work in SHORT else cases[:3])]
        stats = [fmt(cell) for cell in values]
        if work in SHORT:
            x64 = values[-1]
            wins = [sum(a <= b for a, b in zip(cell, x64)) for cell in values[1:3]]
            outcome = f"{wins[0]}/7 · {wins[1]}/7"
        else:
            work += " (CREATE)"
            stats.append("—")
            outcome = "—"
        lines.append("| " + " | ".join([work, *stats, outcome]) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    print(render(json.loads(args.receipt.read_text())))


if __name__ == "__main__":
    main()
