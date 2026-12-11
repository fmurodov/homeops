# HomeOps

[![Uptime](https://badge.uptimerobot.com/psp/3c7594ed74ae7d15dabef4da512ed780.svg?theme=dark)](https://stats.uptimerobot.com/K0gMkYB4jR)
![Alertmanager talos1018](https://healthchecks.io/b/2/d11b9303-5549-4751-9af4-50d1c8a8f018.svg)
![Alertmanager ocivm-1](https://healthchecks.io/b/2/e9144cdc-90d4-4a03-bfed-850a51921d94.svg)

GitOps for two Talos Linux Kubernetes clusters, deployed by Flux CD.

| Cluster | Where | Nodes | Network |
|---|---|---|---|
| `talos1018` | home | 3 amd64, all control plane | dual-stack, IPv6 first; pods on routed GUAs |
| `ocivm-1` | Oracle Cloud | 1 arm64 VM, control plane | dual-stack, IPv6 first; pods on ULAs, masqueraded |

```
talos/<cluster>/          # Talos patches + generate.sh (clusterconfig/ is generated)
kubernetes/
├── clusters/<cluster>/   # Flux entrypoint: flux-system, cluster-config, apps
├── apps/<cluster>/       # Everything Flux deploys, by category: ks.yaml + app/
├── apps/base/            # Manifests shared by both clusters
└── components/           # Cluster secrets and shared Kustomize components
scripts/                  # validate.sh (also the pre-commit hook)
docs/                     # Runbooks: disaster recovery, failover to ocivm-1
```

- Platform: Cilium (native routing, LB IPAM, Gateway API), cert-manager, Longhorn on talos1018 (backups to B2), local-path on ocivm-1
- Secrets: SOPS + age, one key per cluster
- Updates: Renovate, one Talos and one Kubernetes PR per cluster; tuppr rolls them out
- CI validates every push
- Cloud side (DNS, tunnels, OCI, NetBird, Pocket ID clients and groups) is OpenTofu in [fmurodov-tf](https://gitlab.com/fmurodov/fmurodov-tf)

See [kubernetes/README.md](kubernetes/README.md), [talos/talos1018/README.md](talos/talos1018/README.md) and [talos/ocivm-1/README.md](talos/ocivm-1/README.md).

Validate before committing: `./scripts/validate.sh` (or `cp scripts/pre-commit .git/hooks/`).

## Hardware

<img src="docs/images/cluster-photo.jpeg" alt="talos1018 nodes" width="300">
