#!/usr/bin/env python3
"""Run Note. Requires Python 3.10+; no packages to install."""
from __future__ import annotations
import argparse
import json
import sys
import subprocess
import threading
import webbrowser
from practice_local.catalog import DEFAULT_MODEL, MODELS
from practice_local.runtime import DemoRuntime, SetupRuntime, ManagedOllama, RuntimeUnavailable, InvalidRequest, find_ollama
from practice_local.device import device_info, model_directory
from practice_local.server import LocalServer
from practice_local.performance import PROFILES


def serve(runtime, port, open_browser, model=DEFAULT_MODEL):
    with LocalServer(port, runtime, model) as server:
        print(f"Note: {server.origin}", flush=True)
        print("Use only generic or fictional content. Ctrl+C closes this workspace.", flush=True)
        if open_browser:
            threading.Timer(0.25, lambda: webbrowser.open(server.origin)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nWorkspace closed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "pull", "verify", "setup", "doctor", "bench"), default="serve", nargs="?")
    parser.add_argument("--model", choices=MODELS, default=DEFAULT_MODEL)
    parser.add_argument("--profile", choices=PROFILES, default="balanced", help="Local inference profile")
    parser.add_argument("--profiles", default="legacy,adaptive-f16,adaptive-q8,balanced", help="Comma-separated NoteBench profiles")
    parser.add_argument("--suite", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--repeats", type=int, default=1, help="NoteBench repeated case sequences")
    parser.add_argument("--seed", type=int, default=20261210, help="NoteBench deterministic order")
    parser.add_argument("--output-tokens", type=int, default=1200, help="Fixed NoteBench output limit for all profiles")
    parser.add_argument("--output", default="bench-results", help="NoteBench output directory")
    parser.add_argument("--demo", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, default=8766, help="Local web UI port")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.demo and args.action != "serve":
        parser.error("Demo mode supports only serve.")
    if not 1024 <= args.port <= 65535 or args.port == 11435:
        parser.error("Choose a UI port from 1024–65535 other than 11435.")
    try:
        if args.action == "doctor":
            info = device_info()
            try:
                find_ollama()
                installed = True
            except RuntimeUnavailable:
                installed = False
            print(f"Operating system: {info['os']} {info['os_version']}")
            print(f"Python: {info['python']}")
            print(f"Ollama executable: {'found' if installed else 'not found'}")
            print(f"Model storage folder: {model_directory()}")
            print("Free disk on model drive: " + (f"{info['free_bytes']/1e9:.1f} GB" if info['free_bytes'] is not None else "unknown"))
            print("Installed memory: " + (f"{info['memory_bytes']/2**30:.1f} GiB" if info['memory_bytes'] is not None else "unknown"))
            print(f"{args.model}: approx. {MODELS[args.model]['size']} download; aim for {MODELS[args.model]['free_gb']} GB free before downloading.")
            return 0
        if args.action == "bench":
            from practice_local.notebench import run_benchmark
            return run_benchmark(args.model, args.profiles, args.suite, args.repeats, args.output, args.seed, args.output_tokens)
        if args.action == "setup":
            serve(SetupRuntime(), args.port, not args.no_browser, args.model)
            return 0
        if args.demo:
            serve(DemoRuntime(), args.port, not args.no_browser, args.model)
            return 0
        print("Starting a separate Ollama process and checking its cloud-disabled startup marker…", flush=True)
        with ManagedOllama(profile=args.profile) as runtime:
            if args.action == "pull":
                print(f"Checking local weights for {args.model}; a new download requires internet.", flush=True)
                downloaded = runtime.pull(args.model)
                if not downloaded:
                    print("Model already installed; reusing existing local weights.")
                print("Local model verified. Run the verify command with your internet disconnected.")
            elif args.action == "verify":
                status = runtime.status()
                # Fixed synthetic prompt, never user's own content. This must be run offline by the user.
                result = runtime.chat(args.model, [{"role":"user", "content":"Write one short sentence thanking someone for attending a fictional workshop. Do not add details."}])
                version = runtime.client.request("GET", "/api/version").get("version", "unknown")
                tags = runtime.client.request("GET", "/api/tags")["models"]
                digest = next((row.get("digest") for row in tags if row.get("name") == args.model), None)
                print(json.dumps({"model": args.model, "runtime_version": version, "model_digest": digest, "cloud_disabled_marker": status["cloud_disabled_marker"], "generated_text": result["text"], "timing": result["timing"], "truncated": result["truncated"]}, indent=2, ensure_ascii=False))
                print("PASS: a real response from the managed local runtime. Confirm you disconnected networking during this test; the script cannot verify your device's network state.")
            else:
                serve(runtime, args.port, not args.no_browser, args.model)
        return 0
    except (RuntimeUnavailable, InvalidRequest, OSError) as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        print("For setup instructions without a running model: python run.py setup", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130
    except subprocess.CalledProcessError:
        print("STOP: Ollama model download failed. Check the official model and network connection.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
