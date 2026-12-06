"""Checkpointed Last.fm export, independent of GUI. No credentials stored."""
import csv
import json
import hashlib
import math
from datetime import datetime, timezone
import sqlite3
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

API = 'https://ws.audioscrobbler.com/2.0/'
LIMIT = 200

class Paused(Exception): pass

def check(stop):
    if stop.is_set(): raise Paused('Stopped. Saved date ranges can be resumed.')

def get_page(user, key, page, cutoff, stop, log, start=None):
    params = dict(method='user.getRecentTracks', user=user, api_key=key, format='json', limit=LIMIT, page=page, to=cutoff)
    if start is not None: params["from"] = start
    for attempt in range(5):
        check(stop)
        retry = None
        delay = 2
        try:
            request = Request(API+'?'+urlencode(params), headers={'User-Agent':'LastfmMusicRanker/1.5'})
            with urlopen(request, timeout=30) as resp:
                data = json.load(resp)
            if 'error' in data:
                code = str(data['error'])
                if code == '33': raise RuntimeError('Last.fm API error 33: the API key owner needs an active Last.fm Pro subscription for read access.')
                if code in ('8','11','16','29'): retry = f'API {code}'
                else: raise RuntimeError(f'Last.fm: error {code}. Check the API key, username and Pro access.')
            else: return data['recenttracks']
        except HTTPError as exc:
            if exc.code in (429, 500, 502, 503, 504):
                retry = f'HTTP {exc.code}'
                try: delay = max(2, int(exc.headers.get('Retry-After','0')))
                except ValueError: delay = 2
                if delay > 120: raise RuntimeError('API requires a longer cooldown. Resume later.') from None
            else: raise RuntimeError(f'Last.fm: HTTP {exc.code}. Check the key and access.') from None
        except (URLError, TimeoutError, OSError, ValueError, KeyError):
            retry = 'API connection or response problem'
        if retry:
            if attempt == 4: raise RuntimeError(f'{retry}: failed after 5 attempts. Resume later.')
            wait = max(delay, 2**(attempt+1))
            log(f'{retry}. Retrying in {wait} s.')
            if stop.wait(wait): check(stop)
    raise RuntimeError('Unexpected end of retries.')

def text_name(obj):
    return str(obj.get('#text') or obj.get('name') or '').strip() if isinstance(obj,dict) else str(obj or '').strip()

# Each interval is half-open [lo, hi). Query with a one-second margin,
# then filter locally, regardless of API inclusivity at either boundary.
MAX_PART = 2400
MAX_RETRIES = 3
PACE = .5
class Changed(Exception): pass

def interval_label(lo,hi):
    fmt=lambda t:datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%d')
    return f'{fmt(lo)} – {fmt(hi)} UTC'

def parse_page(block,page):
    try:
        attr=block['@attr']; total=int(attr['total']); pages=int(attr['totalPages'])
        if int(attr['page'])!=page or total<0 or (total and pages != math.ceil(total/LIMIT)):
            raise Changed('Inconsistent API pagination')
        raw=block.get('track',[])
        if isinstance(raw,dict): raw=[raw]
        rows=[]
        for t in raw:
            if str(t.get('@attr',{}).get('nowplaying','')).lower()=='true': continue
            a,b,c=text_name(t.get('artist')),text_name(t.get('album')),text_name(t.get('name'))
            date=int(t['date']['uts'])
            if not a or not c or date<0: raise Changed('Incomplete record')
            rows.append((a,b,c,date))
        if len(rows)>LIMIT: raise Changed('Too many records on page')
        return total,max(1,pages),rows
    except (KeyError,ValueError,TypeError) as e:
        raise Changed('Invalid API response') from e

