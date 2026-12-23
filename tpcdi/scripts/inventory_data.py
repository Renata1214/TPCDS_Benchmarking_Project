"""Inventory raw generator output; check XML and DailyMarket source audit counts."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


def inventory(directory):
    files = []
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        digest = hashlib.sha256()
        lines, last, size = 0, b"", 0
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
                lines += block.count(b"\n")
                size += len(block)
                last = block[-1:]
        files.append({"path": str(path.relative_to(directory)), "bytes": size,
                      "sha256": digest.hexdigest(),
                      "physical_lines": lines + int(bool(last) and last != b"\n")})
    counts = {f["path"]: f["physical_lines"] for f in files}
    checks = []
    for batch in (1, 2, 3):
        name = "Batch%d" % batch
        with (directory / name / "DailyMarket_audit.csv").open(newline="") as stream:
            rows = list(csv.reader(stream))
        expected = [int(r[4]) for r in rows[1:] if r[3].strip() == "DM_RECORDS"]
        if len(expected) != 1:
            raise ValueError("Missing or ambiguous DM_RECORDS audit in " + name)
        actual = counts[name + "/DailyMarket.txt"]
        checks.append({"check": name + " DailyMarket source line count",
                       "expected": expected[0], "actual": actual,
                       "passed": expected[0] == actual})
    xml = directory / "Batch1/CustomerMgmt.xml"
    for _, element in ET.iterparse(str(xml), events=("end",)):
        element.clear()
    checks.append({"check": "Batch1 CustomerMgmt XML well formed", "passed": True})
    return {"directory": str(directory), "files": files,
            "total_bytes": sum(f["bytes"] for f in files), "checks": checks,
            "passed": all(c["passed"] for c in checks),
            "warehouse_validation_complete": False,
            "note": "Physical lines are not logical record counts for XML. These checks do not validate ETL results."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = inventory(args.directory.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
