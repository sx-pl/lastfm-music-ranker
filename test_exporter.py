import csv, math, sqlite3, tempfile, time, unittest, threading
from pathlib import Path
from collections import Counter
import exporter as e
from contextlib import closing

class FastStop(threading.Event):
    def wait(self, timeout=None): return self.is_set()

class FakeAPI:
    def __init__(self, rows, inclusive=False): self.rows=rows; self.inclusive=inclusive; self.calls=[]; self.mutate=None
    def __call__(self,user,key,page,cutoff,stop,log,start=None):
        self.calls.append((start,cutoff,page))
        if self.mutate: self.mutate(self,start,cutoff,page)
        rows=sorted((r for r in self.rows if ((start is None) or (r[3]>=start if self.inclusive else r[3]>start)) and (r[3]<=cutoff if self.inclusive else r[3]<cutoff)),key=lambda r:r[3],reverse=True)
        total=len(rows); records=[{'artist':{'#text':a},'album':{'#text':b},'name':c,'date':{'uts':str(d)}} for a,b,c,d in rows[(page-1)*e.LIMIT:page*e.LIMIT]]
        if page==1: records.insert(0,{'@attr':{'nowplaying':'true'}})
        return {'@attr':{'total':str(total),'totalPages':str(math.ceil(total/e.LIMIT)),'page':str(page)},'track':records}

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.db=Path(self.temp.name)/'history.sqlite3'; self.stop=FastStop(); self.messages=[]; self.old=(e.MAX_PART,e.LIMIT,e.PACE); e.MAX_PART=7; e.LIMIT=3; e.PACE=0
        self.cutoff=int(time.time())-2; midpoint=self.cutoff//2
        self.rows=[('A','Album','Song',midpoint-20+i*3) for i in range(14)] + [('A','Album','Song',midpoint)]*2 + [('B','','Different',self.cutoff-10)]
    def tearDown(self): e.MAX_PART,e.LIMIT,e.PACE=self.old; self.temp.cleanup()
    def go(self,api,progress=lambda *a:None,refresh=False): return e.history_db(self.db,'demo_user','fake',self.stop,progress,self.messages.append,fetch=api,refresh=refresh)
    def verify(self,expected):
        target=self.db.with_suffix('.csv'); e.export_csv(self.db,target,self.stop)
        with target.open(encoding='utf-8-sig',newline='') as fh: rows=[(r['artist'],r['album'],r['track'],int(r['date'])) for r in csv.DictReader(fh)]
        self.assertEqual(Counter(rows),Counter(expected))
    def test_strict_boundaries_and_duplicates(self):
        api=FakeAPI(self.rows); self.assertEqual(self.go(api),len(self.rows)); self.verify(self.rows)
    def test_inclusive_boundaries(self):
        api=FakeAPI(self.rows,True); self.assertEqual(self.go(api),len(self.rows)); self.verify(self.rows)
    def test_pause_resume(self):
        api=FakeAPI(self.rows)
        def pause(p,t,n,expected):
            if n>0: self.stop.set()
        with self.assertRaises(e.Paused): self.go(api,pause)
        with closing(sqlite3.connect(self.db)) as db: self.assertGreater(db.execute('SELECT COUNT(*) FROM events').fetchone()[0],0)
        self.stop.clear(); self.assertEqual(self.go(api),len(self.rows)); self.verify(self.rows)
    def test_change_mid_page(self):
        api=FakeAPI(self.rows.copy())
        def mutate(api,start,cutoff,page):
            if page==2:
                api.rows.append(('New','Album','Late',cutoff-1)); api.mutate=None
        api.mutate=mutate
        self.assertEqual(self.go(api),len(api.rows)); self.verify(api.rows); self.assertTrue(any('Attempt' in s for s in self.messages))
    def test_changed_completed_part(self):
        api=FakeAPI(self.rows.copy()); changed=[False]
        def mutate(p,t,n,expected):
            if n>=len(self.rows) and not changed[0]:
                api.rows.append(('Late','','Old',self.rows[0][3])); changed[0]=True
        self.assertEqual(self.go(api,mutate),len(api.rows)); self.verify(api.rows); self.assertTrue(any('Changed ranges' in s for s in self.messages))
    def test_refresh(self):
        api=FakeAPI(self.rows.copy()); self.go(api); api.rows.append(('A','Album','Late',self.rows[0][3])); self.assertEqual(self.go(api,refresh=True),len(api.rows)); self.verify(api.rows)
    def test_empty(self):
        self.assertEqual(self.go(FakeAPI([])),0); self.verify([])

if __name__=='__main__': unittest.main(verbosity=2)
