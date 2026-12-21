# Part II: TPC-DI with Python and DuckDB

This directory implements the TPC-DI 1.1.0 course workload: historical loading,
two incremental updates, history-tracking dimensions, facts, messages and audits.
It is independent of the TPC-DS data used in Part I.

This is a course benchmark, **not an official or certified TPC result**. The
broader Appendix-A community port retains the discrepancies explained in
[KNOWN_DIFFERENCES.md](KNOWN_DIFFERENCES.md). Internal validation, direct count comparisons and independent source-DOB
checks are reported separately from that raw audit. Generated counter
discrepancies remain visible rather than being relabelled as successful audits.

## Requirements

- macOS or Linux, or Windows using WSL; Python 3.9 or later.
- Java 8 for the legacy official DIGen/PDGF generator. Modern Java versions
  such as Java 25 are incompatible with this PDGF release.
- At least 16GB RAM is recommended for the supplied four-scale run. DuckDB's
  4GB limit does not cap Python objects or total process RSS.
- Plan approximately 35GiB free if retaining every generated input, or use
  the explicit `--cleanup-sources` option to release completed smaller inputs. The controller
  stops below a 12GiB reserve; generation requires 20GiB free at startup.

The tested host and exact measured packages are recorded with the evidence.
Timings on the lecturer's hardware will differ.

## 1. Install the Python environment

In a repository checkout, enter `tpcdi/`. In the submission ZIP, enter
the extracted `TPCDI_Project/` directory. Run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/check_environment.py --etl-only
.venv/bin/python -m unittest discover -s tests -v
```

The ETL requires only `duckdb==1.4.3`. Report generation has separate dependencies
in `requirements-report.txt`.

## 2. Obtain the official generator and Java 8

Download the TPC-DI 1.1.0 tools directly from the
[TPC specifications/download page](https://www.tpc.org/tpc_documents_current_versions/current_specifications5.asp).
Complete TPC's download registration and license steps yourself. The software
is excluded from this repository and submission; do not redistribute PDGF.

```sh
.venv/bin/python scripts/setup_generator.py /absolute/path/to/TPC-DI-Tool.zip
```

Install a Java 8 JRE/JDK for your OS and architecture. The original host used
[Azul Zulu Community Java 8](https://www.azul.com/downloads/).
Use an explicit executable path; changing the system default is unnecessary.
Review `vendor/tpcdi-1.1.0/Tools/PDGF/LICENSE.txt` and initialize the license in
an **interactive terminal** before attempting unattended generation:

```sh
cd vendor/tpcdi-1.1.0/Tools/PDGF
/absolute/path/to/java8/bin/java -jar pdgf.jar -help
```

Read the displayed agreement. Accept only if you agree. At the `PDGF:>` prompt,
type `exit`. Return to `tpcdi/`. This acceptance is a user action; the setup and
reproduction scripts never accept the license automatically.

## 3. Reproduce the four-scale experiment

The supplied configuration uses SF3, SF8, SF12 and SF24, with SF24 as the
budgeted reference (relative factors 0.125, 0.333, 0.5 and 1.0). The largest scale
is justified by the retained-source and temporary-storage budget, not asserted
to be the machine's absolute maximum under every possible configuration.
SF6 and SF48 candidates were excluded after raw-source checks found watches
before their first FINWIRE security record; their failed diagnostics are
retained with the evidence. No dates were backfilled to hide that issue.

```sh
bash reproduce.sh --java /absolute/path/to/java8/bin/java --run-id lecturer_run --cleanup-sources
```

This checks the runtime/tests, generates missing source data, inventories it,
then executes one warm-up and three measured fresh-database runs per scale.
Runs are sequential. With `--cleanup-sources`, completed smaller-scale raw
inputs are removed after their reports/hashes are saved; the largest input
is retained. Omit the option to keep all generated inputs. Choose a new run ID on each invocation. Existing source
directories or databases are never overwritten. Only disposable repeat
warehouses created by the current invocation are removed; the final measured
warehouse at each scale is retained.

For one initial development run instead:

```sh
.venv/bin/python scripts/generate_data.py --java /absolute/path/to/java8/bin/java --sf 3
.venv/bin/python scripts/run_etl.py --data data/sf3 \
  --database duckdb/development.duckdb --report results/development.json
```

## 4. Read the results

Published results are in [`deliverables/`](deliverables/):
[`benchmark_summary.csv`](deliverables/benchmark_summary.csv),
[`benchmark_summary.json`](deliverables/benchmark_summary.json) and
[`figures/`](deliverables/figures/). Detailed measured-run evidence is bundled
in `TPCDI_Implementation.zip` under `TPCDI_Project/evidence/`.
The `results/` paths below are created locally when running the project:

- `results/benchmarks/<run-id>/manifest.json`: all repetitions and their labels.
- One JSON and log per run: code hashes, input counts, phase times, internal
  checks, raw external audit findings, visibility snapshots and process RSS.
- `duckdb/bench_<run-id>_sf<scale>_measured_*.duckdb`: retained final warehouse.
- `sql/warehouse.sql`: readable target column definitions.
- `ETL_IMPLEMENTATION.md`: implementation and timing details.
- `KNOWN_DIFFERENCES.md`: reproducible audit/specification discrepancies.

Source generation is outside timed ETL phases. A warm-up is excluded from
summaries, but OS file caches are not forcibly cleared. Primary results use the recorded monotonic phase timer, including validation,
commit/checkpoint and the post-commit observer. Original UTC PCR records are
retained; an observed UTC/performance-clock discrepancy is documented in
`deliverables/clock_review.json`. Observed throughput is distinct from the TPC formula's 1800-second
incremental denominator. Neither is presented as an official TPC result.

To rebuild the PDF and plots:

```sh
.venv/bin/python -m pip install -r requirements-report.txt
.venv/bin/python scripts/build_report.py results/benchmarks/<run-id>/manifest.json
```

## Optional Docker ETL runtime

The included Compose image is for Python ETL over already generated data; Java 8
source generation remains a separate host prerequisite. Allocate sufficient
Docker memory (the service limit is 12GB), then:

```sh
docker compose build tpcdi
docker compose run --rm tpcdi
```

The recorded experiment uses the host environment. Building a new Docker image
was not verified on the original host because Docker's registry credential
helper returned a Keychain error. Host reproduction is the tested path.

## Deliverables

- [Submission ZIP](deliverables/TPCDI_Implementation.zip)
- [Final status and validation scope](PROJECT_STATUS.md)

The written PDF report is kept locally and excluded from Git and the
implementation ZIP. Benchmark figures, code and measured evidence are included.

## Source and licenses

Specification: [TPC-DI 1.1.0](https://www.tpc.org/tpc_documents_current_versions/pdf/tpc-di_v1.1.0.pdf).
Community validation SQL, its MIT license and provenance are under
`sql/validation/`. The ETL is this project's implementation; the validation
port is explicitly attributed. PDGF, virtual environments, raw data and
warehouses are excluded from Git and the submission ZIP.
