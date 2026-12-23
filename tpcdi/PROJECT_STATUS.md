# Final Part II status

The implementation, benchmark evidence and figures are ready for the `yagmur/TPC-DI` branch. The team will write the submitted report separately.

- Four scales: SF3, SF8, SF12, SF24. One warm-up and three measured fresh-database runs per scale.
- All 16 runs completed; all three batches passed 60 internal checks in each run.
- Nine focused regression tests passed. Ten stable source-count comparisons and independent source-DOB checks passed.
- Raw audit outcomes remain non-OK on the explained source/specification differences: 3 / 4 / 5 / 5 returned rows by scale. They are not relabelled as passes.
- Primary timing is the recorded monotonic commit/validation-inclusive interval for every observation. Original UTC records and the timing discrepancy are retained.
- Identical measured executable/query hashes were verified against the files in this checkout.

| Scale | Historical median (s) | Update1 median (s) | Update2 median (s) |
|---|---:|---:|---:|
| SF3 | 6.047 | 0.788 | 0.795 |
| SF8 | 17.720 | 1.602 | 1.618 |
| SF12 | 27.560 | 2.343 | 2.381 |
| SF24 | 57.590 | 4.756 | 4.766 |

Local artifacts: `deliverables/TPCDI_Report.pdf`, `deliverables/TPCDI_Implementation.zip`, figures, CSV/JSON summaries and SHA256SUMS. The written PDF report is excluded from Git and the implementation ZIP; benchmark figures are included.
The ZIP includes raw run evidence, generator reports, inventories, code, licensed validation SQL and reproduction instructions. Proprietary PDGF, raw data and database files are excluded.

SF6/SF48 candidates failed source temporal-reference qualification and were excluded before final measurement. The initial SF24 storage-guard warm-up was excluded and rerun; no failed timing entered the summaries.
Completed smaller-scale raw inputs were removed after preserving reports and inventories to reserve disk space. The largest input and final measured warehouses remain locally; other inputs can be regenerated.

Limitations: no official expected-result comparison or TPC certification; community audit port; custom visibility observer; optional Docker image not built on this host because of the recorded credential error. The tested reproduction path is host Python/Java.

See README.md, ETL_IMPLEMENTATION.md and KNOWN_DIFFERENCES.md for exact scope and instructions.
