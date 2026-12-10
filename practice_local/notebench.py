"""NoteBench: controlled local performance and blind writing-quality review.

Only checked-in original fictional cases are used. No chat history, reference
library, external service, or actual practitioner notes are accessed.
"""
from __future__ import annotations
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import statistics
import subprocess
import sys
import tempfile
import threading
import time

from .bench_cases import DATASET_VERSION, cases_for
from .device import device_info, available_disk_bytes
from .performance import PROFILES, GIB, memory_snapshot
from .runtime import ManagedOllama, RuntimeUnavailable, InvalidRequest

SEED = 20261210
DEFAULT_PROFILES = "legacy,adaptive-f16,adaptive-q8,balanced"
MEASUREMENT_KEYS = ("first_token_ms", "wall_duration_ms", "tokens_per_second",
                    "load_ms", "prefill_ms", "prompt_tokens", "cached_prompt_tokens",
                    "generated_tokens", "peak_runtime_model_bytes",
                    "peak_runtime_vram_bytes", "peak_process_tree_rss_bytes",
                    "min_available_bytes", "swap_growth_bytes")

def utcnow():
    return datetime.now(timezone.utc).isoformat()

def ms(ns):
    return ns / 1e6 if isinstance(ns, (float, int)) else None

def process_tree_rss(pid):
    """Sum RSS of root and child processes on Unix. Shared pages may be counted
    more than once; Metal allocations are not necessarily included. Not peak RAM."""
    if sys.platform == "win32" or not isinstance(pid, int):
        return None
    try:
        raw = subprocess.check_output(["ps", "-axo", "pid=,ppid=,rss="], text=True,
                                      timeout=1.5, stderr=subprocess.DEVNULL)
        rows = [tuple(map(int, line.split())) for line in raw.splitlines()
                if re.fullmatch(r"\s*\d+\s+\d+\s+\d+\s*", line)]
        parents = {p: pp for p, pp, _ in rows}
        if pid not in parents:
            return None
        owned = {pid}
        while True:
            updated = owned | {p for p, pp in parents.items() if pp in owned}
            if updated == owned:
                break
            owned = updated
        return sum(rss for p, _, rss in rows if p in owned) * 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return None

def numeric_max(values):
    clean = [v for v in values if type(v) in (int, float) and math.isfinite(v)]
    return max(clean) if clean else None

def numeric_min(values):
    clean = [v for v in values if type(v) in (int, float) and math.isfinite(v)]
    return min(clean) if clean else None

class MemorySampler:
    """Best-effort sampled high-water marks, not allocator instrumentation."""
    def __init__(self, runtime, model, interval=1.5):
        self.runtime, self.model, self.interval = runtime, model, interval
        self.samples = []
        self.stop = threading.Event()
        self.thread = None

    def sample(self):
        snap = memory_snapshot()
        snap["elapsed"] = time.monotonic()
        snap["rss"] = process_tree_rss(getattr(self.runtime.process, "pid", None))
        try:
            rows = [r for r in self.runtime.client.running_models() if r.get("name") == self.model]
            snap["resident"] = bool(rows)
            snap["model_bytes"] = numeric_max(r.get("size") for r in rows)
            snap["vram_bytes"] = numeric_max(r.get("size_vram") for r in rows)
            snap["reported_context"] = numeric_max(r.get("context_length") for r in rows)
        except (RuntimeUnavailable, OSError):
            snap.update(resident=None, model_bytes=None, vram_bytes=None, reported_context=None)
        self.samples.append(snap)

    def _loop(self):
        while not self.stop.wait(self.interval):
            self.sample()

    def __enter__(self):
        self.sample()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=10)
        self.sample()

    def metrics(self):
        s = list(self.samples)
        swap = numeric_max(r.get("swap_used_bytes") for r in s)
        start = s[0].get("swap_used_bytes") if s else None
        return {
            "sample_count": len(s),
            "memory_method": s[0].get("method") if s else None,
            "resident_at_start": s[0].get("resident") if s else None,
            "resident_at_end": s[-1].get("resident") if s else None,
            "peak_runtime_model_bytes": numeric_max(r.get("model_bytes") for r in s),
            "peak_runtime_vram_bytes": numeric_max(r.get("vram_bytes") for r in s),
            "peak_process_tree_rss_bytes": numeric_max(r.get("rss") for r in s),
            "min_available_bytes": numeric_min(r.get("available_bytes") for r in s),
            "swap_start_bytes": start, "swap_peak_bytes": swap,
            "swap_growth_bytes": None if start is None or swap is None else max(0, swap - start),
            "pressure_observed": any(r.get("pressure") is True for r in s),
            "reported_context_tokens": numeric_max(r.get("reported_context") for r in s),
        }

