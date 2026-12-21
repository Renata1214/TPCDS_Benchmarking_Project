"""Check the runtime without generating data or changing existing databases."""
import json
import argparse
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--etl-only',action='store_true',help='Java is not needed to load already generated source data')
    args=parser.parse_args()
    checks = {}
    java = shutil.which("java")
    if java:
        run = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=20)
        checks["java"] = {"ok": run.returncode == 0, "version": (run.stderr + run.stdout).strip()}
    else:
        checks["java"] = {"ok": False, "error": "Java runtime missing"}
    try:
        import duckdb
        con = duckdb.connect(":memory:")
        value = con.execute("SELECT SUM(x) FROM (VALUES (1), (2)) AS t(x)").fetchone()[0]
        con.close()
        checks["duckdb"] = {"ok": value == 3 and duckdb.__version__ == "1.4.3", "version": duckdb.__version__}
    except Exception as exc:
        checks["duckdb"] = {"ok": False, "error": str(exc)}
    jars = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "vendor").rglob("*.jar"))
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(), "python": sys.version,
        "checks": checks, "runtime_ok": checks['duckdb']['ok'] and (args.etl_only or checks['java']['ok']),
        "generator_jars": jars,
        "data_generation_verified": False,
        "note": "Runtime smoke check only; it does not attest generator compatibility or verify an ETL run.",
    }
    results = ROOT / "results"
    results.mkdir(exist_ok=True)
    name = datetime.now(timezone.utc).strftime("environment_%Y%m%dT%H%M%S_%fZ.json")
    (results / name).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if report["runtime_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
