"""Generate portable, reproducible synthetic CSV; bounded memory even at 10M rows."""
import argparse, csv, gzip, hashlib, io, json, time
from pathlib import Path
from engine import FIELDS, synthetic_event

def generate(path, count, seed=42):
    start = time.monotonic()
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists(): raise ValueError('Output exists; choose a new path')
    with path.open('wb') as raw:
        with gzip.GzipFile(filename='', mode='wb', fileobj=raw, compresslevel=1, mtime=0) as gz:
            with io.TextIOWrapper(gz, encoding='utf-8', newline='') as text:
                writer = csv.writer(text, lineterminator='\n'); writer.writerow(FIELDS)
                for i in range(count): writer.writerow(synthetic_event(i, seed).values())
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    manifest = {'schema': 'incidentloom-events-v1', 'generator': 'generate.py + engine.py synthetic_event', 'seed': seed, 'rows': count, 'sha256': digest, 'bytes': path.stat().st_size, 'synthetic': True, 'containsPublicDataset': False, 'containsPII': False, 'generationSeconds': round(time.monotonic()-start, 3)}
    path.with_suffix(path.suffix+'.manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    return manifest

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('--rows', type=int, default=10000000);p.add_argument('--seed', type=int, default=42);p.add_argument('--out', default='.artifacts/events-10m.csv.gz');a=p.parse_args()
    if not 1<=a.rows<=10000000 or not 0<=a.seed<=1000000: p.error('Rows must be 1..10M and seed 0..1M')
    print(json.dumps(generate(a.out,a.rows,a.seed),indent=2))
