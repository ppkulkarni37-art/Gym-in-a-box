"""Zone isolation: prove which connections the zone networks allow and block.

Throwaway busybox containers play each role:
  ot-client   zone-ot + zone-ot-dmz   (like every OT component)
  ot-service  zone-ot only            (an OT service, e.g. edge inference)
  dmz-client  zone-ot-dmz only        (something sitting in the DMZ)
  cloud-client zone-cloud only        (something in the cloud zone)
"""

import json

import pytest

from tests.smoke.conftest import sh, unique

IMAGE = "busybox:1.37.0"


def ip_of(container: str, network: str) -> str:
    out = sh("docker", "inspect", "-f", "{{json .NetworkSettings.Networks}}", container).stdout
    return json.loads(out)[network]["IPAddress"]


@pytest.fixture(scope="module")
def roles():
    names = {}

    def start(role, networks, cmd=("sleep", "600")):
        name = unique(f"smoke-{role}")
        sh("docker", "run", "-d", "--rm", "--name", name, "--network", networks[0], IMAGE, *cmd)
        for extra in networks[1:]:
            sh("docker", "network", "connect", extra, name)
        names[role] = name
        return name

    httpd = ("sh", "-c", "mkdir -p /www && echo ok > /www/index.html && httpd -f -p 8080 -h /www")
    try:
        start("ot-client", ["zone-ot", "zone-ot-dmz"])
        start("ot-service", ["zone-ot"], httpd)
        start("dmz-client", ["zone-ot-dmz"])
        start("cloud-client", ["zone-cloud"])
        yield names
    finally:
        for name in names.values():  # --rm: stopping also removes them
            sh("docker", "stop", "-t", "0", name, check=False)


def can_connect(client: str, host: str, port: int) -> bool:
    return (
        sh(
            "docker",
            "exec",
            client,
            "nc",
            "-z",
            "-w",
            "3",
            host,
            str(port),
            check=False,
            timeout=20,
        ).returncode
        == 0
    )


def can_http(client: str, url: str) -> bool:
    return (
        sh(
            "docker",
            "exec",
            client,
            "wget",
            "-q",
            "-T",
            "4",
            "-O",
            "/dev/null",
            url,
            check=False,
            timeout=20,
        ).returncode
        == 0
    )


# ---------------- allowed ----------------


def test_ot_can_reach_dmz_mirror(roles, detail):
    assert can_http(roles["ot-client"], "http://dmz-mirror:5000/v2/")
    detail("OT -> dmz-mirror:5000 allowed")


# ---------------- blocked: OT -> cloud / internet ----------------


@pytest.mark.parametrize(
    "target,container,port",
    [
        ("MLflow", "gym-cloud-mlflow-1", 5000),
        ("MinIO", "gym-cloud-minio-1", 9000),
        ("cloud registry", "gym-cloud-registry-1", 5000),
    ],
    ids=["MLflow", "MinIO", "registry"],
)
def test_ot_cannot_reach_cloud(roles, detail, target, container, port):
    ip = ip_of(container, "zone-cloud")
    name = container.removeprefix("gym-cloud-").removesuffix("-1")
    assert not can_connect(roles["ot-client"], name, port), f"OT reached {target} by name"
    assert not can_connect(roles["ot-client"], ip, port), f"OT reached {target} by IP {ip}"
    detail(f"OT -> {target} blocked (by name and by IP {ip})")


def test_ot_has_no_internet(roles, detail):
    assert not can_http(roles["ot-client"], "http://example.com")
    detail("OT -> internet blocked")


# ---------------- blocked: cloud / DMZ -> OT ----------------


def test_cloud_cannot_reach_ot_service(roles, detail):
    ip = ip_of(roles["ot-service"], "zone-ot")
    assert not can_connect(roles["cloud-client"], ip, 8080)
    detail(f"cloud -> OT service {ip}:8080 blocked")


def test_dmz_cannot_reach_ot_service(roles, detail):
    ip = ip_of(roles["ot-service"], "zone-ot")
    assert not can_connect(roles["dmz-client"], ip, 8080)
    detail(f"DMZ -> OT service {ip}:8080 blocked")


def test_dmz_cannot_reach_ot_api_on_ot_ip(roles, detail):
    ip = ip_of("k3d-operations-server-0", "zone-ot")
    assert not can_connect(roles["dmz-client"], ip, 6443)
    detail(f"DMZ -> OT k3s API on OT IP {ip}:6443 blocked")


@pytest.mark.xfail(
    reason="KNOWN GAP: OT node has a DMZ leg and k3s listens on all interfaces "
    "(see README 'Later improvements' #5)",
    strict=False,
)
def test_dmz_cannot_reach_ot_api_on_dmz_leg(roles, detail):
    ip = ip_of("k3d-operations-server-0", "zone-ot-dmz")
    detail(f"DMZ -> OT k3s API on the node's DMZ IP {ip}:6443 / kubelet :10250 reachable")
    assert not can_connect(roles["dmz-client"], ip, 6443), "k3s API reachable from the DMZ"
    assert not can_connect(roles["dmz-client"], ip, 10250), "kubelet reachable from the DMZ"


# ---------------- topology rule ----------------


def test_nothing_joins_cloud_and_ot(detail):
    ids = sh("docker", "ps", "-q").stdout.split()
    out = sh("docker", "inspect", "-f", "{{.Name}} {{json .NetworkSettings.Networks}}", *ids).stdout
    offenders = []
    for line in out.splitlines():
        name, nets = line.split(" ", 1)
        nets = json.loads(nets)
        if "zone-cloud" in nets and "zone-ot" in nets:
            offenders.append(name.lstrip("/"))
    assert not offenders, f"containers on both zone-cloud and zone-ot: {offenders}"
    detail(f"{len(ids)} running containers checked, none on both zone-cloud and zone-ot")
