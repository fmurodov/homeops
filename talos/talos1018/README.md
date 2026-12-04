# talos1018

Home cluster: 3 amd64 nodes, all control plane (`fd6d:cefe:ddc3:5:10:18:6:91-93`, VIP `::90`), managed
by Flux from `kubernetes/clusters/talos1018`.

```
talos1018/
├── generate.sh                # versions + talosctl gen config; writes clusterconfig/
├── secrets.sops.yaml          # `talosctl gen secrets` bundle, SOPS-encrypted
├── patches/
│   ├── controlplane.yaml      # shared by all nodes
│   └── talos-1018-N.yaml      # hostname, addresses, NIC alias
└── clusterconfig/             # generated, gitignored (contains secrets)
```

Configs are generated at the `--talos-version v1.14` contract, so most settings are 1.14 documents rather than
v1alpha1 fields. `patches/controlplane.yaml` overrides the new-cluster defaults that don't fit this cluster:
workload isolation stays off (Longhorn v1 needs the host `iscsid`), control-plane nodes carry no `NoSchedule`
taint (all nodes are control planes), anonymous API auth is limited to the health endpoints, there is no Flannel, and the installer
targets `/dev/nvme0n1`.

## Install

`./generate.sh` decrypts `secrets.sops.yaml` and writes `clusterconfig/`. A new cluster first needs
`talosctl gen secrets -o secrets.sops.yaml && sops --encrypt --in-place secrets.sops.yaml`.

```bash
talosctl apply-config --insecure -n 10.18.6.91 --file clusterconfig/talos1018-talos-1018-1.yaml
talosctl apply-config --insecure -n 10.18.6.92 --file clusterconfig/talos1018-talos-1018-2.yaml
talosctl apply-config --insecure -n 10.18.6.93 --file clusterconfig/talos1018-talos-1018-3.yaml
```

```bash
talosctl bootstrap -n fd6d:cefe:ddc3:5:10:18:6:91   # once, one node
talosctl kubeconfig --nodes fd6d:cefe:ddc3:5:10:18:6:90
```

Cilium and CoreDNS go in by hand, before Flux. Flux's `${IPV6_PREFIX_GUA}` substitution isn't running yet, so
fill it in first:

```bash
IPV6_PREFIX_GUA=$(sops -d ../../kubernetes/components/common/cluster-secrets.sops.yaml | grep IPV6_PREFIX_GUA | awk '{print $2}')
sed "s/\${IPV6_PREFIX_GUA}/$IPV6_PREFIX_GUA/g" \
    ../../kubernetes/apps/talos1018/kube-system/cilium/app/values.yaml > /tmp/cilium-values.yaml
sed "s/\${IPV6_PREFIX_GUA}/$IPV6_PREFIX_GUA/g" \
    ../../kubernetes/apps/talos1018/kube-system/cilium/config/external-pool.yaml > /tmp/external-pool.yaml
```

Cilium, with the version from `../../kubernetes/apps/base/kube-system/cilium/app/helmrelease.yaml`:

```bash
helm repo add cilium https://helm.cilium.io/
helm repo update
helm install cilium cilium/cilium \
    --version <version> \
    --namespace kube-system \
    -f ../../kubernetes/apps/base/kube-system/cilium/app/values.yaml \
    -f /tmp/cilium-values.yaml \
    --create-namespace
```

Its L2 policy and pools:

```bash
kubectl create -f ../../kubernetes/apps/talos1018/kube-system/cilium/config/l2-announcement-policy.yaml
kubectl create -f ../../kubernetes/apps/talos1018/kube-system/cilium/config/internal-pool.yaml
kubectl create -f /tmp/external-pool.yaml
```

CoreDNS (Talos's is disabled in `patches/controlplane.yaml`; Flux needs DNS to reach GitHub):

```bash
kubectl kustomize ../../kubernetes/apps/base/kube-system/coredns | \
    kubectl apply --server-side --field-manager=kustomize-controller -f -
```

Then bootstrap Flux (`kubernetes/README.md`); it adopts Cilium and CoreDNS without disruption.

## Changing config

Edit `patches/`, run `./generate.sh`, then per node `talosctl apply-config -n <node> --file clusterconfig/talos1018-talos-1018-N.yaml --dry-run`,
and apply without `--dry-run`.

## Host ingress firewall

`patches/firewall.yaml` limits who can open connections to the sensitive host
ports: apid, the API server, trustd, etcd, kubelet and the metrics ports
(homeops-project#130). The default action stays accept, so each rule only drops
sources it doesn't list, and new host listeners (hostNetwork pods, Gateway
Envoy, BGP) need no rule.

Block mode (`NetworkDefaultActionConfig`) is left out on purpose: it needs a
rule for every host listener and caps inbound ICMPv6, neighbour discovery
included, at 5 packets/s. Admin ranges list both the GUA and the ULA /64 of
each VLAN: clients pick a ULA source for the nodes' ULA addresses.

Change firewall rules with `--mode=try` first, so a mistake reverts by itself:

```bash
talosctl apply-config -n <node> --file clusterconfig/<config>.yaml --mode=try --timeout=5m
```

To see the rules a node is running: `talosctl -n <node> get chains -o yaml`
(chains `ingress` and `prerouting`).

## Upgrades

tuppr drives upgrades from `kubernetes/apps/talos1018/system-upgrade/tuppr/config/`. Renovate bumps
`TALOS_VERSION`/`KUBERNETES_VERSION` in `generate.sh` in the same PR (titled `[talos1018]`), so regenerated
configs carry the new installer image.

**Merging a Talos PR is not a config-only change:** the `TalosUpgrade` is live, so the merge starts a rolling
drain and reboot of every node. Renovate holds Talos minor/major releases for 14 days and patches for 3. During
the run tuppr holds an Alertmanager silence for the alerts a reboot is expected to trip (`spec.silences`).

Before merging:

1. Read the release notes at the tag (`gh release view <version> --repo siderolabs/talos`), not the PR body:
   it can carry pre-release notes.
2. Check the cluster is healthy: all nodes `Ready`, every Longhorn volume `healthy` (or `unknown` when
   detached), Flux has nothing failing, and no other `TalosUpgrade`/`KubernetesUpgrade` is in progress.
3. Take an etcd snapshot (any control-plane node):

   ```bash
   talosctl -n fd6d:cefe:ddc3:5:10:18:6:92 etcd snapshot ~/talos-etcd-snapshots/etcd-before-$(date +%Y%m%d%H%M).db
   ```

For a Kubernetes minor bump, check the Cilium version supports it first.

Manual upgrade, one node at a time, with `INSTALL_IMAGE` from `generate.sh`:
`talosctl upgrade -n <node> --image <INSTALL_IMAGE> --wait`.

## etcd backups

`kubernetes/apps/talos1018/system-upgrade/talos-backup/` snapshots etcd daily at 02:30 and uploads it to its
own B2 bucket (`talos1018-etcd`, key restricted to that bucket), encrypted to the old X25519 admin key (talos-backup takes no post-quantum recipient).
`EtcdBackupStale` fires when no upload has succeeded in 26h. Retention is a B2 lifecycle rule on the bucket,
not anything in this repo: every snapshot has a unique name, so it needs "days from uploading to hiding" set;
"keep prior versions" alone never expires anything.

Restoring: `docs/disaster-recovery.md` section 3.

## System extensions

The installer image in `generate.sh` is an Image Factory schematic with intel-ucode, iscsi-tools and
util-linux-tools. After changing the extensions, create the new schematic at https://factory.talos.dev and
replace the ID in `generate.sh`.
