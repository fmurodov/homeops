# mosquitto

MQTT broker for the home-automation namespace.

## Listeners

| Port | Transport | Used by |
| ---- | --------- | ------- |
| 1883 | plaintext | Itho add-ons, metrics exporter |
| 8883 | TLS       | Home Assistant, via `mqtt.${CLUSTER_DOMAIN}` (public CA, no custom certificate) |

Both listeners require authentication: the `password-file` and `acl-file`
plugins are loaded with `global_plugin` (the `password_file`/`acl_file` options
are deprecated in 2.1 and go away in 3.0).

Plaintext stays open because the Itho add-on cannot do TLS: its MQTT task is
built on a plain `WiFiClient`, and the firmware's `WiFiClientSecure` is reserved
for firmware update checks. Nothing on the broker side can change that.

## ACL

`acl` in `app/configmap.yaml`. Each Itho module only gets its base topic,
Home Assistant and `admin` get everything, `exporter` only reads `$SYS/#`.
Users not listed get nothing. Changes apply after Reloader restarts the broker.

## Addressing and DNS

The broker is in Cilium's `internal-pool` (`service.kubernetes.io/topology: internal`): a GUA and a ULA
(`:5:3000::42`), plus IPv4 `10.18.6.42` for the Itho add-ons, which are IPv4 only. external-dns writes
`mqtt.${CLUSTER_DOMAIN}` to UniFi from the Service annotation; the certificate is for that name.

## Credentials

Users: `homeassistant`, `itho-hru` (the ventilation add-on), `itho-wpu`
(the heat pump add-on), `itho-autotemp` (the Autotemp add-on), `esphome`,
`exporter` (metrics sidecar) and `admin` (debugging). Plain passwords are in
`app/mosquitto-clients-secret.sops.yaml`; only `exporter` is read from it.
The Itho add-ons themselves are described in [docs/itho-wifi.md](../../../../../docs/itho-wifi.md).
`esphome` is unused today: no device in esphome-config has an `mqtt:` block.

Hashed passwords live in `app/mosquitto-secret.sops.yaml`. The secret carries
`kustomize.toolkit.fluxcd.io/substitute: disabled` because the `$7$` PBKDF2
markers in the hashes would otherwise be consumed by Flux's envsubst.

To add or rotate a user:

```bash
sops -d app/mosquitto-secret.sops.yaml | yq -r '.stringData.password_file' > /tmp/pw
docker run --rm -v /tmp:/w eclipse-mosquitto:<tag from deployment.yaml> mosquitto_passwd -b /w/pw <user> <password>
```

Generate the hash with the broker's own image version, not a locally installed
`mosquitto_passwd`. Mosquitto 2.1 writes a `$7$` hash with a longer salt and
more iterations that 2.0.x cannot verify, so the login is refused as
"not authorised" even though the user is in the file.

Then paste the result back into `stringData.password_file` and re-encrypt with
`sops --encrypt --in-place`. Stakater Reloader restarts the broker when either
the secret or the certificate changes, so no manual rollout is needed.

Mosquitto 2.0 warns that the password file is not owned by the `mosquitto`
user and that "future versions will refuse to load" it. Kubernetes always owns
projected secret files as `root:<fsGroup>`, so this cannot be fixed from here —
it is a constraint to watch when the image is bumped.

## Metrics

The `exporter` sidecar (sapcc/mosquitto-exporter) turns `$SYS` into Prometheus
metrics on :9234. Grafana dashboard `mosquitto`, alerts in vmalert's `mosquitto.yaml`.
