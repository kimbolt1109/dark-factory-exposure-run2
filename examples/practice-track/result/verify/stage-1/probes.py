"""Host side of the stage 1 probes (see PROBES.md). Stdlib only; needs docker.

Usage: python3 probes.py --clone <fresh clone> --out <new folder> [--stage stage-N]
--stage re-runs these probes against a later stage folder (default stage-1).
"""
import argparse
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.request
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
CLIENT_IMAGE = "python:3.12-slim"
RUN_ID = "vfy" + uuid.uuid4().hex[:8]
IMAGE = RUN_ID + "-img"
NET = RUN_ID + "-net"
results = {}
containers = []


def sh(args, timeout=900, stdin=None):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=stdin)


def record(row, ok, detail):
    old = results.get(row)
    if old:
        ok = ok and old["ok"]
        detail = old["detail"] + detail
    results[row] = {"ok": ok, "detail": detail}


def start(port=None):
    name = f"{RUN_ID}-s{len(containers)}"
    args = ["docker", "run", "-d", "--name", name, "--network", NET, "--cpus", "2", "--memory", "3g"]
    if port:
        args += ["-e", f"PORT={port}"]
    done = sh(args + [IMAGE])
    containers.append(name)
    if done.returncode:
        raise RuntimeError("docker run failed: " + done.stderr.strip())
    return name


def stop(name):
    sh(["docker", "rm", "-f", "-v", name])


def client(probe, name, port=8080):
    with open(os.path.join(HERE, "client.py"), encoding="utf-8") as fh:
        script = fh.read()
    done = sh(["docker", "run", "-i", "--rm", "--network", NET, CLIENT_IMAGE,
               "python", "-", probe, name, str(port)], timeout=600, stdin=script)
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except Exception:
        return {"ok": False, "problems": ["client failed: " + (done.stderr or done.stdout)[-1500:]],
                "notes": [], "slowest": {}}


def run_client(row, probe, name, port=8080):
    out = client(probe, name, port)
    record(row, out["ok"], [f"{probe}: {p}" for p in out["problems"]]
           + [f"{probe} note: {n}" for n in out["notes"]] + [f"{probe} slowest: {out['slowest']}"])
    return out


def one(row, probe=None, port=None):
    name = start(port)
    run_client(row, probe or row, name, port or 8080)
    return name


