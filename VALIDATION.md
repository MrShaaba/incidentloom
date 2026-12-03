# Reliability-v2 validation — 3 December 2026

- All 13 Python tests pass. Coverage includes upstream/time-qualified deployment candidates, unknown causes, deployment context versus health incidents, source/signal validation, event-time grouping, duplicate handling, cycle-safe impact, response plans, archive integrity, incompatible archive rejection, preservation of incompatible databases, versioned database reopening and HTTP source filters/counts.
- Generated and validated exactly 10,000,000 synthetic reliability-v2 records, imported all rows and built the SQLite indexes.
- Compressed archive: 62,807,183 bytes. SHA-256: `e4b49bc91960c45f12143a38045149bf3b10b27f7dbaf9c6d82d10b77645c453`.
- Observed generation: 12.482 seconds. Import/indexing: 62.72 seconds. Database: 2,264,735,744 bytes. These are individual observations on this Mac, not target-environment guarantees.
- Local Chrome checks passed against the full store: dashboard count, deployment opt-in, unknown cause for deployment-only records, investigation/impact display and JSON export. No external requests, page exceptions or mobile horizontal overflow were observed. The 390-pixel mobile screenshot was inspected.
- The active model has four fictional observation sources: Application Metrics, Health Probe, Capacity Monitor and Deployment Log. No live platform, real incident, automatic remediation or confirmed causal diagnosis was tested. Target Linux execution remains unverified.

The dataset, database, logs and screenshots remain local under ignored `.artifacts/` directories. Older generated files and handoff archives are preserved snapshots and are not part of this model. Use the current generator and versioned filenames in the README to reproduce the current dataset.
