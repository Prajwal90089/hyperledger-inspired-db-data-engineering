"""Runs notebook cells in one locked-down container per session. Never runs user code on the host."""
import base64
import itertools
import json
import os
import queue
import shutil
import stat
import subprocess
import threading
from pathlib import Path

from .config import settings

MAX_REPLY = 64 * 1024 * 1024


class KernelError(Exception):
    pass


class Kernel:
    def __init__(self, session_id: str, folder: Path):
        s = settings()
        self.name, self.out, self.lock, self.ids = f"enhancex-nb-{session_id}", folder / "out", threading.Lock(), itertools.count(1)
        (folder / "in").mkdir(exist_ok=True)
        self.out.mkdir(exist_ok=True)
        os.chmod(self.out, 0o777)  # the parent folder is private to this service
        command = [
            "docker", "run", "--rm", "-i", "--name", self.name, "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--user", "10001:10001", "--memory", s.notebook_memory, "--memory-swap", s.notebook_memory,
            "--cpus", s.notebook_cpus, "--pids-limit", "128", "--ulimit", "fsize=4294967296", "--ulimit", "core=0",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=256m", "-v", f"{folder / 'in'}:/in:ro", "-v", f"{self.out}:/out",
        ]
        if s.notebook_runtime:
            command += ["--runtime", s.notebook_runtime]
        self.proc = subprocess.Popen([*command, s.notebook_image], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.replies: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        first = self._next(90)
        if not first or not first.get("ready"):
            self.stop()
            raise KernelError("The notebook could not start")

    def _read(self):
        while True:
            line = self.proc.stdout.readline(MAX_REPLY)
            if not line or not line.endswith(b"\n"):
                break
            try:
                self.replies.put(json.loads(line))
            except ValueError:
                break
        self.replies.put(None)

    def _next(self, timeout: float):
        try:
            return self.replies.get(timeout=timeout)
        except queue.Empty:
            return {}

    def alive(self) -> bool:
        return self.proc.poll() is None

    def interrupt(self):
        subprocess.run(["docker", "kill", "-s", "INT", self.name], capture_output=True, timeout=20)

    def run(self, code: str, theme: str) -> dict:
        if not self.lock.acquire(blocking=False):
            raise KernelError("Another cell is still running")
        try:
            rid = next(self.ids)
            self.proc.stdin.write(json.dumps({"id": rid, "code": code, "theme": theme}).encode() + b"\n")
            self.proc.stdin.flush()
            reply = self._next(settings().notebook_cell_timeout)
            if reply == {}:
                self.interrupt()
                reply = self._next(5)
            if not reply or reply.get("id") != rid:
                self.stop()
                raise KernelError("The notebook stopped. It may have run out of time or memory. Run the cells again to restart it")
            return {"ok": bool(reply.get("ok")), "outputs": check_outputs(reply.get("outputs"))}
        except OSError:
            self.stop()
            raise KernelError("The notebook stopped. Run the cells again to restart it") from None
        finally:
            self.lock.release()

    def stop(self):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True, timeout=30)
        self.proc.kill()
        self.proc.wait(timeout=10)


def clear_output(out: Path):
    """Deletes what a notebook left behind, as the notebook's own user."""
    subprocess.run([
        "docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "10001:10001",
        "-v", f"{out}:/out", settings().notebook_image, "sh", "-c",
        "find /out -mindepth 1 -type d -exec chmod 700 {} \\; ; find /out -mindepth 1 -delete",
    ], capture_output=True, timeout=60)


def check_outputs(items) -> list[dict]:
    """The container is not trusted, so only known shapes are passed on."""
    out = []
    for o in items if isinstance(items, list) else []:
        kind = o.get("type") if isinstance(o, dict) else None
        if kind in ("text", "stream"):
            out.append({"type": kind, "text": str(o.get("text", ""))[:200_000]})
        elif kind == "error":
            out.append({"type": kind, "name": str(o.get("name", ""))[:80], "text": str(o.get("text", ""))[:20_000]})
        elif kind == "saved":
            out.append({"type": kind})
        elif kind == "image":
            try:
                raw = base64.b64decode(o.get("png", ""), validate=True)
            except (ValueError, TypeError):
                continue
            if raw.startswith(b"\x89PNG\r\n\x1a\n"):
                out.append({"type": kind, "png": base64.b64encode(raw).decode()})
        elif kind == "table":
            columns = [{"name": str(c.get("name")), "kind": "number" if c.get("kind") == "number" else "text"} for c in o.get("columns", [])[:101]]
            rows = [[v if v is None or isinstance(v, (int, float, bool)) else str(v)[:300] for v in r[: len(columns)]] for r in o.get("rows", [])[:200]]
            out.append({"type": kind, "columns": columns, "rows": rows, "total": int(o.get("total", len(rows)))})
    return out


kernels: dict[str, Kernel] = {}
guard = threading.Lock()


def available() -> bool:
    return settings().notebook_enabled and shutil.which("docker") is not None


def get(session_id: str, folder: Path) -> Kernel:
    if not available():
        raise KernelError("Notebooks are not available on this server because Docker is missing or notebooks are turned off")
    with guard:
        k = kernels.get(session_id)
        if k and k.alive():
            return k
        if sum(x.alive() for x in kernels.values()) >= settings().notebook_max_sessions:
            raise KernelError("All notebook places are in use. Try again shortly")
        kernels[session_id] = k = Kernel(session_id, folder)
        return k


def stop(session_id: str):
    with guard:
        k = kernels.pop(session_id, None)
    if k:
        k.stop()


def take_output(folder: Path) -> bytes | None:
    """Reads the table left by save(). Refuses links, so a cell cannot make the server read other files."""
    path = folder / "out" / "next.parquet"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > settings().max_upload_mb * 1024 * 1024:
            return None
        body = f.read()
    path.unlink(missing_ok=True)
    return body
