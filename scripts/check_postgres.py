"""Run the explicitly requested PostgreSQL test in a throwaway loopback-only container."""

from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE = "pgvector/pgvector@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-container",
        action="store_true",
        required=True,
        help="Start an isolated pgvector test container on 127.0.0.1:55432 and stop it on exit",
    )
    parser.parse_args()
    token = uuid.uuid4().hex
    name = f"scholar-test-{token}"
    env = os.environ.copy()
    password = secrets.token_urlsafe(32)
    env["POSTGRES_PASSWORD"] = password
    env["SCHOLAR_TEST_PASSWORD"] = password
    env["SCHOLAR_TEST_INSTANCE"] = token
    for key in list(env):
        if key.startswith("PG") or key in (
            "SCHOLAR_DEV_PASSWORD",
            "SCHOLAR_CONFIG",
            "DATABASE_URL",
        ):
            env.pop(key)
    container = subprocess.run(
        [
            "docker",
            "run",
            "--detach",
            "--rm",
            "--name",
            name,
            "--label",
            "scholar.test=" + token,
            "--tmpfs",
            "/var/lib/postgresql/data:rw",
            "--publish",
            "127.0.0.1:55432:5432",
            "--env",
            "POSTGRES_PASSWORD",
            "--env",
            "POSTGRES_DB=scholar_rag_test",
            "--env",
            "POSTGRES_USER=scholar",
            IMAGE,
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    if container.returncode:
        sys.stderr.write(
            "Unable to launch the test container. Check Docker, image access, or port 55432.\n"
        )
        return 2
    cid = container.stdout.strip()
    try:
        for _ in range(60):
            ready = subprocess.run(
                [
                    "docker",
                    "exec",
                    cid,
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "scholar",
                    "-d",
                    "scholar_rag_test",
                ],
                capture_output=True,
                timeout=5,
            )
            if ready.returncode == 0:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("Test database did not become ready")
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "pytest",
                "-q",
                "tests/integration/test_postgres.py",
                "tests/integration/test_combined.py",
                "--tb=short",
            ],
            env=env,
            cwd=ROOT,
            timeout=240,
        ).returncode
    finally:
        # The immutable Docker ID belongs to the new --rm container only.
        subprocess.run(
            ["docker", "stop", "-t", "5", cid], check=True, stdout=subprocess.DEVNULL, timeout=25
        )
        print("Stopped the disposable test container.", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
