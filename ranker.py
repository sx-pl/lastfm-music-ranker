"""Local Last.fm history exporter and ranker. Python 3.10+.
Inspired by Ben Foxall's lastfm-to-csv concept; independent implementation.
"""
import argparse
import csv
import getpass
import math
import os
import time
from collections import Counter, defaultdict
from pathlib import Path

import requests
import xlsxwriter

API = 'https://ws.audioscrobbler.com/2.0/'


def name(obj):
    if isinstance(obj, dict):
        return str(obj.get('#text') or obj.get('name') or '').strip()
    return str(obj or '').strip()


def api_history(user, key):
    # Freeze the upper date boundary to avoid pagination drift during listening.
    cutoff = int(time.time()) - 1
    page = 1
    with requests.Session() as session:
        session.headers['User-Agent'] = 'LastfmMusicRanker/1.5'
        while True:
            try:
                resp = session.get(API, params={'method': 'user.getRecentTracks', 'user': user,
                    'api_key': key, 'format': 'json', 'limit': 200, 'page': page, 'to': cutoff}, timeout=30)
            except requests.RequestException:
                raise RuntimeError('Cannot connect to the Last.fm API.') from None
            if resp.status_code == 429:
                raise RuntimeError('API rate limit (429). Try again later; no automatic retry.')
            try:
                payload = resp.json()
            except ValueError:
                raise RuntimeError(f'API returned an invalid response (HTTP {resp.status_code}).') from None
            if 'error' in payload:
                raise RuntimeError(f"Last.fm: error {payload['error']}. Check key and Pro access.")
            if not resp.ok or 'recenttracks' not in payload:
                raise RuntimeError(f'Unexpected API response (HTTP {resp.status_code}).')
            block = payload['recenttracks']
            total = int(block['@attr']['totalPages'])
            tracks = block.get('track', [])
            if isinstance(tracks, dict):
                tracks = [tracks]
            print(f'Downloading history: page {page}/{total}', flush=True)
            for track in tracks:
                if track.get('@attr', {}).get('nowplaying') == 'true':
                    continue
                artist, album, title = name(track.get('artist')), name(track.get('album')), name(track.get('name'))
                if not artist or not title:
                    raise RuntimeError('Incomplete API record; export stopped to avoid undercounting.')
                yield artist, album, title, str(track.get('date', {}).get('uts', ''))
            if page >= total:
                break
            if not tracks:
                raise RuntimeError('Empty page before end of history; export stopped.')
            page += 1
            time.sleep(0.5)


def read_csv(path):
    # Header-based exports, or Ben Foxall's conventional 4-column headerless CSV.
    aliases = {'artist': {'artist', 'artist_name', 'artistname', 'artysta', 'artist name'},
               'album': {'album', 'album_name', 'albumname', 'album name'},
               'track': {'track', 'track_name', 'trackname', 'track name', 'name', 'title', 'utwor', 'utwór'},
               'date': {'date', 'timestamp', 'uts_timestamp', 'datetime', 'played_at', 'time', 'data', 'scrobble_date'}}
    with open(path, encoding='utf-8-sig', newline='') as fh:
        sample = fh.read(8192); fh.seek(0)
        if not sample.strip():
            raise ValueError('Empty CSV.')
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
        except csv.Error:
            dialect = csv.excel
        reader = csv.reader(fh, dialect)
        first = next(reader)
        normalized = [x.strip().casefold() for x in first]
        idx = {kind: next((i for i, x in enumerate(normalized) if x in opts or (kind=='date' and x.startswith('date#'))), None) for kind, opts in aliases.items()}
        if idx['artist'] is not None and idx['track'] is not None:
            if any(x in {'playcount', 'plays', 'odtworzenia', 'count'} for x in normalized):
                raise ValueError('This is a ranking, not a history with one scrobble per row.')
        elif len(first) == 4 and idx['artist'] is None and idx['track'] is None:
            # Headerless order: artist, album, track, date.
            from itertools import chain
            idx = dict(artist=0, album=1, track=2, date=3)
            reader = chain([first], reader)
        else:
            raise ValueError('Unknown CSV format. Use artist, album, track, date columns.')
        for row in reader:
            if not row or not any(row):
                continue
            def field(k):
                i = idx[k]
                return row[i].strip() if i is not None and i < len(row) else ''
            artist, album, track, date = (field(k) for k in ('artist', 'album', 'track', 'date'))
            if not artist or not track:
                raise ValueError('Incomplete CSV record: missing artist or track.')
            yield artist, album, track, date


def aggregate(history):
    artists, albums, tracks = Counter(), Counter(), Counter()
    track_albums = defaultdict(Counter)
    labels = {}
    def key(s):
        k = s.casefold()
        labels.setdefault(k, s)
        return k
    total = missing = 0
    for artist, album, track, _ in history:
        a, t = key(artist), key(track)
        b = key(album) if album else None
        artists[(a,)] += 1
        tracks[(a, t)] += 1
        if b is not None:
            albums[(a, b)] += 1
            track_albums[(a, t)][b] += 1
        else:
            missing += 1
        total += 1
    def ranked(counter):
        return sorted(counter.items(), key=lambda item: (-item[1], item[0]))
    ar = [(labels[a], n) for (a,), n in ranked(artists)]
    al = [(labels[a], labels[b], n) for (a,b), n in ranked(albums)]
    tr = []
    for (a,t), n in ranked(tracks):
        candidates = track_albums[(a,t)]
        b = min(candidates, key=lambda x: (-candidates[x], x)) if candidates else None
        tr.append((labels[a], labels[b] if b else '', labels[t], n))
    return (ar, al, tr), total, missing


