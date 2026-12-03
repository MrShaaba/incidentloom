"""Deterministic, synthetic incident correlation. No network clients or model calls."""
import hashlib
import json
import sqlite3
from collections import deque

SCHEMA = 'incidentloom-reliability-v2'
SOURCE_SIGNALS = {'Application Metrics': 'latency', 'Health Probe': 'unavailable',
                  'Capacity Monitor': 'capacity', 'Deployment Log': 'deployment'}
SOURCES = tuple(SOURCE_SIGNALS)
SIGNALS = tuple(SOURCE_SIGNALS.values())
CATEGORIES = {'latency': 'performance', 'unavailable': 'availability', 'capacity': 'capacity', 'deployment': 'change'}
RESPONSES = {
    'performance': ['Compare latency before and after the candidate change.', 'Inspect upstream database and edge health before changing application capacity.'],
    'availability': ['Confirm the service outage with an independent health observation.', 'Review affected consumers and recovery options with the service owner.'],
    'capacity': ['Inspect utilization and saturation evidence for the resource.', 'Check limits and demand changes before proposing a scale adjustment.'],
    'change': ['Review the change scope and expected effect with its owner.', 'Correlate subsequent health evidence; a change alone does not establish an incident.'],
}
FIELDS = ('id', 'ts', 'source', 'service', 'resource', 'signal', 'severity', 'change_id')
BASE = 1796256000

def topology():
    nodes, edges = [], []
    for g in range(8):
        for role in ('edge', 'api', 'db', 'worker'):
            nodes.append({'id': f'{role}-{g}', 'label': f'{role.upper()} {g}', 'service': f'service-{g}', 'role': role})
        edges += [[f'api-{g}', f'edge-{g}'], [f'api-{g}', f'db-{g}'], [f'worker-{g}', f'db-{g}']]
    return {'nodes': nodes, 'edges': edges, 'meaning': 'consumer depends on provider'}

def ancestors(resource, graph=None):
    graph = graph or topology()
    distance, queue = {resource: 0}, deque([resource])
    while queue:
        item = queue.popleft()
        for consumer, provider in graph['edges']:
            if consumer == item and provider not in distance:
                distance[provider] = distance[item] + 1
                queue.append(provider)
    return distance

def impacted(resource, graph=None):
    graph = graph or topology()
    affected, queue = {resource}, deque([resource])
    while queue:
        item = queue.popleft()
        for consumer, provider in graph['edges']:
            if provider == item and consumer not in affected:
                affected.add(consumer); queue.append(consumer)
    return sorted(affected)

INVENTORY = {n['id']: n['service'] for n in topology()['nodes']}

def normalize(event):
    if not isinstance(event, dict) or set(event) != set(FIELDS):
        raise ValueError('Expected exactly the eight documented normalized alert fields')
    e = dict(event)
    for key in ('id', 'source', 'service', 'resource', 'signal', 'change_id'):
        if not isinstance(e[key], str) or len(e[key]) > 100 or any(ord(c) < 32 for c in e[key]):
            raise ValueError(f'Invalid {key}')
    if not e['id'] or type(e['ts']) is not int or not 0 <= e['ts'] <= 4102444800:
        raise ValueError('Invalid ID or timestamp')
    if type(e['severity']) is not int or not 1 <= e['severity'] <= 4:
        raise ValueError('Severity must be integer 1–4 (1 is highest)')
    if e['source'] not in SOURCES or e['signal'] not in SIGNALS:
        raise ValueError('Unknown source or signal')
    if SOURCE_SIGNALS[e['source']] != e['signal']:
        raise ValueError('Signal does not match its observation source')
    if INVENTORY.get(e['resource']) != e['service']:
        raise ValueError('Resource is missing from inventory or belongs to another service')
    category = CATEGORIES[e['signal']]
    # A fixed event-time window makes membership independent of ingestion order.
    key = f"{e['service']}|{category}|{e['ts'] // 300}"
    e['category'] = category
    e['incident'] = 'INC-' + hashlib.sha256(key.encode()).hexdigest()[:12].upper()
    return e

