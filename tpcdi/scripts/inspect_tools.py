"""Inventory a user-downloaded TPC-DI tools ZIP; never executes its contents."""
import argparse
import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    archive = args.archive.resolve()
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    with zipfile.ZipFile(archive) as bundle:
        entries = [
            {"path": f.filename, "bytes": f.file_size}
            for f in bundle.infolist() if not f.is_dir()
        ]
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "archive_name": archive.name, "sha256": digest.hexdigest(),
        "files": entries,
        "note": "Inventory only; does not establish authenticity or license acceptance.",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
