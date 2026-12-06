"""Fail when the newest data-moat backup is missing, too old, or incomplete (#76).

The weekly Zuxas-DataMoat-Backup task failed silently from 2026-09-27 until it
was disabled; nothing noticed for two months. This makes that loud.

    python scripts/check_backup_age.py [--dest DIR] [--max-days 8] [--json]
    python scripts/check_backup_age.py --verify ARCHIVE.zip

Exit 0 = fresh and complete, 1 = stale, missing, or not a complete archive.
Dest defaults to ZUXAS_BACKUP_DEST, else the same default as
backup-data-moat.ps1. --verify is what the writer runs on its staged archive
before publishing it, so both sides agree on what "complete" means.
"""
import argparse
import json
import os
import sys
import time
import zipfile
from pathlib import Path

DEFAULT_DEST = r"F:\backups\data-moat"
# What backup-data-moat.ps1 promises. A zip missing any of these is not a backup.
REQUIRED_FILES = ("mtg_meta.db", "mtg_archive.db", "MEMORY.md", "IMPERFECTIONS.md",
                  "team-resolve.bundle")
REQUIRED_DIRS = ("knowledge/",)


def verify_archive(path, expect=()):
    """Return (ok, message): a readable zip holding every required member.

    expect: (prefix, source_dir) pairs; every file under source_dir, hidden
    ones included, must be in the zip as prefix/relpath.
    """
    path = Path(path)
    if not path.is_file():
        return False, f"{path.name} is not a regular file"
    try:
        with zipfile.ZipFile(path) as z:
            # Windows PowerShell 5.1 Compress-Archive writes backslash separators.
            names = {n.replace("\\", "/") for n in z.namelist()}
            bad = z.testzip()
    except (zipfile.BadZipFile, OSError) as e:
        return False, f"{path.name} is not a readable zip ({e})"
    if bad:
        return False, f"{path.name} has a corrupt member: {bad}"
    missing = [f for f in REQUIRED_FILES if f not in names]
    missing += [d for d in REQUIRED_DIRS if not any(n.startswith(d) and n != d for n in names)]
    for prefix, src in expect:
        if not os.path.isdir(src):
            return False, f"expected source {src} is not a directory"

        def walk_error(e):  # os.walk swallows these by default, which hides files
            raise e
        try:
            # os.walk does not skip hidden files
            for root, _, files in os.walk(src, onerror=walk_error):
                for f in files:
                    rel = os.path.relpath(os.path.join(root, f), src).replace("\\", "/")
                    if f"{prefix}/{rel}" not in names:
                        missing.append(f"{prefix}/{rel}")
        except OSError as e:
            return False, f"cannot enumerate expected source {src} ({e})"
    if missing:
        more = f" (+{len(missing) - 10} more)" if len(missing) > 10 else ""
        return False, f"{path.name} is missing {', '.join(missing[:10])}{more}"
    return True, f"{path.name} is complete"


def check(dest, max_days, now=None):
    """Return (ok, message) for the newest archive in dest."""
    now = time.time() if now is None else now
    zips = sorted((p for p in Path(dest).glob("data-moat-*.zip") if p.is_file()),
                  key=lambda p: p.stat().st_mtime)
    if not zips:
        return False, f"no data-moat-*.zip in {dest}"
    newest = zips[-1]
    ok, msg = verify_archive(newest)
    if not ok:
        return False, f"newest backup {msg}"
    age = (now - newest.stat().st_mtime) / 86400
    if age > max_days:
        return False, f"newest backup {newest.name} is {age:.1f} days old (limit {max_days})"
    return True, f"newest backup {newest.name} is {age:.1f} days old"


def main(argv=None):
    ap = argparse.ArgumentParser()
    # `or`: an empty ZUXAS_BACKUP_DEST falls back, as it does in the writer.
    ap.add_argument("--dest", default=os.environ.get("ZUXAS_BACKUP_DEST") or DEFAULT_DEST)
    ap.add_argument("--max-days", type=float, default=8)
    ap.add_argument("--verify", metavar="ARCHIVE")
    ap.add_argument("--expect", action="append", default=[], metavar="PREFIX=DIR",
                    help="with --verify: every file under DIR must be in the zip under PREFIX/")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.verify:
        ok, msg = verify_archive(a.verify, [e.split("=", 1) for e in a.expect])
    else:
        ok, msg = check(a.dest, a.max_days)
    print(json.dumps({"ok": ok, "message": msg, "dest": a.dest}) if a.json else msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
