import argparse,json,sqlite3
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlparse,parse_qs
from engine import connect,insert,synthetic_event,analyze,topology,SOURCES

ROOT=Path(__file__).resolve().parent

class Handler(BaseHTTPRequestHandler):
    def reply(self,value,status=200,kind='application/json'):
        data=json.dumps(value).encode() if kind=='application/json' else value
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)));self.send_header('X-Content-Type-Options','nosniff');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
    def do_GET(self):
        url=urlparse(self.path);q=parse_qs(url.query)
        try:
            with connect(self.server.database) as db:
                if url.path=='/api/overview':
                    recent=[dict(r) for r in db.execute('SELECT * FROM events ORDER BY ts DESC LIMIT 2000')]
                    count=db.execute('SELECT count(*) FROM events').fetchone()[0]
                    self.reply({'total':count,'recentWindow':len(recent),'recentIncidents':len({e['incident'] for e in recent if e['category'] not in ('change','posture')}),'sources':{s:sum(e['source']==s for e in recent) for s in SOURCES},'topology':topology()});return
                if url.path=='/api/events':
                    source=q.get('source',[''])[0];conditions=[];args=[]
                    if source:
                        if source not in SOURCES:raise ValueError('Unknown source')
                        conditions.append('source=?');args.append(source)
                    if q.get('noise',['0'])[0]!='1':conditions.append("category NOT IN ('change','posture')")
                    where=' WHERE '+' AND '.join(conditions) if conditions else ''
                    self.reply([dict(r) for r in db.execute('SELECT * FROM events'+where+' ORDER BY ts DESC,id LIMIT 120',args)]);return
                if url.path=='/api/incident':
                    row=db.execute('SELECT * FROM events WHERE id=?',(q.get('event',[''])[0],)).fetchone()
                    if row is None:self.reply({'error':'Event not found'},404);return
                    result=analyze(db,row)
                    result['related']=[dict(r) for r in db.execute('SELECT * FROM events WHERE incident=? ORDER BY ts LIMIT 100',(row['incident'],))]
                    self.reply(result);return
            files={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if url.path in files:
                kind={'/':'text/html; charset=utf-8','/app.js':'text/javascript','/style.css':'text/css'}[url.path]
                self.reply((ROOT/'web'/files[url.path]).read_bytes(),kind=kind)
            else:self.reply({'error':'Not found'},404)
        except (ValueError,sqlite3.Error) as e:self.reply({'error':str(e)},400)
    def do_POST(self):
        if self.path!='/api/alerts':self.reply({'error':'Not found'},404);return
        # Browser-origin writes are same-origin; no credential or external-system write path.
        origin=self.headers.get('Origin')
        if origin and origin not in (f'http://localhost:{self.server.server_port}',f'http://127.0.0.1:{self.server.server_port}'):
            self.reply({'error':'Origin rejected'},403);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 1<=length<=16384:raise ValueError('Body must be 1–16384 bytes')
            data=json.loads(self.rfile.read(length))
            with connect(self.server.database) as db:
                created,event=insert(db,data);db.commit()
                result=analyze(db,event);result['created']=created
            self.reply(result,201 if created else 200)
        except (ValueError,sqlite3.Error) as e:self.reply({'error':str(e)},400)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=4330);p.add_argument('--db',default=str(ROOT/'.artifacts/demo.db'));a=p.parse_args()
    path=Path(a.db);path.parent.mkdir(parents=True,exist_ok=True)
    with connect(path) as db:
        if not db.execute('SELECT 1 FROM events LIMIT 1').fetchone():
            for i in range(4096):insert(db,synthetic_event(i))
            db.commit()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler);server.database=path
    print(f'IncidentLoom http://localhost:{a.port} database={path}',flush=True);server.serve_forever()
