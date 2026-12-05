# Zone networks

Each Purdue zone is a separate Docker bridge network. Docker blocks traffic
between different bridges by default, so a container can only talk to
containers that share at least one network with it.

| Network | Subnet | Internet? | Purdue level | Real-world equivalent |
|---|---|---|---|---|
| `zone-cloud` | 172.30.0.0/24 | yes | Enterprise / cloud | Azure VNet |
| `zone-ot-dmz` | 172.30.1.0/24 | **no** (`--internal`) | 3.5 (OT DMZ) | DMZ segment between IT and OT firewalls |
| `zone-ot` | 172.30.2.0/24 | **no** (`--internal`) | 3 → 0 | Plant network (operations, cells, robots) |

## Who joins which network

| Component | zone-cloud | zone-ot-dmz | zone-ot |
|---|:-:|:-:|:-:|
| MinIO, Postgres, MLflow, cloud registry | ✅ | | |
| k3d `training` cluster | ✅ | | |
| `dmz-mirror`, `dmz-hub-mirror` | ✅ | ✅ | |
| k3d `operations` cluster | | ✅ | ✅ |
| Edge inference, MuJoCo sim | | | ✅ |

## Rules

1. **Nothing joins both `zone-cloud` and `zone-ot`.** The DMZ is the only bridge.
2. **OT connects outbound to the DMZ only.** The DMZ mirror never opens connections into OT;
   OT pulls from it.
3. **The DMZ mirror is pull-only toward OT.** It serves cached images/artifacts read-only;
   OT cannot push anything back into the cloud through it.
4. `zone-ot-dmz` and `zone-ot` have no internet route. Anything OT needs must come through the DMZ.
5. Host-published ports bind to `127.0.0.1` only (laptop-local admin access, not part of the zone model).

The smoke test `tests/smoke` (zone isolation) checks rules 1, 2 and 4 automatically.

Managed by `scripts/networks.sh up|down|status` (`make networks`).

## The laptop (host) is a special case

- The host has an address on every zone bridge (`172.30.0.1`, `172.30.1.1`, `172.30.2.1`),
  so it can reach any container **by IP**. Containers cannot do this to each other.
- Ports *published* (`-p`) by a container that is only on an `--internal` network are **not**
  reachable from the host. So OT admin access (e.g. `kubectl` to the operations cluster) uses
  the container's OT IP directly, not a published port.
- Treat the host as the "admin jump host". It is outside the zone model.

## DMZ relays

| Relay | Upstream | DNS name (from OT) |
|---|---|---|
| `dmz-mirror` | cloud registry `http://registry:5000` | `http://dmz-mirror:5000` |
| `dmz-hub-mirror` | Docker Hub `https://registry-1.docker.io` | `http://dmz-hub-mirror:5000` |

Both run `registry` in proxy mode: pull-through cache, pushes rejected with `UNSUPPORTED`.

## Kubernetes clusters on the zone networks

- `k3d-training-server-0` (+ `k3d-training-serverlb`): `zone-cloud` only.
- `k3d-operations-server-0`: created on `zone-ot`, then connected to `zone-ot-dmz` by
  `scripts/k8s.sh`. It pulls **all** images through the DMZ relays
  (`docker.io` → `dmz-hub-mirror`, `127.0.0.1:5001` → `dmz-mirror`).
- Because `zone-ot` has no default route, k3s/flannel can't auto-detect the node IP;
  `infra/k8s/operations/k3d-entrypoint-nodeip.sh` sets `node-ip` and `flannel-iface` at every start.
