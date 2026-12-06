# Akvorado

NetFlow/IPFIX/sFlow collector and analytics console for the home network.

## Layout

Four Flux Kustomizations in the `akvorado` namespace, chained by `dependsOn`:

```
akvorado-kafka ─┐
                    ├─→ akvorado-orchestrator ─→ akvorado-services
akvorado-clickhouse ─┘
```

| Component | What it does |
| --- | --- |
| `kafka` | Single-node KRaft broker. Buffers raw datagrams between inlet and outlet. |
| `clickhouse` | Single-node flow store. Holds `flows` plus the 1m/5m/1h rollups. |
| `orchestrator` | Owns the Kafka topic, the ClickHouse schema, and the config the other three fetch over HTTP at startup. |
| `services` | `inlet` (receives UDP), `outlet` (decodes, enriches, writes to ClickHouse), `console` (web UI), `oauth2-proxy`. |

Kafka is not optional — the inlet only ever writes to it, and the outlet only
ever reads from it. Everything else is deliberately single-replica: no Kafka
cluster, no ClickHouse Keeper, no replicated tables, no Redis (the console's
cache backend defaults to in-memory).

All service configuration lives in one place: the `akvorado-config` ConfigMap in
[orchestrator/app/configmap.yaml](orchestrator/app/configmap.yaml). The inlet,
outlet and console have no config of their own — they fetch it from the
orchestrator over HTTP **once, at startup**.

That last detail is a trap. Only the orchestrator mounts the ConfigMap, so
`reloader.stakater.com/auto` restarts only the orchestrator when the config
changes, and the other three keep serving the previous settings indefinitely. The
orchestrator visibly restarting is what makes the change look applied. All three
therefore name the ConfigMap explicitly:

```yaml
configmap.reloader.stakater.com/reload: "akvorado-config"
```