def score(n, lo, hi):
    if hi == lo:
        return 9.9  # All counts equal: identical top score.
    return round(0.1 + 9.8 * (math.log(n)-math.log(lo))/(math.log(hi)-math.log(lo)), 1)


def write_xlsx(path, categories, limit):
    specs = [('Artists', ['Artist'], [42]), ('Albums', ['Artist','Album'], [36,52]),
             ('Tracks', ['Artist','Album','Track'], [36,48,54])]
    with xlsxwriter.Workbook(str(path), {'strings_to_formulas': False, 'strings_to_urls': False}) as wb:
        num = wb.add_format({'num_format':'#,##0'})
        rating = wb.add_format({'num_format':'0.0'})
        header = wb.add_format({'bold': True, 'font_color': 'white', 'bg_color': '#254458'})
        from analytics import ratings, TARGETS
        for (sheetname, fields, widths), all_rows, target in zip(specs, categories, TARGETS):
            rows = all_rows[:limit]
            ws = wb.add_worksheet(sheetname)
            ws.freeze_panes(1,1)
            ws.set_column(0,0,10)
            for c,w in enumerate(widths,1): ws.set_column(c,c,w)
            countcol = len(fields)+1
            ws.set_column(countcol,countcol,15,num)
            ws.set_column(countcol+1,countcol+1,12,rating)
            headings = ['Rank', *fields, 'Plays', 'Rating']
            ws.write_row(0,0,headings,header)
            if not rows:
                continue
            scores = ratings(rows, target)
            from xlsxwriter.utility import xl_col_to_name
            letter = xl_col_to_name(countcol)
            rng = f'${letter}$2:${letter}${len(rows)+1}'
            ws.add_table(0,0,len(rows),len(headings)-1, {'columns':[{'header':h} for h in headings], 'style':'Table Style Medium 2'})
            for i, row in enumerate(rows,1):
                ws.write_number(i,0,i)
                for c,value in enumerate(row[:-1],1): ws.write_string(i,c,value)
                n = row[-1]
                ws.write_number(i,countcol,n,num)
                ws.write_number(i,countcol+1,scores[i-1],rating)
            ws.conditional_format(1,countcol+1,len(rows),countcol+1, {'type':'3_color_scale', 'min_type':'num','min_value':0.1,'min_color':'#F5C2C0','mid_type':'num','mid_value':5,'mid_color':'#FFF3C4','max_type':'num','max_value':9.9,'max_color':'#9AD6AE'})


def main():
    parser = argparse.ArgumentParser(description='Last.fm Music Ranker')
    src = parser.add_mutually_exclusive_group()
    src.add_argument('--api', action='store_true', help='Download history from the official API')
    src.add_argument('--csv', type=Path, help='Import history file')
    parser.add_argument('--user', help='Last.fm username (required for API downloads)')
    parser.add_argument('--limit', type=int, default=5000)
    parser.add_argument('--output', type=Path, default=Path('Lastfm_ranking.xlsx'))
    args = parser.parse_args()
    if not 1 <= args.limit <= 5000:
        parser.error('Limit must be between 1 and 5000.')
    if not args.api and args.csv is None:
        mode = input('1 — download history from Last.fm API (Pro)\n2 — import CSV\nChoose 1 or 2: ').strip()
        if mode == '1': args.api = True
        elif mode == '2': args.csv = Path(input('CSV path: ').strip().strip('"'))
        else: raise ValueError('Unknown option.')
    if args.api:
        if not args.user or not args.user.strip(): parser.error('--user is required for API downloads.')
        key = os.environ.get('LASTFM_API_KEY') or getpass.getpass('Last.fm API key: ').strip()
        if not key: raise ValueError('API key missing.')
        backup = args.output.with_suffix('.csv')
        partial = backup.with_suffix('.csv.part')
        if backup.exists(): raise ValueError(f'File {backup} already exists. Choose another --output name.')
        with partial.open('w', encoding='utf-8-sig', newline='') as fh:
            writer = csv.writer(fh); writer.writerow(['artist','album','track','date'])
            for row in api_history(args.user,key): writer.writerow(row)
        partial.replace(backup)
        print(f'History backup: {backup.resolve()}')
        history = read_csv(backup)
    else:
        history = read_csv(args.csv)
    cats, total, missing = aggregate(history)
    if not total: raise ValueError('No scrobbles in history.')
    if args.output.exists(): raise ValueError(f'File {args.output} already exists. Choose another --output name.')
    temp = args.output.with_suffix('.tmp.xlsx')
    write_xlsx(temp,cats,args.limit)
    temp.replace(args.output)
    print(f'Done: {args.output.resolve()}\nScrobbles: {total}; missing album: {missing}.')
    for label, rows in zip(['Artists','Albums','Tracks'],cats):
        print(f'{label}: {len(rows)} unique entries, exported {min(len(rows),args.limit)}.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print(f'ERROR: {exc}')
        raise SystemExit(1)
