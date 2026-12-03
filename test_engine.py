import csv,gzip,json,tempfile,unittest
from pathlib import Path
from engine import *
from generate import generate
from load import load

class Rules(unittest.TestCase):
    def setUp(self):self.db=connect(':memory:')
    def tearDown(self):self.db.close()
    def event(self,**kw):
        e=synthetic_event(4);e.update(kw);return e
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
    def test_reproducible_archive_and_verified_stream_import(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.gz';b=Path(d)/'b.gz'
            m=generate(a,500);n=generate(b,500);self.assertEqual(m['sha256'],n['sha256'])
            report=load(a,Path(d)/'out.db');self.assertEqual(report['rows'],500)
            with gzip.open(a,'rt') as f:self.assertEqual(sum(1 for _ in csv.DictReader(f)),500)
            a.write_bytes(a.read_bytes()+b'x')
            with self.assertRaisesRegex(ValueError,'hash mismatch'):load(a,Path(d)/'bad.db')

if __name__=='__main__':unittest.main()
