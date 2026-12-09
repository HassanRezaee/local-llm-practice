#!/usr/bin/env python3
"""Owner-only first publication of the educational preview.

Default: validate the extracted files, with no network access or writes.
--publish: create a NEW private repository, push the verified tree, compare the
remote main commit, and make that exact repository public. Never overwrite an
existing repository, force-push, or stage anything outside this release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess

OWNER = "HassanRezaee"
REPO = "local-llm-practice"
TARGET = f"{OWNER}/{REPO}"
ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "MANIFEST.sha256"
DESCRIPTION = "Local AI literacy for mental health professionals. A guided Ollama workspace for generic and fictional tasks. Educational preview; no clinical use."


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stop(message):
    raise SystemExit(f"STOP: {message}")


def inventory(root=ROOT):
    root = root.resolve()
    if root.name != REPO or root == Path.home() or not (root / "run.py").is_file() or not (root / "practice_local/runtime.py").is_file():
        stop("Not a clean extracted project folder.")
    if (Path.home() / ".git").exists():
        stop("Home-directory Git metadata exists. Resolve that before publishing.")
    if any(k.startswith("GIT_") for k in os.environ):
        stop("Git environment overrides detected. Use a clean terminal.")
    if (root / ".git").exists():
        stop("This checkout already contains Git metadata. Use a fresh extraction.")
    manifest = root / MANIFEST
    if not manifest.is_file() or manifest.is_symlink():
        stop("Release manifest is missing or unsafe.")
    expected = {}
    for line in manifest.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  (.+)", line)
        if not match:
            stop("Malformed release manifest.")
        sha, rel = match.groups()
        path = PurePosixPath(rel)
        if path.is_absolute() or any(x in (".", "..", ".git") for x in path.parts) or "\\" in rel or rel in expected or rel == MANIFEST:
            stop(f"Unsafe release path: {rel}")
        p = root / path
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root) or digest(p.read_bytes()) != sha:
            stop(f"Release file is missing, unsafe or changed: {rel}")
        expected[rel] = sha
    expected[MANIFEST] = digest(manifest.read_bytes())
    actual = set()
    for p in root.rglob("*"):
        if p.is_symlink():
            stop(f"Symbolic link in release: {p.relative_to(root)}")
        if p.is_file() and p.name != ".DS_Store" and not ("__pycache__" in p.parts and p.suffix == ".pyc"):
            actual.add(p.relative_to(root).as_posix())
    if actual != set(expected):
        stop(f"Unexpected inventory; extra={sorted(actual-set(expected))}, missing={sorted(set(expected)-actual)}")
    return expected


def run(*args, check=True, capture=False, binary=False):
    env = {**os.environ, "GH_HOST": "github.com", "GH_PROMPT_DISABLED": "1"}
    env.pop("GH_REPO", None)
    return subprocess.run(args, cwd=ROOT, env=env, check=check, capture_output=capture, text=not binary)


def remote_status():
    return json.loads(run("gh", "repo", "view", TARGET, "--json", "nameWithOwner,visibility,url,defaultBranchRef", capture=True).stdout)


def verify_remote(head, visibility):
    state = remote_status()
    if (state["nameWithOwner"].casefold() != TARGET.casefold() or state["visibility"] != visibility or (state.get("defaultBranchRef") or {}).get("name") != "main"):
        stop("Remote repository identity, visibility or default branch is unexpected.")
    sha = run("gh", "api", f"repos/{TARGET}/git/ref/heads/main", "--jq", ".object.sha", capture=True).stdout.strip()
    if sha != head:
        stop("Remote main differs from the verified local release.")
    return state


def publish(expected):
    if run("git", "rev-parse", "--show-toplevel", check=False, capture=True).returncode == 0:
        stop("Project is inside an existing Git repository.")
    login = run("gh", "api", "user", "--jq", ".login", capture=True).stdout.strip()
    if login.casefold() != OWNER.casefold():
        stop(f"Unexpected GitHub account: {login}")
    # The create command also refuses any existing name; never update a repository here.
    if run("gh", "repo", "view", TARGET, check=False, capture=True).returncode == 0:
        stop("Target already exists. No changes made. Inspect it before any update.")
    run("git", "init", "-b", "main")
    top = Path(run("git", "rev-parse", "--show-toplevel", capture=True).stdout.strip()).resolve()
    if top != ROOT:
        stop("Git initialized in an unexpected folder.")
    # List every allowed path explicitly. Never use git add .
    run("git", "add", "--", *sorted(expected))
    staged = run("git", "ls-files", "-z", capture=True, binary=True).stdout.split(b"\0")
    if {os.fsdecode(x) for x in staged if x} != set(expected):
        stop("Staged inventory differs from release.")
    for rel, sha in expected.items():
        if digest(run("git", "show", ":" + rel, capture=True, binary=True).stdout) != sha:
            stop(f"Staged bytes differ: {rel}")
    run("git", "commit", "-m", "Publish TIL Local AI educational preview v0.2.0")
    # Verify committed content too: hooks or configuration must not alter the tree.
    head = run("git", "rev-parse", "HEAD", capture=True).stdout.strip()
    committed = run("git", "ls-tree", "-r", "--name-only", "-z", head, capture=True, binary=True).stdout.split(b"\0")
    if {os.fsdecode(x) for x in committed if x} != set(expected):
        stop("Committed inventory differs from release.")
    for rel, sha in expected.items():
        if digest(run("git", "show", f"{head}:{rel}", capture=True, binary=True).stdout) != sha:
            stop(f"Committed bytes differ: {rel}")
    run("gh", "repo", "create", TARGET, "--private", f"--source={ROOT}", "--remote=origin", "--push", "--description", DESCRIPTION, "--homepage", "https://therapistintheloop.org/")
    verify_remote(head, "PRIVATE")
    print("Verified the private GitHub repository and remote main commit.", flush=True)
    # Only this explicit --publish path changes visibility, and only after verifying the exact new tree.
    run("gh", "repo", "edit", TARGET, "--visibility", "public", "--accept-visibility-change-consequences")
    state = verify_remote(head, "PUBLIC")
    print(f"PUBLIC: {state['url']}\nVerified main: {head}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Explicitly publish this new verified repository as public")
    args = parser.parse_args()
    expected = inventory()
    print(f"PASS: Verified {len(expected)} files in {ROOT}", flush=True)
    if not args.publish:
        print("Dry run only. No Git or GitHub changes made.")
        return
    print("Publishing a NEW public educational preview, not a clinical product.", flush=True)
    try:
        publish(expected)
    except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as exc:
        stop(f"Publication did not finish or could not be verified ({type(exc).__name__}). Inspect the target repository and local checkout before retrying; no automatic overwrite or retry.")


if __name__ == "__main__":
    main()
