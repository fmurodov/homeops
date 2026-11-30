# Failover to ocivm-1

Wishlist and Pocket ID run at home with a cold standby on ocivm-1 (#167).
Only one side may run (SQLite). Git picks the side, fmurodov-tf
`tunnel_subdomains` picks where traffic goes. Drilled for Wishlist on
2026-11-30: ~15 min each way, no data lost.

Each side replicates to `homeops-ha/<app>/<cluster>/{db,uploads}` in R2 and, on
start **without a local DB**, restores from the other side's path.
ocivm-1 commands need `--kubeconfig ~/.kube/ocivm-1`.

Commands are for Wishlist; Pocket ID is the same in namespace `security`.

## Failover

Stopping a pod syncs its uploads to R2 (preStop), so there is no manual flush.

1. On ocivm-1: `flux suspend ks wishlist`.
2. PR: home `replicas: 0`, ocivm-1 without its `replicas: 0` patch (like #1410). Merge.
3. Home pod gone, its log ends with `litestream shut down`.
4. On ocivm-1: `flux resume ks wishlist`. Restore inits exit 0, pod Ready, data there.
5. fmurodov-tf MR `wishlist = "ocivm-1"` (plan: 1 to change). Merge.
6. Test from outside.

## Failback

1. At home: `flux suspend ks wishlist`.
2. Move home's old DB aside, or home starts on it and skips the restore:
   `kubectl apply -f docs/failover/move-db-aside-wishlist.yaml`, check its log,
   then `kubectl -n self-hosted delete pod wishlist-move-db-aside`
   (Pocket ID: `move-db-aside-pocket-id.yaml`).
3. Revert the failover PR (like #1414). Merge.
4. ocivm-1 pod gone, `litestream shut down` logged.
5. At home: `flux resume ks wishlist`. Restore inits exit 0, new items there.
6. fmurodov-tf MR `wishlist = "talos1018"`. Merge.
7. After a week, delete `data/*.pre-failback-*` on the home PVC.

## Known limits

- For a few minutes after a CNAME change, some Cloudflare edges still use the
  old tunnel: expect some 503s.
- On ocivm-1, bol.com, Amazon and Coolblue block "add from URL" (no picture).
- ocivm-1 has no disk: a pod restart there restores home's copy again. Fail
  back soon.
