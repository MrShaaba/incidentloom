# IncidentLoom

A local operational-resilience workbench: synthetic CloudWatch, Config, Security Hub and ServiceNow-shaped records become categorized local incident groups, traceable change candidates and a dependency-impact diagram. This is an independent prototype inspired by the user's operations workflow; it does not copy AWS DevOps Agent code or connect to AWS or ServiceNow.

## Open the workbench

Requires Python 3.11+ with SQLite. No pip packages, internet, AI model, credentials or cloud service is needed.

```sh
python3 server.py
```

Open http://localhost:4330. The first launch creates 4,096 synthetic records in `.artifacts/demo.db`. The server binds to loopback. Paste a normalized JSON alert in the interface, inspect the incident and export its evidence. Real vendor payload adapters are not implemented; source labels identify fixture conventions, not working integrations.

```sh
python3 -m unittest -v test_engine.py
```

## The ten-million-event dataset

The delivered bulk archive is in `.artifacts/events-10m.csv.gz` on the development machine and `bulk/` in the separate offline handoff bundle. It contains exactly 10,000,000 generated rows, not scraped public data. No people, email addresses, credentials or real account identifiers are used. The seed and SHA-256 are in its adjacent manifest. Generation uses fixed gzip timestamps, so content is reproducible.

To generate a fresh archive and load it, use paths that do not already exist:

```sh
python3 generate.py --rows 10000000 --seed 42 --out .artifacts/events-10m.csv.gz
python3 load.py .artifacts/events-10m.csv.gz --out .artifacts/events-10m.db
python3 server.py --db .artifacts/events-10m.db --port 4330
```

Stop the demo server before starting another on the same port, or choose `--port 4340`. The loader validates the archive hash, fields and count, streams batches into a temporary SQLite file and promotes it only after successful indexing. Allow several GB of disk for the database and its indexes. The dashboard queries bounded recent windows; the total count is all records, while incident/source summaries explicitly cover the latest 2,000. This tests bulk storage and lookup, not a ten-million-node graph.

## Rules and evidence contract

- Incident grouping: service + category + fixed five-minute event-time bucket. Arrival order does not affect membership. Adjacent windows are separate; this is not session clustering.
- The supported signals map deterministically to performance, availability, capacity, change or posture. Severity 1 is highest. A local `INC-` identifier is derived from the group key; it is not a ServiceNow incident number.
- A potential cause must be a change on the same resource or a dependency upstream, at or before the alert within 30 minutes. Rank by dependency distance, then time gap, then ID. These are hypotheses, not confirmed RCA or calibrated probabilities.
- If no candidate meets the rules, cause remains unknown. Posture/change observations do not themselves establish outages. Noise is hidden by default and can be included in the inbox.
- Impact follows reverse dependency edges. Traversal handles cycles; this first model assumes hard dependencies and has no redundancy/quorum semantics. The inventory has eight synthetic services and 32 resources.
- Event IDs are idempotent only when content is identical. Conflicting duplicates fail. Input resources must match the declared service inventory. The browser escapes imported strings; bounded same-origin writes affect only the local SQLite store.

## Useful next engineering work

Real payload normalization with versioned fixtures; incident lifecycle/reopening; topology snapshots effective at event time; dependency uncertainty and redundancy; change rollback evidence; competing cause explanations; bounded replay across late arrivals. These are product gaps, not delivered features.

This prototype has not been validated for production use or vendor equivalence. Its cause candidates do not establish confirmed causal diagnoses.
