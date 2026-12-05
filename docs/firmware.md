# Device Firmware

Firmware on devices outside the clusters, and how a new release becomes visible.

## Tracked by Renovate

Renovate opens a PR when a release below is newer. Update the devices first, then merge;
these PRs never automerge.

```yaml
# Itho Wi-Fi add-ons, see itho-wifi.md
# renovate: datasource=github-releases depName=arjenhiemstra/ithowifi
ithowifi: 3.3.0
```

## Tracked elsewhere

| Device | Where updates show |
| ------ | ------------------ |
| Devices with a Home Assistant `update.*` entity (UniFi, Matter, Zigbee, Dyson, printer) | Home Assistant Settings > Updates |
| Thread dongles (`otbr` RCP) | Manual; the flasher repo has no releases, see [thread-dongle.md](thread-dongle.md) |

`update.itho_wifi_add_on_update` in Home Assistant is the `ithodaalderop` integration, not the
add-on firmware.
