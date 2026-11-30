# Kubernetes (Flux)

```
clusters/<cluster>/
├── flux-system/          # Flux-managed, don't edit
├── cluster-config.yaml   # applies components/<cluster secrets> (cluster-secrets Secret)
└── apps.yaml             # applies apps/<cluster>, substitutes ${VARS} from cluster-secrets
apps/<cluster>/<category>/<app>/
├── ks.yaml               # Flux Kustomization: path, dependsOn, decryption
└── app/                  # manifests, kustomization.yaml sets the namespace
apps/base/<category>/<app>/ # shared by both clusters; ks.yaml points here or at an app/ overlay
components/               # cluster secrets (common = talos1018, ocivm-1) and shared components
```

## Bootstrap

1. Create the `sops-age` Secret in `flux-system`: the talos1018 one is stored as a manifest in the
   password manager ("SOPS flux talos1018"), `pbpaste | kubectl apply -f -`; ocivm-1 has its own key.
2. talos1018: `flux bootstrap github --owner=fmurodov --repository=homeops --branch=master --personal --path=kubernetes/clusters/talos1018`
   (fine-grained PAT with read/write on contents and administration).
   ocivm-1: `kubectl apply -k kubernetes/clusters/ocivm-1/flux-system`.

On a fresh cluster Cilium and CoreDNS are installed by hand first; see `talos/<cluster>/README.md`.

## Secrets

Write a Secret as `app/<app>-secret.sops.yaml` with plain `stringData`, list it in `app/kustomization.yaml`,
and give the `ks.yaml` `decryption.secretRef.name: sops-age`. Then:

```bash
sops --encrypt --in-place path/to/<app>-secret.sops.yaml   # key picked by .sops.yaml path rules
sops path/to/<app>-secret.sops.yaml                         # edit
```

Files under a path containing `ocivm-1/` use the ocivm-1 key, everything else the talos1018 key.

## Moving or renaming safely

- Changing a Kustomization's `spec.path` is safe when the rendered objects stay the same: Flux re-applies them and prunes nothing.
- Renaming a Kustomization, or moving it to another parent, deletes everything it applied (`prune: true`).
  Set `kustomize.toolkit.fluxcd.io/prune: disabled` and `spec.deletionPolicy: Orphan` on it first.
- Cilium and Longhorn keep `deletionPolicy: Orphan` for good.
- Check with `flux diff kustomization <name> --path <dir>` before merging.

## Failover to ocivm-1 (#167)

Wishlist and Pocket ID run active on one cluster and cold (replicas 0) on the other. Litestream and rclone
copy each side's DB and uploads to R2 `homeops-ha/<app>/<cluster>/`; `restore-db`/`restore-uploads` pull
the other side's copy when the local DB is missing. Never run both sides: one writer per app.
Drilled with wishlist on 2026-11-30. Below, "active" is the side being stopped, "standby" the other.

1. Flush uploads on the active side:
   `kubectl -n <ns> exec deploy/<app> -c uploads-sync -- rclone sync /uploads r2:homeops-ha/<app>/<active>/uploads --s3-no-check-bucket`
   and compare `ls /uploads | wc -l` with `rclone lsf … | wc -l`.
2. `flux suspend ks <app>` on the standby, so it can't start early.
3. Standby is talos1018 (failback): with home at 0, rename `<db>*` and `.<db>-litestream` on its PVC
   aside (`….pre-failback-<date>`; `<db>` is `prod.db` or `pocket-id.db`) with a one-off pod, then
   delete the pod so the RWO volume is free.
   Skip this when the standby is ocivm-1 (emptyDir).
4. PR swapping the `replicas: 0` patch between `apps/talos1018/…/<app>/app` and `apps/ocivm-1/…/<app>/app`;
   merge. Litestream logs `litestream shut down` on the stopping side.
5. `flux resume ks <app>` on the standby. Check `restore-uploads` and `restore-db` exit 0, the upload count
   matches, and a known list or login works (port-forward before DNS moves).
6. fmurodov-tf: set `<app> = "<cluster>"` in `tunnel_subdomains` (`modules/cloudflare/main.tf`), merge.
   For a few minutes some Cloudflare edges still use the old tunnel and return 503.

On ocivm-1, shops (bol, Amazon, Coolblue) block the datacenter IP, so wishlist's "add from link" gets no
picture; upload it by hand.