def check_probes(case, text, turn):
    # Followups can legitimately change format; only first turns use automatic probes.
    if turn != 1:
        return []
    return [{"label": label, "expected_present": expected,
             "observed_present": bool(re.search(pattern, text, re.I | re.M)),
             "passed": bool(re.search(pattern, text, re.I | re.M)) == expected}
            for label, pattern, expected in case.probes]

def metrics_from_result(result):
    t, p = result.get("timing", {}), result.get("inference", {})
    return {
        "first_token_ms": t.get("first_token_ms"), "wall_duration_ms": t.get("wall_duration_ms"),
        "tokens_per_second": t.get("tokens_per_second"), "load_ms": ms(t.get("load_duration")),
        "prefill_ms": ms(t.get("prompt_eval_duration")), "prompt_tokens": t.get("prompt_eval_count"),
        "cached_prompt_tokens": t.get("prompt_eval_cached_count"), "generated_tokens": t.get("eval_count"),
        "context_tokens": p.get("context_tokens"), "estimated_prompt_tokens": p.get("estimated_prompt_tokens"),
        "requested_cache_precision": p.get("requested_cache_precision"),
        "max_output_tokens": p.get("max_output_tokens"), "keep_alive_seconds": p.get("keep_alive_seconds"),
        "omitted_turns": p.get("omitted_turns"), "truncated": bool(result.get("truncated")),
    }

def percentile(values, p):
    values = sorted(v for v in values if type(v) in (int, float) and math.isfinite(v))
    if not values:
        return None
    rank = (len(values) - 1) * p
    lo, hi = math.floor(rank), math.ceil(rank)
    return round(values[lo] + (values[hi] - values[lo]) * (rank - lo), 3)

def summarize(records):
    groups = {}
    for row in records:
        groups.setdefault((row["profile"], row["turn"]), []).append(row)
    out = []
    for (profile, turn), rows in sorted(groups.items()):
        ok = [r for r in rows if r["status"] == "ok"]
        metrics = {}
        for k in MEASUREMENT_KEYS:
            vals = [r.get(k) for r in ok]
            metrics[k] = {"p50": percentile(vals, .5), "p90": percentile(vals, .9),
                          "n": sum(type(v) in (int, float) and math.isfinite(v) for v in vals)}
        probes = [p for r in ok for p in r.get("probes", [])]
        out.append({"profile": profile, "turn": turn, "attempted": len(rows), "successful": len(ok),
                    "failed": sum(r["status"] == "error" for r in rows),
                    "skipped": sum(r["status"] == "skipped" for r in rows),
                    "truncated": sum(bool(r.get("truncated")) for r in ok),
                    "warm_resident_at_start": sum(r.get("resident_at_start") is True for r in ok),
                    "probes_passed": sum(p["passed"] for p in probes), "probes_total": len(probes),
                    "metrics": metrics})
    return out

