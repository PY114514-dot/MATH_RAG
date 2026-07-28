"""One-command local launcher for the MATH_RAG research workspace.

Usage:
    python start.py
    python start.py --install
    python start.py --no-docker
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
VENV_PYTHON = ROOT / "venv" / "Scripts" / "python.exe"
API_URL = "http://127.0.0.1:8000/api/health"
WEB_URL = "http://127.0.0.1:5173"


def load_env_file(env: dict[str, str], path: Path) -> None:
    """Load simple KEY=VALUE entries without adding a runtime dependency."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def command_exists(name: str) -> bool:
    return shutil.which(name) is not None


def resolve_npm() -> str | None:
    """Return an executable npm command on every supported platform.

    On Windows Node installs npm as ``npm.cmd``.  Checking for ``npm`` can
    succeed via PATHEXT while passing the bare name to CreateProcess still
    fails, so resolve the command once and reuse the concrete path.
    """
    candidates = ("npm.cmd", "npm") if os.name == "nt" else ("npm",)
    return next((path for name in candidates if (path := shutil.which(name))), None)


def run(command: Iterable[str], *, cwd: Path = ROOT, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    print("\n> " + " ".join(command))
    return subprocess.run(list(command), cwd=cwd, check=check, text=True, env=env)


def wait_for(url: str, timeout_seconds: int = 45) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if 200 <= response.status < 500:
                    return True
        except OSError:
            pass
        time.sleep(1)
    return False


def stop(processes: list[subprocess.Popen[object]]) -> None:
    for process in processes:
        if process.poll() is None:
            process.terminate()
    for process in processes:
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the MATH_RAG local workspace.")
    parser.add_argument("--install", action="store_true", help="Install or update Python and npm dependencies before starting.")
    parser.add_argument("--no-docker", action="store_true", help="Do not start PostgreSQL, Redis, and MinIO.")
    args = parser.parse_args()

    created_venv = not VENV_PYTHON.exists()
    if created_venv:
        print("[SETUP] Creating a local Python virtual environment …")
        run([sys.executable, "-m", "venv", "venv"])
    python = str(VENV_PYTHON)
    npm = resolve_npm()
    if not command_exists("node") or npm is None:
        print("[ERROR] Node.js and npm are required. Install Node.js LTS, then run this command again.")
        return 1

    env = os.environ.copy()
    load_env_file(env, ROOT / ".env")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("API_HOST", "127.0.0.1")
    env.setdefault("API_PORT", "8000")

    # Reinstalling the full Python dependency set on every launch is slow and
    # unnecessary. A fresh virtual environment must be populated once; later
    # updates are opt-in via --install.
    if created_venv or args.install:
        run([python, "-m", "pip", "install", "-r", "requirements.txt"])
    if not (WEB_DIR / "node_modules").exists():
        print("[SETUP] Installing Web dependencies …")
        run([npm, "install"], cwd=WEB_DIR)

    if not args.no_docker and command_exists("docker"):
        try:
            run(["docker", "compose", "up", "-d"])
            env.setdefault(
                "RESEARCH_DATABASE_URL",
                "postgresql+psycopg2://mathrag:mathrag_local_only@127.0.0.1:5432/mathrag",
            )
        except subprocess.CalledProcessError:
            print("[WARN] Docker services could not be started. Falling back to the local SQLite research database.")
            env.pop("RESEARCH_DATABASE_URL", None)
    elif not args.no_docker:
        print("[WARN] Docker was not found. Falling back to the local SQLite research database.")

    processes: list[subprocess.Popen[object]] = []
    try:
        print("\n[1/2] Starting FastAPI on http://127.0.0.1:8000 …")
        api_process = subprocess.Popen([python, "-m", "backend.api"], cwd=ROOT, env=env)
        processes.append(api_process)
        if not wait_for(API_URL):
            print("[ERROR] The API did not become ready. Check the terminal output above.")
            return 1

        print("[2/2] Starting the Web workspace on http://127.0.0.1:5173 …")
        web_process = subprocess.Popen([npm, "run", "dev", "--", "--host", "127.0.0.1"], cwd=WEB_DIR, env=env)
        processes.append(web_process)
        if not wait_for(WEB_URL):
            print("[ERROR] The Web workspace did not become ready. Check the terminal output above.")
            return 1

        print(f"\n[READY] Open {WEB_URL}")
        webbrowser.open(WEB_URL)
        print("Press Ctrl+C to stop the API and Web processes. Docker data services stay running.")
        while True:
            if any(process.poll() is not None for process in processes):
                print("[ERROR] A required process exited unexpectedly.")
                return 1
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping MATH_RAG …")
        return 0
    finally:
        stop(processes)


if __name__ == "__main__":
    raise SystemExit(main())
