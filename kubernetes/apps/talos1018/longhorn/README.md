Backups go to Backblaze B2 only (set in `app/helmrelease.yaml`):

Backup Target: s3://talos1018-longhorn@auto/1018/
Backup Target Credential Secret: longhorn-b2-backups

Restoring a backup, in the cluster or without it, and the drill log: `docs/disaster-recovery.md`.
