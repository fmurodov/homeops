# Failover to ocivm-1

Wishlist and Pocket ID run at home with a standby on ocivm-1 (#167).
Git picks the side, fmurodov-tf `tunnel_subdomains` picks where traffic goes.
ocivm-1 commands need `--kubeconfig ~/.kube/ocivm-1`.

## Pocket ID

Postgres via CloudNativePG in a distributed topology: both clusters run
`pocket-id-pg`, `PG_PRIMARY` in both `security/pocket-id/ks.yaml` names the
primary side, and the other side replays its WAL from R2
(`homeops-ha/pocket-id/<cluster>/pg`). The app itself keeps nothing on disk.

1. PR: `PG_PRIMARY: <target>` in the **source**'s ks only. Merge. CNPG demotes
   the source and archives its last WAL (`kubectl get cluster pocket-id-pg`
   shows it as a replica).
2. PR: `PG_PRIMARY: <target>` in the target's ks, target app at 2 replicas,
   source at 0. Merge. The target promotes after replaying everything.
3. fmurodov-tf MR `pocket-id = "<target>"`. Merge.

If the source is gone, skip step 1: the target promotes on what reached R2
(at most `archive_timeout`, 5 min, is lost).

## Wishlist

Only one side may run (SQLite). Drilled on 2026-11-30: ~15 min each way, no
data lost.
Both sides keep the DB on a PVC (Longhorn at home, local-path on ocivm-1).

Each side replicates to `homeops-ha/wishlist/<cluster>/{db,uploads}` in R2 and, on
start **without a local DB**, restores from the other side's path.

### Steps

The same in both directions. Source is the side running now, target the one
taking over. Stopping a pod syncs its uploads to R2 (preStop).

1. On the target: `flux suspend ks wishlist`.
2. On the target, move its old DB aside, or it starts on it and skips the
   restore: `kubectl apply -f docs/failover/move-db-aside-wishlist.yaml`,
   check its log, then `kubectl -n self-hosted delete pod wishlist-move-db-aside`.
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
