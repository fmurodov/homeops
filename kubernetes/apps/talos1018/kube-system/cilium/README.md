# Cilium CNI Controller

This directory manages Cilium installation via Flux CD.

Bootstrap installs Cilium by hand with `helm install` (see `talos/talos1018/README.md`); Flux then adopts the
release. Values: `kubernetes/apps/base/kube-system/cilium/app/values.yaml` (shared) plus `app/values.yaml` here.
Upgrades: bump the version in the base `helmrelease.yaml`.

## Configuration

Key features enabled:
- Dual-stack IPv4/IPv6 support (IPv6-primary)
- L2 announcements for LoadBalancer IPs
- Hubble observability (relay and UI)
- Gateway API access logs (see below)
- Native routing (direct node routes, no tunnel)
- IPv4 masquerading; pods use global IPv6 addresses, not masqueraded

## Pod addressing

Pods get IPv6 from `${IPV6_PREFIX_GUA}:100::/56`, one /64 per node
(talos-1018-N gets `:10N::/64`), plus IPv4 from `10.244.0.0/16`. With global
source addresses, RFC 6724 makes pods prefer IPv6. Pod IPv6 is not
masqueraded, so the UniFi gateway has a static route for each node's /64 via
that node's `fd6d:cefe:ddc3:5:10:18:6:9N` address. Its zone firewall drops
unsolicited WAN and LAN traffic to pods; services are reached through the LB
pools. dn42 traffic from pods is prefix-translated on rock64
(`fd6d:cefe:ddc3:100::/56`, fmurodov/dn42).

Node `spec.podCIDRs` can't be changed in place. Moving a node to another range
means drain, delete the Node, restart kubelet, patch the podCIDRs by hand and
recycle the pods left with old IPs: see the runbook and lessons in
fmurodov/homeops-project#113. Apps that trust proxies by IP range (Caddy
`trusted_proxies`, Home Assistant `trusted_proxies`) must include the pod range.

## Gateway API access logs

Every request through the gateway is one JSON line on cilium-envoy's stdout,
collected by fluent-bit into VictoriaLogs:

```
{kubernetes_container_name="cilium-envoy"}
```

The format is in `kubernetes/apps/base/kube-system/cilium/access-logs/`, a
component that adds it to every CiliumGatewayClassConfig on both clusters. It
is delivered over xDS, so edits restart nothing. A `postRenderers` patch on the
HelmRelease points the `cilium` GatewayClass at `config/gatewayclassconfig.yaml`,
because the chart exposes no `parametersRef` value.

Fields follow Istio's canonical Envoy JSON schema. That buys vocabulary, not a
drop-in dashboard: the popular community board
([14876](https://grafana.com/grafana/dashboards/14876)) is LogQL against Loki,
while this cluster queries VictoriaLogs. The installed VictoriaLogs Explorer
(22759) works on the stream as-is.

Non-obvious bits:

- The GatewayClass stays Helm-owned deliberately — Cilium tears down a
  Gateway's Service and CiliumEnvoyConfig if its GatewayClass disappears.
- The config lives in `config/` because that Kustomization waits on the
  HelmRelease, so Cilium's CRDs exist before it is applied. The cost is a brief
  `Accepted=False` on the GatewayClass during a first apply, which is cosmetic:
  Gateways do not read that condition, and a missing config means "no
  parameters", not an error.
- `spec.service` only sets `allocateLoadBalancerNodePorts: false`. Cilium
  creates gateway Services IPv4-primary dual stack, and the API rejects a
  change of the primary family in place, so `ipFamilies` stays unset there.
  IPv6-only gateways (dn42-gateway) use the `cilium-ipv6-only` GatewayClass and
  its `gateway-ipv6-only` config instead. Moving an existing Gateway onto that
  class needs its `cilium-gateway-<name>` Service deleted once, so Cilium
  recreates it.
- Only `%CILIUM_GATEWAY_*%` is Cilium's. Everything else must be a real Envoy
  [command operator](https://www.envoyproxy.io/docs/envoy/latest/configuration/observability/access_log/usage).
- `client_ip` prefers Cloudflare's header and falls back to `X-Forwarded-For`
  for clients reaching a listener directly over split DNS; `client_country` is
  null for those. `downstream_remote_address` is the only one a caller cannot
  forge.
- LAN callers keep their source address despite `externalTrafficPolicy:
  Cluster`, because gateway traffic is redirected to the node-local Envoy
  instead of being forwarded to another node.
- `CiliumGatewayClassConfig` is `v2alpha1`; read the release notes when bumping
  the chart.

Bootstrap is unaffected: the manual `helm install` uses only the values files,
which this does not touch, and without the Gateway API CRDs the chart renders no
GatewayClass, making the post-render a no-op.

## Related Resources

L2 announcement policies and IP pools are in the same directory:
- `kubernetes/apps/talos1018/kube-system/cilium/`
