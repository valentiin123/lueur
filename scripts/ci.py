#!/usr/bin/env python3
"""Dispatch the engine workflow, wait, and download what it made. Linux, stdlib only.

The repository is public: every artifact is deleted once downloaded (failed run
included), and the IPA and dSYM come from the run's draft release, also deleted.
Visibility is never changed here.

usage: ci.py <output directory> [record] [no-simulator] [nature-only] [ref=<branch>] [run=<id>]
`run=<id>` only waits for and downloads a run dispatched earlier.
After 9 minutes (CI_WAIT seconds) it stops with exit code 3: call again with `run=<id>`.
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

REPO = "https://api.github.com/repos/valentiin123/noolum"
KEY = "GITHUB_PERSONAL_ACCESS_TOKEN"


def token():
    if os.environ.get(KEY):
        return os.environ[KEY]
    for line in (Path.home() / ".hermes/.env").read_text().splitlines():
        name, _, value = line.strip().partition("=")
        if name == KEY:
            return value.strip("\"'")
    sys.exit(f"{KEY} not found")


def api(path, body=None, raw=False, method=None, accept=None):
    request = urllib.request.Request(REPO + path, data=None if body is None else json.dumps(body).encode(),
                                     method=method)
    if accept:
        request.add_header("Accept", accept)
    # Unredirected: artifact downloads redirect to a host that must not get the token.
    request.add_unredirected_header("Authorization", "Bearer " + token())
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read()
    return data if raw else json.loads(data or b"null")


def fetch(run_id, out):
    """Downloads then deletes the artifacts and the draft release of a finished run."""
    failed = []
    for artifact in api(f"/actions/runs/{run_id}/artifacts")["artifacts"]:
        try:
            data = api(f"/actions/artifacts/{artifact['id']}/zip", raw=True)
            where = out / "packs" if artifact["name"] == "nature-pack" else out
            zipfile.ZipFile(io.BytesIO(data)).extractall(where)
        except (OSError, zipfile.BadZipFile) as error:
            failed.append(f"{artifact['name']}: {error}")
        finally:
            api(f"/actions/artifacts/{artifact['id']}", method="DELETE")
            print("artifact deleted:", artifact["name"])
    for release in api("/releases?per_page=30"):
        if release["tag_name"] != f"build-{run_id}":
            continue
        if not release["draft"]:
            sys.exit(f"release build-{run_id} is PUBLIC: delete it")
        for asset in release["assets"]:
            data = api(f"/releases/assets/{asset['id']}", raw=True, accept="application/octet-stream")
            if len(data) != asset["size"]:
                sys.exit(f"{asset['name']}: truncated, draft kept")
            (out / asset["name"]).write_bytes(data)
        api(f"/releases/{release['id']}", method="DELETE")
        print("draft release fetched and deleted")
    if failed:
        sys.exit("not downloaded: " + "; ".join(failed))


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
    start = time.monotonic()
    while run["status"] != "completed":
        if time.monotonic() - start > float(os.environ.get("CI_WAIT", "540")):
            print("still running, resume with run=" + str(run["id"]))
            sys.exit(3)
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
    out.mkdir(parents=True, exist_ok=True)
    fetch(run["id"], out)
    print("downloaded to", out)


if __name__ == "__main__":
    main()
