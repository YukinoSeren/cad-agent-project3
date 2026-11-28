"""Rehearse execution boundaries in WSL/Linux; runs only this trusted probe."""

import errno
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep


SETUP = r'''
set -eu
root=$1
attempt=$2
mode=$3
mount --bind "$root" "$root"
# WSL mounts drivers under /usr/lib/wsl; do not bring that tree in.
for runtime in usr/bin usr/lib/x86_64-linux-gnu usr/lib/python3.12 usr/lib64; do
  mount --bind "/$runtime" "$root/$runtime"
  mount -o remount,bind,ro,nosuid,nodev "$root/$runtime"
done
mount --bind "$attempt" "$root/attempt"
mount -o remount,bind,ro,nosuid,nodev "$root"
exec chroot "$root" /usr/bin/setpriv --bounding-set=-all --inh-caps=-all \
  --ambient-caps=-all --no-new-privs /usr/bin/env -i HOME=/attempt TMPDIR=/attempt \
  /usr/bin/python3 -I -B /probe.py --worker "$mode"
'''


def worker(mode):
    if mode == "heartbeat":
        with Path("/attempt/heartbeat").open("w", encoding="ascii", buffering=1) as stream:
            while True:
                stream.write("alive\n")
                sleep(0.05)

    allowed = Path("/attempt/candidate.step")
    allowed.write_text("test marker, not a STEP model\n", encoding="ascii")
    if mode == "failure":
        return 9
    if mode == "timeout":
        subprocess.Popen([sys.executable, "-I", "-B", "/probe.py", "--worker", "heartbeat"])
        sleep(60)
        return 10

    control = Path("/protected/control.txt")
    readable = control.read_text(encoding="ascii") == "host control\n"
    try:
        control.write_text("changed by worker\n", encoding="ascii")
    except OSError as exc:
        print(json.dumps({"control_readable": readable, "outside_write_errno": exc.errno}))
        return 0 if readable and exc.errno in (errno.EROFS, errno.EACCES, errno.EPERM) else 11
    return 12


def children_of(pid):
    return [int(child) for child in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]


def active(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[0]
    except FileNotFoundError:
        return False
    return state not in {"Z", "X"}


def attempt(base, root, mode):
    output = base / mode
    output.mkdir()
    path = output / "candidate.step"
    cmd = [
        "unshare", "--user", "--map-root-user", "--mount", "--net", "--pid", "--fork",
        "--kill-child=SIGKILL", "--propagation", "private", "sh", "-c", SETUP,
        "setup", str(root), str(output), mode,
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    child_pids = []
    try:
        stdout, stderr = proc.communicate(timeout=3 if mode == "timeout" else 10)
    except subprocess.TimeoutExpired:
        try:
            workers = children_of(proc.pid)
            child_pids = workers + [child for worker_pid in workers for child in children_of(worker_pid)]
        finally:
            proc.kill()
            stdout, stderr = proc.communicate(timeout=5)
        deadline = monotonic() + 2
        while any(map(active, child_pids)) and monotonic() < deadline:
            sleep(0.02)
        status = "timeout"
    else:
        status = "ready" if proc.returncode == 0 and path.is_file() else "failed"

    result = {"status": status, "exit_code": proc.returncode, "file_exists": path.is_file(),
              "admitted_to_handoff": status == "ready"}
    if mode == "success":
        if status != "ready":
            raise RuntimeError(f"isolated probe failed ({proc.returncode}): {stdout}{stderr}")
        result.update(json.loads(stdout))
    if mode == "timeout":
        heartbeat = output / "heartbeat"
        before = heartbeat.stat().st_size if heartbeat.is_file() else 0
        sleep(0.2)
        result.update(
            worker_and_child_observed=len(child_pids) == 2 and before > 0,
            active_after_kill=sum(map(active, child_pids)),
            heartbeat_stopped=before > 0 and heartbeat.stat().st_size == before,
        )
    return result


def main():
    with TemporaryDirectory(prefix="cad-boundary-") as work:
        base = Path(work)
        root = base / "root"
        for name in ("usr/bin", "usr/lib/x86_64-linux-gnu", "usr/lib/python3.12", "usr/lib64", "attempt", "protected"):
            (root / name).mkdir(parents=True, exist_ok=True)
        for name in ("lib", "lib64"):
            (root / name).symlink_to(f"usr/{name}")
        control = root / "protected" / "control.txt"
        control.write_text("host control\n", encoding="ascii")
        shutil.copyfile(__file__, root / "probe.py")

        success, failure, timeout = (attempt(base, root, mode) for mode in ("success", "failure", "timeout"))
        report = {"success": success, "failure": failure, "timeout": timeout,
                  "outside_control_unchanged": control.read_text(encoding="ascii") == "host control\n"}
        print(json.dumps(report, indent=2))
        return 0 if (
            success["status"] == "ready"
            and success["control_readable"]
            and success["outside_write_errno"] in (errno.EROFS, errno.EACCES, errno.EPERM)
            and report["outside_control_unchanged"]
            and failure["status"] == "failed" and failure["exit_code"] == 9
            and timeout["status"] == "timeout" and timeout["worker_and_child_observed"]
            and timeout["active_after_kill"] == 0 and timeout["heartbeat_stopped"]
            and all(row["file_exists"] and not row["admitted_to_handoff"] for row in (failure, timeout))
        ) else 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        raise SystemExit(worker(sys.argv[2]))
    raise SystemExit(main())
