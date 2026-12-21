# Audit findings that must remain visible

The broad SQL audit in `sql/validation/appendix_a_duckdb.sql` is a community
port of TPC-DI Appendix A, not an authenticated original TPC download. Its checks
are kept intact. Every returned non-OK row remains in the raw run JSON. A
source-based explanation does **not** make the raw audit successful.

## Historical customer tier alerts

TPC-DI clause 4.5.4.4 requires an alert when a customer tier is invalid; it does
not exempt explicit invalid `UPDCUST` values. XML missing fields and empty
fields differ: missing fields preserve prior values, explicit empties become
NULL. This implementation checks new customer tiers, including missing tiers,
and explicitly supplied tier changes.

In the SF3 source, 251 NEW events contain invalid/missing tiers, and 61 UPDCUST
events explicitly provide invalid/empty tiers. This produces 312 alerts. The
shipped `Tools/PDGF/config/tpc-di-Audit/CustomerMgmt-Audit.xml` increments the
`C_TIER_INV` counter only inside the `cdcFlag.equals("NEW")` guard, reporting
251. The raw audit's equality comparison therefore fails in Batch1. We preserve
the transformation, original source audit values, and raw failed check rather
than suppressing update alerts or changing the audit answer key.

## Trade closing dates versus creation BatchID

Clauses 4.5.8.2 and 4.6.7.2 retain the BatchID and dimension references assigned
when a trade is initially created. A trade created in Batch1 may close during
Batch2 or Batch3, and a Batch2 trade may close in Batch3. The raw audit date-window
check nevertheless compares closing dates with the window of the retained
creation BatchID. These cross-batch closures generate raw failures for earlier
batches, while keeping the BatchID is required by the transformation rule.

The SF3 source reconciliation confirms 138 matching later closure records in
Batch2 and 124 in Batch3 for earlier-created trades. See the JSON evidence for
exact input-derived counts; they are source CDC records, not a claim that the
raw audit has passed.

## Reproduce the explanations

```sh
.venv/bin/python scripts/reconcile_audit.py --data data/sf3 \
  --database duckdb/<completed-sf3-warehouse>.duckdb \
  --report results/audit_reconciliation_sf3.json
```

The script compares source XML event counts and source CDC closures with the
saved warehouse. Audit SQL and source values are not rewritten. Additional
unexplained audit findings stop the measurement driver for investigation.

Official expected-result comparison, independent TPC qualification, pricing,
and certification have not been performed. The final report must continue to
state this limitation.

## Historical customer row-count minimum versus daily grain

Clause 4.4.1.5 requires at most one history version per natural customer key per
day. In the SF8 source there are 17,432 NEW/UPDCUST/INACT events, but only 17,431
unique (CustomerID, date) pairs. The warehouse correctly retains 17,431
historical versions. The generated `C_ID_HIST` correction is zero, so the raw
minimum-count audit nevertheless expects at least 17,432. We do not add a
second same-day version just to satisfy that minimum. The reconciliation
script derives the input events, unique key/day count and target count
independently; a matching explanation is required to continue measurements.

## Candidate scales excluded before final measurement

The generated SF6 and SF48 candidates contain, respectively, 551 and 207 ACTV
watch records dated before the first FINWIRE SEC posting for the referenced
symbol. For example, an SF6 watch for `AAAAAAAAAAAAGLU` is dated 2017-06-24,
while the first SEC posting is 2017-06-30. Under clause 4.5.6.2 the security
history begins on the SEC posting date, so the temporal watch lookup in clause
4.5.12.3 cannot resolve a matching surrogate key.

Strict warehouse validation rejected the SF48 preflight rather than dropping
those rows, fabricating older security versions or backdating source records.
Raw-source diagnostics detected the same issue at SF6. SF3, SF8, SF12 and SF24
have zero such raw-date violations and are the final measurement scales.
Generator reports, file inventories/hashes, sample source records and the
failed preflight evidence for the excluded candidates are retained in the
submission. Their large raw datasets were removed after diagnosis; they can
be regenerated with official DIGen for independent review.

## DOB audit counts versus actual source dates

At SF12, the Batch2 and Batch3 Customer audit files each report one too-old DOB.
Directly scanning their source Customer.txt files using the date-only rule in
clause 4.6.4.5 finds zero invalid dates in each batch. The oldest Batch2 DOB is
1918-06-09 (valid on 2017-07-08), and the oldest Batch3 DOB is 1917-07-27 (valid
on 2017-07-09). The historical source has 30 invalid DOB events and 30 alerts.
The summed generated counter is therefore 32 while the source-derived total is
30. This is a raw audit discrepancy; no extra alerts are fabricated to match it.

All 11 direct source-audit comparisons are retained, including the failed DOB
comparison where it differs. Ten unambiguous count checks must match directly.
DOB correctness must additionally match an independent per-batch scan of the
actual source dates. The raw Appendix-A age-range alert check remains failed
when its generated counter differs. Reconciliation details are retained for
every measured run. This distinction must remain explicit in the report.
