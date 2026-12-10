# NoteBench v1: local inference and writing-quality research

## Fast path on the Mac

Stop the existing Note instance (and only its owned Ollama child on port 11435).
Keep the existing installed model weights. Close memory-heavy applications.
Run from the repository root:

    python3 run.py doctor --model qwen3:1.7b
    python3 run.py bench --model qwen3:1.7b --suite smoke --profiles legacy,balanced
    python3 run.py serve --model qwen3:1.7b --profile balanced

The smoke suite has three synthetic cases (English email, Québec French
progress-note rewriting, fictional source-based review), each with one
follow-up. Two profiles therefore produce 12 timed responses. The fuller
four-profile comparison produces 24. No automatic model downloads.

For a more controlled ablation:

    python3 run.py bench --model qwen3:1.7b --suite smoke --profiles legacy,adaptive-f16,adaptive-q8,balanced --repeats 2

Then run the 24-case full suite with the most promising profiles:

    python3 run.py bench --model qwen3:1.7b --suite full --profiles legacy,balanced --repeats 2

The default fixed output budget is 1,200 tokens across all arms. It can be
reduced with --output-tokens 768, but use the same limit for comparisons.
The production planner instead adapts the response budget (384, 768, 1,200).

## Profiles

| Profile | Context | Requested KV precision | Flash Attention | Retention |
|---|---|---|---|---|
| legacy | 12,288 | f16 | runtime default | 0 |
| adaptive-f16 | adaptive, minimum 4,096 | f16 | requested on | 0 |
| adaptive-q8 | adaptive, minimum 4,096 | q8_0 | requested on | 0 |
| balanced | adaptive, minimum 4,096 | q8_0 | requested on | up to 120 s when normal pressure |
| low-memory | adaptive, minimum 2,048 | q8_0 | requested on | 0 |
| quality | adaptive, minimum 4,096 | f16 | requested on | up to 120 s when normal pressure |

All profiles are constrained to one parallel inference and one loaded model.
The legacy arm matches the old context/retention/precision settings under that
same controlled concurrency. It uses streaming internally to observe intrinsic
first-token latency; the original UI was non-streaming. It is not a byte-for-byte
replay of every inherited Ollama environment setting. The context planner uses
an estimate (UTF-8 bytes / 2 plus template reserve), not the exact tokenizer.
Modern Ollama supports truncate=false and shift=false; older versions may
ignore these flags, so verify long-context behavior before enabling the optimized
profile for users. An explicit length error is preferable to losing the latest
source text. Context can grow to 12,288 tokens; this may increase memory.

The cache precision is **requested**, not certified effective. Ollama can choose
different backend kernels depending on platform. Inspect runtime version and
/api/ps reported context and model/VRAM size. Verify the backend's effective cache
configuration in sanitized local diagnostics; never copy prompt logs.

Official technical references:
- https://docs.ollama.com/faq
- https://docs.ollama.com/api/chat
- https://docs.ollama.com/api/ps
- https://github.com/ollama/ollama/blob/main/api/types.go

## Experimental design

- Case and profile order are deterministically shuffled; seed and dataset hash
  are recorded. Use an unchanged model digest and runtime version.
- Each case starts after a verified unload; the next turn uses the actual
  preceding answer. Compare turn one with turn one and turn two with turn two.
  Generated histories may differ between arms. Follow-up residency is measured,
  not assumed. File-system caching, thermal effects, other applications and
  OS scheduling remain potential confounders.
- Compare prefill and decode timings separately. Tokens per second is
  generated tokens / generation duration. First-token time is measured from
  local request planning through receipt of the first visible text chunk.
- The sampler reports peak sampled Ollama model/VRAM bytes, process-tree RSS,
  available-memory proxy, system-wide swap growth and pressure. RSS can
  double-count shared pages and omit GPU allocations; do not add it to VRAM.
  Unavailable measurements remain null. It is not exact unified-memory
  instrumentation; sampling can miss short peaks and has overhead.
- The runner checks disk and pressure, refuses elevated pressure at admission,
  and stops a run if elevated pressure accompanies >512 MiB observed swap
  growth. This is not a hard operating-system memory cap or a guarantee
  against swapping. Stop manually if the machine becomes unresponsive.
- Record all failed/skipped/truncated requests. Do not drop failures from
  acceptance criteria.

## Files and evaluation

Each run creates a unique directory under bench-results/ (Git ignored):

- manifest.json: profile configuration, model digest, runtime version, hardware,
  dataset hash, seed, completeness and errors.
- records.jsonl: per-turn synthetic input/output and timing, flushed immediately.
- measurements.csv: numeric metrics and status.
- summary.json and REPORT.md: median and 90th percentile metrics by profile/turn.
- blind-review.csv: randomized candidate responses without profile labels.
- review-key.json: candidate-to-profile mapping, keep away from the reviewer.

Kate can score factual precision, factual recall, natural language, and adherence
on 0–2 scales. Independently flag critical meaning changes, invented facts,
unsupported regulatory claims and important omissions. Surface-form regex
probes are debugging signals only, not automatic clinical-quality judgments.
The fictional reference cases intentionally do not claim to reproduce current
OPQ rules. Add licensed, verified public sources to a separate future evaluation
set. Do not use actual clinical records or confidential notes.

Suggested engineering acceptance: no failed requests or new critical meaning
errors on the smoke cases; review longer inputs and the full suite before
publishing a new default. Compare warm first-token and total wall-time, output
length, memory pressure and swap jointly; lower latency alone is insufficient.
For publication-grade claims use more independent cases, randomized repeated
runs, real hardware strata, and blinded human ratings with paired intervals.

The code is an initial benchmark implementation, not a measured result.

After the reviewer completes the CSV, generate paired case-cluster bootstrap estimates locally:

    python3 -m practice_local.bench_review bench-results/notebench-<run-id>

The report keeps critical errors separate from writing scores. Unrated candidates are not imputed. With only three smoke cases, intervals are exploratory and should not be used for safety or publication claims.
