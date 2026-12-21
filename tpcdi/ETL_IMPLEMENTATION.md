# TPC-DI implementation notes

This is a course implementation based on TPC Benchmark DI Standard Specification
1.1.0 (November 2014), clauses 2-4. The primary source is:
https://www.tpc.org/tpc_documents_current_versions/pdf/tpc-di_v1.1.0.pdf

## Run locally

From `tpcdi/`, after preparing the environment and official data:

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/run_etl.py --data data/sf3 \
  --database duckdb/sf3_run.duckdb --report results/etl_sf3_run.json
```

Use a new database filename for every run. The runner refuses an existing file.
Each batch is a transaction. Validation failure rolls back that batch and exits
with failure; earlier committed batches remain. Evidence is written on failure
as well as success. Threads are fixed at four and DuckDB memory at 4GB.

## Modules and dependencies

- `etl/schema.py`: warehouse definitions, exact decimal fields, source schemas.
- `etl/common.py`: typed source reading, bulk insertion, history changes,
  audit loading and messages.
- `etl/finwire.py`: fixed-width CMP/SEC/FIN records; company changes propagate
  to security histories. Empty fixed-width fields become NULL.
- `etl/customers.py`: XML partial updates distinguish absent and empty fields;
  daily SCD2 merges; tax/phone/demographic transformations; incremental CDC;
  customer changes propagate to account histories.
- `etl/facts.py`: initial and incremental trades, cumulative daily balances,
  holdings, market history and watches. Trade updates preserve original
  surrogate references and creation BatchID. Year windows partition by natural
  security symbol across surrogate changes; equal-price ties use earliest dates.
- `etl/validate.py`: surrogate references, unique natural grains, daily history
  continuity, all source market/holdings counts and independent cash totals.

The input order is static references, brokers, companies/securities/financials,
prospects, customers, accounts, trades and facts. Prospect customer flags are
computed after customers. Batch2/3 preserve static tables and Financial while
updating the changing entities. Audit inputs are loaded after the three batches.

## Timing, audit and evidence limits

`phases.py` writes the full 24-row validation summary and phase completion
records for phases 0-3. A separate connection reads committed fact snapshots
and their dimension joins; these observations and any errors are retained.
The bulk ASOF loop-join threshold is pinned at zero to avoid an inappropriate
nested-loop plan on freshly loaded, uncommitted tables. This is a fixed runtime
setting for every measured scale.

The JSON evidence distinguishes transformation time, commit/validation-inclusive
monotonic time and UTC phase-completion elapsed time. The report consistently
uses the recorded monotonic interval for all observations after detecting a
UTC/performance-clock discrepancy; raw UTC records remain unchanged. DIGen logical input counts are used
for throughput. Observed rates and the specification's capped incremental
formula are separate. No result is labelled an official TPC-DI metric.

Internal checks, ten direct count comparisons and independent source-DOB
checks must pass. All 11 raw count comparisons are retained, including any
generated DOB counter mismatch. The full community
Appendix-A port also runs and retains every failed row. Known source/specification
conflicts are explained in `KNOWN_DIFFERENCES.md`; they are not converted into
passes. The benchmark driver stops on any additional unexplained finding.
See `sql/validation/NOTICE.md` for query provenance and licensing.

Raw data and PDGF are not redistributed. The final ZIP includes our code,
licensed validation SQL, evidence and download/reproduction instructions.

`ETLBatch.CompletedAt` is auxiliary transaction-timestamp metadata; elapsed-time
analysis uses the dedicated phase timers rather than that column.
