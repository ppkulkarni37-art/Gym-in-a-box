"""Shared setup for the smoke tests: load .env, headless rendering, helpers."""

from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts" / "smoke"

# Headless rendering for MuJoCo (no window): draw on the GPU via EGL.
# Must be set before mujoco is imported anywhere.
os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("PYOPENGL_PLATFORM", "egl")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")


def _load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"')
    return values


@pytest.fixture(scope="session")
def env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.exists():
        pytest.fail(".env missing - run `make env` first")
    return _load_env_file(path)


@pytest.fixture(scope="session")
def artifacts_dir() -> Path:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    return ARTIFACTS


@pytest.fixture
def detail(record_property):
    """Attach a short human-readable note to the test (shown in the summary table)."""

    def _detail(text: str) -> None:
        record_property("detail", text)

    return _detail


def sh(*cmd: str, timeout: float = 120, check: bool = True) -> subprocess.CompletedProcess:
    """Run a command, capture output, raise with stderr on failure."""
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    if check and proc.returncode != 0:
        raise AssertionError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr.strip()[-800:]}"
        )
    return proc


def unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:6]}"