def command_lines(text):
    blocks = re.findall(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```", text, re.S | re.M)
    source = "\n".join(blocks) if blocks else "\n".join(
        l for l in text.splitlines() if l.strip().lstrip("$ ").startswith("docker"))
    source = source.replace("\\\n", " ")
    return [l.strip().removeprefix("$ ") for l in source.splitlines()
            if l.strip() and not l.strip().startswith("#")]


def port_busy(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def probe_l2(stage, out):
    lines = command_lines(open(os.path.join(stage, "RUN.md"), encoding="utf-8").read())
    detail = [f"command lines in RUN.md: {lines}"]
    if not lines:
        return record("L2", False, detail + ["no command found"])
    if port_busy(8080):
        return record("L2", False, detail + ["host port 8080 busy before the probe: probe did not start"])
    log = open(os.path.join(out, "run-md.log"), "w")
    began = time.monotonic()
    proc = subprocess.Popen(["bash", "-c", lines[0]], cwd=stage, stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    ok = False
    while time.monotonic() - began < 180:
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=3) as answer:
                ok = answer.status == 200
                break
        except Exception:
            if proc.poll() not in (None, 0):
                break
            time.sleep(0.5)
    took = time.monotonic() - began
    detail.append(f"healthy={ok} after {took:.1f} s; exit code so far {proc.poll()}")
    ids = sh(["docker", "ps", "-q", "--filter", "publish=8080"]).stdout.split()
    for cid in ids:
        stop(cid)
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    log.close()
    record("L2", ok and len(lines) == 1, detail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clone", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stage", default="stage-1")
    opts = ap.parse_args()
    os.makedirs(opts.out)
    stage = os.path.join(os.path.abspath(opts.clone), opts.stage)

    files = sorted(os.path.relpath(os.path.join(d, f), stage)
                   for d, _, fs in os.walk(stage) for f in fs)
    runmd = os.path.join(stage, "RUN.md")
    length = len(open(runmd, encoding="utf-8").read().splitlines()) if os.path.exists(runmd) else 0
    record("L1", "Dockerfile" in files and 0 < length <= 60 and len(files) >= 3,
           [f"files: {files}", f"RUN.md lines: {length}"])

    alone = tempfile.mkdtemp(prefix="vfy-stage-")
    shutil.copytree(stage, alone, dirs_exist_ok=True)
    built = sh(["docker", "build", "--no-cache", "--progress=plain", "-t", IMAGE, alone], timeout=900)
    open(os.path.join(opts.out, "build.log"), "w").write(built.stdout + built.stderr)
    record("J1", built.returncode == 0, [f"build of {opts.stage}/ alone: exit {built.returncode}"])
    if built.returncode:
        record("L6", False, ["build failed"])
        return finish(opts.out)

    try:
        sh(["docker", "network", "create", "--internal", NET])

        began = time.monotonic()
        name = start()
        run_client("L6", "wait_healthy", name)
        took = time.monotonic() - began
        record("L6", took <= 30, [f"healthy {took:.1f} s after docker run (client start included)"])
        stop(name)

        stop(one("L4", "first_read"))
        stop(one("L4", "first_inc"))
        name = start()
        run_client("L4", "seed7", name)
        sh(["docker", "restart", name])
        run_client("L4", "first_read", name)
        stop(name)

        stop(one("L5", "wait_healthy"))
        for port in (8081, 9123):
            name = one("L5", "wait_healthy", port)
            run_client("L5", "closed_8080", name, port)
            stop(name)

        for row in ("L7", "L9", "L10", "L11", "L12", "L13", "L14", "L15", "L16", "L17",
                    "L18", "L19", "L20", "L21", "L22", "L23"):
            name = one(row)
            state = sh(["docker", "inspect", "-f", "{{.State.Running}} {{.State.OOMKilled}}", name]).stdout.strip()
            if state != "true false":
                record(row, False, [f"container state after probe (running, oom): {state}"])
            if row == "L7":
                stats = sh(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name]).stdout.strip()
                record(row, True, [f"memory after load: {stats}"])
            stop(name)

        cfg = json.loads(sh(["docker", "image", "inspect", IMAGE]).stdout)[0]["Config"]
        start_cmd = (cfg.get("Entrypoint") or []) + (cfg.get("Cmd") or [])
        installs = re.search(r"(pip|npm|yarn|pnpm|apt-get|apk|cargo|go) +(install|add|get|mod)",
                             " ".join(start_cmd))
        name = one("L8", "L9")
        record("L8", not installs, [f"start command: {start_cmd}"])
        stop(name)
        record("L22", not cfg.get("Volumes"), [f"image volumes: {cfg.get('Volumes')}"])

        probe_l2(stage, opts.out)
    finally:
        for name in containers:
            stop(name)
        sh(["docker", "network", "rm", NET])
        sh(["docker", "rmi", IMAGE])
        shutil.rmtree(alone, ignore_errors=True)
    finish(opts.out)


def finish(out):
    order = sorted(results, key=lambda r: (r[0] != "L", int(r[1:])))
    for row in order:
        print(("PASS " if results[row]["ok"] else "FAIL ") + row)
        for line in results[row]["detail"]:
            print("     " + line)
    json.dump(results, open(os.path.join(out, "probes.json"), "w"), indent=1)
    failed = [r for r in order if not results[r]["ok"]]
    print(f"rows run: {len(order)}; failed: {failed or 'none'}; L3 has no probe; J2, J3 judged separately")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
