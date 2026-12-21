# Validation query provenance

`appendix_a_duckdb.sql` and `batch_validation.sql` were retrieved from
https://github.com/djouallah/tpcdi (`sequential/sql/automated_audit.sql` and
`sequential/sql/batch_validation.sql`). The project licenses its contributions
under the MIT license reproduced in `LICENSE`. Its headers trace the SQL to
`shannon-barrow/databricks-tpc-di`, based on TPC-DI Appendix A/B.

These are a **community port**, not an authenticated download of the original
TPC appendices. All checks and their failure results are retained. The source
query is not weakened to make a run pass. The sole substitution in the batch
validation query is its explicit batch parameter. Retrieval URLs and SHA-256
values are recorded in the supplied evidence provenance.

The TPC-DI Standard Specification, Version 1.1.0, November 2014, is copyright
2013, 2014 Transaction Processing Performance Council. Attribution to TPC does
not imply approval, certification, or official validation of this course project.
