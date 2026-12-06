"""Excel reports generated locally. No network access."""
from pathlib import Path
from analytics import ratings, TARGETS, coverage

SPECS=[('Artists',['Artist']),('Albums',['Artist','Album']),('Tracks',['Artist','Album','Track'])]

def workbook(path,lib,year,limit,cache,report='rank'):
    import xlsxwriter
    path=Path(path); tmp=path.with_name(path.stem+'.tmp.xlsx')
    p=lib.period(year)
    with xlsxwriter.Workbook(str(tmp),{'strings_to_formulas':False,'strings_to_urls':False}) as wb:
        hdr=wb.add_format({'bold':True,'bg_color':'#B90020','font_color':'white','font_name':'Segoe UI'})
        num=wb.add_format({'num_format':'#,##0'}); rate=wb.add_format({'num_format':'0.0'}); pct=wb.add_format({'num_format':'0.0%'})
        def sheet(name,headers,rows,formats=None,widths=None):
            ws=wb.add_worksheet(name); ws.hide_gridlines(2); ws.freeze_panes(1,1); ws.set_row(0,25)
            formats=formats or {}; widths=widths or {}
            for i,h in enumerate(headers): ws.set_column(i,i,widths.get(i, max(14,min(42,len(h)+4))),formats.get(i))
            ws.write_row(0,0,headers,hdr)
            if rows:
                ws.add_table(0,0,len(rows),len(headers)-1,{'columns':[{'header':h,'header_format':hdr} for h in headers],'style':'Table Style Medium 3'})
                for i,row in enumerate(rows,1):
                    for j,v in enumerate(row):
                        if v is not None: ws.write(i,j,v,formats.get(j))
            return ws
        if report=='rank':
            for (name,fields),rows,target in zip(SPECS,lib.ranks(year),TARGETS):
                rows=rows[:limit]; scores=ratings(rows,target); n=len(fields)+1
                ws=sheet(name,['Rank',*fields,'Plays','Rating'],[(i,*r,s) for i,(r,s) in enumerate(zip(rows,scores),1)],{0:num,n:num,n+1:rate},{i:42 for i in range(1,n)})
                if rows: ws.conditional_format(1,n+1,len(rows),n+1,{'type':'3_color_scale','min_type':'num','min_value':.1,'min_color':'#F3CED0','mid_type':'num','mid_value':5,'mid_color':'#FFF3C4','max_type':'num','max_value':9.9,'max_color':'#9AD6AE'})
        else:
            evo=lib.evolution(); ws=sheet('Evolution',['Year','Plays','Artists','Albums','Tracks','New artists','Discovery share','Top 10 share','Year-over-year similarity','Artist of the year','Artist plays'],evo,{**{i:num for i in range(1,6)},6:pct,7:pct,8:pct,10:num},{9:40})
            chart=wb.add_chart({'type':'column'}); chart.add_series({'name':'Plays','categories':['Evolution',1,0,len(evo),0],'values':['Evolution',1,1,len(evo),1],'fill':{'color':'#C90024'}}); chart.set_title({'name':'Listening history by year'}); chart.set_legend({'none':True}); ws.insert_chart('M2',chart)
            yearly_ranks={y:lib.ranks(y) for y in lib.periods}
            for idx,(name,fields) in enumerate(SPECS):
                rows=[]; new=[]
                for y in sorted(lib.periods):
                    rr=yearly_ranks[y][idx][:limit]; sc=ratings(rr,TARGETS[idx]); rows.extend((y,i,*r,s) for i,(r,s) in enumerate(zip(rr,sc),1)); new.extend((y,i,*r) for i,r in enumerate(lib.discoveries(y,idx)[:limit],1))
                n=len(fields)+2; sheet(name+' by year',['Year','Rank',*fields,'Plays','Rating'],rows,{n:num,n+1:rate},{i:40 for i in range(2,n)})
                # Track discoveries do not assign an album, because track identity is artist+title.
                f=fields if idx!=2 else ['Artist','Track']; sheet('Discoveries '+name.lower(),['Year','Rank',*f,'Plays'],new,{len(f)+2:num},{i:40 for i in range(2,len(f)+2)})
            months=[(m,p.months.get(m,0)) for m in ([f'{year}-{i:02}' for i in range(1,13)] if year else sorted(p.months))]; sheet('Months',['Month (UTC)','Plays'],months,{1:num})
            sheet('Album coverage',['Artist','Album','Plays','Unique tracks','Matched tracks','Catalog tracks','Coverage','Status'],coverage(lib,year,cache,limit),{2:num,3:num,4:num,5:num,6:pct},{0:35,1:45,7:25})
            top=lib.ranks(year); summary=[('Period',str(year or 'All time')),('Plays',p.total),('Artists',len(p.artists)),('Albums',len(p.albums)),('Tracks',len(p.tracks)),('Active days',len(p.days)),('Missing album',p.missing),('Most active day',max(p.days,key=p.days.get)),('Most plays in a day',max(p.days.values())),('Top artist',top[0][0][0]),('Top album',' – '.join(top[1][0][:-1]) if top[1] else '—'),('Top track',top[2][0][0]+' – '+top[2][0][2])]; sheet('Wrapped',['Metric','Value'],summary,widths={0:36,1:65})
            sheet('Methodology',['Metric','Definition'],[('Time','UTC; listening dates, not release dates.'),('Discovery','First recorded play, not necessarily the first ever listen.'),('Similarity','Jaccard similarity of artist sets in consecutive years.'),('Coverage','Unique tracks matched to the Last.fm catalog / unique catalog tracks. Missing catalog = unknown coverage.'),('Ratings','Rank within the exported category and period. Ties share a score. Small groups have a smaller top tier.'),('Limit',str(limit))],widths={0:26,1:110})
    tmp.replace(path)
    return path