def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    # Keep incompatible saved data intact and require a new database path.
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    schema = db.execute("SELECT value FROM meta WHERE key='schema'").fetchone() if 'meta' in tables else None
    populated = 'events' in tables and db.execute('SELECT 1 FROM events LIMIT 1').fetchone()
    if (schema and schema[0] != SCHEMA) or (populated and not schema):
        db.close()
        raise ValueError('Incompatible event database. Use a new --db path or regenerate a reliability-v2 archive; existing data was not changed.')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA busy_timeout=10000')
    db.executescript('''CREATE TABLE IF NOT EXISTS events(
      id TEXT PRIMARY KEY, ts INTEGER NOT NULL, source TEXT, service TEXT, resource TEXT,
      signal TEXT, severity INTEGER, change_id TEXT, category TEXT, incident TEXT);
      CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
      CREATE INDEX IF NOT EXISTS event_time ON events(ts DESC);
      CREATE INDEX IF NOT EXISTS incident_idx ON events(incident,ts);
      CREATE INDEX IF NOT EXISTS resource_time ON events(resource,ts);
      CREATE INDEX IF NOT EXISTS source_time ON events(source,ts DESC);''')
    db.execute('INSERT OR IGNORE INTO meta VALUES(?,?)', ('schema', SCHEMA))
    db.commit()
    return db

def insert(db, event):
    e = normalize(event)
    existing = db.execute('SELECT * FROM events WHERE id=?', (e['id'],)).fetchone()
    if existing:
        if dict(existing) != e: raise ValueError('Conflicting duplicate event ID')
        return False, e
    db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)', tuple(e[k] for k in (*FIELDS, 'category', 'incident')))
    return True, e

def analyze(db, event):
    upstream = ancestors(event['resource'])
    candidates = []
    for resource, hops in upstream.items():
        rows = db.execute("SELECT * FROM events WHERE resource=? AND ts BETWEEN ? AND ? AND category='change' ORDER BY ts DESC LIMIT 8", (resource, event['ts'] - 1800, event['ts'])).fetchall()
        for row in rows:
            c = dict(row)
            c.update(distance=hops, seconds_before=event['ts']-row['ts'], reason=f"{'Same resource' if not hops else str(hops)+' dependency hop(s) upstream'}; change precedes alert within 30 minutes")
            candidates.append(c)
    candidates.sort(key=lambda c: (c['distance'], c['seconds_before'], c['id']))
    # A deployment record alone does not establish an operational outage.
    if event['category'] == 'change':
        candidates = []
    root = candidates[0]['resource'] if candidates else event['resource']
    return {'event': dict(event), 'candidates': candidates[:12], 'affected': impacted(root), 'rootCandidate': root if candidates else None,
            'status': 'correlated' if candidates else 'unknown', 'rule': 'upstream-change-v1',
            'responsePlan': RESPONSES[event['category']], 'responseMode': 'human review only; no tool execution',
            'explanation': 'Temporal/topological correlation is a hypothesis, not proof of causation. Impact assumes hard dependencies; no automatic remediation.'}

def synthetic_event(i, seed=42):
    group = (i // 64 + seed) % 8
    phase = i % 64
    ts = BASE + i // 8
    resource = f'api-{group}'
    source, signal, severity, change = 'Application Metrics', 'latency', 2, ''
    if phase in (0, 1, 2, 3):
        resource = f'db-{group}' if phase == 0 else resource
        source, signal, severity, change = 'Deployment Log', 'deployment', 4, f'DEP-{i:010}'
    elif phase % 7 == 0 or phase % 17 == 0:
        source, signal, severity = 'Capacity Monitor', 'capacity', 3
    elif phase % 11 == 0:
        source, signal, severity = 'Health Probe', 'unavailable', 1
    return dict(zip(FIELDS, (f'evt-{i:010}', ts, source, f'service-{group}', resource, signal, severity, change)))
