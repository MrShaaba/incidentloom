import csv,gzip,json,tempfile,unittest,sqlite3,threading
from urllib.request import urlopen
from pathlib import Path
from engine import *
from generate import generate
from load import load

class Rules(unittest.TestCase):
    def setUp(self):self.db=connect(':memory:')
    def tearDown(self):self.db.close()
    def event(self,**kw):
        e=synthetic_event(4);e.update(kw)
        if 'signal' in kw and 'source' not in kw:
            e['source']=next(source for source,signal in SOURCE_SIGNALS.items() if signal==e['signal'])
        return e
    def test_duplicate_and_conflict(self):
        e=self.event();self.assertTrue(insert(self.db,e)[0]);self.assertFalse(insert(self.db,e)[0])
        with self.assertRaises(ValueError):insert(self.db,self.event(severity=1))
    def test_candidate_must_precede_and_be_upstream(self):
        e=self.event(ts=BASE+100,resource='api-2',service='service-2')
        for id,ts,resource in [('valid',BASE+20,'db-2'),('future',BASE+101,'db-2'),('unrelated',BASE+10,'worker-2')]:
            insert(self.db,self.event(id=id,ts=ts,resource=resource,service='service-2',signal='deployment',change_id='CHG-X'))
        _,normalized=insert(self.db,e);result=analyze(self.db,normalized)
        self.assertEqual([x['id'] for x in result['candidates']],['valid']);self.assertEqual(result['affected'],['api-2','db-2','worker-2'])
    def test_unknown_is_not_rca(self):
        _,e=insert(self.db,self.event());self.assertEqual(analyze(self.db,e)['status'],'unknown')
    def test_response_is_category_specific_and_never_executed(self):
        for signal,category in CATEGORIES.items():
            e=normalize(self.event(signal=signal));r=analyze(self.db,e)
            self.assertEqual(r['responsePlan'],RESPONSES[category]);self.assertIn('no tool execution',r['responseMode'])
    def test_cycle_terminates_and_transitive_impact(self):
        graph={'edges':[['a','b'],['b','a'],['c','b']]}
        self.assertEqual(impacted('a',graph),['a','b','c']);self.assertEqual(ancestors('a',graph),{'a':0,'b':1})
    def test_incident_stable_late_arrival_and_categories(self):
        a=normalize(self.event(ts=BASE+30));b=normalize(self.event(id='late',ts=BASE+1))
        self.assertEqual(a['incident'],b['incident']);self.assertNotEqual(a['incident'],normalize(self.event(signal='capacity'))['incident'])
    def test_validation(self):
        for change in ({'severity':0},{'ts':True},{'resource':'unknown'},{'source':'live'},{'service':'service-7'}):
            with self.assertRaises(ValueError):normalize(self.event(**change))
        with self.assertRaisesRegex(ValueError,'does not match'):
            normalize(self.event(source='Deployment Log',signal='latency'))
    def test_deployment_is_context_not_a_health_incident(self):
        _,earlier=insert(self.db,self.event(id='release-1',signal='deployment',ts=BASE))
        _,later=insert(self.db,self.event(id='release-2',signal='deployment',ts=BASE+10))
        result=analyze(self.db,later)
        self.assertEqual(result['status'],'unknown');self.assertEqual(result['candidates'],[])
        health=self.event(id='probe',signal='unavailable',ts=BASE+20)
        result=analyze(self.db,normalize(health))
        self.assertEqual(result['status'],'correlated')
        self.assertEqual([e['id'] for e in result['candidates']],['release-2','release-1'])
    def test_incompatible_database_is_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'previous.db'
            db=sqlite3.connect(path);db.execute('CREATE TABLE events(id TEXT)')
            db.execute("INSERT INTO events VALUES('previous-record')");db.commit();db.close()
            before=path.read_bytes()
            with self.assertRaisesRegex(ValueError,'Incompatible event database'):connect(path)
            self.assertEqual(path.read_bytes(),before)
    def test_versioned_database_reopens_without_losing_events(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'current.db'
            db=connect(path);insert(db,self.event());db.commit();db.close()
            db=connect(path)
            self.assertEqual(db.execute('SELECT count(*) FROM events').fetchone()[0],1)
            self.assertEqual(db.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0],SCHEMA)
            db.close()
    def test_incompatible_archive_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'events.gz';generate(path,64)
            manifest=path.with_suffix('.gz.manifest.json');data=json.loads(manifest.read_text())
            data['schema']='obsolete-format';manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'Incompatible archive'):load(path,Path(d)/'out.db')
            self.assertFalse((Path(d)/'out.db').exists());self.assertFalse((Path(d)/'out.loading').exists())
    def test_http_sources_and_deployment_filter(self):
        from server import Handler,ThreadingHTTPServer
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'events.db'
            db=connect(path)
            for i in range(256):insert(db,synthetic_event(i))
            expected=db.execute("SELECT count(DISTINCT incident) FROM events WHERE category!='change'").fetchone()[0]
            db.commit();db.close()
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.database=path
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            def get(route):
                with urlopen(f'http://127.0.0.1:{server.server_port}'+route) as response:return json.load(response)
            try:
                overview=get('/api/overview');self.assertEqual(overview['recentIncidents'],expected)
                self.assertEqual(set(overview['sources']),set(SOURCES))
                self.assertTrue(all(count>0 for count in overview['sources'].values()))
                self.assertEqual(get('/api/events?source=Deployment%20Log'),[])
                releases=get('/api/events?source=Deployment%20Log&noise=1');self.assertTrue(releases)
                self.assertTrue(all(e['signal']=='deployment' for e in releases))
                report=get('/api/incident?event='+releases[0]['id'])
                self.assertEqual(report['status'],'unknown');self.assertEqual(report['candidates'],[])
                for source,signal in SOURCE_SIGNALS.items():
                    if signal=='deployment':continue
                    events=get('/api/events?source='+source.replace(' ','%20'))
                    self.assertTrue(events);self.assertTrue(all(e['signal']==signal for e in events))
            finally:server.shutdown();server.server_close();thread.join()
    def test_reproducible_archive_and_verified_stream_import(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.gz';b=Path(d)/'b.gz'
            m=generate(a,500);n=generate(b,500);self.assertEqual(m['sha256'],n['sha256'])
            report=load(a,Path(d)/'out.db');self.assertEqual(report['rows'],500)
            with gzip.open(a,'rt') as f:self.assertEqual(sum(1 for _ in csv.DictReader(f)),500)
            a.write_bytes(a.read_bytes()+b'x')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):load(a,Path(d)/'bad.db')

if __name__=='__main__':unittest.main()