def matched_comparisons(records, baseline="legacy"):
    """Pair by case, repeat and turn; no imputation for failed/missing runs."""
    base = {(r["case_id"], r["repeat"], r["turn"]): r for r in records
            if r["profile"] == baseline and r["status"] == "ok"}
    groups = {}
    for row in records:
        if row["profile"] == baseline or row["status"] != "ok":
            continue
        key = (row["case_id"], row["repeat"], row["turn"])
        other = base.get(key)
        if other is not None:
            groups.setdefault((row["profile"], row["turn"]), []).append((other, row))
    result = []
    for (profile, turn), pairs in sorted(groups.items()):
        measures = {}
        for metric in ("first_token_ms", "wall_duration_ms", "tokens_per_second",
                       "peak_runtime_model_bytes", "peak_process_tree_rss_bytes", "swap_growth_bytes"):
            deltas, ratios = [], []
            for a, b in pairs:
                x, y = a.get(metric), b.get(metric)
                if type(x) not in (int, float) or type(y) not in (int, float):
                    continue
                deltas.append(y - x)
                if x > 0:
                    ratios.append(100 * (y / x - 1))
            measures[metric] = {"matched_n": len(deltas), "median_delta": percentile(deltas, .5),
                                "median_percent_change": percentile(ratios, .5)}
        result.append({"baseline": baseline, "profile": profile, "turn": turn,
                       "matched_requests": len(pairs), "metrics": measures})
    return result

def candidate_id(run_id, row):
    return hashlib.sha256(f"{run_id}|{row['profile']}|{row['case_id']}|{row['repeat']}|{row['turn']}".encode()).hexdigest()[:16]

def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: csv_safe(row.get(k)) for k in fields})

def csv_safe(value):
    # Prevent formula execution if model output is opened in a spreadsheet.
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value

