"""Graphical front end for Chess Video Studio V3 (Windows, Python 3.11+)."""
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import date, datetime
from pathlib import Path
import webbrowser
import run_chess as core

BG = '#eef2f6'
NAVY = '#14263a'
GREEN = '#167c68'

class Studio:
    def __init__(self, root, auto=True):
        self.root = root
        self.api = core.ChessAPI()
        self.events = queue.Queue()
        self.busy = False
        self.games = []
        self.visible = {}
        self.history_paths = {}
        self.last_output = None
        root.title('ENNOUINI | Chess Video Studio')
        root.geometry('1180x820')
        root.minsize(940, 680)
        root.configure(bg=BG)
        root.protocol('WM_DELETE_WINDOW', self.close)
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=NAVY, font=('Segoe UI', 10))
        style.configure('TLabelframe', background=BG, padding=9)
        style.configure('TLabelframe.Label', background=BG, foreground=NAVY, font=('Segoe UI', 11, 'bold'))
        style.configure('TButton', font=('Segoe UI', 10), padding=(10, 7))
        style.configure('Accent.TButton', background=GREEN, foreground='white', font=('Segoe UI', 11, 'bold'))
        style.map('Accent.TButton', background=[('disabled','#a7b7b3'),('active','#126553')])
        style.configure('Treeview', rowheight=27, font=('Segoe UI', 10), background='white', fieldbackground='white')
        style.configure('Treeview.Heading', font=('Segoe UI', 10, 'bold'), background='#dce5ed')
        header = tk.Frame(root, bg=NAVY, padx=20, pady=13)
        header.pack(fill='x')
        tk.Label(header, text='CHESS VIDEO STUDIO  /  ENNOUINI', bg=NAVY, fg='white', font=('Segoe UI', 18, 'bold')).pack(anchor='w')
        tk.Label(header, text='1. Rechercher  →  2. Choisir  →  3. Analyser et générer  →  4. Regarder', bg=NAVY, fg='#b9cfdd', font=('Segoe UI', 11)).pack(anchor='w')
        body = ttk.Frame(root, padding=(15,10))
        body.pack(fill='both', expand=True)
        self.mode = tk.StringVar(value="Aujourd’hui")
        self.name = tk.StringVar()
        self.day = tk.StringVar(value=date.today().isoformat())
        self.month = tk.StringVar(value=date.today().strftime('%Y-%m'))
        self.result = tk.StringVar(value='Tous')
        search = ttk.LabelFrame(body, text='1  Recherche des parties')
        search.pack(fill='x', pady=(0,8))
        for i in range(5): search.columnconfigure(i, weight=1)
        ttk.Label(search, text='Type de recherche').grid(row=0,column=0,sticky='w')
        self.modebox = ttk.Combobox(search,textvariable=self.mode,values=("Aujourd’hui",'Nom adverse','Date exacte','Année et mois'),state='readonly',width=20)
        self.modebox.grid(row=1,column=0,sticky='ew',padx=(0,8)); self.modebox.bind('<<ComboboxSelected>>',self.mode_change)
        ttk.Label(search,text='Nom adverse').grid(row=0,column=1,sticky='w')
        self.namebox=ttk.Entry(search,textvariable=self.name,width=20); self.namebox.grid(row=1,column=1,sticky='ew',padx=(0,8))
        ttk.Label(search,text='Date (AAAA-MM-JJ)').grid(row=0,column=2,sticky='w')
        self.daybox=ttk.Entry(search,textvariable=self.day,width=15); self.daybox.grid(row=1,column=2,sticky='ew',padx=(0,8))
        ttk.Label(search,text='Mois (AAAA-MM)').grid(row=0,column=3,sticky='w')
        self.monthbox=ttk.Entry(search,textvariable=self.month,width=14); self.monthbox.grid(row=1,column=3,sticky='ew',padx=(0,8))
        self.searchbtn=ttk.Button(search,text='Rechercher',style='Accent.TButton',command=self.search); self.searchbtn.grid(row=1,column=4,sticky='ew')
        self.hint=tk.StringVar(); ttk.Label(search,textvariable=self.hint,wraplength=900).grid(row=2,column=0,columnspan=5,sticky='w',pady=(7,2))
        buttons=ttk.Frame(search); buttons.grid(row=3,column=0,columnspan=5,sticky='ew')
        self.todaybtn=ttk.Button(buttons,text="Parties d’aujourd’hui",command=self.today); self.todaybtn.pack(side='left')
        self.cachebtn=ttk.Button(buttons,text='Dernière recherche (hors ligne)',command=self.cached); self.cachebtn.pack(side='left',padx=8)
        ttk.Label(buttons,text='Résultat :').pack(side='left',padx=(12,4))
        self.filterbox=ttk.Combobox(buttons,textvariable=self.result,values=('Tous','Victoires','Défaites','Nulles'),state='readonly',width=13); self.filterbox.pack(side='left'); self.filterbox.bind('<<ComboboxSelected>>',lambda e:self.fill_games())
        self.tabs=ttk.Notebook(body); self.tabs.pack(fill='both',expand=True)
        games_tab=ttk.Frame(self.tabs,padding=7); hist_tab=ttk.Frame(self.tabs,padding=7)
        self.tabs.add(games_tab,text='2  Parties trouvées'); self.tabs.add(hist_tab,text='4  Historique des vidéos')
        self.count=tk.StringVar(value='Aucune recherche'); ttk.Label(games_tab,textvariable=self.count).pack(anchor='w',pady=(0,4))
        self.tree=self.table(games_tab, [('date','Date',95),('time','Heure',75),('opponent','Adversaire',205),('color','Couleur',80),('result','Résultat',90),('mode','Cadence',85),('status','Vidéo',100)])
        self.tree.bind('<<TreeviewSelect>>',self.selection); self.tree.bind('<Double-1>',lambda e:self.preview_game())
        self.selected_text=tk.StringVar(value='Sélectionne une ligne pour choisir la partie.')
        ttk.Label(games_tab,textvariable=self.selected_text).pack(anchor='w',pady=5)
        action=ttk.Frame(games_tab); action.pack(fill='x')
        self.generatebtn=ttk.Button(action,text='Analyser + générer MP4',style='Accent.TButton',command=self.generate,state='disabled'); self.generatebtn.pack(side='left')
        self.linkbtn=ttk.Button(action,text='Voir sur Chess.com',command=self.preview_game,state='disabled'); self.linkbtn.pack(side='left',padx=8)
        ttk.Label(hist_tab,text='Vidéos récentes, classées par date de génération.').pack(anchor='w')
        self.hist=self.table(hist_tab,[('export','Export',150),('opponent','Adversaire',170),('date','Date partie',95),('result','Résultat',80),('file','Fichier',340),('status','État',90)])
        hbuttons=ttk.Frame(hist_tab); hbuttons.pack(fill='x',pady=4)
        ttk.Button(hbuttons,text='Ouvrir la vidéo',command=self.open_history).pack(side='left')
        ttk.Button(hbuttons,text='Actualiser',command=self.fill_history).pack(side='left',padx=7)
        self.hist.bind('<Double-1>',lambda e:self.open_history())
        progress=ttk.LabelFrame(body,text='3  Analyse Stockfish et export vidéo'); progress.pack(fill='x',pady=(8,0))
        self.status=tk.StringVar(value='Prêt.'); ttk.Label(progress,textvariable=self.status,wraplength=1000).pack(anchor='w')
        self.bar=ttk.Progressbar(progress,maximum=100,mode='determinate'); self.bar.pack(fill='x',pady=5)
        self.log=tk.Text(progress,height=5,bg='#172a3d',fg='#dceaf1',font=('Consolas',9),wrap='word',state='disabled'); self.log.pack(fill='x')
        foot=ttk.Frame(body); foot.pack(fill='x',pady=(5,0))
        ttk.Button(foot,text='Ouvrir dossier vidéos',command=self.open_folder).pack(side='left')
        self.openbtn=ttk.Button(foot,text='Ouvrir dernière vidéo',command=lambda:self.open_path(self.last_output),state='disabled'); self.openbtn.pack(side='left',padx=8)
        ttk.Button(foot,text='Aide',command=self.help).pack(side='right')
        self.mode_change(); self.fill_history(); root.after(70,self.poll)
        if auto: root.after(180,self.today)

    def table(self,parent,cols):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True,pady=4)
        t=ttk.Treeview(frame,columns=[c[0] for c in cols],show='headings',selectmode='browse',height=9)
        for k,label,w in cols: t.heading(k,text=label); t.column(k,width=w,minwidth=55,anchor='w',stretch=(k in ('opponent','file')))
        sc=ttk.Scrollbar(frame,orient='vertical',command=t.yview); t.configure(yscrollcommand=sc.set)
        sx=ttk.Scrollbar(frame,orient='horizontal',command=t.xview); t.configure(xscrollcommand=sx.set)
        frame.rowconfigure(0,weight=1); frame.columnconfigure(0,weight=1)
        t.grid(row=0,column=0,sticky='nsew'); sc.grid(row=0,column=1,sticky='ns'); sx.grid(row=1,column=0,sticky='ew')
        t.tag_configure('done',foreground=GREEN); t.tag_configure('loss',foreground='#a64040'); t.tag_configure('unsupported',foreground='#737373')
        return t

    def mode_change(self,event=None):
        m=self.mode.get()
        self.namebox.configure(state='normal' if m=='Nom adverse' and not self.busy else 'disabled')
        self.daybox.configure(state='normal' if m=='Date exacte' and not self.busy else 'disabled')
        self.monthbox.configure(state='normal' if m in ('Nom adverse','Année et mois') and not self.busy else 'disabled')
        self.hint.set({"Aujourd’hui":'Date locale automatique : '+date.today().isoformat()+' · parties terminées disponibles via Chess.com.', 'Nom adverse':'Nom complet ou partiel. Efface le mois pour chercher dans toutes les archives.', 'Date exacte':'Exemple : 2026-12-03. Affiche toutes les parties terminées de ce jour.', 'Année et mois':'Exemple : 2026-12. Affiche toutes les parties du mois.'}[m])

    def today(self):
        if self.busy:return
        self.mode.set('Aujourd’hui'); self.mode_change(); self.search()

    def search(self):
        if self.busy:return
        try:
            mode=self.mode.get(); opponent=''
            if mode=='Aujourd’hui': first=last=date.today(); title=f'Aujourd’hui — {first}'
            elif mode=='Date exacte': first=last=date.fromisoformat(self.day.get().strip()); title=f'Date — {first}'
            elif mode=='Année et mois': first,last=core.month_range(self.month.get().strip()); title=f'Mois — {self.month.get()}'
            else:
                opponent=self.name.get().strip()
                if not opponent: raise ValueError('Entre le nom de l’adversaire.')
                scope=self.month.get().strip(); first,last=core.month_range(scope) if scope else (None,None); title=f'Adversaire — {opponent} ({scope or "toutes archives"})'
        except ValueError as e: messagebox.showerror('Recherche',str(e)); return
        self.set_busy(True,'Recherche Chess.com…'); self.bar.configure(mode='indeterminate'); self.bar.start(12)
        def work():
            # Reuse V3 API and normalize functions; progress by archive.
            available=self.api.archives()
            periods=sorted(available.intersection(core.utc_months(first,last)) if first else available,reverse=True)
            found={}
            for i,(y,m) in enumerate(periods,1):
                self.events.put(('log',f'Archive {y}-{m:02d} ({i}/{len(periods)})'))
                for g in self.api.month(y,m):
                    if first and not(first.isoformat()<=g['game_date']<=last.isoformat()):continue
                    if opponent and opponent.casefold() not in g['opponent'].casefold():continue
                    found[g['game_id']]=g
            games=sorted(found.values(),key=lambda g:(g['game_date'],g['game_time'],g['game_id']),reverse=True)
            core.write_json(core.LAST_SEARCH,{'title':title,'games':games})
            self.events.put(('games',(title,games)))
        self.worker(work)

    def cached(self):
        if self.busy:return
        try:
            data=core.read_json(core.LAST_SEARCH,{})
            if not data: messagebox.showinfo('Hors ligne','Aucune recherche sauvegardée.');return
            self.show_games(data.get('title','Dernière recherche'),data.get('games',[]))
        except Exception as e: messagebox.showerror('Hors ligne',str(e))

    def show_games(self,title,games):
        self.title=title; self.games=games; self.result.set('Tous'); self.fill_games(); self.tabs.select(0)

    def fill_games(self):
        for row in self.tree.get_children():self.tree.delete(row)
        self.visible={}; history=core.read_json(core.HISTORY,[])
        wanted={'Victoires':'WIN','Défaites':'LOSS','Nulles':'DRAW'}.get(self.result.get())
        for g in self.games:
            if wanted and g['result']!=wanted:continue
            unsupported=g['rules']!='chess' or not g['pgn']; done=core.known_video(g,history)
            status='Non compatible' if unsupported else 'Déjà exportée' if done else 'Nouvelle'
            tags=('unsupported',) if unsupported else ('done',) if done else ('loss',) if g['result']=='LOSS' else ()
            row=self.tree.insert('', 'end',values=(g['game_date'],g['game_time'],g['opponent'],g['color'],g['result'],g['time_class'],status),tags=tags)
            self.visible[row]=g
        self.count.set(f'{getattr(self,"title","Recherche")} · {len(self.visible)} / {len(self.games)} parties · ordre récent')
        self.selection()

    def picked(self):
        rows=self.tree.selection(); return self.visible.get(rows[0]) if rows else None

    def selection(self,event=None):
        g=self.picked(); valid=bool(g and g['rules']=='chess' and g['pgn'])
        self.generatebtn.configure(state='normal' if valid and not self.busy else 'disabled')
        self.linkbtn.configure(state='normal' if g and g.get('url') else 'disabled')
        self.selected_text.set(f"ENNOUINI ({g.get('rating','?')}) vs {g['opponent']} ({g.get('opponent_rating','?')}) | {g['result']}" if g else 'Sélectionne une ligne pour choisir la partie.')

    def preview_game(self):
        g=self.picked()
        if g and g.get('url'):webbrowser.open(g['url'])

    def generate(self):
        if self.busy:return
        g=self.picked()
        if not g or g['rules']!='chess' or not g['pgn']:return
        try:
            history=core.read_json(core.HISTORY,[])
            if core.known_video(g,history) and not messagebox.askyesno('Déjà exportée','Créer une nouvelle version de cette vidéo ?'):return
            for path in [core.GENERATOR,core.BASE/'stockfish.exe']:
                if not path.is_file():raise FileNotFoundError(path)
            output=core.output_path(g); core.write_json(core.SELECTED,g)
        except Exception as e:messagebox.showerror('Génération',str(e));return
        self.set_busy(True,f'Stockfish : {g["opponent"]}…'); self.bar.configure(mode='determinate',value=0)
        def work():
            cmd=[sys.executable,'-u',str(core.GENERATOR),str(core.SELECTED),str(output)]
            env=dict(os.environ,PYTHONIOENCODING='utf-8')
            with subprocess.Popen(cmd,cwd=core.BASE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',env=env,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
                for line in proc.stdout:
                    self.events.put(('log',line.rstrip()))
                    match=re.match(r'(Analysis|Render)\s+(\d+)/(\d+)',line)
                    if match:
                        phase,n,total=match.groups(); fraction=int(n)/max(1,int(total)); value=40*fraction if phase=='Analysis' else 40+55*fraction
                        self.events.put(('progress',(value,f'{"Stockfish" if phase=="Analysis" else "Rendu vidéo"} : {n}/{total} demi-coups')))
                if proc.wait()!=0:raise RuntimeError(f'Le générateur a échoué (code {proc.returncode}). Consulte le journal.')
            if not core.valid_video(output):raise RuntimeError('Vidéo finale introuvable.')
            history.append({'game_id':g['game_id'],'opponent':g['opponent'],'game_date':g['game_date'],'result':g['result'],'url':g['url'],'generated_at':datetime.now().astimezone().isoformat(timespec='seconds'),'file':output.relative_to(core.BASE).as_posix()})
            core.write_json(core.HISTORY,history); self.events.put(('video',output))
        self.worker(work)

    def fill_history(self):
        for row in self.hist.get_children():self.hist.delete(row)
        self.history_paths={}; tracked=set()
        for h in sorted(core.read_json(core.HISTORY,[]),key=lambda x:x.get('generated_at',''),reverse=True):
            if not h.get('file'):continue
            p=core.BASE/h['file']; tracked.add(p.resolve()); exists=core.valid_video(p)
            r=self.hist.insert('','end',values=(h.get('generated_at','')[:19].replace('T',' '),h.get('opponent','?'),h.get('game_date',''),h.get('result',''),p.name,'Disponible' if exists else 'Absent')); self.history_paths[r]=p
        for p in sorted((p for p in core.VIDEOS.glob('*.mp4') if p.resolve() not in tracked and core.valid_video(p)),key=lambda p:p.stat().st_mtime,reverse=True):
            r=self.hist.insert('','end',values=(datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d %H:%M'),'Ancien export','','',p.name,'Disponible')); self.history_paths[r]=p

    def open_history(self):
        rows=self.hist.selection()
        if rows:self.open_path(self.history_paths.get(rows[0]))
        else:messagebox.showinfo('Historique','Sélectionne une vidéo.')

    def open_folder(self):
        core.VIDEOS.mkdir(exist_ok=True); self.open_path(core.VIDEOS)

    def open_path(self,p):
        if not p or not p.exists():messagebox.showwarning('Fichier','Fichier introuvable.');return
        try:
            if os.name=='nt':os.startfile(str(p))
            elif sys.platform=='darwin':subprocess.Popen(['open',str(p)])
            else:subprocess.Popen(['xdg-open',str(p)])
        except OSError as e:messagebox.showerror('Ouvrir',str(e))

    def set_busy(self,busy,status):
        self.busy=busy; self.status.set(status)
        for w in (self.searchbtn,self.todaybtn,self.cachebtn):w.configure(state='disabled' if busy else 'normal')
        self.modebox.configure(state='disabled' if busy else 'readonly'); self.mode_change(); self.selection()

    def worker(self,fn):
        def wrapped():
            try:fn()
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=wrapped,daemon=True).start()

    def append_log(self,text):
        self.log.configure(state='normal'); self.log.insert('end',text+'\n'); self.log.see('end'); self.log.configure(state='disabled')

    def poll(self):
        try:
            for _ in range(100):
                kind,data=self.events.get_nowait()
                if kind=='log':self.append_log(data)
                elif kind=='progress': self.bar.configure(value=data[0]); self.status.set(data[1])
                elif kind=='games':
                    self.bar.stop(); self.bar.configure(mode='determinate',value=100); self.set_busy(False,f'Recherche terminée : {len(data[1])} parties.'); self.show_games(*data)
                elif kind=='video':
                    self.bar.configure(value=100); self.last_output=data; self.openbtn.configure(state='normal'); self.set_busy(False,'Vidéo prête : '+data.name); self.fill_games(); self.fill_history(); messagebox.showinfo('Vidéo prête',str(data))
                elif kind=='error':
                    self.bar.stop(); self.bar.configure(mode='determinate',value=0); self.set_busy(False,'Erreur — consulte le journal.'); self.append_log(data); messagebox.showerror('Erreur',data)
        except queue.Empty:pass
        finally:self.root.after(70,self.poll)

    def help(self):
        messagebox.showinfo('Comment utiliser Chess Video Studio', '1. Recherche : aujourd’hui, nom, date ou mois.\n2. Filtre et sélectionne une partie dans le tableau.\n3. Analyse + générer : Stockfish analyse uniquement cette partie, puis exporte le MP4 avec badges et sons.\n4. Historique : ouvre les anciennes vidéos. Les exports récents ont un identifiant de partie.\nDernière recherche : fonctionne hors ligne.\nLe statut Nouvelle/Déjà exportée ne concerne que la génération vidéo.')

    def close(self):
        if self.busy:messagebox.showinfo('Opération en cours','Attends la fin de l’opération avant de fermer la fenêtre.');return
        self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); Studio(root); root.mainloop()
