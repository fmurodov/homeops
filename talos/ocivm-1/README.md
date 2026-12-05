# ocivm-1

Oracle Cloud cluster: 1 arm64 VM, control plane, managed by Flux from
`kubernetes/clusters/ocivm-1`. The VM, network and addresses are in fmurodov-tf.

```
ocivm-1/
├── generate.sh          # versions + talosctl gen config; writes clusterconfig/
├── secrets.sops.yaml    # talosctl gen secrets bundle (ocivm-1 key + admin key)
└── patches/             # controlplane.yaml, firewall.yaml
```

## Never touch talos1018 by mistake

Keep this cluster's configs in their own files and always pass them:

```bash
talosctl --talosconfig ~/.talos/ocivm-1 ...
kubectl --kubeconfig ~/.kube/ocivm-1 ...
```

Never merge them into `~/.talos/config` or `~/.kube/config`. The CAs differ, so
a wrong pairing fails rather than reaching the other cluster.

Both use the node's NetBird address, which works at home and away; the public
address only answers from home. `talosctl kubeconfig` writes the cluster
endpoint (public, also the service-account issuer), so switch it after:

```bash
kubectl --kubeconfig ~/.kube/ocivm-1 config set-cluster ocivm-1 --server 'https://[fd49:a02e:1c7:0:9290:55dc:5fd0:38bc]:6443'
```

## Install

The VM boots a custom image (fmurodov-tf `oci_core_image.talos`): the Image
Factory `oracle-arm64` image for this schematic, converted to a streamOptimized
VMDK and uploaded by hand to bucket `talos-images`, with UEFI_64 set through an
image capability schema. Talos then waits in maintenance mode. The qcow2 does
not boot on OCI.

1. `./generate.sh`, with `NB_SETUP_KEY` set in cluster-secrets first.
2. `talosctl apply-config --insecure -n <node IPv6> --file clusterconfig/controlplane.yaml`.
   It installs to the boot disk and reboots from it.
3. `cp clusterconfig/talosconfig ~/.talos/ocivm-1`, then
   `talosctl --talosconfig ~/.talos/ocivm-1 bootstrap` and
   `talosctl --talosconfig ~/.talos/ocivm-1 kubeconfig ~/.kube/ocivm-1`
   (add `-e <node IPv6> -n <node IPv6>` until NetBird is up).
4. Cilium and CoreDNS by hand once (no CNI, no DNS yet), with the `${...}`
   values from cluster-secrets filled in:
   `helm install cilium cilium/cilium -n kube-system --version <helmrelease version> -f kubernetes/apps/base/kube-system/cilium/app/values.yaml -f kubernetes/apps/ocivm-1/kube-system/cilium/app/values.yaml`,
   then `kubectl kustomize kubernetes/apps/ocivm-1/kube-system/coredns/app | kubectl apply --server-side --field-manager=kustomize-controller -f -`.
5. Flux: create the `sops-age` secret in `flux-system` from the ocivm-1 key
   ("SOPS age PQ flux ocivm-1" in Apple Passwords),
   then `kubectl apply -k kubernetes/clusters/ocivm-1/flux-system`.

Flux then takes over Cilium and CoreDNS.

## Upgrades

tuppr upgrades Talos and Kubernetes from `kubernetes/apps/ocivm-1/system-upgrade/tuppr/config/`.
Renovate opens separate `talos ocivm-1` and `kubernetes ocivm-1` PRs (titled `[ocivm-1]`). The only node reboots, so
everything on it is down for a few minutes.
