"""Last.fm Music Ranker v1.5 – desktop analytics studio."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import os, sys, json, re, threading, queue, subprocess, importlib, importlib.util, time
from exporter import history_db, export_csv, get_page, Paused, check
from analytics import Library, db_rows, ratings, TARGETS, cache_load, fetch_catalog, coverage
from reports import workbook

BASE=Path(__file__).resolve().parent
BG='#101014'; PANEL='#1c1c23'; SURFACE='#282830'; TEXT='#f5f2f4'; MUTED='#aaaab6'; RED='#d92345'; PINK='#ff7188'; LINE='#393943'; GREEN='#58d8a2'; FONT='Segoe UI'

class App:
    def __init__(self,root):
        self.root=root; root.title('Last.fm Music Ranker | Music Analytics 1.5'); root.geometry('1200x840'); root.minsize(960,740); root.configure(bg=BG)
        self.settings_path=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'.config')))/'LastfmMusicRanker'/'settings_v15.json'
        try: s=json.loads(self.settings_path.read_text(encoding='utf-8'))
        except (OSError,ValueError): s={}
        self.user=tk.StringVar(value=s.get('user','')); self.folder=tk.StringVar(value=s.get('folder',str(BASE/'Results'))); self.limit=tk.StringVar(value=str(s.get('limit',5000))); self.key=tk.StringVar(); self.dbpath=tk.StringVar(); self.year=tk.StringVar(value='All time'); self.kind=tk.StringVar(value='Artists'); self.search=tk.StringVar(); self.catalog_limit=tk.StringVar(value='100'); self.status=tk.StringVar(value='Load your listening history to get started.'); self.percent=tk.StringVar(value='0%'); self.events=queue.Queue(); self.stop=threading.Event(); self.busy=False; self.lib=None; self.cache={}; self.source=None; self.loaded_user=None; self.source_kind=None; self.page='Library'; self.operation=tk.StringVar(value='load'); self.album_filter=tk.StringVar(value='All albums'); self.album_detail=tk.StringVar(); self.buttons=[]; self.inputs=[]; self.nav={}; self.ranking_view=[]
        self.style(); self.build(); self.user.trace_add('write',lambda *_:self.target_changed(reset_db=True)); self.folder.trace_add('write',lambda *_:self.target_changed()); self.target_changed();
        if s.get('dbpath'): self.dbpath.set(s['dbpath'])
        self.root.after(80,self.poll); root.protocol('WM_DELETE_WINDOW',self.close)
    def style(self):
        s=ttk.Style(self.root); s.theme_use('clam'); s.configure('.',font=(FONT,10),background=BG,foreground=TEXT,fieldbackground=SURFACE,bordercolor=LINE,lightcolor=LINE,darkcolor=LINE,arrowcolor=TEXT); s.configure('TFrame',background=BG); s.configure('TLabel',background=BG,foreground=TEXT); s.configure('TEntry',padding=8,fieldbackground=SURFACE,foreground=TEXT,insertcolor=TEXT); s.configure('TCombobox',padding=7,fieldbackground=SURFACE,foreground=TEXT); s.map('TCombobox',fieldbackground=[('readonly',SURFACE)],foreground=[('readonly',TEXT)]); s.configure('TButton',padding=(13,9),background=SURFACE,foreground=TEXT,borderwidth=0,relief='flat'); s.map('TButton',background=[('active','#45454f'),('disabled',PANEL)],foreground=[('disabled','#656570')]); s.configure('Accent.TButton',background=RED,foreground='white',font=(FONT,10,'bold')); s.map('Accent.TButton',background=[('active','#eb3154'),('disabled','#502c38')]); s.configure('Nav.TButton',anchor='w',padding=(17,13),background=PANEL,foreground=MUTED); s.configure('Selected.Nav.TButton',anchor='w',padding=(17,13),background='#412631',foreground='#ff8198',font=(FONT,10,'bold')); s.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=31,borderwidth=0); s.configure('Vertical.TScrollbar',background=LINE,troughcolor=PANEL,arrowcolor=MUTED); s.configure('Horizontal.TScrollbar',background=LINE,troughcolor=PANEL,arrowcolor=MUTED); s.configure('Treeview.Heading',background=SURFACE,foreground=TEXT,font=(FONT,10,'bold'),padding=6); s.map('Treeview',background=[('selected','#663244')],foreground=[('selected','white')]); s.configure('Horizontal.TProgressbar',background=RED,troughcolor=SURFACE,borderwidth=0,thickness=7); self.root.option_add('*TCombobox*Listbox.background',SURFACE); self.root.option_add('*TCombobox*Listbox.foreground',TEXT)
        s.configure('Primary.Nav.TButton',anchor='w',padding=(14,13),background='#452534',foreground=PINK,font=(FONT,10,'bold'))
        s.map('Primary.Nav.TButton',background=[('active','#643047')]); s.configure('Primary.Selected.Nav.TButton',anchor='w',padding=(14,13),background=RED,foreground='white',font=(FONT,10,'bold')); s.map('Primary.Selected.Nav.TButton',background=[('active','#ef365a')])
        s.configure('Choice.TRadiobutton',padding=(9,7),background=SURFACE,foreground=TEXT,font=(FONT,10),indicatorcolor='#40343f'); s.map('Choice.TRadiobutton',background=[('selected','#593043'),('active','#39313e')],foreground=[('selected','#ffb7c5'),('disabled','#656570')],indicatorcolor=[('selected',PINK)])
        s.configure('Start.TButton',padding=(24,9),background=RED,foreground='white',font=(FONT,11,'bold')); s.map('Start.TButton',background=[('disabled','#502c38'),('active','#ec3c60')])
    def gradient(self,canvas,left,right,vertical=False):
        def draw(event=None):
            canvas.delete('gradient'); w=max(1,canvas.winfo_width()); h=max(1,canvas.winfo_height()); steps=min(96,h if vertical else w)
            a=tuple(int(left[i:i+2],16) for i in (1,3,5)); b=tuple(int(right[i:i+2],16) for i in (1,3,5))
            for i in range(steps):
                t=i/max(1,steps-1); c='#'+''.join(f'{round(x+(y-x)*t):02x}' for x,y in zip(a,b)); x0,x1=w*i//steps,w*(i+1)//steps; y0,y1=h*i//steps,h*(i+1)//steps
                canvas.create_rectangle(0,y0,w,y1,fill=c,outline='',tags='gradient') if vertical else canvas.create_rectangle(x0,0,x1,h,fill=c,outline='',tags='gradient')
            canvas.tag_lower('gradient')
        canvas.bind('<Configure>',draw,add='+'); return draw
    def backdrop(self,parent,left,right,vertical=False):
        c=tk.Canvas(parent,highlightthickness=0,bd=0); c.place(x=0,y=0,relwidth=1,relheight=1); self.gradient(c,left,right,vertical); return c
    def label(self,parent,text='',size=10,color=TEXT,bold=False,bg=None,**kw): return tk.Label(parent,text=text,font=(FONT,size,'bold' if bold else 'normal'),fg=color,bg=bg or parent.cget('bg'),**kw)
    def frame(self,parent,bg=BG,**kw): return tk.Frame(parent,bg=bg,**kw)
    def button(self,parent,text,command,accent=False,track=True,**kw):
        b=ttk.Button(parent,text=text,command=command,style='Accent.TButton' if accent else 'TButton',**kw)
        if track: self.buttons.append(b)
        return b
    def build(self):
        side=self.frame(self.root,PANEL,width=235); side.pack(side='left',fill='y'); side.pack_propagate(False); self.backdrop(side,'#30202b','#15151d',True)
        brand=tk.Canvas(side,height=112,highlightthickness=0,bd=0,bg='#30202b'); brand.pack(fill='x',padx=9,pady=(15,12)); self.gradient(brand,'#34202b','#2d2029',True); brand.create_text(11,18,anchor='nw',text='LastFM Music\nRanker',fill=PINK,font=(FONT,19,'bold')); brand.create_text(12,89,anchor='nw',text='Version 1.5',fill=MUTED,font=(FONT,10))
        b=ttk.Button(side,text='Library & export',style='Primary.Nav.TButton',command=lambda:self.show('Library')); b.pack(fill='x',padx=12,pady=(0,5)); self.nav['Library']=b
        self.label(side,'STEP 1  •  DATA SOURCE',8,MUTED,True,bg='#281e28').pack(anchor='w',padx=19,pady=(0,20))
        self.label(side,'RESULTS & ANALYTICS',9,MUTED,True,bg='#251d26').pack(anchor='w',padx=19,pady=(0,6))
        for name,caption in [('Dashboard','01   Overview'),('Rankings','02   Rankings'),('Evolution','03   Evolution'),('Discoveries','04   Discoveries'),('Albums','05   Albums'),('Wrapped','06   Wrapped')]:
            b=ttk.Button(side,text=caption,style='Nav.TButton',command=lambda n=name:self.show(n)); b.pack(fill='x',padx=12,pady=2); self.nav[name]=b
        self.label(side,'YOUR MUSIC ARCHIVE',8,MUTED,True,bg='#16151d',wraplength=180,justify='left').pack(side='bottom',anchor='w',padx=19,pady=24)
        main=self.frame(self.root); main.pack(side='left',fill='both',expand=True); self.backdrop(main,'#261923','#10141d',True)
        top=self.frame(main,'#231b26',height=74); top.pack(fill='x',padx=20,pady=(14,10)); top.pack_propagate(False); self.header_canvas=self.backdrop(top,'#452333','#22212e'); self.heading=self.header_canvas.create_text(17,37,text='Library & export',anchor='w',font=(FONT,23,'bold'),fill=TEXT); self.yearbox=ttk.Combobox(top,textvariable=self.year,values=['All time'],state='readonly',width=15); self.yearbox.pack(side='right',padx=(0,14)); self.yearbox.bind('<<ComboboxSelected>>',lambda _:self.show(self.page)); self.label(top,'Year',10,MUTED,True,bg='#27222e').pack(side='right',padx=9)
        self.content=self.frame(main); self.content.pack(fill='both',expand=True,padx=20,pady=(0,10))
        foot=self.frame(main,PANEL); foot.pack(fill='x',side='bottom',before=self.content); f=self.frame(foot,PANEL); f.pack(fill='x',padx=20,pady=(7,2)); self.label(f,size=9,color=MUTED,textvariable=self.status,wraplength=690,justify='left').pack(side='left'); self.label(f,size=9,color=PINK,textvariable=self.percent).pack(side='right'); self.cancel=self.button(f,'Stop',self.pause,track=False); self.cancel.pack(side='right',padx=8); self.cancel.configure(state='disabled'); self.bar=ttk.Progressbar(foot,maximum=100); self.bar.pack(fill='x',padx=20,pady=(0,7)); self.show('Library')
    def output(self):
        u=self.user.get().strip().casefold()
        if not re.fullmatch(r'[a-z0-9_-]+',u): raise ValueError('Enter a valid Last.fm username.')
        if re.fullmatch(r'con|prn|aux|nul|com[1-9]|lpt[1-9]',u): u='profile_'+u
        if not self.folder.get().strip(): raise ValueError('Choose an output folder.')
        return Path(self.folder.get()).expanduser()/u
    def target_changed(self,reset_db=False):
        try:
            out=self.output(); u=self.user.get().strip().casefold(); default=str(out/(u+'_history_v12.sqlite3'))
            if reset_db or not self.dbpath.get() or self.dbpath.get()==getattr(self,'default_db',None): self.dbpath.set(default)
            self.default_db=default
            if hasattr(self,'target'): self.target.set(str(out))
        except ValueError:
            self.dbpath.set('')
            if hasattr(self,'target'): self.target.set('—')
    def save(self):
        try: self.settings_path.parent.mkdir(parents=True,exist_ok=True); self.settings_path.write_text(json.dumps({'user':self.user.get().strip(),'folder':self.folder.get(),'limit':self.limit.get(),'dbpath':self.dbpath.get()},ensure_ascii=False),encoding='utf-8')
        except OSError: pass
    def choose_folder(self):
        p=filedialog.askdirectory(initialdir=self.folder.get() if Path(self.folder.get()).is_dir() else str(BASE))
        if p: self.folder.set(p)
    def choose_db(self):
        initial=Path(self.dbpath.get()).parent if self.dbpath.get() else BASE
        p=filedialog.askopenfilename(initialdir=str(initial if initial.is_dir() else BASE),filetypes=[('SQLite','*.sqlite3 *.sqlite *.db'),('All files','*.*')]);
        if p: self.dbpath.set(p)
    def open_folder(self):
        try:
            p=self.output(); p.mkdir(parents=True,exist_ok=True)
            if os.name=='nt': os.startfile(str(p))
            else: subprocess.Popen(['xdg-open',str(p)])
        except (OSError,ValueError) as e: messagebox.showerror('Folder',str(e))
    def selected_year(self): return None if self.year.get()=='All time' else int(self.year.get())
    def fmt(self,n): return f'{n:,}'.replace(',',' ')
    def show(self,page):
        self.page=page
        for name,b in self.nav.items(): b.configure(style=('Primary.Selected.Nav.TButton' if name==page else 'Primary.Nav.TButton') if name=='Library' else ('Selected.Nav.TButton' if name==page else 'Nav.TButton'))
        self.header_canvas.itemconfigure(self.heading,text={'Dashboard':'Library overview','Albums':'Album coverage','Evolution':'Listening evolution','Discoveries':'Music discoveries','Wrapped':'Your listening story','Library':'Library & export'}.get(page,page));
        for child in self.content.winfo_children(): child.destroy()
        self.buttons=[]; self.inputs=[]
        self.backdrop(self.content,'#17151e','#11141c',True)
        if page=='Library': self.library_view()
        elif self.lib is None:
            card=self.frame(self.content,PANEL); card.pack(fill='both',expand=True); self.label(card,'Your music, your statistics.',24,TEXT,True,wraplength=650).pack(pady=(90,10)); self.label(card,'Download history, import a CSV, or open a saved SQLite database.\nStart in Library & export.',12,MUTED,justify='center').pack(pady=8); self.button(card,'Open library',lambda:self.show('Library'),True,track=False).pack(pady=18)
        else: {'Dashboard':self.dashboard,'Rankings':self.rank_view,'Evolution':self.evolution_view,'Discoveries':self.discovery_view,'Albums':self.album_view,'Wrapped':self.wrapped}[page]()
        if self.busy:
            for b in self.buttons+self.inputs: b.configure(state='disabled')
    def card(self,parent,title,value,detail='',color=TEXT):
        f=self.frame(parent,PANEL); f.pack(side='left',fill='both',expand=True,padx=(0,9)); strip=tk.Canvas(f,width=1,height=4,highlightthickness=0,bd=0); strip.pack(fill='x'); self.gradient(strip,'#b73354','#393046'); self.label(f,title,9,MUTED,True).pack(anchor='w',padx=14,pady=(13,5)); self.label(f,value,24,color,True).pack(anchor='w',padx=14); self.label(f,detail,9,MUTED,wraplength=175,justify='left').pack(anchor='w',padx=14,pady=(4,13)); return f
    def chart(self,parent,items,title,height=190,unit='scrobbles',select_year=False):
        f=self.frame(parent,PANEL); f.pack(fill='both',expand=True,pady=(10,0)); self.label(f,title,11,TEXT,True).pack(anchor='w',padx=14,pady=(12,0)); c=tk.Canvas(f,bg=PANEL,height=height,highlightthickness=0); c.pack(fill='both',expand=True,padx=8,pady=5)
        def draw(event=None):
            c.delete('bars'); w=max(c.winfo_width(),100); h=max(c.winfo_height(),100); mx=max([v for _,v in items] or [1],default=1) or 1; n=max(1,len(items)); slot=(w-45)/n; base=h-30
            for i,(name,v) in enumerate(items):
                x=27+i*slot+slot*.16; bw=slot*.68; y=base-(base-26)*v/mx; tag=f'b{i}'; c.create_rectangle(x,y,x+bw,base,fill=RED if v==mx else '#8d344a',outline='',tags=(tag,'bars')); c.create_text(x+bw/2,base+12,text=name,fill=MUTED,font=(FONT,8),tags='bars');
                if n<=15: c.create_text(x+bw/2,max(12,y-10),text=self.fmt(v),fill=TEXT,font=(FONT,8),tags='bars')
                c.tag_bind(tag,'<Enter>',lambda e,nm=name,val=v:self.status.set(f'{nm}: {self.fmt(val)} {unit}')); c.tag_bind(tag,'<Leave>',lambda e:self.status.set('Your listening statistics.'))
                if select_year: c.tag_bind(tag,'<Button-1>',lambda e,nm=name:(self.year.set(nm),self.show(self.page)))
        self.gradient(c,'#24202d','#191923',True); c.bind('<Configure>',draw,add='+'); return f
    def table(self,parent,heads,rows,widths=None):
        f=self.frame(parent,PANEL); f.pack(fill='both',expand=True,pady=(10,0)); tree=ttk.Treeview(f,columns=list(range(len(heads))),show='headings',selectmode='browse',height=5); y=ttk.Scrollbar(f,orient='vertical',command=tree.yview); x=ttk.Scrollbar(f,orient='horizontal',command=tree.xview); tree.configure(yscrollcommand=y.set,xscrollcommand=x.set); y.pack(side='right',fill='y'); x.pack(side='bottom',fill='x'); tree.pack(fill='both',expand=True); tree.tag_configure('alt',background='#22222b')
        def sort(col,reverse):
            ids=tree.get_children(); key=lambda id: sort_value(tree.set(id,col)); pairs=sorted(ids,key=key,reverse=reverse)
            for i,id in enumerate(pairs): tree.move(id,'',i)
            tree.heading(col,command=lambda:sort(col,not reverse))
        def sort_value(s):
            try:return (0,float(s.split('/')[0].replace(' ','').replace(',','.').replace('%','')))
            except ValueError:return (1,s.casefold())
        for i,h in enumerate(heads): tree.heading(i,text=h,command=lambda col=i:sort(col,True)); tree.column(i,width=(widths[i] if widths else max(95,min(250,len(h)*10+20))),minwidth=55,stretch=True,anchor='w')
        for i,r in enumerate(rows): tree.insert('','end',values=['—' if v is None else v for v in r],tags=('alt',) if i%2 else ())
        return tree
    def dashboard(self):
        y=self.selected_year(); p=self.lib.period(y); r=self.frame(self.content); r.pack(fill='x'); self.card(r,'PLAYS',self.fmt(p.total),'Recorded scrobbles',PINK); self.card(r,'ARTISTS',self.fmt(len(p.artists)),'Unique artists'); self.card(r,'ALBUMS',self.fmt(len(p.albums)),'With album names'); self.card(r,'TRACKS',self.fmt(len(p.tracks)),'Unique tracks');
        items=[(str(yr),a.total) for yr,a in sorted(self.lib.periods.items())] if y is None else [(f'{i:02}',p.months.get(f'{y}-{i:02}',0)) for i in range(1,13)]; self.chart(self.content,items,'Plays by '+('year' if y is None else 'month'),170,select_year=y is None)
        self.label(self.content,'Most played artists',13,TEXT,True).pack(anchor='w',pady=(14,0)); rows=self.lib.ranks(y)[0][:10]; self.table(self.content,['#','Artist','Plays'],[(i,a,self.fmt(n)) for i,(a,n) in enumerate(rows,1)],[55,420,130])
    def ranking_controls(self,callback,search=True):
        bar=self.frame(self.content); bar.pack(fill='x'); combo=ttk.Combobox(bar,textvariable=self.kind,values=['Artists','Albums','Tracks'],state='readonly',width=14); combo.pack(side='left'); combo.bind('<<ComboboxSelected>>',lambda _:callback());
        if search:
            entry=ttk.Entry(bar,textvariable=self.search,width=22); entry.pack(side='left',padx=8); entry.bind('<Return>',lambda _:callback()); self.button(bar,'Filter',callback,track=False).pack(side='left')
        return bar
    def rank_view(self):
        bar=self.ranking_controls(lambda:self.show('Rankings')); self.button(bar,'Export Excel',lambda:self.start('rank'),True).pack(side='right'); k=['Artists','Albums','Tracks'].index(self.kind.get()); rows=self.lib.ranks(self.selected_year())[k][:self.get_limit()]; scores=ratings(rows,TARGETS[k]); q=self.search.get().strip().casefold(); h=[['#','Artist','Plays','Rating'],['#','Artist','Album','Plays','Rating'],['#','Artist','Album','Track','Plays','Rating']][k]; rr=[(i,*r[:-1],self.fmt(r[-1]),f'{s:.1f}') for i,(r,s) in enumerate(zip(rows,scores),1) if not q or q in ' '.join(map(str,r[:-1])).casefold()]; self.label(self.content,f'{len(rr):,} results • click headers to sort • Enter to filter',10,MUTED).pack(anchor='w',pady=(10,0)); self.table(self.content,h,rr,[52]+[220]*k+[200,115,75])
    def evolution_view(self):
        self.label(self.content,'Compare years: new artists, listening concentration and library similarity.',10,MUTED,wraplength=700,justify='left').pack(anchor='w'); ev=self.lib.evolution(); self.chart(self.content,[(str(r[0]),r[5]) for r in ev],'New artists by year',140,unit='new artists',select_year=True); self.table(self.content,['Year','Plays','Artists','New','Discovery share','TOP 10','Similarity','Artist of the year'],[(r[0],self.fmt(r[1]),r[2],r[5],f'{r[6]:.1%}',f'{r[7]:.1%}',None if r[8] is None else f'{r[8]:.1%}',r[9]) for r in ev],[65,110,85,80,110,95,115,180]); self.button(self.content,'Export analytics report',lambda:self.start('report'),True).pack(anchor='e',pady=8)
    def discovery_view(self):
        y=self.selected_year(); y=max(self.lib.periods) if y is None else y; self.ranking_controls(lambda:self.show('Discoveries')); k=['Artists','Albums','Tracks'].index(self.kind.get()); rr=self.lib.discoveries(y,k); q=self.search.get().strip().casefold(); rows=[(i,*r[:-1],self.fmt(r[-1])) for i,r in enumerate(rr[:self.get_limit()],1) if not q or q in ' '.join(map(str,r[:-1])).casefold()]; self.label(self.content,f'{y} • first recorded listen • {len(rr)} discoveries',11,MUTED).pack(anchor='w',pady=(12,0)); h=[['#','Artist','Plays'],['#','Artist','Album','Plays'],['#','Artist','Track','Plays']][k]; self.table(self.content,h,rows,[55,260,120] if k==0 else [55,200,300,120]); self.button(self.content,'Export discoveries for all years',lambda:self.start('report'),True).pack(anchor='e',pady=8)
    def album_view(self):
        rows=coverage(self.lib,self.selected_year(),self.cache,self.get_limit()); known=sum(r[6] is not None for r in rows); complete=sum(r[6]==1 for r in rows)
        intro=self.frame(self.content,PANEL); intro.pack(fill='x'); self.label(intro,'How much of each album have you heard?',15,TEXT,True).pack(anchor='w',padx=14,pady=(10,3)); self.label(intro,'Coverage compares unique tracks played with the full album tracklist. Example: 8 of 10 = 80%.',10,MUTED,wraplength=670,justify='left').pack(anchor='w',padx=14,pady=(0,4)); self.label(intro,'Without a catalog, coverage is unknown. Downloaded tracklists are cached for offline use.',9,MUTED,wraplength=670,justify='left').pack(anchor='w',padx=14,pady=(0,9))
        r=self.frame(self.content); r.pack(fill='x',pady=(9,0)); self.card(r,'RANKED ALBUMS',self.fmt(len(rows)),'Most played albums'); self.card(r,'CATALOGED',self.fmt(known),'With tracklists',PINK); self.card(r,'FULLY EXPLORED',self.fmt(complete),'100% matched',GREEN)
        b=self.frame(self.content,PANEL); b.pack(fill='x',pady=(9,0)); self.label(b,'Complete the catalog',11,TEXT,True).pack(anchor='w',padx=12,pady=(8,1)); self.label(b,'Download tracklists for your top albums (API required).',9,MUTED,wraplength=650,justify='left').pack(anchor='w',padx=12); controls=self.frame(b,PANEL); controls.pack(fill='x',padx=12,pady=(5,8)); self.label(controls,'TOP',9,MUTED,True).pack(side='left'); entry=ttk.Entry(controls,textvariable=self.catalog_limit,width=6); entry.pack(side='left',padx=6); self.inputs.append(entry); self.button(controls,'Fetch tracklists',lambda:self.start('catalog'),True).pack(side='left'); self.button(controls,'Export report',lambda:self.start('report')).pack(side='right')
        filters=self.frame(self.content); filters.pack(fill='x',pady=(8,0)); self.label(filters,'Results',12,TEXT,True).pack(side='left'); combo=ttk.Combobox(filters,textvariable=self.album_filter,values=['All albums','With catalog','No catalog','Complete (100%)'],state='readonly',width=21); combo.pack(side='right'); combo.bind('<<ComboboxSelected>>',lambda _:self.show('Albums')); selection=self.album_filter.get(); filtered=[r for r in rows if selection=='All albums' or (selection=='With catalog' and r[6] is not None) or (selection=='No catalog' and r[6] is None) or (selection=='Complete (100%)' and r[6]==1)]
        self.album_detail.set('Select an album to view details.'); detail=self.frame(self.content,PANEL); detail.pack(side='bottom',fill='x',pady=(7,0)); self.label(detail,size=9,color=MUTED,textvariable=self.album_detail,wraplength=700,justify='left').pack(anchor='w',padx=12,pady=8)
        tree=self.table(self.content,['Artist','Album','Plays','Heard / total','Coverage'],[(r[0],r[1],self.fmt(r[2]),f'{r[4]} / {r[5]}' if r[5] is not None else f'{r[3]} / ?',None if r[6] is None else f'{r[6]:.1%}') for r in filtered],[160,235,105,145,105]); mapping=dict(zip(tree.get_children(),filtered))
        def selected(_=None):
            ids=tree.selection()
            if not ids:return
            a,b,n,played,matched,total,ratio,status=mapping[ids[0]]
            self.album_detail.set(f'{a} — {b}  •  {played} unique tracks played. '+(f'{matched} of {total} catalog tracks; {max(0,played-matched)} unmatched (e.g. another edition).' if total is not None else 'Full tracklist unavailable; fetch the catalog to calculate coverage.'))
        tree.bind('<<TreeviewSelect>>',selected)
    def wrapped(self):
        y=self.selected_year(); y=max(self.lib.periods) if y is None else y; p=self.lib.period(y); rr=self.lib.ranks(y); banner=self.frame(self.content,'#581d31'); banner.pack(fill='x'); self.backdrop(banner,'#581d31','#27213e'); self.label(banner,f'{y}  /  REPLAY' + ('  •  latest recorded year' if self.selected_year() is None else ''),12,'#ffb2be',True).pack(anchor='w',padx=22,pady=(12,3)); self.label(banner,self.fmt(p.total),36,'white',True).pack(anchor='w',padx=22); self.label(banner,'plays in your listening history',12,'#ffb2be').pack(anchor='w',padx=22,pady=(0,12)); row=self.frame(self.content); row.pack(fill='x',pady=(10,0)); self.card(row,'ACTIVE DAYS',str(len(p.days)),'Days with scrobbles'); self.card(row,'DISCOVERIES',str(sum(self.lib.first[a]==y for a in p.artists)),'New artists',PINK); self.card(row,'ARTISTS',str(len(p.artists)),'Unique artists');
        for title,items in zip(('ARTIST OF THE YEAR','ALBUM OF THE YEAR','TRACK OF THE YEAR'),rr):
            f=self.frame(self.content,PANEL); f.pack(fill='x',pady=(8,0)); self.label(f,title,9,PINK,True).pack(anchor='w',padx=14,pady=(6,0)); v=items[0] if items else None; text=' — '.join(v[:-1] if title!='TRACK OF THE YEAR' else (v[0],v[2])) if v else '—'; self.label(f,text,15,TEXT,True,wraplength=680,justify='left').pack(anchor='w',padx=14,pady=(2,0)); self.label(f,self.fmt(v[-1])+' scrobbles' if v else 'No data',9,MUTED).pack(anchor='w',padx=14,pady=(1,6))
        self.button(self.content,'Export Wrapped & analytics',lambda:self.start('report',year_override=y),True).pack(anchor='e',pady=10)
    def library_view(self):
        p=self.frame(self.content,PANEL); p.pack(fill='x'); p.columnconfigure(1,weight=1); self.label(p,'01   PROFILE & DATA SOURCE',11,PINK,True).grid(row=0,column=0,columnspan=3,sticky='w',padx=15,pady=(10,5)); self.target=tk.StringVar(value=str(self.output()) if self.user.get() and re.fullmatch(r'[a-zA-Z0-9_-]+',self.user.get()) and self.folder.get() else '—')
        def entry(row,label,var,action=None,mask=None):
            self.label(p,label,10,MUTED).grid(row=row,column=0,sticky='w',padx=15,pady=2); e=ttk.Entry(p,textvariable=var,show=mask or ''); e.grid(row=row,column=1,sticky='ew',pady=2,padx=(0,6)); self.inputs.append(e);
            if action: self.button(p,action[0],action[1]).grid(row=row,column=2,padx=(0,15),pady=2,sticky='ew')
            return e
        entry(1,'Username',self.user); entry(2,'API key',self.key,mask='•'); entry(3,'Output folder',self.folder,('Choose',self.choose_folder)); entry(4,'SQLite database',self.dbpath,('Browse',self.choose_db)); entry(5,'Limit / category',self.limit); self.label(p,'Save to:',9,MUTED).grid(row=6,column=0,sticky='w',padx=15,pady=(4,12)); self.label(p,size=9,color=MUTED,textvariable=self.target,wraplength=560,justify='left').grid(row=6,column=1,columnspan=2,sticky='w',pady=(4,12))
        p2=self.frame(self.content,PANEL); p2.pack(fill='x',pady=(10,0)); self.label(p2,'02   HISTORY & REPORTS',11,PINK,True).pack(anchor='w',padx=15,pady=(10,4)); self.label(p2,('Loaded: '+Path(self.source).name) if self.lib is not None and self.source else 'Select an operation, then click Start.',9,MUTED,wraplength=650).pack(anchor='w',padx=15,pady=(0,4))
        operations=[('load','Load SQLite','Read saved history without downloading.'),('csv','Import CSV','Select a CSV history file and create rankings.'),('rank','Export rankings','Save Excel rankings for a selected year or all time.'),('report','Analytics report','Create an Excel report with analytics and Wrapped.'),('api','Download / resume','Download history via API or resume an interrupted operation.'),('refresh','Refresh','Refresh existing history via the API.')]
        choices=self.frame(p2,PANEL); choices.pack(fill='x',padx=15,pady=(3,0)); self.operation_help=tk.StringVar(); descriptions={k:d for k,_,d in operations}
        def update_choice(): self.operation_help.set(descriptions[self.operation.get()])
        for i,(mode,name,_) in enumerate(operations):
            choices.columnconfigure(i%3,weight=1,uniform='actions'); btn=ttk.Radiobutton(choices,text=name,value=mode,variable=self.operation,command=update_choice,style='Choice.TRadiobutton'); btn.grid(row=i//3,column=i%3,sticky='ew',padx=(0,6),pady=3); self.buttons.append(btn)
        update_choice(); self.label(p2,size=9,color=MUTED,textvariable=self.operation_help,wraplength=660,justify='left').pack(anchor='w',padx=15,pady=(4,0)); r=self.frame(p2,PANEL); r.pack(fill='x',padx=15,pady=(6,9)); start=ttk.Button(r,text='Start',style='Start.TButton',command=lambda:self.start(self.operation.get())); start.pack(side='left'); self.buttons.append(start); self.button(r,'Test API',lambda:self.start('test')).pack(side='right'); self.button(r,'Open folder',self.open_folder,track=False).pack(side='right',padx=7)
        self.label(self.content,'ACTIVITY LOG',10,MUTED,True).pack(anchor='w',pady=(14,4)); self.logbox=tk.Text(self.content,bg=PANEL,fg=MUTED,relief='flat',highlightthickness=0,font=(FONT,10),height=3,padx=10,pady=7,wrap='word'); self.logbox.pack(fill='both',expand=True); self.logbox.insert('end','\n'.join(getattr(self,'logs',[]))); self.logbox.configure(state='disabled')
    def get_limit(self):
        try:return max(1,min(5000,int(self.limit.get())))
        except ValueError:return 5000
    def pause(self): self.stop.set(); self.status.set('Stopping…'); self.cancel.configure(state='disabled')
    def close(self):
        if self.busy:
            if messagebox.askyesno('Stop operation?','Stop and close after saving the current batch?'): self.pause(); self.root.after(250,self.close_when_idle)
        else: self.save(); self.root.destroy()
    def close_when_idle(self):
        if self.busy: self.root.after(250,self.close_when_idle)
        else: self.save(); self.root.destroy()
    def emit(self,k,v): self.events.put((k,v))
    def start(self,mode,year_override=None):
        if self.busy:return
        try:
            out=self.output(); user=self.user.get().strip(); key=self.key.get().strip(); limit=int(self.limit.get()); assert 1<=limit<=5000
            if mode in ('api','refresh','test','catalog') and not re.fullmatch('[a-fA-F0-9]{32}',key): raise ValueError('Enter a valid 32-character API key.')
            if mode in ('rank','report','catalog') and self.lib is not None and self.loaded_user!=user.casefold(): raise ValueError('Profile changed. Load its history before exporting.')
            catalog_limit=int(self.catalog_limit.get()) if mode=='catalog' else 0
            if mode=='catalog' and not 1<=catalog_limit<=5000: raise ValueError('Album limit: 1–5000.')
            year=year_override if year_override is not None else self.selected_year(); src=Path(self.dbpath.get()) if self.dbpath.get() else None
            if mode=='csv':
                p=filedialog.askopenfilename(initialdir=str(BASE),filetypes=[('CSV history','*.csv')]);
                if not p:return
                src=Path(p)
            if mode in ('api','refresh') and src and src.is_file() and src.resolve()!=(out/(user.casefold()+'_history_v12.sqlite3')).resolve():
                if not messagebox.askyesno('Different database path', 'API download uses the database in the output folder, not the selected file. To refresh an existing database, select its original output folder. Continue?'): return
            chosen_lib=self.lib
            if mode in ('rank','report','catalog') and self.source_kind=='db' and self.source and src and src.resolve()!=Path(self.source).resolve():
                chosen_lib=None; year=None
            if mode in ('rank','report','catalog') and chosen_lib is None: year=None
            if mode in ('rank','report','api','refresh','csv'):
                fname=('Lastfm_analytics' if mode=='report' else 'Lastfm_ranking')+(f'_{year}' if year and mode in ('rank','report') else '')+'_v15.xlsx'
                dest=out/fname
                if dest.exists() and not messagebox.askyesno('Overwrite report?',str(dest)):return
            else: dest=None
        except (ValueError,AssertionError) as e: messagebox.showerror('Settings',str(e) or 'Limit: 1–5000.'); return
        if dest and any(importlib.util.find_spec(m) is None for m in ('requests','xlsxwriter')):
            if not messagebox.askyesno('Install dependencies?', 'Excel export needs the Python packages in requirements.txt. Install them now using pip? Internet access is required.'): return
        self.save(); self.busy=True; self.stop.clear(); self.bar['value']=0; self.percent.set('0%'); self.status.set('Starting…'); self.cancel.configure(state='normal');
        for b in self.buttons+self.inputs:b.configure(state='disabled')
        threading.Thread(target=self.work,args=(mode,user,key,out,limit,src,year,catalog_limit,dest,chosen_lib,self.source,self.source_kind),daemon=True).start()
    def deps(self):
        if any(importlib.util.find_spec(m) is None for m in ('requests','xlsxwriter')):
            self.emit('status','First run: installing dependencies…'); exe=Path(sys.executable); console=exe.with_name('python.exe') if exe.name.lower()=='pythonw.exe' else exe; console=console if console.exists() else exe
            res=subprocess.run([str(console),'-m','pip','install','-r',str(BASE/'requirements.txt')],capture_output=True,timeout=240,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if res.returncode:raise RuntimeError('Could not install dependencies. Check pip and your internet connection.')
            importlib.invalidate_caches()
    def work(self,mode,user,key,out,limit,src,year,catlimit,dest,lib,loaded_source,source_kind):
        log=lambda s:self.emit('log',s); progress=lambda p,t,n,e:self.emit('progress',(min(99,100*n/max(1,e)),f'Ranges {p}/{t} • {self.fmt(n)} scrobbles'))
        try:
            if mode=='test':
                b=get_page(user,key,1,int(time.time())-1,self.stop,log); self.emit('done',f'API connected • {b["@attr"]["total"]} scrobbles');return
            out.mkdir(parents=True,exist_ok=True); cachepath=out/'album_catalog_v13.sqlite3'
            if mode in ('api','refresh'):
                src=out/(user.casefold()+'_history_v12.sqlite3'); backup=out/(user.casefold()+'_scrobbles.csv'); history_db(src,user,key,self.stop,progress,log,refresh=mode=='refresh'); export_csv(src,backup,self.stop); lib=None; year=None
            if mode=='csv': self.deps(); from ranker import read_csv; rows=read_csv(src); lib=Library(rows,self.stop); year=None; loaded_source=str(src); source_kind='csv'
            elif mode in ('load','api','refresh') or lib is None:
                if not src: raise ValueError('Select a SQLite database.')
                self.emit('status','Reading SQLite and calculating statistics…'); lib=Library(db_rows(src,user),self.stop); loaded_source=str(src); source_kind='db'
            cache=cache_load(cachepath); check(self.stop)
            if mode=='catalog':
                cache=fetch_catalog(lib,year,cachepath,key,catlimit,self.stop,lambda i,t:self.emit('progress',(100*i/max(1,t),f'Album catalog {i}/{t}')),log)
            self.emit('library',(lib,cache,user.casefold(),loaded_source,source_kind))
            if dest:
                self.deps(); self.emit('status','Creating Excel report…'); check(self.stop); workbook(dest,lib,year if mode in ('rank','report') else None,limit,cache,'report' if mode=='report' else 'rank'); log('Saved '+str(dest))
            self.emit('done',f'Done • {self.fmt(lib.all.total)} scrobbles'+(f' • {dest.name}' if dest else ''))
        except Paused as e:self.emit('paused',str(e))
        except Exception as e:
            msg=str(e); self.emit('error',msg.replace(key,'[redacted]') if key else msg)
    def poll(self):
        try:
            while True:
                k,v=self.events.get_nowait()
                if k=='library':
                    self.lib,self.cache,self.loaded_user,self.source,self.source_kind=v;
                    if self.source_kind=='db' and self.source: self.dbpath.set(self.source)
                    years=['All time']+[str(y) for y in sorted(self.lib.periods,reverse=True)]; self.yearbox['values']=years
                    if self.year.get() not in years:self.year.set('All time')
                    self.show(self.page)
                elif k=='progress': n,msg=v; self.bar['value']=n; self.percent.set(f'{n:.0f}%'); self.status.set(msg)
                elif k in ('log','status'):
                    if not hasattr(self,'logs'):self.logs=[]
                    self.logs.append(v); self.logs=self.logs[-500:]; self.status.set(v)
                    if self.page=='Library' and hasattr(self,'logbox') and self.logbox.winfo_exists(): self.logbox.configure(state='normal'); self.logbox.insert('end',v+'\n'); self.logbox.see('end'); self.logbox.configure(state='disabled')
                else:
                    self.busy=False; self.cancel.configure(state='disabled'); self.status.set(v)
                    for b in self.buttons+self.inputs:b.configure(state='normal')
                    if k=='done':self.bar['value']=100; self.percent.set('100%')
                    if k=='error':messagebox.showerror('Error',v or 'Unknown error')
        except queue.Empty:pass
        self.root.after(80,self.poll)

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