Reloader restarts all four at once, so a service can in principle come back
before the new orchestrator does and read the old config again. After changing
anything that shows up in the data, confirm it in the data rather than in the
ConfigMap — see [Sampling](#sampling) for the `SamplingRate` query.

The SNMP community is the one thing that does not belong in a ConfigMap, so it
lives in `akvorado-snmp-secret` and is pulled in with a YAML `!include`. That
include resolves relative to the config file, which is why the orchestrator
mounts a *projected* volume — it is the only way to surface a ConfigMap key and
a Secret key in the same directory.

## Addresses

- Console: `https://akvorado.${CLUSTER_DOMAIN}` (behind oauth2-proxy / Pocket ID)
- Collector: `10.18.6.41`, UDP 2055 (NetFlow v9), 4739 (IPFIX), 6343 (sFlow)

The Service also has `fd6d:cefe:ddc3:5:3000::41`, but UniFi's collector field
takes an IPv4 address, so exporters use `10.18.6.41`.

Akvorado identifies exporters by source address, so the Service pairs
`externalTrafficPolicy: Cluster` with `service.cilium.io/forwarding-mode: dsr`.
Cilium's L2 announcer does not follow the backend node, so `Local` would
blackhole traffic whenever the lease landed on a node without the inlet pod;
DSR is what preserves the gateway's address instead.

## Enrichment

**Metadata** comes from SNMP against the gateway (`ClassifyExternal` on the
PPPoE and WireGuard interfaces, everything else internal). The gateway's
interfaces are effectively static, so a cached entry is only re-polled once a
day and the cache is persisted across restarts: SNMP has to be down a long time
before any flow is dropped for missing metadata.

The classifier matches the WAN on either `Interface.Name` or
`Interface.Description` being `ppp0`, because UniFi copies interface names into
`ifAlias` and Akvorado only exposes `ifAlias` as the description when it differs
from `ifName`. Whichever way round the gateway reports it, one branch matches.

**Networks** map all seven VLANs to a name and a role, IPv4 and IPv6, so
`SrcNetName`/`DstNetRole` are populated. The IPv6 entries are built from
`${IPV6_PREFIX_GUA}`, which is the site **/48** — `:5` is the SRV VLAN the
cluster nodes live on.

**GeoIP** fills `SrcAS`/`DstAS` and `SrcCountry`/`DstCountry`. A `geoipupdate`
sidecar in the outlet pod pulls GeoLite2-ASN and GeoLite2-Country from MaxMind
into a shared `emptyDir` every 72 hours, and the outlet reloads them through
fsnotify without restarting. Credentials live in `akvorado-geoip-secret`.

It is a plain sidecar rather than an init container on purpose: bad or missing
MaxMind credentials degrade to no geo data instead of stopping the outlet from
consuming flows. The databases are a cache, so they are re-fetched on every pod
restart rather than kept on a volume.

`SrcGeoCity` and `SrcGeoState` stay empty: they need GeoLite2-City, which is a
deliberate trade. Akvorado loads the whole database into a prefix trie, and
measured on this stack that costs **1.85 GiB** resident against **579 MiB** for
Country — 3 GiB during a refresh, when the old and new tries briefly coexist.
Country-only fits in a 2 GiB limit with room to spare. Swapping back means
changing `GEOIPUPDATE_EDITION_IDS`, the `geo-database` path, the memory limit
and `GOMEMLIMIT` together.

`GOMEMLIMIT` is not optional here. Go does not return freed heap to the OS
promptly, so without a ceiling each refresh ratchets RSS up until the pod is
OOMKilled — which is exactly how this was found.

## Retention

All four resolutions are kept for **1 year** (`8760h`); the storage budget goes into
[sampling](#sampling) instead. The rollups still decide how fast a year-wide query answers.

Changing a TTL keeps the data (`ALTER TABLE ... MODIFY TTL`), but `ALTER` cannot change
`PARTITION BY`, so the partition key stays derived from the **old** TTL (TTL/50) and nothing
warns. After any TTL change, check `SHOW CREATE TABLE flows`: `toIntervalSecond(N)` should be
the new TTL / 50. The tables were rebuilt for this on 2026-08-22 (7.3-day partitions).

Rebuilding loses the stored history, and the order matters: scale the outlet to zero, **drop the
materialized views before the tables**, keep the five dictionaries, restart the orchestrator (its
migration recreates whatever is missing), scale the outlet back. Kafka buffers in between, so no
live flows are lost. Transient `cannot open geo database` afterwards is the GeoIP re-fetch; confirm
with `countIf(SrcAS != 0)`.

## Before this can reconcile

Point the gateway at the collector: UniFi Network → Settings → CyberSecure →
Traffic Logging → NetFlow (IPFIX), collector `10.18.6.41`, port 4739.

SNMP must stay enabled on the gateway (v2c, community from `akvorado-snmp-secret`, set in
UniFi → Settings → System → Advanced → SNMP) or the outlet drops every flow once the metadata
cache expires.

Put a MaxMind account id and license key into `akvorado-geoip-secret`
(`sops kubernetes/apps/talos1018/akvorado/services/app/akvorado-geoip-secret.sops.yaml`).
A free GeoLite2 account is enough. Without them the stack still collects flows,
just with no AS or geo columns.

## Sampling

UniFi Network → Settings → CyberSecure → Traffic Logging: IPFIX (v10) on all 7 networks,
**Sampling Mode Random, Sampling Rate 16**, timeout 5 minutes, refresh 20 packets.

**The rate is never advertised in the export** (every record has `SamplingRate = 1`), so
`core.default-sampling-rate: 16` supplies it. The two are halves of one value: change one without
the other and every byte figure is silently scaled. Check the export still advertises nothing:

```bash
kubectl -n akvorado exec deploy/akvorado-clickhouse -- clickhouse-client --query "SELECT DISTINCT SamplingRate FROM flows"
```

If that returns anything other than 1, UniFi advertises its own rate and `default-sampling-rate` is unused.

Why these values (measured 2026-08-22):

- **Not Hash.** Hash mode selects whole flows by 5-tuple: a flow is exported in full or not at all.
  Four test downloads (168 MiB) produced zero records at Hash 1:512.
- **1:16** because the inlet sees well under 1 packet/s and drops nothing; finer sampling only costs disk.
- **No inter-VLAN flows** at any rate: the gateway doesn't export routed VLAN-to-VLAN traffic. Use
  Hubble for east-west.
- **NTP is ~98% of records** (the public chrony service). Keep that in mind reading any console view.

Cost at 1:16: ~3,300 records/min, ~13 bytes/row, ~75 MB/day with rollups, so **~25 GiB per year on
the 30 GiB volume** (~84%, little margin; ClickHouse needs free space to merge). Levers if it gets
tight: 1:32 (about half), a shorter TTL on the raw table only, or a larger PVC. Decide early, per the
partition-key trap above.

## Grafana

Grafana reads ClickHouse directly through the `Akvorado` datasource
(`grafana-clickhouse-datasource`, HTTP on 8123) as the `grafana` user from
`clickhouse/app/configmap.yaml`: `readonly=2`, 60 s and 2 GB per query. Two
dashboards use it: **Akvorado flows** (WAN traffic by direction, family,
protocol, VLAN, AS and country, from `flows_1m0s`) and the traffic rows of
**NTP (chrony)**, which need ports and so read raw `flows`.

The rollups drop `SrcAddr`, `DstAddr`, both ports, prefixes and AS paths. A
panel that filters on any of those has to read `flows`. Byte and packet sums
multiply by `SamplingRate`, as the console does.

## Troubleshooting

Flows arriving but not showing up is almost always the outlet dropping them for
missing metadata, or the schema version having moved on (the Kafka topic is
named `flows-v5`, and the number changes on incompatible schema changes):

```bash
kubectl -n akvorado logs deploy/akvorado-outlet
kubectl -n akvorado exec deploy/akvorado-clickhouse -- clickhouse-client --query "SELECT count() FROM flows"
```

Nothing arriving at all is usually the exporter or the LoadBalancer path. The
akvorado image ships no shell utilities, so reach the metrics endpoint from
outside the container:

```bash
kubectl -n akvorado port-forward deploy/akvorado-inlet 8080:8080
```

```bash
curl -s http://127.0.0.1:8080/api/v0/metrics | grep flow_input_udp
```

To check what SNMP resolved, and confirm the boundary split is right:

```bash
kubectl -n akvorado exec deploy/akvorado-clickhouse -- clickhouse-client --query "SELECT DISTINCT ExporterName, InIfName, InIfDescription, InIfBoundary, InIfConnectivity FROM flows"
```
