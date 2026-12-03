"""Stream a generated archive into indexed SQLite. Run while server is stopped."""
import argparse,csv,gzip,hashlib,json,sqlite3,time
from pathlib import Path
from engine import connect, normalize, FIELDS, SCHEMA

def load(archive, output):
    archive,output=Path(archive),Path(output)
    if output.exists(): raise ValueError('Database exists; use a new output path')
    manifest=json.loads(archive.with_suffix(archive.suffix+'.manifest.json').read_text())
    if manifest.get('schema') != SCHEMA:
        raise ValueError('Incompatible archive schema; regenerate with the current generator')
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=manifest['sha256']: raise ValueError('Archive hash mismatch')
    output.parent.mkdir(parents=True,exist_ok=True)
    temporary=output.with_suffix('.loading')
    if temporary.exists(): raise ValueError('Temporary database exists; use a new output path')
    start=time.monotonic();db=sqlite3.connect(temporary)
    try:
        db.execute('PRAGMA journal_mode=OFF');db.execute('PRAGMA synchronous=OFF')
        db.execute('CREATE TABLE events(id TEXT PRIMARY KEY, ts INTEGER NOT NULL, source TEXT, service TEXT, resource TEXT, signal TEXT, severity INTEGER, change_id TEXT, category TEXT, incident TEXT)')
        db.execute('CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT)')
        db.execute('INSERT INTO meta VALUES(?,?)',('schema',SCHEMA))
        total=0;batch=[]
        with gzip.open(archive,'rt',newline='') as stream:
            rows=csv.DictReader(stream)
            if tuple(rows.fieldnames)!=FIELDS: raise ValueError('Invalid CSV header')
            for row in rows:
                row['ts']=int(row['ts']);row['severity']=int(row['severity']);e=normalize(row)
                batch.append(tuple(e[k] for k in (*FIELDS,'category','incident')));total+=1
                if len(batch)==10000:
                    db.executemany('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)',batch);batch=[]
                if total%1000000==0: print(f'{total:,} validated rows loaded',flush=True)
                if total>manifest['rows'] or total>10000000: raise ValueError('Too many rows')
            if batch: db.executemany('INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?,?)',batch)
        if total!=manifest['rows']:raise ValueError('Row count mismatch')
        db.commit();db.close()
        db=connect(temporary)
        db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',('archive',json.dumps(manifest)))
        db.commit();db.execute('PRAGMA wal_checkpoint(TRUNCATE)');db.close();temporary.replace(output)
        return {'rows':total,'seconds':round(time.monotonic()-start,2),'databaseBytes':output.stat().st_size}
    except BaseException:
        db.close()
        for suffix in ('','-wal','-shm'):
            p=Path(str(temporary)+suffix)
            if p.exists():p.unlink()
        raise

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive');p.add_argument('--out',default='.artifacts/events.db');a=p.parse_args();print(json.dumps(load(a.archive,a.out),indent=2))
