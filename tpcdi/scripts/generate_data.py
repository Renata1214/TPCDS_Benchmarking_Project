"""Run unmodified DIGen with disk guards and record evidence, not ETL timings."""
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time
from datetime import datetime, timezone


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", type=Path, required=True)
    parser.add_argument("--sf", type=int, default=3)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--timeout-minutes", type=float, default=30)
    args = parser.parse_args()
    if not 3 <= args.sf <= 2147483:
        parser.error("SF must be >=3 and avoid DIGen's 32-bit multiplication overflow")
    if args.timeout_minutes <= 0:
        parser.error("timeout must be positive")
    java = args.java.resolve(strict=True)
    tools = root / "vendor/tpcdi-1.1.0/Tools"
    output = (args.output or root / "data" / ("sf%d" % args.sf)).resolve()
    if output.exists():
        parser.error("output already exists; choose a fresh directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    gib = 1024 ** 3
    if shutil.disk_usage(output.parent).free < 20 * gib:
        parser.error("data generation requires at least 20 GiB free before starting")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    evidence = root / "results" / ("generation_sf%d_%s" % (args.sf, stamp))
    evidence.parent.mkdir(exist_ok=True)
    command = [str(java), "-Xmx256m", "-jar", "DIGen.jar", "-sf", str(args.sf),
               "-o", str(output), "-jvm", "-Xms256m -Xmx2g -XX:ActiveProcessorCount=4"]
    record = {"command": command, "cwd": str(tools), "output": str(output),
              "started_utc": stamp, "sf": args.sf,
              "free_bytes_before": shutil.disk_usage(output.parent).free,
              "purpose": "Source data generation; separate from timed warehouse loading"}
    start = time.monotonic()
    reason = None
    with evidence.with_suffix(".log").open("w") as log:
        # DIGen forwards stdin to PDGF's shell; EOF causes repeated null-command
        # errors and aborts generation. Keep the input pipe open until exit.
        process = subprocess.Popen(command, cwd=tools, stdin=subprocess.PIPE,
                                   stdout=log, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            while process.poll() is None:
                free = shutil.disk_usage(output.parent).free
                elapsed = time.monotonic() - start
                if free < 12 * gib:
                    reason = "Stopped: free disk below 12 GiB"
                elif elapsed > args.timeout_minutes * 60:
                    reason = "Stopped: data generation time limit"
                if reason:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                    break
                time.sleep(2)
        except BaseException:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=10)
            raise
        process.wait()
        process.stdin.close()
    log_text = evidence.with_suffix(".log").read_text(errors="replace")
    files = [{"path": str(p.relative_to(output)), "bytes": p.stat().st_size}
             for p in sorted(output.rglob("*")) if p.is_file()]
    # DIGen can return zero even if PDGF fails: require its success marker too.
    completed = (process.returncode == 0 and reason is None
                 and "DIGen completed successfully." in log_text
                 and (output / "digen_report.txt").is_file()
                 and all((output / ("Batch%d" % i)).is_dir() for i in (1, 2, 3)))
    record.update(returncode=process.returncode, stop_reason=reason,
                  elapsed_seconds=time.monotonic() - start,
                  free_bytes_after=shutil.disk_usage(output.parent).free,
                  generated_bytes=sum(f["bytes"] for f in files), files=files,
                  generator_completed=completed, etl_validated=False)
    evidence.with_suffix(".json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({k: v for k, v in record.items() if k != "files"}, indent=2))
    print("Evidence:", evidence.with_suffix(".json"))
    return 0 if completed else 1


if __name__ == "__main__":
    raise SystemExit(main())
