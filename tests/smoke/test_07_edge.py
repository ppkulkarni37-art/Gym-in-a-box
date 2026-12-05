"""Edge supply chain: build the edge stub image, push it to the CLOUD registry, and run it on
the OT operations cluster, which can only pull it through the DMZ relay (dmz-mirror)."""

import json
import urllib.request

from tests.smoke.conftest import ROOT, sh, unique

REPO = "127.0.0.1:5001/gym/edge"
CTX = "k3d-operations"


def test_build_push_run_on_ot(env, detail):
    tag = f"{REPO}:smoke"
    sh("docker", "build", "-q", "-t", tag, str(ROOT / "edge"), timeout=600)
    sh("docker", "push", "-q", tag, timeout=300)
    # Pin by digest: the exact bytes we pushed, no matter what the tag points to later.
    digest_ref = sh("docker", "inspect", "-f", "{{index .RepoDigests 0}}", tag).stdout.strip()

    pod = unique("edge-smoke")
    sh(
        "kubectl",
        "--context",
        CTX,
        "run",
        pod,
        f"--image={digest_ref}",
        "--restart=Never",
        "--image-pull-policy=IfNotPresent",
    )
    try:
        sh(
            "kubectl",
            "--context",
            CTX,
            "wait",
            f"pod/{pod}",
            "--for=jsonpath={.status.phase}=Succeeded",
            "--timeout=240s",
            timeout=260,
        )
        logs = sh("kubectl", "--context", CTX, "logs", pod).stdout
        assert "edge inference stub: ok" in logs
    finally:
        sh("kubectl", "--context", CTX, "delete", "pod", pod, "--wait=false", check=False)

    with urllib.request.urlopen(f"http://127.0.0.1:{env['DMZ_MIRROR_PORT']}/v2/_catalog") as r:
        catalog = json.load(r)["repositories"]
    assert "gym/edge" in catalog, "image did not pass through the DMZ relay"
    detail(f"cloud registry -> dmz-mirror -> OT pod ({digest_ref.split('@')[1][:19]}...)")
