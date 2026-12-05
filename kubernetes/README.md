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
   password manager ("SOPS age PQ flux talos1018"), `pbpaste | kubectl apply -f -`; ocivm-1 has its own
   key ("SOPS age PQ flux ocivm-1").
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
