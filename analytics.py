"""Read-only v1.2 database analytics, ranking scores, and optional catalog cache."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import sqlite3, json, time, unicodedata, math
from contextlib import closing
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from exporter import check, API

TARGETS=(50,200,500)

def norm(s): return unicodedata.normalize('NFC',str(s)).strip().casefold()
def parse_date(s):
    try: return int(s)
    except (ValueError,TypeError):
        try:
            d=datetime.fromisoformat(str(s).replace('Z','+00:00'))
        except ValueError:
            try: d=datetime.strptime(str(s),'%d %b %Y, %H:%M')
            except ValueError: raise ValueError(f'Unrecognized CSV date: {s!r}') from None
        return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())

def db_rows(path,user=None):
    path=Path(path).resolve()
    if not path.is_file(): raise ValueError('SQLite database not found. Select an existing v1.2-compatible file.')
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try:
        db.execute('BEGIN')
        meta=dict(db.execute('SELECT k,v FROM meta'))
        if meta.get('schema')!='2': raise ValueError('A v1.2-compatible database is required.')
        if user and meta.get('user')!=user.casefold(): raise ValueError('Database belongs to another profile: '+str(meta.get('user')))
        if meta.get('complete')!='1': raise ValueError('Database is incomplete. Resume the download in Library first.')
        n,=db.execute('SELECT COUNT(*) FROM events').fetchone()
        if n!=int(meta['expected']): raise ValueError('Stored play count does not match the metadata.')
        yield from db.execute('SELECT artist,album,track,date FROM events')
    finally: db.close()

class Period:
    def __init__(self):
        self.artists=Counter(); self.albums=Counter(); self.tracks=Counter(); self.track_albums=defaultdict(Counter); self.album_tracks=defaultdict(set); self.months=Counter(); self.days=Counter(); self.total=0; self.missing=0
    def add(self,a,b,t,day):
        self.total+=1; self.artists[a]+=1; self.tracks[a,t]+=1; self.months[day[:7]]+=1; self.days[day]+=1
        if b:
            self.albums[a,b]+=1; self.track_albums[a,t][b]+=1; self.album_tracks[a,b].add(t)
        else: self.missing+=1

class Library:
    def __init__(self,rows,stop=None):
        self.labels={}; self.periods={}; self.all=Period(); self.first={}; self.first_album={}; self.first_track={}
        def k(s):
            v=norm(s); self.labels.setdefault(v,str(s).strip()); return v
        for i,(artist,album,track,date) in enumerate(rows):
            if stop and i%1000==0: check(stop)
            a,b,t=k(artist),k(album),k(track)
            if not a or not t: raise ValueError('Missing artist or track.')
            # Dates in UTC, same timezone as v1.2 database.
            day=datetime.fromtimestamp(parse_date(date),timezone.utc).strftime('%Y-%m-%d'); y=int(day[:4]); p=self.periods.setdefault(y,Period()) if y not in self.periods else self.periods[y]
            self.all.add(a,b,t,day); p.add(a,b,t,day)
            self.first[a]=min(y,self.first.get(a,y)); self.first_track[a,t]=min(y,self.first_track.get((a,t),y))
            if b: self.first_album[a,b]=min(y,self.first_album.get((a,b),y))
        if not self.all.total: raise ValueError('No scrobbles found.')
    def label(self,k): return self.labels.get(k,k)
    def period(self,y=None): return self.all if y is None else self.periods[y]
    def ranks(self,y=None):
        p=self.period(y); label=self.label
        sort=lambda c: sorted(c.items(),key=lambda x:(-x[1],x[0]))
        a=[(label(a),n) for a,n in sort(p.artists)]
        b=[(label(a),label(b),n) for (a,b),n in sort(p.albums)]
        t=[(label(a),label(min(p.track_albums[a,t],key=lambda b:(-p.track_albums[a,t][b],b))) if p.track_albums[a,t] else '',label(t),n) for (a,t),n in sort(p.tracks)]
        return a,b,t
    def discoveries(self,y,kind=0):
        p=self.period(y); c,first=( (p.artists,self.first),(p.albums,self.first_album),(p.tracks,self.first_track) )[kind]
        return [(*(self.label(v) for v in (k if isinstance(k,tuple) else (k,))),n) for k,n in sorted(c.items(),key=lambda x:(-x[1],x[0])) if first[k]==y]
    def evolution(self):
        rows=[]; previous=None
        for y,p in sorted(self.periods.items()):
            old=set(previous.artists) if previous and prevyear==y-1 else None
            overlap=len(old & set(p.artists))/len(old | set(p.artists)) if old is not None else None
            new=sum(n for a,n in p.artists.items() if self.first[a]==y)
            top=sorted(p.artists.items(),key=lambda x:(-x[1],x[0]))[0]
            rows.append((y,p.total,len(p.artists),len(p.albums),len(p.tracks),sum(self.first[a]==y for a in p.artists),new/p.total,sum(sorted(p.artists.values(),reverse=True)[:10])/p.total,overlap,self.label(top[0]),top[1]))
            previous=p; prevyear=y
        return rows

def ratings(rows,target):
    """Ordinal tie-aware score, normalized over exported rows."""
    N=len(rows)
    if not N: return []
    counts=[r[-1] for r in rows]
    if counts[0]==counts[-1]: return [9.9]*N
    quota=min(target,max(1,N//4)); elite=max(1,(quota+1)//2)
    # Use the first rank of each tie group. Final tie group is always .1.
    result=[]; start=1
    last_start=next(i for i,n in enumerate(counts,1) if n==counts[-1])
    for i,n in enumerate(counts,1):
        if i==1 or n!=counts[i-2]: start=i
        if n==counts[-1]: value=.1
        elif start<=elite: value=9.9
        elif start<=quota: value=9.8
        else:
            x=(start-quota-1)/max(1,last_start-quota-1)
            value=max(.2,round(9.7-9.6*max(0,min(1,x))**1.5,1))
        result.append(value)
    return result

def cache_load(path):
    if not Path(path).exists(): return {}
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS catalog (artist TEXT,album TEXT,titles TEXT,PRIMARY KEY(artist,album))')
        return {(a,b):set(json.loads(t)) for a,b,t in db.execute('SELECT artist,album,titles FROM catalog')}

def fetch_catalog(lib,y,path,key,limit,stop,progress,log):
    p=lib.period(y); cache=cache_load(path); items=sorted(p.albums.items(),key=lambda x:(-x[1],x[0]))[:limit]; pending=[k for k,_ in items if k not in cache]
    for i,(a,b) in enumerate(pending,1):
        check(stop); params=dict(method='album.getInfo',artist=lib.label(a),album=lib.label(b),api_key=key,format='json',autocorrect=0)
        req=Request(API+'?'+urlencode(params),headers={'User-Agent':'LastfmMusicRanker/1.5'})
        try:
            with urlopen(req,timeout=25) as resp: data=json.load(resp)
        except HTTPError as e: raise RuntimeError(f'Last.fm HTTP {e.code}. Existing catalog has been retained.') from None
        if 'error' in data:
            if str(data['error']) not in ('6','7'): raise RuntimeError(f'Last.fm: error {data["error"]}. Existing catalog has been retained.')
            log(f'Catalog unavailable: {lib.label(b)}')
        else:
            album=data.get('album',{}); tracks=album.get('tracks',{}).get('track',[])
            if isinstance(tracks,dict): tracks=[tracks]
            titles={norm(t.get('name','')) for t in tracks if t.get('name')}
            if titles and norm(album.get('name',''))==b and norm(album.get('artist',''))==a:
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute('CREATE TABLE IF NOT EXISTS catalog (artist TEXT,album TEXT,titles TEXT,PRIMARY KEY(artist,album))')
                    db.execute('INSERT OR REPLACE INTO catalog VALUES (?,?,?)',(a,b,json.dumps(sorted(titles),ensure_ascii=False)))
                cache[a,b]=titles
            else: log(f'No matching tracklist: {lib.label(b)}')
        progress(i,len(pending)); stop.wait(.6)
    check(stop); return cache

def coverage(lib,y,cache,limit):
    p=lib.period(y); out=[]
    for (a,b),n in sorted(p.albums.items(),key=lambda x:(-x[1],x[0]))[:limit]:
        played=p.album_tracks[a,b]; known=cache.get((a,b)); matched=len(played & known) if known else None
        out.append((lib.label(a),lib.label(b),n,len(played),matched,len(known) if known else None,matched/len(known) if known else None,'Catalog available' if known else 'No catalog'))
    return sorted(out,key=lambda r:(r[6] is None,-(r[6] or 0),-r[2],r[0],r[1]))
