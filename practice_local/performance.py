"""Conservative, local inference planning. No dependencies or telemetry."""
from __future__ import annotations
from dataclasses import dataclass
import ctypes
import math
import os
import re
import subprocess
import sys
from pathlib import Path

from .catalog import SYSTEM

GIB = 1024 ** 3
CONTEXT_TIERS = (2048, 4096, 8192, 12288)
MAX_CONTEXT = CONTEXT_TIERS[-1]

@dataclass(frozen=True)
class Profile:
    name: str
    cache: str
    retain: int
    floor: int = 4096
    fixed_context: int | None = None
    flash: str | None = "1"

PROFILES = {
    "legacy": Profile("legacy", "f16", 0, fixed_context=12288, flash=None),
    "adaptive-f16": Profile("adaptive-f16", "f16", 0),
    "adaptive-q8": Profile("adaptive-q8", "q8_0", 0),
    "balanced": Profile("balanced", "q8_0", 120),
    "low-memory": Profile("low-memory", "q8_0", 0, floor=2048),
    "quality": Profile("quality", "f16", 120),
}

def configure_env(env, profile):
    """Only affect the owned child, not the user's ordinary Ollama service."""
    env = dict(env)
    env.update(OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1",
               OLLAMA_MAX_QUEUE="4", OLLAMA_KV_CACHE_TYPE=profile.cache,
               OLLAMA_KEEP_ALIVE=str(profile.retain), OLLAMA_KV_CACHE_SIZE="0",
               OLLAMA_KV_CACHE_POLICY="lean" if profile.retain == 0 else "balanced")
    # A controlled legacy comparison uses runtime auto Flash Attention.
    if profile.flash is None:
        env.pop("OLLAMA_FLASH_ATTENTION", None)
    else:
        env["OLLAMA_FLASH_ATTENTION"] = profile.flash
    return env

def _command(args, timeout=1.5):
    try:
        return subprocess.check_output(args, text=True, timeout=timeout,
                                       stderr=subprocess.DEVNULL).strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""

def memory_snapshot():
    """Best-effort system memory observations; None means unavailable, not zero."""
    out = {"available_bytes": None, "swap_used_bytes": None, "pressure": None,
           "method": "unavailable"}
    try:
        if sys.platform == "darwin":
            # Memory-pressure level is more useful than raw free pages on macOS.
            level = _command(["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"])
            if level in {"1", "2", "4"}:
                out["pressure"] = level != "1"
            else:
                # -Q queries only; never run memory_pressure without -Q.
                free = _command(["/usr/bin/memory_pressure", "-Q"])
                match = re.search(r"System-wide memory free percentage:\s*(\d+)%", free)
                if match:
                    out["pressure"] = int(match.group(1)) < 12
            vm = _command(["/usr/bin/vm_stat"])
            page = re.search(r"page size of (\d+) bytes", vm)
            if page:
                # Conservative free + speculative proxy, not OS 'available' RAM.
                counts = {k: int(v) for k, v in re.findall(r"Pages (free|speculative):\s*(\d+)", vm)}
                if counts:
                    out["available_bytes"] = sum(counts.values()) * int(page.group(1))
            swap = _command(["/usr/sbin/sysctl", "-n", "vm.swapusage"])
            match = re.search(r"used\s*=\s*([\d.]+)\s*([KMGTP])", swap)
            if match:
                out["swap_used_bytes"] = int(float(match.group(1)) * 1024 ** ("KMGTP".index(match.group(2)) + 1))
            out["method"] = "macOS pressure; free+speculative pages proxy; system swap"
        elif sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                    (k, ctypes.c_uint64) for k in
                    ("total_phys", "avail_phys", "total_page", "avail_page", "total_virtual", "avail_virtual", "avail_extended")]
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                out["available_bytes"] = int(status.avail_phys)
                out["pressure"] = status.avail_phys < max(GIB, status.total_phys // 10)
                out["method"] = "Windows physical memory; swap unavailable"
        elif sys.platform.startswith("linux"):
            data = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s*(\d+)\s+kB", Path("/proc/meminfo").read_text(), re.M)}
            out["available_bytes"] = data.get("MemAvailable")
            if "SwapTotal" in data and "SwapFree" in data:
                out["swap_used_bytes"] = data["SwapTotal"] - data["SwapFree"]
            if out["available_bytes"] is not None:
                out["pressure"] = out["available_bytes"] < max(GIB, data.get("MemTotal", 0) // 10)
            out["method"] = "Linux MemAvailable; system swap"
    except (OSError, ValueError, AttributeError, OverflowError):
        pass
    return out

def estimated_tokens(messages):
    """Deliberately conservative bilingual text heuristic; not a tokenizer.

    Account for the fixed system prompt and chat-template overhead. Estimate
    more tokens for punctuation/UTF-8 and long inputs than chars/4. Ollama
    receives truncate=false/shift=false on adaptive profiles as a second guard.
    """
    texts = [SYSTEM, *(m["content"] for m in messages)]
    return 96 + sum(math.ceil(len(t.encode("utf-8")) / 2) + 24 for t in texts)

def prediction_budget(messages):
    latest = messages[-1]["content"]
    prior = next((m["content"] for m in reversed(messages[:-1]) if m["role"] == "assistant"), "")
    if len(latest) >= 1200 or len(prior) >= 1200 or re.search(r"\b(expand|detailed|lengthen|développe|détaill|allonge)", latest, re.I):
        return 1200
    if re.search(r"\b(one short sentence|one sentence|une seule phrase|under 50 words|moins de 50 mots)\b", latest, re.I):
        return 384
    return 768

class ContextBudgetError(ValueError):
    pass

@dataclass(frozen=True)
class InferencePlan:
    messages: list
    context: int
    predict: int
    keep_alive: int
    estimated_prompt_tokens: int
    omitted_turns: int

    def metadata(self):
        return {"context_tokens": self.context, "max_output_tokens": self.predict,
                "estimated_prompt_tokens": self.estimated_prompt_tokens,
                "omitted_turns": self.omitted_turns, "keep_alive_seconds": self.keep_alive}

def plan_request(messages, profile, pressure=None, retained_context=0, predict_override=None):
    """Never split or remove the newest request. Drop complete oldest turns only.

    Keep a previously selected context bucket while the model is warm so short
    follow-ups do not trigger a needless runner reload. Pressure disables
    retention and allows shrinking back to the minimum required context.
    """
    predict = predict_override if predict_override is not None else (
        1200 if profile.fixed_context else prediction_budget(messages))
    if type(predict) is not int or not 1 <= predict <= 1200:
        raise ValueError("Invalid output token budget.")
    if profile.fixed_context is not None:
        return InferencePlan(list(messages), profile.fixed_context, predict, 0,
                             estimated_tokens(messages), 0)
    chosen = list(messages)
    budget = MAX_CONTEXT
    omitted = 0
    while estimated_tokens(chosen) + predict > budget and len(chosen) > 1:
        chosen = chosen[2:]
        omitted += 1
    estimated = estimated_tokens(chosen)
    if estimated + predict > budget:
        raise ContextBudgetError("The newest message and output budget exceed this model's configured context. Split the document into shorter sections.")
    minimum = 2048 if pressure is True else profile.floor
    if pressure is False and retained_context in CONTEXT_TIERS and profile.retain:
        minimum = max(minimum, retained_context)
    context = next(t for t in CONTEXT_TIERS if t >= max(minimum, estimated + predict))
    # Unknown pressure is not evidence of memory headroom.
    keep = profile.retain if pressure is False else 0
    return InferencePlan(chosen, context, predict, keep, estimated, omitted)
