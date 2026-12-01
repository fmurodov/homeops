# Paperless-ngx

`backup-cronjob.yaml` exports the documents nightly and syncs them to Google Drive (`gdrive:docs-export`)
with rclone. When the token expires, renew it:

```bash
rclone config create gdrive drive scope=drive   # opens the browser for OAuth
rclone config show gdrive
sops kubernetes/apps/talos1018/self-hosted/paperless/app/paperless-secret.sops.yaml
```

Replace `stringData.rclone.conf` with the `show` output.
