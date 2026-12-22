"""Host side of the stage 2 probes (see PROBES.md). Stdlib only; needs docker and git.

Usage: python3 probes.py --clone <fresh clone> --rev <revision> --out <new folder>
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ACCEPTED = "50795a910ce6ef9f3189618e0c1ee8333a6fc7bb"
BROWSER_IMAGE = "df-harness-runner"
RUN_ID = "vfy" + uuid.uuid4().hex[:8]
IMAGE = RUN_ID + "-img"
NET = RUN_ID + "-net"
results = {}


def sh(args, timeout=900, stdin=None):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=stdin)


def record(row, ok, detail):
    results[row] = {"ok": ok, "detail": detail}


def ui(probe, out):
    name = f"{RUN_ID}-{probe.lower()}"
    done = sh(["docker", "run", "-d", "--name", name, "--network", NET,
               "--cpus", "2", "--memory", "3g", IMAGE])
    try:
        if done.returncode:
            return record(probe, False, ["docker run failed: " + done.stderr.strip()])
        with open(os.path.join(HERE, "ui.py"), encoding="utf-8") as fh:
            script = fh.read()
        run = sh(["docker", "run", "-i", "--rm", "--name", name + "-browser", "--network", NET,
                  "-v", f"{out}:/out", "-e", "PYTHONDONTWRITEBYTECODE=1", BROWSER_IMAGE,
                  "python", "-", probe, f"http://{name}:8080"], timeout=300, stdin=script)
        try:
            answer = json.loads(run.stdout.strip().splitlines()[-1])
        except Exception:
            return record(probe, False, ["browser run failed: " + (run.stderr or run.stdout)[-2000:]])
        record(probe, answer["ok"], answer["problems"] + ["note: " + n for n in answer["notes"]])
    finally:
        sh(["docker", "rm", "-f", "-v", name, name + "-browser"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clone", required=True)
    ap.add_argument("--rev", required=True)
    ap.add_argument("--out", required=True)
    opts = ap.parse_args()
    clone, out = os.path.abspath(opts.clone), os.path.abspath(opts.out)
    os.makedirs(out)

    git = ["git", "-C", clone]
    head = sh(git + ["rev-parse", "HEAD"]).stdout.strip()
    if head != opts.rev:
        raise SystemExit(f"clone is at {head}, not {opts.rev}")

    diff = sh(git + ["diff", "--name-status", ACCEPTED, opts.rev, "--", "stage-1"])
    record("K2", diff.returncode == 0 and not diff.stdout.strip(),
           [f"diff of stage-1/: {(diff.stdout + diff.stderr).strip() or 'none'}"])

    stage = os.path.join(clone, "stage-2")
    meta = [os.path.join(d, n) for d, ds, fs in os.walk(stage) for n in ds + fs if n in (".git", ".gitmodules")]

    def files(folder):
        found = {}
        for d, _, fs in os.walk(folder):
            for f in fs:
                path = os.path.join(d, f)
                with open(path, "rb") as fh:
                    found[os.path.relpath(path, folder)] = fh.read()
        return found

    old, new = files(os.path.join(clone, "stage-1")), files(stage)
    detail = [f"Git metadata: {meta or 'none'}",
              f"unchanged from stage-1: {sorted(k for k in old if new.get(k) == old[k])}",
              f"changed: {sorted(k for k in old if k in new and new[k] != old[k])}",
              f"dropped: {sorted(k for k in old if k not in new)}",
              f"added: {sorted(k for k in new if k not in old)}"]

    alone = tempfile.mkdtemp(prefix="vfy-stage-")
    shutil.copytree(stage, alone, dirs_exist_ok=True)
    built = sh(["docker", "build", "--no-cache", "--progress=plain", "-t", IMAGE, alone])
    with open(os.path.join(out, "build.log"), "w") as fh:
        fh.write(built.stdout + built.stderr)
    shutil.rmtree(alone, ignore_errors=True)
    kept = any(k in new and new[k] == old[k] for k in old)
    record("K1", not meta and kept and built.returncode == 0,
           detail + [f"build of stage-2/ alone: exit {built.returncode}"])

    if built.returncode == 0:
        try:
            sh(["docker", "network", "create", "--internal", NET])
            for probe in ("U4", "U5", "U6", "U7", "U8", "U9", "U10", "U11", "U12"):
                ui(probe, out)
        finally:
            sh(["docker", "network", "rm", NET])
            sh(["docker", "rmi", IMAGE])

    first = os.path.join(HERE, "..", "stage-1", "probes.py")
    run = sh(["python3", first, "--clone", clone, "--stage", "stage-2",
              "--out", os.path.join(out, "stage-1-probes")], timeout=1200)
    with open(os.path.join(out, "stage-1-probes.log"), "w") as fh:
        fh.write(run.stdout + run.stderr)
    try:
        with open(os.path.join(out, "stage-1-probes", "probes.json")) as fh:
            rows = json.load(fh)
    except OSError:
        rows = {}
    tail = run.stdout.strip().splitlines()[-1:] or [run.stderr[-1500:]]
    record("U1", run.returncode == 0, tail)
    for row, source in (("U2", "L1"), ("U3", "L2")):
        got = rows.get(source, {"ok": False, "detail": ["not run"]})
        record(row, got["ok"], got["detail"])

    order = sorted(results, key=lambda r: (r[0] != "U", int(r[1:])))
    for row in order:
        print(("PASS " if results[row]["ok"] else "FAIL ") + row)
        for line in results[row]["detail"]:
            print("     " + line)
    with open(os.path.join(out, "probes.json"), "w") as fh:
        json.dump(results, fh, indent=1)
    failed = [r for r in order if not results[r]["ok"]]
    print(f"rows run: {len(order)}; failed: {failed or 'none'}; K3, K4 judged separately")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
