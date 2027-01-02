# cloudflared

All public traffic enters through a Cloudflare tunnel, one per cluster (`homeops`, `ocivm-1`), to the
cluster's `cilium-gateway-internet-gateway` Service. The Deployment is shared; each cluster's
`apps/<cluster>/cloudflared/app/` holds its ingress rules (`configmap.yaml`) and credentials. The namespace
is `restricted` PSA, unlike `network`.

## Tunnels stay locally-managed

The tunnels are `config_src = "local"` resources in fmurodov-tf (`modules/cloudflare/tunnel.tf`), so the
ingress rules in `configmap.yaml` are the only source of truth. A remotely-managed tunnel (anything created in
the Zero Trust dashboard) pushes its own rules on connect and silently overrides the file. `config_src`
can't be changed: converting means a new tunnel and repointed DNS.

`cloudflared-secret.sops.yaml` holds `credentials.json`: `AccountTag` (output `cloudflare_account_id`),
`TunnelID` (output `cloudflare_tunnel` / `cloudflare_tunnel_ocivm_1`) and `TunnelSecret` (GitLab CI variable
`cloudflared_tunnel_secret` / `cloudflared_ocivm_1_tunnel_secret`). The tunnel id is also
`${CLOUDFLARE_TUNNEL_ID}` in cluster-secrets. Changing the secret replaces the tunnel: new id, DNS repoint.

## Adding a public hostname

1. An HTTPRoute on the `https-external` listener.
2. A `hostname:` rule in the cluster's `configmap.yaml` (listed by name, no wildcard, so a stray proxied
   record publishes nothing).
3. The name in `tunnel_subdomains` in fmurodov-tf, pointing at the cluster's tunnel.
4. The app's pods and port in `networkpolicy.yaml`, or the gateway answers 403.

## ifconfig tunnel

`ip.${DOMAIN}` has its own tunnel, `ifconfig`, with a connector in both clusters (`base/cloudflared-ip`),
so it answers while either cluster is up. Its `TUNNEL_TOKEN` (same in both clusters) is
`base64({"a": account id, "t": tunnel id, "s": TunnelSecret})`, with output `cloudflare_tunnel_ifconfig`
and GitLab CI variable `cloudflared_ifconfig_tunnel_secret`.
