# IncidentLoom

An offline service-reliability simulator. Explore invented application latency, availability, capacity and deployment events; group related observations; inspect possible causes and the services affected through their dependencies. All records describe fictional services. No external platform or account is required.

## Run locally

Requires Python 3.11+ with SQLite. No packages, network connection or model runtime is needed.

```sh
python3 server.py
```

Open http://localhost:4330. First launch creates 4,096 synthetic events in `.artifacts/demo-reliability-v2.db`. The server binds to loopback. Select an observation, inspect its dependency diagram, review deployment candidates or export the investigation as JSON.

```sh
python3 -m unittest -v test_engine.py
```

## Observation model

| Source | Signal | Category | Meaning |
| --- | --- | --- | --- |
| Application Metrics | `latency` | performance | An application response-time observation |
| Health Probe | `unavailable` | availability | A synthetic failed availability check |
| Capacity Monitor | `capacity` | capacity | A resource saturation observation |
| Deployment Log | `deployment` | change | A release record used as possible explanatory context |

A source accepts only its matching signal. Deployment records are hidden from the default inbox and excluded from the health-incident count; select **Include deployment records** to inspect them. A deployment alone does not establish an outage.

Paste a JSON event using exactly these fields: `id`, `ts` (Unix seconds), `source`, `service`, `resource`, `signal`, `severity` (1–4, with 1 highest) and `change_id` (release reference or empty string). The interface provides a working example. Service and resource must belong to the built-in inventory.

## Ten-million-event workload

The generator produces repeatable invented records using a fixed seed and gzip timestamp. The manifest identifies `incidentloom-reliability-v2` and records the row count and SHA-256. It contains no public dataset or personal records.

```sh
python3 generate.py --rows 10000000 --seed 42 --out .artifacts/reliability-v2-10m.csv.gz
python3 load.py .artifacts/reliability-v2-10m.csv.gz --out .artifacts/reliability-v2-10m.db
python3 server.py --db .artifacts/reliability-v2-10m.db --port 4330
```

Choose new output paths when files already exist. Stop the demo server before using the same port, or choose another port. Allow several GB of disk for the database and indexes. The loader validates the manifest version, archive hash, row count and every event before publishing the database. Archived data and database files from earlier model versions are incompatible; regenerate them. Existing files are preserved, never silently relabeled.

The total event count covers the full store. Incident and source summaries cover the latest 2,000 events, and the inbox returns at most 120 matches. The graph models 32 resources across eight services. Ten million events test ingestion and lookup, not ten million independent dependency graphs.

## Correlation rules and limits

- Group health observations by service, category and a fixed five-minute event-time window. Local `INC-` IDs are derived from this key, so late arrival does not change membership.
- A possible cause must be a deployment on the same resource or an upstream dependency, occurring at or before the observation within 30 minutes. Rank by dependency distance, elapsed time and event ID.
- Candidates are hypotheses, not confirmed root causes. Missing evidence leaves the cause unknown. Suggested response steps are for human review; the simulator executes no remediation.
- Impact traversal handles cycles but assumes hard dependencies, without redundancy or quorum semantics.
- Repeated IDs with identical content are idempotent. Conflicting copies reject. Imported strings are escaped in the interface, and bounded writes affect only the local store.

Future work includes incident reopening, topology snapshots effective at event time, dependency uncertainty, redundant providers, rollback evidence and competing cause explanations. These are not implemented. This prototype has not been validated for production use.

## License

MIT. See `LICENSE`.
