"""Opt-in test of the batch launchers with isolated Windows service data."""
import json
import os
from pathlib import Path
import socket
import subprocess

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(
    os.name != "nt" or os.getenv("NEXUS_TEST_WINDOWS_LAUNCH") != "1",
    reason="requires an isolated Windows launch environment",
)


def test_batch_start_reuse_conflict_and_stop():
    run = Path(os.environ["NEXUS_RUN_DIR"]).resolve()
    port = int(os.environ["NEXUS_WEB_PORT"])
    api_port = int(os.environ["NEXUS_API_PORT"])
    assert ROOT / ".tmp" in run.parents and port != 5173 and api_port != 8000
    env = {**os.environ, "NEXUS_NO_PAUSE": "1", "PYTHONIOENCODING": "utf-8"}

    def batch(name):
        command = f'cmd.exe /d /s /c ""{ROOT / (name + ".bat")}" --no-browser"'
        return subprocess.run(
            command, cwd=run.parent, env=env, capture_output=True, encoding="utf-8",
            errors="replace", timeout=100,
        )

    def healthy():
        with httpx.Client(trust_env=False, timeout=3) as client:
            return client.get(f"http://127.0.0.1:{port}/api/v1/health").json()["success"]

    def pids():
        return {
            p.stem: json.loads(p.read_text(encoding="utf-8")).get("pid")
            for p in run.glob("*.json")
        }

    with socket.socket() as occupied:
        occupied.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        occupied.bind(("127.0.0.1", port))
        occupied.listen(16)
        result = batch("start")
        assert result.returncode != 0 and str(port) in result.stdout, result.stdout + result.stderr
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass
        assert not any(pids().values())

    try:
        result = batch("start")
        assert result.returncode == 0 and healthy(), result.stdout + result.stderr
        started = pids()
        assert all(started.get(service) for service in ("mysql", "redis", "qdrant", "worker", "api", "frontend"))
        assert not started.get("ollama")
        result = batch("start")
        assert result.returncode == 0 and pids() == started, result.stdout + result.stderr
    finally:
        result = batch("stop")
        assert result.returncode == 0, result.stdout + result.stderr

    for closed_port in (port, api_port):
        with socket.socket() as probe:
            probe.settimeout(0.5)
            assert probe.connect_ex(("127.0.0.1", closed_port)) != 0
    assert not any(pids().values())
