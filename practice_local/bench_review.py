"""Analyze a completed, locally retained NoteBench blind-review CSV.

Paired estimates use only matching case/repeat/turn candidates. Bootstrap
resampling is by case (cluster), not by response, to respect dependencies.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import random
import statistics
from .notebench import percentile, write_json

DIMENSIONS = ("factual_precision_0_2", "factual_recall_0_2",
              "language_naturalness_0_2", "instruction_following_0_2",
              "critical_error_0_1")

def read_ratings(path):
    rows = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            cid = row.get("candidate_id", "")
            if not cid or cid in rows:
                raise ValueError("Missing or duplicate candidate_id.")
            cells = [row.get(d, "").strip() for d in DIMENSIONS]
            if not any(cells):
                rows[cid] = None
                continue
            if any(v not in ({"0", "1"} if d == DIMENSIONS[-1] else {"0", "1", "2"})
                   for d, v in zip(DIMENSIONS, cells)):
                raise ValueError(f"Incomplete or invalid rating for candidate {cid}.")
            rows[cid] = {d: int(v) for d, v in zip(DIMENSIONS, cells)}
    return rows

def clustered_delta(pairs, dimension, draws=2000, seed=20261210):
    clusters = {}
    for case, a, b in pairs:
        clusters.setdefault(case, []).append(b[dimension] - a[dimension])
    if not clusters:
        return {"matched_cases": 0, "matched_responses": 0, "mean_delta": None, "ci95": None}
    # Equal weight per independent fictional case, with repeats/turns averaged within case.
    means = [statistics.mean(v) for v in clusters.values()]
    rng = random.Random(seed)
    samples = [statistics.mean(rng.choices(means, k=len(means))) for _ in range(draws)]
    return {"matched_cases": len(means), "matched_responses": len(pairs),
            "mean_delta": statistics.mean(means),
            "ci95": [percentile(samples, .025), percentile(samples, .975)] if len(means) > 1 else None}

def analyze(ratings, key, baseline="legacy", draws=2000, seed=20261210):
    identities = {}
    profiles = {}
    for entry in key:
        cid = entry["candidate_id"]
        identity = (entry["case_id"], entry["repeat"], entry["turn"])
        if cid in identities:
            raise ValueError("Duplicate candidate in review key.")
        identities[cid] = entry
        bucket = profiles.setdefault(entry["profile"], {})
        if identity in bucket:
            raise ValueError("Duplicate profile/case/repeat/turn in review key.")
        bucket[identity] = ratings.get(cid)
    if set(ratings) - set(identities):
        raise ValueError("Ratings contain candidates not present in the review key.")
    if baseline not in profiles:
        raise ValueError("Baseline not present in the review key.")
    summary = {}
    for p, bucket in sorted(profiles.items()):
        values = [v for v in bucket.values() if v is not None]
        summary[p] = {"available": len(bucket), "rated": len(values),
                      "critical_errors": sum(v[DIMENSIONS[-1]] for v in values),
                      "means": {d: statistics.mean(v[d] for v in values) if values else None for d in DIMENSIONS}}
    comparisons = []
    for p, bucket in sorted(profiles.items()):
        if p == baseline:
            continue
        pairs = [(ident[0], a, bucket[ident]) for ident, a in profiles[baseline].items()
                 if a is not None and bucket.get(ident) is not None]
        comparisons.append({"baseline": baseline, "profile": p,
                            "dimensions": {d: clustered_delta(pairs, d, draws, seed) for d in DIMENSIONS}})
    return {"ratings": summary, "paired_comparisons": comparisons,
            "method": "Case-cluster bootstrap; equal weight per fictional case. A positive critical-error delta is worse. Missing ratings are not imputed.",
            "limitations": "Few independent cases yield unstable intervals; these ratings do not establish clinical safety."}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_directory")
    parser.add_argument("--ratings", help="Completed CSV (default: blind-review.csv in run directory)")
    parser.add_argument("--baseline", default="legacy")
    parser.add_argument("--draws", type=int, default=2000)
    args = parser.parse_args()
    if not 100 <= args.draws <= 10000:
        parser.error("--draws must be 100–10000")
    directory = Path(args.run_directory)
    ratings = read_ratings(args.ratings or directory / "blind-review.csv")
    key = json.loads((directory / "review-key.json").read_text(encoding="utf-8"))
    report = analyze(ratings, key, args.baseline, args.draws)
    path = directory / "human-review-summary.json"
    write_json(path, report)
    print(path)

if __name__ == "__main__":
    main()
