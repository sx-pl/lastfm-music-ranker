import unittest, tempfile, sqlite3, threading, zipfile, json
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from analytics import Library, ratings, db_rows, coverage, cache_load, fetch_catalog
from reports import workbook

def ts(y,m=1,d=1):return int(datetime(y,m,d,tzinfo=timezone.utc).timestamp())

def sample():return [('Artist A','Album A','Song A',ts(2023)),('Artist A','Album A','Song A',ts(2023)),('Artist B','Album B','Song B',ts(2024)),('Artist A','Album A','Song C',ts(2024)),('Artist A','','Song A',ts(2024)),('Artist C','Album C','Song Z',ts(2024))]

class Tests(unittest.TestCase):
    def test_scale_targets(self):
        for quota in (50,200,500):
            rows=[('x',n) for n in range(5000,0,-1)]; r=ratings(rows,quota)
            self.assertEqual(r.count(9.9),quota//2); self.assertEqual(r.count(9.8),quota//2); self.assertEqual(r[-1],.1); self.assertTrue(all(a>=b for a,b in zip(r,r[1:])))
    def test_ties(self):
        r=ratings([('x',n) for n in [10,10,5,4,4,1,1]],50); self.assertEqual(r[0],r[1]); self.assertEqual(r[3],r[4]); self.assertEqual(r[-2:],[.1,.1]); self.assertEqual(ratings([('x',1)]*3,50),[9.9]*3)
    def test_aggregation_and_discoveries(self):
        lib=Library(sample()); self.assertEqual(lib.all.total,6); self.assertEqual(lib.ranks()[0][0],('Artist A',4)); self.assertEqual(lib.ranks()[2][0],('Artist A','Album A','Song A',3)); self.assertEqual(lib.discoveries(2024),[('Artist B',1),('Artist C',1)]); self.assertEqual(lib.period(2024).missing,1); self.assertEqual(lib.evolution()[1][8],1/3)
    def test_coverage(self):
        lib=Library(sample()); c=coverage(lib,None,{('artist a','album a'):{'song a','song c','song d'}},100); self.assertEqual(c[0][4:7],(2,3,2/3)); self.assertIsNone(c[1][6]); self.assertEqual(coverage(lib,2023,{('artist a','album a'):{'song a','song c'}},100)[0][6],.5)
    def test_db_readonly(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'v12.sqlite3'; db=sqlite3.connect(path); db.execute('CREATE TABLE meta(k,v)'); db.executemany('INSERT INTO meta VALUES (?,?)',[('schema','2'),('user','demo_user'),('complete','1'),('expected','6')]); db.execute('CREATE TABLE events(artist,album,track,date)'); db.executemany('INSERT INTO events VALUES (?,?,?,?)',sample()); db.commit(); db.close(); original=path.read_bytes(); self.assertEqual(len(list(db_rows(path,'Demo_user'))),6); self.assertEqual(path.read_bytes(),original); self.assertRaises(ValueError,lambda:list(db_rows(path,'Other'))); self.assertRaises(ValueError,lambda:list(db_rows(path.parent/'missing.db'))); self.assertFalse((path.parent/'missing.db').exists())
    def test_incomplete_db(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'v12.sqlite3'; db=sqlite3.connect(path); db.execute('CREATE TABLE meta(k,v)'); db.executemany('INSERT INTO meta VALUES (?,?)',[('schema','2'),('user','demo_user'),('complete','0')]); db.commit(); db.close(); self.assertRaises(ValueError,lambda:list(db_rows(path,'demo_user')))
    def test_workbooks(self):
        with tempfile.TemporaryDirectory() as d:
            lib=Library(sample()); p=Path(d)/'test.xlsx'; workbook(p,lib,2024,5000,{},'rank');
            with zipfile.ZipFile(p) as z: self.assertEqual(z.testzip(),None); xml=z.read('xl/workbook.xml').decode(); self.assertIn('Artists',xml); self.assertIn('Albums',xml); self.assertIn('Tracks',xml); self.assertIn('9.9',z.read('xl/worksheets/sheet1.xml').decode())
            workbook(p,lib,None,5000,{},'report')
            with zipfile.ZipFile(p) as z: self.assertEqual(z.testzip(),None); xml=z.read('xl/workbook.xml').decode(); self.assertIn('Evolution',xml); self.assertIn('Wrapped',xml); self.assertIn('Album coverage',xml); self.assertIn('Discoveries tracks',xml)
    def test_catalog_cache(self):
        import io
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'catalog.db'; response={'album':{'artist':'Artist A','name':'Album A','tracks':{'track':[{'name':'Song A'},{'name':'Song C'}]}}}
            with patch('analytics.urlopen',return_value=io.BytesIO(json.dumps(response).encode())) as mock:
                c=fetch_catalog(Library(sample()),None,p,'fake',1,threading.Event(),lambda *a:None,lambda s:None); self.assertEqual(c[('artist a','album a')],{'song a','song c'}); self.assertEqual(cache_load(p),c)
                fetch_catalog(Library(sample()),None,p,'fake',1,threading.Event(),lambda *a:None,lambda s:None); self.assertEqual(mock.call_count,1)
if __name__=='__main__':unittest.main(verbosity=2)
