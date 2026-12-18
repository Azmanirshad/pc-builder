"""Estimate speed scores for older chips we do not recommend, so they can still show points.

Usage: python3 tools/build_scores.py BOTTLENECKPC_JSON

Our own scores (cpu_scores.csv, gpu_scores.csv) come first. Other chips are placed on the same
scale using BottleneckPC's published game scores (bottleneckpc.com/data, CC BY 4.0).
Writes data/cpu_scores_older.csv and data/gpu_scores_older.csv.
"""
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def read(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def key(name, memory=""):
    name = re.sub(r"\b(amd|intel|nvidia|core|geforce|radeon|lhr|gddr\w+|\d+ ?gb)\b", "", name.lower().replace("-", " "))
    return re.sub(r"[^a-z0-9]", "", name) + (f"|{memory}" if memory else "")


def curve(pairs):
    """A rising line through (their score, our score) pairs. Returns a function."""
    groups = {}
    for theirs, ours in pairs:
        groups.setdefault(theirs, []).append(ours)
    blocks = []
    for x in sorted(groups):
        blocks.append([[x], groups[x]])
        while len(blocks) > 1 and statistics.mean(blocks[-2][1]) >= statistics.mean(blocks[-1][1]):
            xs, ys = blocks.pop()
            blocks[-1][0] += xs
            blocks[-1][1] += ys
    line = [(0, 0)] + [(statistics.mean(xs), statistics.mean(ys)) for xs, ys in blocks]

    def at(x):
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            if x <= x1:
                return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        return line[-1][1]
    return at


def write(name, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))


def main(path):
    theirs = json.loads(Path(path).read_text())
    cpus = {key(c["name"]): c["gaming_score"] for c in theirs["cpus"]}
    gpus = {}
    for g in theirs["gpus"]:
        gpus[key(g["name"])] = gpus[key(g["name"], g["vram"])] = g["gaming_score"]

    ours = {r["name"]: r for r in read("cpu_scores.csv")}
    parts = {p["name"]: p for p in read("parts/cpu.csv")}
    games = curve([(cpus[key(n)], float(r["gaming"])) for n, r in ours.items() if key(n) in cpus])

    def size(p):  # a second thread on a core is worth about a quarter of a core
        return math.log(float(p["cores"]) + (float(p["threads"]) - float(p["cores"])) / 4)
    known = [(size(parts[n]), math.log(float(r["multi"]) / float(r["gaming"])))
             for n, r in ours.items() if n in parts and "X3D" not in n]
    slope, start = statistics.linear_regression(*zip(*known))
    miss = statistics.median(abs(math.exp(slope * x + start - y) - 1) for x, y in known)
    print(f"Heavy-work estimate is typically {miss:.0%} off on chips we know")
    write("cpu_scores_older.csv", [
        {"name": n, "gaming": round(games(cpus[key(n)])), "multi": round(games(cpus[key(n)]) * math.exp(slope * size(p) + start))}
        for n, p in parts.items() if n not in ours and key(n) in cpus])

    ours = {(r["chipset"], int(r["memory_gb"])): float(r["score"]) for r in read("gpu_scores.csv")}

    def look_up(chipset, memory):
        return gpus.get(key(chipset, memory), gpus.get(key(chipset)))
    speed = curve([(look_up(*k), v) for k, v in ours.items() if look_up(*k)])
    kinds = sorted({(p["chipset"], int(float(p["memory_gb"]))) for p in read("parts/gpu.csv")} - set(ours))
    write("gpu_scores_older.csv", [{"chipset": c, "memory_gb": m, "score": round(speed(look_up(c, m)))}
                                   for c, m in kinds if look_up(c, m)])


if __name__ == "__main__":
    main(sys.argv[1])