def digest(rows):
    # Ignore harmless reordering of identical timestamps on a single page.
    return hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def history_db(path,user,key,stop,progress,log,fetch=get_page,refresh=False):
    db=sqlite3.connect(path,timeout=10)
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS parts (lo INTEGER, hi INTEGER, state INTEGER DEFAULT 0, raw_total INTEGER, signature TEXT, n INTEGER DEFAULT 0, PRIMARY KEY(lo,hi))')
        db.execute('CREATE TABLE IF NOT EXISTS events (lo INTEGER, hi INTEGER, idx INTEGER, artist TEXT, album TEXT, track TEXT, date INTEGER, PRIMARY KEY(lo,hi,idx), FOREIGN KEY(lo,hi) REFERENCES parts(lo,hi) ON DELETE CASCADE)')
        meta=dict(db.execute('SELECT k,v FROM meta'))
        def put(**items):
            db.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)',[(k,str(v)) for k,v in items.items()]); meta.update({k:str(v) for k,v in items.items()})
        if not meta:
            cutoff=max(1,int(time.time())-2)
            with db:
                put(user=user.casefold(),schema=2,cutoff=cutoff,complete=0,expected=0)
                db.execute('INSERT INTO parts(lo,hi) VALUES (0,?)',(cutoff,))
        if meta.get('schema')!='2' or meta.get('user')!=user.casefold(): raise ValueError('Database is incompatible with this profile or version.')
        if refresh and meta.get('complete')=='1':
            old=int(meta['cutoff']); new=max(old,int(time.time())-2)
            with db:
                if new>old: db.execute('INSERT INTO parts(lo,hi) VALUES (?,?)',(old,new))
                put(cutoff=new,complete=0)
            log('Updating: new scrobbles and verification of existing batches.')
        cutoff=int(meta['cutoff'])
        count=lambda:db.execute('SELECT COALESCE(SUM(n),0) FROM parts WHERE state=1').fetchone()[0]
        def notify():
            n=count(); done,allp=db.execute('SELECT COALESCE(SUM(state),0),COUNT(*) FROM parts').fetchone()
            progress(done,allp,n,max(n,int(meta['expected'])))
        if meta.get('complete')=='1':
            notify(); log('History complete. Using saved snapshot.'); return count()
        def request(lo,hi,page):
            check(stop)
            # All requests, including checks, respect the pace limit.
            if stop.wait(PACE): check(stop)
            return parse_page(fetch(user,key,page,hi,stop,log,start=max(0,lo-1) if lo else None),page)
        def split(lo,hi):
            mid=(lo+hi)//2
            if mid<=lo or mid>=hi: return False
            with db:
                db.execute('DELETE FROM parts WHERE lo=? AND hi=?',(lo,hi))
                db.executemany('INSERT INTO parts(lo,hi) VALUES (?,?)',[(lo,mid),(mid,hi)])
            return True
        def download(lo,hi):
            for attempt in range(MAX_RETRIES):
                check(stop)
                try:
                    total,pages,first=request(lo,hi,1)
                    if lo==0 and hi==cutoff:
                        with db: put(expected=total)
                    if total>MAX_PART and split(lo,hi): return
                    raw=list(first)
                    for p in range(2,pages+1):
                        t,ps,rows=request(lo,hi,p)
                        if (t,ps)!=(total,pages): raise Changed('Play count changed')
                        raw.extend(rows)
                    if len(raw)!=total: raise Changed(f'Row count: {len(raw)} / {total}')
                    if any(a[3]<b[3] for a,b in zip(raw,raw[1:])): raise Changed('Date order changed')
                    if any(r[3]<max(0,lo-1) or r[3]>hi for r in raw): raise Changed('API returned records outside the requested range')
                    t,ps,again=request(lo,hi,1)
                    if (t,ps)!=(total,pages) or digest(again)!=digest(first): raise Changed('Batch changed during download')
                    rows=[r for r in raw if lo<=r[3]<hi]
                    # No deduplication by artist/track/timestamp: genuine repeated plays are retained.
                    with db:
                        db.execute('DELETE FROM events WHERE lo=? AND hi=?',(lo,hi))
                        db.executemany('INSERT INTO events VALUES (?,?,?,?,?,?,?)',((lo,hi,i,*r) for i,r in enumerate(rows)))
                        db.execute('UPDATE parts SET state=1,raw_total=?,signature=?,n=? WHERE lo=? AND hi=?',(total,digest(first),len(rows),lo,hi))
                    log(f'Saved {len(rows):,} scrobbles | {interval_label(lo,hi)}'); notify(); return
                except Changed as exc:
                    log(f'{interval_label(lo,hi)}: {exc}. Attempt {attempt+1}/{MAX_RETRIES}.')
                    if stop.wait(1+attempt): check(stop)
            if split(lo,hi):
                log('Splitting an unstable batch into smaller ranges.'); return
            raise RuntimeError('API returned an inconsistent one-second range. Resume later; other data is saved.')
        log(f'Resuming export. Saved {count():,} scrobbles. Snapshot cutoff: {datetime.fromtimestamp(cutoff,timezone.utc):%Y-%m-%d %H:%M:%S} UTC.')
        notify()
        for cycle in range(4):
            while True:
                check(stop)
                part=db.execute('SELECT lo,hi FROM parts WHERE state=0 ORDER BY hi DESC LIMIT 1').fetchone()
                if part is None: break
                download(*part)
            parts=list(db.execute('SELECT lo,hi,raw_total,signature FROM parts ORDER BY lo'))
            log(f'Consistency check: {len(parts)} ranges (pass {cycle+1}/4).')
            invalid=[]
            for i,(lo,hi,raw_total,signature) in enumerate(parts,1):
                check(stop)
                try:
                    total,_,first=request(lo,hi,1)
                    if total!=raw_total or digest(first)!=signature: invalid.append((lo,hi))
                except Changed: invalid.append((lo,hi))
                if i%20==0 or i==len(parts): log(f'Verified {i}/{len(parts)} ranges.')
            if not invalid:
                n=count()
                with db: put(complete=1,expected=n)
                notify(); return n
            with db:
                for lo,hi in invalid:
                    db.execute('DELETE FROM events WHERE lo=? AND hi=?',(lo,hi))
                    db.execute('UPDATE parts SET state=0,raw_total=NULL,signature=NULL,n=0 WHERE lo=? AND hi=?',(lo,hi))
            log(f'Changed ranges: {len(invalid)}. Other batches remain saved.'); notify()
        raise RuntimeError('History is still changing. Resume in the same folder to retry only unverified batches.')
    finally: db.close()

def export_csv(dbpath,path,stop):
    tmp=path.with_suffix('.csv.part')
    db=sqlite3.connect(dbpath)
    try:
        meta=dict(db.execute('SELECT k,v FROM meta'))
        if meta.get('complete')!='1': raise ValueError('History is incomplete.')
        with tmp.open('w',encoding='utf-8-sig',newline='') as fh:
            w=csv.writer(fh); w.writerow(['artist','album','track','date'])
            for i,row in enumerate(db.execute('SELECT artist,album,track,date FROM events ORDER BY hi DESC,idx')):
                if i%1000==0: check(stop)
                w.writerow(row)
        check(stop); tmp.replace(path)
    finally: db.close()
