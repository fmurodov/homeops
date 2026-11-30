# Failover to ocivm-1

Wishlist and Pocket ID run at home with a cold standby on ocivm-1 (#167).
Only one side may run (SQLite). Git picks the side, fmurodov-tf
`tunnel_subdomains` picks where traffic goes. Drilled for Wishlist on
2026-11-30: ~15 min each way, no data lost.
Both sides keep the DB on a PVC (Longhorn at home, local-path on ocivm-1).

Each side replicates to `homeops-ha/<app>/<cluster>/{db,uploads}` in R2 and, on
start **without a local DB**, restores from the other side's path.
ocivm-1 commands need `--kubeconfig ~/.kube/ocivm-1`.

Commands are for Wishlist; Pocket ID is the same in namespace `security`.

## Steps

The same in both directions. Source is the side running now, target the one
taking over. Stopping a pod syncs its uploads to R2 (preStop).

1. On the target: `flux suspend ks wishlist`.
2. On the target, move its old DB aside, or it starts on it and skips the
   restore: `kubectl apply -f docs/failover/move-db-aside-wishlist.yaml`,
   check its log, then `kubectl -n self-hosted delete pod wishlist-move-db-aside`
   (Pocket ID: `move-db-aside-pocket-id.yaml`).
3. PR: source `replicas: 0`, target `replicas: 1` (like #1410, #1414). Merge.
4. Source pod gone, its log ends with `litestream shut down`.
5. On the target: `flux resume ks wishlist`. Restore inits exit 0, pod Ready,
   data there.
6. fmurodov-tf MR `wishlist = "<target>"` (plan: 1 to change). Merge.
7. Test from outside. After a week, delete the `*.pre-failover-*` files on the
   target's PVC.

## Known limits

- For a few minutes after a CNAME change, some Cloudflare edges still use the
  old tunnel: expect some 503s.
- On ocivm-1, bol.com, Amazon and Coolblue block "add from URL" (no picture).
