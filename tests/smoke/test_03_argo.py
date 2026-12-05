"""Argo Workflows on the training cluster: submit hello-world, wait for Succeeded."""

import json

from tests.smoke.conftest import ROOT, sh

ARGO = ("argo", "--context", "k3d-training", "-n", "argo")


def test_hello_world_workflow(detail):
    # `submit --wait -o json` prints the workflow as *submitted*; read the final state afterwards.
    name = (
        sh(
            *ARGO,
            "submit",
            str(ROOT / "tests/smoke/argo-hello.yaml"),
            "--wait",
            "-o",
            "name",
            timeout=240,
        )
        .stdout.strip()
        .splitlines()[-1]
    )
    wf = json.loads(sh(*ARGO, "get", name, "-o", "json").stdout)
    phase = wf["status"]["phase"]
    assert phase == "Succeeded", (
        f"workflow {name} ended in {phase}: {wf['status'].get('message', '')}"
    )
    detail(f"{name} {phase}")
