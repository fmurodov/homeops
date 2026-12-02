"""Compare Rebrickable's set collection with BrickTracker and send a Pushover note on differences."""
import collections
import json
import os
import shutil
import sqlite3
import urllib.parse
import urllib.request

DB = "/data/app.db"


def rebrickable_sets():
    url = "https://rebrickable.com/api/v3/users/%s/sets/?page_size=1000" % os.environ["REBRICKABLE_USER_TOKEN"]
    sets = collections.Counter()
    while url:
        req = urllib.request.Request(url, headers={"Authorization": "key " + os.environ["BK_REBRICKABLE_API_KEY"]})
        with urllib.request.urlopen(req, timeout=60) as resp:
            page = json.load(resp)
        for item in page["results"]:
            sets[item["set"]["set_num"]] += item["quantity"]
        url = page["next"]
    return sets


def bricktracker_sets():
    # Copy the live WAL database so the read-only volume is never locked or written.
    for suffix in ("", "-wal"):
        if os.path.exists(DB + suffix):
            shutil.copy(DB + suffix, "/tmp/app.db" + suffix)
    con = sqlite3.connect("/tmp/app.db")
    rows = con.execute('SELECT "set" FROM bricktracker_sets').fetchall()
    con.close()
    return collections.Counter(r[0] for r in rows)


def main():
    rb, bt = rebrickable_sets(), bricktracker_sets()
    missing = rb - bt
    extra = bt - rb
    print("rebrickable=%d bricktracker=%d missing=%d extra=%d"
          % (sum(rb.values()), sum(bt.values()), sum(missing.values()), sum(extra.values())))
    if not missing and not extra:
        return
    lines = []
    if missing:
        # One entry per copy, ready to paste into BrickTracker's bulk add.
        lines.append("Add to BrickTracker: " + ", ".join(sorted(missing.elements())))
        lines.append(os.environ["BRICKTRACKER_URL"] + "/add/bulk")
    if extra:
        lines.append("Only in BrickTracker: " + ", ".join(sorted(extra.elements())))
    message = "\n".join(lines)
    print(message)
    data = urllib.parse.urlencode({
        "token": os.environ["PUSHOVER_TOKEN"],
        "user": os.environ["PUSHOVER_USER"],
        "title": "Lego sets out of sync",
        "message": message,
    }).encode()
    urllib.request.urlopen("https://api.pushover.net/1/messages.json", data, timeout=30).read()


main()
