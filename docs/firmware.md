# Device Firmware

Firmware on devices outside the clusters, and how a new release becomes visible.

## Tracked by Renovate

Renovate opens a PR when a release below is newer. Update the devices first, then merge;
these PRs never automerge.

```yaml
# Itho Wi-Fi add-ons, see itho-wifi.md
# renovate: datasource=github-releases depName=arjenhiemstra/ithowifi
ithowifi: 3.3.1

# Thread dongles (Sonoff Dongle-PMG24, otbr RCP), see thread-dongle.md
# renovate: datasource=github-releases depName=Nerivec/silabs-firmware-builder
silabs-firmware-builder: v2026.6.2-pre1
```

## Tracked elsewhere

| Device | Where updates show |
| ------ | ------------------ |
| Devices with a Home Assistant `update.*` entity (UniFi, Matter, Zigbee, Dyson, printer) | Home Assistant Settings > Updates |

`update.itho_wifi_add_on_update` in Home Assistant is the `ithodaalderop` integration, not the
add-on firmware.