def write_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def write_reports(directory, run_id, manifest, records):
    report = summarize(records)
    write_json(directory / "summary.json", {"run": manifest, "groups": report, "matched_vs_legacy": matched_comparisons(records)})
    fields = ["profile", "case_id", "task", "language", "repeat", "turn", "status", "error",
              *MEASUREMENT_KEYS, "context_tokens", "reported_context_tokens", "estimated_prompt_tokens",
              "requested_cache_precision", "max_output_tokens", "keep_alive_seconds", "omitted_turns",
              "truncated", "resident_at_start", "resident_at_end", "pressure_observed", "sample_count"]
    write_csv(directory / "measurements.csv", fields, records)
    # Give reviewers the actual prompts and previous synthetic responses, but no model/profile.
    blind, key = [], []
    for row in records:
        if row["status"] != "ok":
            continue
        cid = candidate_id(run_id, row)
        blind.append({"candidate_id": cid, "case_id": row["case_id"], "turn": row["turn"],
                      "language": row["language"], "task": row["task"], "context": row["review_context"],
                      "expected_facts": row["expected_facts"], "response": row["response"],
                      "factual_precision_0_2": "", "factual_recall_0_2": "",
                      "language_naturalness_0_2": "", "instruction_following_0_2": "",
                      "critical_error_0_1": "", "notes": ""})
        key.append({"candidate_id": cid, "profile": row["profile"], "case_id": row["case_id"],
                    "repeat": row["repeat"], "turn": row["turn"]})
    random.Random(manifest["seed"]).shuffle(blind)
    write_csv(directory / "blind-review.csv",
              ["candidate_id", "case_id", "turn", "language", "task", "context", "expected_facts", "response",
               "factual_precision_0_2", "factual_recall_0_2", "language_naturalness_0_2",
               "instruction_following_0_2", "critical_error_0_1", "notes"], blind)
    write_json(directory / "review-key.json", key)
    lines = ["# NoteBench results", "", f"Run: {run_id}", f"Model: {manifest['model']}",
             f"Dataset: {manifest['dataset_version']}; {manifest['suite']} suite.", "",
             "Only synthetic cases. These are measured performance metrics, not a clinical safety assessment.",
             "", "| Profile | Turn | Successful / attempted | Median first token (ms) | Median total (ms) | Median tok/s | Median peak RSS proxy (GiB) |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    def fmt(v, divisor=1):
        return "n/a" if v is None else f"{v/divisor:.2f}"
    for g in report:
        metric = lambda k: g["metrics"][k]["p50"]
        lines.append(f"| {g['profile']} | {g['turn']} | {g['successful']} / {g['attempted']} | {fmt(metric('first_token_ms'))} | {fmt(metric('wall_duration_ms'))} | {fmt(metric('tokens_per_second'))} | {fmt(metric('peak_process_tree_rss_bytes'),GIB)} |")
    lines += ["", "Turn 1 begins after a confirmed model unload; turn 2 uses the preceding generated reply and may be warm. Compare actual residency and context in measurements.csv. Legacy uses a streaming measurement transport for intrinsic first-token timing; the old Note UI displayed the response only after total wall time.",
              "", "See summary.json for matched per-request changes versus legacy, excluding only unmatched or failed requests and preserving the failure counts above.",
              "", "RSS is a sampled process-tree proxy, not total GPU/unified memory. System swap is system-wide. Requested cache type is not proof that a backend applied it. Probe matches are lexical diagnostics, not factual or regulatory validation.",
              "", "For blinded clinician review, give the reviewer only blind-review.csv. Score each 0–2 dimension (0 failed, 1 partial, 2 met). Critical error = 1 for a clinically material change of meaning, invented fact, unsupported regulatory claim or dangerous omission; otherwise 0. Do not combine this with fluency. Keep review-key.json separate until ratings are finalized."]
    (directory / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

def run_benchmark(model, profiles=DEFAULT_PROFILES, suite="smoke", repeats=1,
                  output="bench-results", seed=SEED, output_tokens=1200):
    names = [p.strip() for p in profiles.split(",") if p.strip()]
    if not names or len(set(names)) != len(names) or any(p not in PROFILES for p in names):
        raise InvalidRequest("Choose distinct supported NoteBench profiles.")
    if type(repeats) is not int or not 1 <= repeats <= 10 or not 128 <= output_tokens <= 1200:
        raise InvalidRequest("NoteBench repeats must be 1–10 and output tokens 128–1200.")
    cases = cases_for(suite)
    # Keep sufficient disk for normal OS operations; never trigger a model pull.
    free = available_disk_bytes(Path.home())
    if free is not None and free < 2 * GIB:
        raise InvalidRequest("Less than 2 GiB is free on the home volume. Free disk space before benchmarking.")
    if memory_snapshot()["pressure"] is True:
        raise InvalidRequest("System memory pressure is elevated. Close memory-intensive applications before benchmarking.")
    parent = Path(output).expanduser().resolve()
    parent.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="notebench-", dir=parent))
    run_id = directory.name
    profile_order = names[:]
    random.Random(seed).shuffle(profile_order)
    manifest = {"run_id": run_id, "started_at": utcnow(), "model": model,
                "dataset_version": DATASET_VERSION, "suite": suite, "seed": seed,
                "repeats": repeats, "output_tokens": output_tokens, "profiles": profile_order,
                "profile_parameters": {n: asdict(PROFILES[n]) for n in names},
                "device": {**device_info(), "machine": platform.machine(), "cpu_count": os.cpu_count()},
                "runtime_versions": {}, "model_metadata": {}, "profile_failures": [],
                "sampling_interval_s": 1.5}
    # Hash inputs, not just dataset label, to make comparisons reproducible.
    manifest["dataset_sha256"] = hashlib.sha256(json.dumps([asdict(c) for c in cases], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    write_json(directory / "manifest.json", manifest)
    print(f"NoteBench synthetic results: {directory}", flush=True)
    records = []
    aborted = False
    # Emit each result immediately. Reports are rebuilt even after a failure.
    with (directory / "records.jsonl").open("w", encoding="utf-8") as raw:
        def record(row):
            records.append(row)
            raw.write(json.dumps(row, ensure_ascii=False) + "\n")
            raw.flush()
            print(f"{row['profile']} {row['case_id']} rep={row['repeat']} turn={row['turn']}: {row['status']}" +
                  (f" ({row.get('wall_duration_ms')} ms)" if row["status"] == "ok" else ""), flush=True)
        try:
            for name in profile_order:
                if aborted:
                    break
                print(f"Starting managed local runtime: {name}", flush=True)
                try:
                    with ManagedOllama(profile=name, monitor=False) as runtime:
                        status = runtime.status()
                        if model not in status["models"]:
                            raise InvalidRequest("Benchmark model must already be installed; no automatic download.")
                        manifest["runtime_versions"][name] = runtime.client.request("GET", "/api/version").get("version")
                        tags = runtime.client.request("GET", "/api/tags").get("models", [])
                        meta = next(r for r in tags if r.get("name") == model)
                        identity = {"digest": meta.get("digest"), "size": meta.get("size"),
                                    "quantization": meta.get("details", {}).get("quantization_level")}
                        if manifest["model_metadata"] and identity != manifest["model_metadata"]:
                            raise RuntimeUnavailable("Model identity changed during comparison.")
                        manifest["model_metadata"] = identity
                        write_json(directory / "manifest.json", manifest)
                        for repeat in range(1, repeats + 1):
                            order = cases[:]
                            random.Random(seed + repeat).shuffle(order)
                            for case in order:
                                runtime.free_memory()
                                if memory_snapshot()["pressure"] is True:
                                    raise RuntimeUnavailable("Elevated memory pressure after unloading the previous model.")
                                messages = [{"role": "user", "content": case.prompt}]
                                for turn in (1, 2) if case.followup else (1,):
                                    row = {"profile": name, "case_id": case.id, "task": case.task, "language": case.language,
                                           "repeat": repeat, "turn": turn, "timestamp": utcnow(),
                                           "review_context": json.dumps(messages, ensure_ascii=False),
                                           "expected_facts": case.facts if turn == 1 else case.followup_facts}
                                    sampler = MemorySampler(runtime, model)
                                    try:
                                        with sampler:
                                            result = runtime.chat_stream(model, messages, lambda _: None,
                                                                         predict_override=output_tokens)
                                        row.update(metrics_from_result(result), **sampler.metrics(),
                                                   status="ok", response=result["text"],
                                                   probes=check_probes(case, result["text"], turn))
                                        record(row)
                                    except (RuntimeUnavailable, InvalidRequest, OSError) as exc:
                                        row.update(sampler.metrics(), status="error", error=str(exc))
                                        record(row)
                                        # A failed first turn cannot produce a valid paired followup.
                                        if turn == 1 and case.followup:
                                            record({"profile": name, "case_id": case.id, "task": case.task,
                                                    "language": case.language, "repeat": repeat, "turn": 2,
                                                    "status": "skipped", "error": "First turn failed"})
                                        break
                                    if row.get("pressure_observed") and (row.get("swap_growth_bytes") or 0) > 512 * 1024**2:
                                        aborted = True
                                        raise RuntimeUnavailable("Stopped benchmark: memory pressure and more than 512 MiB system swap growth.")
                                    if turn == 1 and case.followup:
                                        messages = [*messages, {"role": "assistant", "content": result["text"]},
                                                    {"role": "user", "content": case.followup}]
                except (RuntimeUnavailable, InvalidRequest, OSError) as exc:
                    manifest["profile_failures"].append({"profile": name, "error": str(exc)})
                    print(f"Profile {name} incomplete: {exc}", file=sys.stderr, flush=True)
        except KeyboardInterrupt:
            manifest["interrupted"] = True
            aborted = True
        finally:
            manifest["finished_at"] = utcnow()
            manifest["aborted"] = aborted
            manifest["records"] = len(records)
            write_json(directory / "manifest.json", manifest)
            write_reports(directory, run_id, manifest, records)
    print(f"Report: {directory / 'REPORT.md'}", flush=True)
    return 1 if aborted or manifest["profile_failures"] or not records or any(r["status"] != "ok" for r in records) else 0
