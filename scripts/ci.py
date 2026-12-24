#!/usr/bin/env python3
"""Dispatch the engine workflow, wait, and download its artifact. Linux, stdlib only.

usage: ci.py <output directory> [record] [no-simulator] [nature-only] [ref=<branch>] [run=<id>]
`run=<id>` only waits for and downloads a run dispatched earlier.
The GitHub token is read from GITHUB_PERSONAL_ACCESS_TOKEN (environment or
~/.hermes/.env) and never printed.
"""
import io
import json
import os
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

REPO = "https://api.github.com/repos/valentiin123/lueur"
KEY = "GITHUB_PERSONAL_ACCESS_TOKEN"


def token():
    if os.environ.get(KEY):
        return os.environ[KEY]
    for line in (Path.home() / ".hermes/.env").read_text().splitlines():
        name, _, value = line.strip().partition("=")
        if name == KEY:
            return value.strip("\"'")
    sys.exit(f"{KEY} not found")


def api(path, body=None, raw=False):
    request = urllib.request.Request(REPO + path, data=None if body is None else json.dumps(body).encode())
    # Unredirected: artifact downloads redirect to a host that must not get the token.
    request.add_unredirected_header("Authorization", "Bearer " + token())
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    return data if raw else json.loads(data or b"null")


def main():
    out = Path(sys.argv[1])
    ref = next((a[4:] for a in sys.argv if a.startswith("ref=")), "main")
    head = subprocess.check_output(["git", "rev-parse", "origin/" + ref], text=True).strip()
    known = next((a[4:] for a in sys.argv if a.startswith("run=")), None)
    if known:
        run = api(f"/actions/runs/{known}")
    else:
        before = {r["id"] for r in api("/actions/workflows/engine.yml/runs?per_page=10")["workflow_runs"]} \
            if any(w["path"].endswith("engine.yml") for w in api("/actions/workflows")["workflows"]) else set()
        api("/actions/workflows/engine.yml/dispatches", {"ref": ref, "inputs": {
            "record": "true" if "record" in sys.argv else "false",
            "simulator": "false" if "no-simulator" in sys.argv else "true",
            "nature_only": "true" if "nature-only" in sys.argv else "false"}})
        run = None
        while run is None:
            time.sleep(5)
            runs = api("/actions/workflows/engine.yml/runs?per_page=10")["workflow_runs"]
            run = next((r for r in runs if r["id"] not in before and r["head_branch"] == ref), None)
        print("run", run["id"], run["head_sha"][:7], "expected", head[:7], flush=True)
    while run["status"] != "completed":
        time.sleep(15)
        run = api(f"/actions/runs/{run['id']}")
    print(run["conclusion"], run["html_url"])
    for job in api(f"/actions/runs/{run['id']}/jobs")["jobs"]:
        for step in job["steps"]:
            print(" ", step["conclusion"], step["name"])
        out.mkdir(parents=True, exist_ok=True)
        try:  # one log per job; a missing one must not lose the artifacts
            (out / f"{job['name']}.log").write_bytes(api(f"/actions/jobs/{job['id']}/logs", raw=True))
        except OSError as error:
            print("  no log for", job["name"], error)
    for artifact in api(f"/actions/runs/{run['id']}/artifacts")["artifacts"]:
        if artifact["name"] == "nature-pack":
            continue
        zipfile.ZipFile(io.BytesIO(api(f"/actions/artifacts/{artifact['id']}/zip", raw=True))).extractall(out)
    print("downloaded to", out)


if __name__ == "__main__":
    main()
