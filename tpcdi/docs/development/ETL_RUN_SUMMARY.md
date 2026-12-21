# SF3 ETL development result

All three batches committed and passed the internal checks in the final run.
This is a development verification, not an official TPC-DI result.

- Evidence: `results/etl_sf3_v1.json`.
- Database: `duckdb/sf3_etl_v1.duckdb`.
- Source data: official DIGen 1.1.0, SF3, `data/sf3/`.
- Runtime: DuckDB 1.4.3, Python 3.9.6, four threads, 3GB DuckDB memory limit.
- Eight focused regression tests passed.
- Each batch passed 60 internal checks.
- All 11 selected source audit count comparisons passed.
- Code SHA-256 values match those recorded by the final run.

| Target | Final rows |
|---|---:|
| DimCustomer | 6,481 |
| DimAccount | 16,211 |
| DimCompany | 1,500 |
| DimSecurity | 3,147 |
| DimTrade | 391,406 |
| Financial | 98,576 |
| FactMarketHistory | 1,286,344 |
| FactCashBalances | 330,844 |
| FactHoldings | 362,768 |
| FactWatches | 724,068 |
| Prospect | 15,018 |

The final database is 86.26 MiB.
Sources, runtime downloads, development databases and evidence are Git-ignored.
Retain the evidence deliberately when assembling the submission.

Still required: official Appendix A/B/C SQL and expected-results comparison,
team review, scale selection, repeated performance runs, final report and ZIP.
Current timings include development checks and are not official throughput figures.
