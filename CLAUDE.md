# CLAUDE.md

GitOps for two Talos Linux clusters, deployed by Flux, secrets in SOPS + age, updates by Renovate.
Read `README.md` and `kubernetes/README.md` first. Main branch `master`.

| Cluster | Talos | Flux | Tools |
|---|---|---|---|
| `talos1018` (home, 3 amd64 nodes) | `talos/talos1018/` | `kubernetes/clusters/talos1018` → `apps/talos1018` | default contexts |
| `ocivm-1` (OCI, 1 arm64 node) | `talos/ocivm-1/` | `kubernetes/clusters/ocivm-1` → `apps/ocivm-1` | always `--talosconfig ~/.talos/ocivm-1` / `--kubeconfig ~/.kube/ocivm-1` (both on its NetBird IPv6) |

Versions: `talos/<cluster>/generate.sh` (Talos, Kubernetes) and the HelmReleases.

## Layout and ordering

- Each app is `apps/<cluster>/<category>/<app>/ks.yaml` + `app/` (`app/kustomization.yaml` sets the namespace).
  Add `./<app>/ks.yaml` to the category's `kustomization.yaml`.
- An app on both clusters keeps its shared manifests in `apps/base/<category>/<app>/` (no secrets, no ks.yaml).
  Each cluster's ks.yaml points at the base, or at its own `app/` overlay when it adds secrets or patches.
- One `apps` Kustomization per cluster applies every `ks.yaml`; ordering is per-app `dependsOn`.
  Kustomization names are the app name, `-config` for a second stage that needs the first's CRDs.
- talos1018: `gateway-api` → `cilium`, `cert-manager` → their `-config` → `longhorn` → `longhorn-config`.
  Every app with a Longhorn PVC lists `longhorn-config` in `dependsOn`.
- Cilium and Longhorn keep `deletionPolicy: Orphan`.
- Renaming a Kustomization or moving it to another parent prunes everything it applied; see
  `kubernetes/README.md` "Moving or renaming safely". A Talos `upgrade-k8s` once pruned Flux-owned CoreDNS.

## Rules

- Validate before committing: `./scripts/validate.sh` (`flux` or `talos` for one part).
- Commits: `<type>(<scope>): <message>`, e.g. `fix(container): update image x ( 1.2.3 ➔ 1.2.4 )`. Keep commits,
  PR text and comments short; comment only the non-obvious reason.
- Secrets only in `*.sops.yaml`, `stringData` with plain values, encrypted. `.sops.yaml` picks the key by path.
- Use `${CLUSTER_DOMAIN}`, `${DOMAIN}`, `${IPV6_PREFIX_GUA}` etc. from `cluster-secrets`; never hardcode
  domains or addresses that a variable covers.
- Never edit `talos/*/clusterconfig/` (generated) or `kubernetes/clusters/*/flux-system/` (Flux-managed).
- Pocket ID clients and groups are in fmurodov-tf `pocketid/`; change them there, not in the UI.
- Prefer raw Deployment + Service + HTTPRoute; Helm only for upstream charts that ship CRDs/RBAC/webhooks.
  If a chart supports `route:`, use it instead of a separate HTTPRoute.

## Routing (talos1018)

All apps use Cilium Gateway API; gateways are in namespace `network`. Add `gethomepage.dev/*` annotations.

- Internal: `internal-gateway`, `<name>.${CLUSTER_DOMAIN}`, listener `https-internal`. The DNS wildcard
  (fmurodov-tf) already points at it. UniFi keeps the internet out. Gitea ssh is its own
  LoadBalancer (`gitea-ssh.${CLUSTER_DOMAIN}`).
- External: `internet-gateway`, `<name>.${DOMAIN}`, listener `https-external`. Its addresses are a LAN GUA
  and ULA (only the ULA survives an internet outage); from the internet the only way in is the Cloudflare
  tunnel via Service `cilium-gateway-internet-gateway`.
  A host is public only with a line in cloudflared's configmap and a tunnel CNAME in fmurodov-tf. Never attach
  a `${CLUSTER_DOMAIN}` host to it; an app with both gets two HTTPRoutes (see home-assistant).
- Home DNS: external-dns writes route and annotated LB Service names to UniFi, so they resolve directly at
  home and without internet; Cloudflare keeps the public view.
- DN42: `dn42-gateway` (pool `dn42-pool`), `<name>.fmurodov.dn42`, one `https-<name>` listener and certificate
  per name (ClusterIssuer `dn42`, HTTP-01, no wildcards), plus an AAAA in `dn42/authoritative`. Ports other
  than 80/443 also need a `dn42-fw` rule on rock64 (fmurodov/dn42).

## Talos changes

Edit `talos/<cluster>/patches/`, run `./scripts/validate.sh talos` (no age key needed), then
`talos/<cluster>/generate.sh` and `talosctl apply-config ... --dry-run` before applying.
