"""cosign: sign and verify a dummy model file with a local key pair, fully offline.

cosign v3 uploads signatures to the public Rekor transparency log by default. To make that
impossible, cosign runs in a container with NO network (--network none) and an empty signing
config (no Rekor, no timestamp authority). Keys live in .secrets/cosign/ (git-ignored).
"""

import json
import os
import shutil
from pathlib import Path

import pytest

from tests.smoke.conftest import ROOT, sh

WORK = ROOT / ".secrets" / "cosign"
SIGNING_CONFIG = ROOT / "infra" / "cosign" / "offline-signing-config.json"
COSIGN_BIN = shutil.which("cosign")
IMAGE = "busybox:1.37.0"


def cosign(env, *args: str, check: bool = True):
    return sh(
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-e",
        f"COSIGN_PASSWORD={env['COSIGN_PASSWORD']}",
        "-v",
        f"{COSIGN_BIN}:/cosign:ro",
        "-v",
        f"{SIGNING_CONFIG}:/config/signing-config.json:ro",
        "-v",
        f"{WORK}:/w",
        "-w",
        "/w",
        IMAGE,
        "/cosign",
        *args,
        check=check,
        timeout=60,
    )


@pytest.fixture(scope="module")
def keys(env) -> Path:
    assert COSIGN_BIN, "cosign not installed (make tools)"
    WORK.mkdir(parents=True, exist_ok=True)
    if not (WORK / "cosign.key").exists():
        cosign(env, "generate-key-pair")
    return WORK


def test_sign_and_verify(env, keys, detail):
    blob = keys / "dummy-model.bin"
    blob.write_bytes(os.urandom(4096))
    cosign(
        env,
        "sign-blob",
        "--key",
        "cosign.key",
        "--signing-config",
        "/config/signing-config.json",
        "--bundle",
        "dummy-model.bundle",
        "dummy-model.bin",
    )

    bundle = json.loads((keys / "dummy-model.bundle").read_text())
    tlog = bundle.get("verificationMaterial", {}).get("tlogEntries", [])
    assert tlog == [], "signature was recorded in a transparency log (should be offline)"

    proc = cosign(
        env,
        "verify-blob",
        "--key",
        "cosign.pub",
        "--bundle",
        "dummy-model.bundle",
        "--insecure-ignore-tlog=true",
        "dummy-model.bin",
    )
    assert "Verified OK" in proc.stdout + proc.stderr
    detail("signed offline (0 tlog entries), verified with cosign.pub")


def test_tampered_file_is_rejected(env, keys, detail):
    blob = keys / "dummy-model.bin"
    if not (keys / "dummy-model.bundle").exists():
        pytest.skip("needs test_sign_and_verify first")
    blob.write_bytes(blob.read_bytes() + b"tampered")
    proc = cosign(
        env,
        "verify-blob",
        "--key",
        "cosign.pub",
        "--bundle",
        "dummy-model.bundle",
        "--insecure-ignore-tlog=true",
        "dummy-model.bin",
        check=False,
    )
    assert proc.returncode != 0, "tampered file was accepted!"
    detail("file changed after signing -> verification fails (as it must)")
