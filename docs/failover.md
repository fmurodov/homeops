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

1. Flush uploads at home:
   `kubectl -n self-hosted exec deploy/wishlist -c uploads-sync -- rclone sync /uploads r2:homeops-ha/wishlist/talos1018/uploads --s3-no-check-bucket`
2. On ocivm-1: `flux suspend ks wishlist`.
3. PR: home `replicas: 0`, ocivm-1 without its `replicas: 0` patch (like #1410). Merge.
4. Home pod gone, its log ends with `litestream shut down`.
5. On ocivm-1: `flux resume ks wishlist`. Restore inits exit 0, pod Ready, data there.
6. fmurodov-tf MR `wishlist = "ocivm-1"` (plan: 1 to change). Merge.
7. Test from outside.

## Failback

1. Flush uploads on ocivm-1 (as above, path `wishlist/ocivm-1/uploads`).
2. At home: `flux suspend ks wishlist`.
3. Move home's old DB aside, or home starts on it and skips the restore:
   `kubectl apply -f docs/failover/move-db-aside-wishlist.yaml`, check its log,
   then `kubectl -n self-hosted delete pod wishlist-move-db-aside`
   (Pocket ID: `move-db-aside-pocket-id.yaml`).
4. Revert the failover PR (like #1414). Merge.
5. ocivm-1 pod gone, `litestream shut down` logged.
6. At home: `flux resume ks wishlist`. Restore inits exit 0, new items there.
7. fmurodov-tf MR `wishlist = "talos1018"`. Merge.
8. After a week, delete `data/*.pre-failback-*` on the home PVC.

## Known limits

- For a few minutes after a CNAME change, some Cloudflare edges still use the
  old tunnel: expect some 503s.
- On ocivm-1, bol.com, Amazon and Coolblue block "add from URL" (no picture).
- ocivm-1 has no disk: a pod restart there restores home's copy again. Fail
  back soon.
- Before a real failover, restrict ocivm-1's internet gateway to the tunnel.
