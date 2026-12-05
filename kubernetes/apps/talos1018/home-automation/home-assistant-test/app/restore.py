"""Restore the newest backup, then cut the copy off from prod's backup targets."""

import json
import os
import sys
from pathlib import Path

from homeassistant import components
from homeassistant.backup_restore import RestoreBackupFileContent, _extract_backup

COMPONENTS = Path(components.__file__).parent

config = Path("/config")
backup = config / "backups" / "latest.tar"
if not backup.exists():
    sys.exit(0)

# What a restore from the UI runs, without writing the password to .HA_RESTORE.
_extract_backup(
    config,
    RestoreBackupFileContent(
        backup_file_path=backup,
        password=os.environ["HA_BACKUP_PASSWORD"],
        remove_after_restore=True,
        restore_database=True,
        restore_homeassistant=True,
    ),
)
backup.unlink()


# Drop every off-site backup agent: retention or a click in this copy would
# otherwise delete prod's backups there.
def is_backup_agent(domain: str) -> bool:
    platform = COMPONENTS / domain / "backup.py"
    return platform.exists() and "async_get_backup_agents" in platform.read_text()


path = config / ".storage" / "core.config_entries"
entries = json.loads(path.read_text())
entries["data"]["entries"] = [
    e for e in entries["data"]["entries"] if not is_backup_agent(e["domain"])
]
path.write_text(json.dumps(entries))

path = config / ".storage" / "backup"
store = json.loads(path.read_text())
store["data"]["config"]["create_backup"]["agent_ids"] = ["backup.local"]
store["data"]["config"]["schedule"]["recurrence"] = "never"
path.write_text(json.dumps(store))
print("Restored", file=sys.stderr)
