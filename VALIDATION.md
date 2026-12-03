# Observed validation — 3 December 2026

- Eight Python unit tests pass: idempotent/conflicting duplicates; upstream/time-qualified candidates; unknown causes; cycle-safe impact traversal; event-time grouping; category-specific human response plans; malformed input; reproducible archive and hash-verified streaming import.
- Generated exactly 10,000,000 synthetic CSV records, imported and validated all ten million, built SQLite indexes and served the full database to the browser.
- Compressed archive: 60,966,878 bytes. SHA-256: `8cca7bd5758393c3eef01b81912ba18f9a8158f628f77517f2a7a94bc43f34d5`.
- Observed Mac generation: 11.534 seconds. Full import/indexing: 60.57 seconds. SQLite database: 2,096,381,952 bytes. These single local observations are not sandbox performance guarantees.
- A warm local request sampled overview at 0.0392 seconds, recent events at 0.0012 seconds and an investigation at 0.0010 seconds. The dashboard uses bounded recent queries and a fixed 32-resource inventory.
- Browser checks covered full-store count, hidden/opted-in posture noise, unknown cause for posture observations, event investigation/impact, response checklist and JSON evidence export. No external browser requests or page exceptions were observed. Desktop and fresh 390-pixel mobile views were inspected.
- No live AWS/ServiceNow payloads, actual incidents, automatic remediation or real causal diagnosis were exercised. The normalized schema is a fixture contract, not certified vendor interoperability. Target Linux runtime and upload limits remain unverified.

Logs, screenshots, generated datasets and the development database are under ignored `.artifacts/`; the handoff package carries the compressed dataset and manifest, not the large SQLite database.
