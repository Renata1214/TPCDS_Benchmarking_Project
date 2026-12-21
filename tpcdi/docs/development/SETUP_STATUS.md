# Initial setup evidence

- Base: upstream `main`, commit `28828af02e71d3d5da0e2d00705518f8974bd109`.
- Local working branch: `tpcdi-development` in an isolated checkout.
- Docker server responds, version 29.8.0.
- Existing TPC-DS Docker image ran DuckDB CLI v1.4.3 successfully; the
  in-memory SUM smoke query returned 3. This checks Docker execution only.
- Host Java: OpenJDK 25.0.1. Host DuckDB 1.4.3 smoke query passed; see the
  local `results/environment_*.json` files for actual runtime details.
- New Compose configuration parsed successfully.
- New Docker image build did **not** complete: retrieving the Python base
  image failed with `Keychain Error. (-67674)`. Therefore the new container's
  Python/Java combination has not been verified. No credential settings were changed.
- User supplied the official TPC-DI tools ZIP from Downloads. Archive provenance
  and SHA-256 are recorded in `results/tools_download.json`. Extracted under
  `vendor/tpcdi-1.1.0/`.
- DIGen help confirms version 1.1.0 and supported integer scale factors starting
  at 3. No pilot data has been generated yet.
- On host Java 25, `java -jar DIGen.jar -h` failed to load its bundled commons-cli.
  Extracting that same bundled JAR and using the direct classpath ran help
  successfully (the tool returns 255 for help). This does not establish PDGF
  compatibility. No downloaded generator classes were modified.
- Host Java 25 could not initialize PDGF (AppClassLoader/URLClassLoader mismatch).
  A local Azul Zulu Java 8 JRE was downloaded from the official metadata API;
  SHA-256 matched the vendor value. Package details are in
  `results/java8_package.json`. The system Java was not changed.
- PDGF includes a separate end-user license agreement in
  `vendor/tpcdi-1.1.0/Tools/PDGF/LICENSE.txt`. User accepted after receiving
  a summary of the terms; YES was entered at the PDGF prompt.
- SF3 generation completed with Java 8: 280,086,227 bytes of files,
  Batch1/2/3 present, unmodified `digen_report.txt` present. Generator reports
  4,539,962 / 19,900 / 19,855 source records respectively. These are source
  generator totals, not warehouse row counts.
- `scripts/inventory_data.py` recorded file hashes/sizes and passed all three
  DailyMarket line-count checks against generator audits; CustomerMgmt XML
  parsed successfully. This is not complete benchmark or ETL validation.
- First unattended attempt aborted because closing stdin caused PDGF shell
  null-command errors. Evidence and 3,671 bytes of partial files are retained
  in `data/sf3_failed_stdin_20261220T234511Z/`. Wrapper now holds stdin open.
- At pilot completion disk free was approximately 33 GiB. Guard stops a run
  below 12 GiB free; future scales and warehouse storage remain to be sized.
- Historical and incremental ETL have been implemented in `etl/`, with an
  isolated three-batch runner, explicit source types, exact decimal fields,
  daily SCD2 histories, references, facts, messages and audit imports.
- Eight focused regression tests passed (including balance carry-forward,
  same-day SCD2, XML absent/empty distinction, exact ratio rounding,
  calendar-year market windows, trade reference preservation and watch
  cancellation across surrogate changes).
- Final SF3 three-batch run completed: each batch passed 60 internal checks,
  and all 11 selected source audit count checks passed. Code hashes match the
  executed files. Evidence: `results/etl_sf3_v1.json`; readable summary:
  `ETL_RUN_SUMMARY.md`.
- Official Appendix A/B/C SQL and expected-results comparison were not in
  the supplied tools archive. Official comparison and four-scale performance
  benchmarking remain incomplete. Internal checks do not imply certification.
- The current Docker Java 17 configuration is not suitable for this legacy
  PDGF runtime and needs replacement before using Docker for generation;
  verified generation used host Java 8 and verified ETL used host Python.
- No changes have been pushed to GitHub.
