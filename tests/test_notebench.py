import csv
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from practice_local.bench_cases import CASES, cases_for
from practice_local.notebench import (GIB, check_probes, percentile, summarize,
                                      matched_comparisons, run_benchmark)
from practice_local.bench_review import DIMENSIONS, read_ratings, analyze

MODEL = "qwen3:1.7b"
TAG = {"name":MODEL,"digest":"a"*64,"size":1400000000,"details":{"quantization_level":"Q4_K_M"}}
MEMORY = {"available_bytes": 6*GIB, "swap_used_bytes": 0, "pressure": False, "method":"test fixture"}

class Fixture:
    def __init__(self, profile, monitor):
        self.profile=profile
        self.client=self
        self.process=SimpleNamespace(pid=None)
        self.resident=False
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        pass
    def status(self):
        return {"models":[MODEL], "cloud_disabled_marker":True}
    def request(self, method, path):
        return {"version":"test"} if path=="/api/version" else {"models":[TAG]}
    def running_models(self):
        return [{"name":MODEL,"size":2*GIB,"size_vram":GIB,"context_length":4096}] if self.resident else []
    def free_memory(self):
        self.resident=False
        return []
    def chat_stream(self, model, messages, callback, predict_override):
        self.resident=self.profile=="balanced"
        text="Fictional fixture response: 190 dollars, 14 April, 16 April, 10:30."
        callback(text)
        return {"text":text,"demo":False,"truncated":False,
                "timing":{"first_token_ms":10,"wall_duration_ms":20,"tokens_per_second":25,
                          "load_duration":1000000,"prompt_eval_count":30,"eval_count":10},
                "inference":{"context_tokens":4096,"estimated_prompt_tokens":100,
                             "requested_cache_precision":"q8_0","keep_alive_seconds":120,
                             "max_output_tokens":predict_override,"omitted_turns":0}}

class BenchmarkTests(unittest.TestCase):
    def test_corpus_is_fixed_and_fictional(self):
        self.assertEqual(len(CASES), 24)
        self.assertEqual(len({c.id for c in CASES}), len(CASES))
        self.assertEqual(len(cases_for("smoke")), 3)
        self.assertTrue(all(c.followup for c in cases_for("smoke")))
        self.assertTrue(all(c.facts for c in CASES))
        self.assertEqual(check_probes(CASES[0],"190",2),[])
    def test_metrics_and_pairs(self):
        self.assertEqual(percentile([1, 3],.5),2)
        self.assertIsNone(percentile([None],.5))
        rows=[{"profile":"legacy","case_id":"a","repeat":1,"turn":1,"status":"ok","wall_duration_ms":100},
              {"profile":"balanced","case_id":"a","repeat":1,"turn":1,"status":"ok","wall_duration_ms":60},
              {"profile":"balanced","case_id":"b","repeat":1,"turn":1,"status":"error"}]
        self.assertEqual(matched_comparisons(rows)[0]["metrics"]["wall_duration_ms"]["median_percent_change"],-40)
        self.assertEqual(summarize(rows)[0]["failed"],1)
    @patch("practice_local.notebench.ManagedOllama", Fixture)
    @patch("practice_local.notebench.available_disk_bytes", return_value=10*GIB)
    @patch("practice_local.notebench.memory_snapshot", return_value=MEMORY)
    def test_full_smoke_report_pipeline(self, *_):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(run_benchmark(MODEL,"legacy,balanced","smoke",1,directory),0)
            path=next(Path(directory).iterdir())
            rows=[json.loads(line) for line in (path/"records.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(rows),12)
            self.assertTrue(all(r["status"]=="ok" for r in rows))
            self.assertTrue(all(r["first_token_ms"]==10 for r in rows))
            manifest=json.loads((path/"manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["model_metadata"]["digest"],"a"*64)
            self.assertEqual(manifest["records"],12)
            summary=json.loads((path/"summary.json").read_text(encoding="utf-8"))
            self.assertEqual(len(summary["groups"]),4)
            self.assertEqual(len(summary["matched_vs_legacy"]),2)
            with (path/"blind-review.csv").open(encoding="utf-8",newline="") as handle:
                candidates=list(csv.DictReader(handle))
            self.assertEqual(len(candidates),12)
            self.assertNotIn("profile",candidates[0])
            self.assertTrue(all(c["expected_facts"] for c in candidates))
            self.assertTrue((path/"REPORT.md").exists())
            self.assertEqual(len(json.loads((path/"review-key.json").read_text(encoding="utf-8"))),12)
    def test_review_pairing_and_missing_values(self):
        key=[{"candidate_id":"a","case_id":"case","profile":"legacy","repeat":1,"turn":1},
             {"candidate_id":"b","case_id":"case","profile":"balanced","repeat":1,"turn":1}]
        ratings={"a":{d:1 for d in DIMENSIONS},"b":{d:2 if d!=DIMENSIONS[-1] else 0 for d in DIMENSIONS}}
        report=analyze(ratings,key,draws=100)
        dims=report["paired_comparisons"][0]["dimensions"]
        self.assertEqual(dims[DIMENSIONS[0]]["mean_delta"],1)
        self.assertEqual(dims[DIMENSIONS[-1]]["mean_delta"],-1)
        self.assertIsNone(dims[DIMENSIONS[0]]["ci95"])
        ratings["b"]=None
        self.assertEqual(analyze(ratings,key,draws=100)["paired_comparisons"][0]["dimensions"][DIMENSIONS[0]]["matched_cases"],0)
