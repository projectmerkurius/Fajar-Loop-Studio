"""Lightweight Tkinter user interface. Media work runs in a worker thread."""
import queue
import sys
import json
import os
import random
import threading
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, simpledialog
from media import AUDIO_EXT, locate_tool
from renderer import Renderer
from batch import BatchRunner, add_job, rename_job

APP = 'FajarLoopStudio 2.6 User Friendly Ultra Light'
BG, PANEL, FIELD, TEXT, MUTED, ACCENT = '#101925', '#1b293b', '#293b50', '#e8edf4', '#a2adbc', '#38d5ef'

HELP = {'video': 'Video master: visual yang diulang sampai durasi audio tercapai.', 'audio': 'Pilih folder audio atau beberapa file untuk playlist.', 'output': 'Folder penyimpanan MP4/MP3 dan tracklist.', 'name': 'Nama hasil render tunggal. Batch video mengikuti nama asli master.', 'fade_in': 'Volume audio naik perlahan (detik). 0 = nonaktif.', 'fade_out': 'Volume audio turun perlahan (detik). 0 = nonaktif.', 'crossfade': 'Overlap antar lagu (detik); memerlukan encoding audio.', 'audio_loops': 'Jumlah pengulangan playlist.', 'hours': 'Target durasi jam. Semua durasi 0 = mengikuti loop playlist.', 'minutes': 'Target durasi menit.', 'seconds': 'Target durasi detik.', 'mode': 'Smart Copy paling ringan; CPU dan Quick Sync melakukan encoding ulang.', 'resolution': 'Original mempertahankan resolusi sumber. Mengubah resolusi perlu encoding.', 'preset': 'Preset encoding: ultrafast lebih cepat; tidak berlaku untuk Smart Copy.', 'format': 'MP4/MOV untuk video; MP3/WAV untuk audio saja.', 'Folder': 'Pilih folder melalui dialog Windows.', 'File': 'Pilih file melalui dialog Windows.', 'Retry gagal': 'Render ulang pekerjaan yang berstatus gagal.', 'Rename': 'Ubah nama output pekerjaan terpilih.', 'Hapus': 'Hapus pekerjaan terpilih dari antrean, bukan file sumber.', 'Kosongkan': 'Hapus semua pekerjaan dari antrean, bukan file sumber.', 'Naik': 'Geser lagu terpilih ke atas.', 'Turun': 'Geser lagu terpilih ke bawah.', 'Acak': 'Pratinjau urutan playlist acak.', 'START SINGLE': 'Render satu pekerjaan berdasarkan pengaturan saat ini.', 'PREVIEW': 'Buka sumber video/audio di pemutar Windows.', 'ADD BATCH A • FILE': 'Pilih banyak video dengan playlist dan pengaturan yang sama.', 'ADD BATCH A • FOLDER': 'Tambahkan semua video dalam folder dengan playlist yang sama.', 'ADD BATCH B': 'Simpan satu pekerjaan dengan pengaturan saat ini.', 'START QUEUE': 'Render antrean secara berurutan.', 'CANCEL PROCESS': 'Hentikan render aktif setelah konfirmasi.', 'BUKA FOLDER OUTPUT': 'Buka folder penyimpanan hasil render.'}

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP)
        self.geometry('1120x680')
        self.minsize(900, 600)
        self.configure(bg=BG)
        self.events = queue.Queue()
        self.worker = None
        self.scan_job = None
        self.batch_jobs = []
        self.batch_runner = None
        self.playlist = []
        self.playlist_dir = None
        self.vars = {k: tk.StringVar(value=v) for k, v in {
            'name':'', 'audio':'', 'video':'', 'output':str(Path.home() / 'Videos'),
            'audio_loops':'1', 'mode':'Smart Copy', 'resolution':'Original', 'preset':'ultrafast', 'format':'MP4', 'hours':'0', 'minutes':'0', 'seconds':'0', 'fade_in':'0', 'fade_out':'0', 'crossfade':'0'
        }.items()}
        self.audio_only = tk.BooleanVar(value=False)
        self.allow_aac = tk.BooleanVar(value=False)
        self.shuffle_mode = tk.StringVar(value='Manual')
        self.shuffle_seed = None
        self.preview_order = []
        self.status = tk.StringVar(value='Siap')
        self.count = tk.StringVar(value='Belum memilih folder audio')
        self.pct = tk.DoubleVar(value=0)
        self._last_logged_percent = -1
        self._last_log_entry = None
        self._batch_failed = False
        self.queue_path = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "FajarLoopStudio" / "queue.json"
        self.help_text = tk.StringVar(value="Arahkan kursor ke tombol atau pengaturan untuk melihat panduan.")
        self._build()
        self.load_queue()
        self.after(180, self.poll)
        self.after(400, self.initial_check)
        self.protocol('WM_DELETE_WINDOW', self.close)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure('TCombobox', fieldbackground=FIELD, background=FIELD, foreground=TEXT, arrowsize=12)
        style.map('TCombobox', fieldbackground=[('readonly', FIELD)], foreground=[('readonly', TEXT)])
        style.configure('Horizontal.TProgressbar', background=ACCENT, troughcolor=BG)
        root = tk.Frame(self, bg=BG, highlightbackground=ACCENT, highlightthickness=2, padx=10, pady=7)
        root.pack(fill='both', expand=True, padx=8, pady=8)
        header = tk.Frame(root,bg=BG); header.pack(fill='x')
        try:
            self.logo = tk.PhotoImage(file=str(Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'logo.png'))
            self.iconphoto(True,self.logo)
            tk.Label(header,image=self.logo,bg=BG).pack(side='left',padx=8)
        except (tk.TclError,OSError): pass
        tk.Label(header, text='FAJARLOOPSTUDIO  •  V2.6 USER FRIENDLY', bg=BG, fg=ACCENT, font=('Segoe UI', 16, 'bold')).pack(fill='x', pady=(0,7))
        tk.Label(root,textvariable=self.help_text,bg=FIELD,fg=TEXT,anchor='w',justify='left',wraplength=850,padx=8,pady=5).pack(side='bottom',fill='x',pady=(5,0))
        body=tk.Frame(root,bg=BG); body.pack(fill='both',expand=True)
        body.columnconfigure(0,weight=3); body.columnconfigure(1,weight=2); body.rowconfigure(0,weight=1)
        left=tk.Frame(body,bg=BG); left.grid(row=0,column=0,sticky='nsew',padx=(0,8))
        right=tk.Frame(body,bg=BG); right.grid(row=0,column=1,sticky='nsew')
        def panel(parent,title,expand=False):
            p=tk.Frame(parent,bg=PANEL,padx=8,pady=5); p.pack(fill='both' if expand else 'x',expand=expand,pady=(0,5))
            tk.Label(p,text=title,bg=PANEL,fg='#ffad62',font=('Segoe UI',9,'bold')).pack(anchor='w',pady=(0,3)); return p
        def btn(parent,label,fn,color=FIELD,**kw):
            w = tk.Button(parent,text=label,command=fn,bg=color,fg='white',activebackground='#41627a',activeforeground='white',relief='flat',font=('Segoe UI',9,'bold'),**kw)
            self.hint(w, HELP.get(label,label))
            return w
        files=panel(left,'FILE & DESTINATION')
        for label,key,kind in [('Video master','video','video'),('Audio','audio','dir'),('Output folder','output','dir'),('Nama output','name',None)]:
            row=tk.Frame(files,bg=PANEL); row.pack(fill='x',pady=2)
            tk.Label(row,text=label,bg=PANEL,fg=MUTED,width=13,anchor='w',font=('Segoe UI',9)).pack(side='left')
            entry = tk.Entry(row,textvariable=self.vars[key],bg=FIELD,fg=TEXT,insertbackground=TEXT,relief='flat'); entry.pack(side='left',fill='x',expand=True,ipady=3); self.hint(entry,HELP[key])
            if kind: btn(row,'Folder' if kind=='dir' else 'File',lambda k=key,t=kind:self.browse(k,t),'#a76a21',width=7).pack(side='right',padx=(4,0))
            if key=='audio': btn(row,'File',self.pick_audio,width=6).pack(side='right',padx=(4,0))
        settings=panel(left,'SEAMLESS & RENDER SETTINGS')
        grid=tk.Frame(settings,bg=PANEL); grid.pack(fill='x')
        for i,(label,key) in enumerate([('Fade In (s)','fade_in'),('Fade Out (s)','fade_out'),('X-Fade (s)','crossfade'),('Loop audio','audio_loops'),('Jam','hours'),('Menit','minutes'),('Detik','seconds')]):
            cell=tk.Frame(grid,bg=PANEL); cell.grid(row=0,column=i,sticky='ew',padx=2); grid.columnconfigure(i,weight=1)
            tk.Label(cell,text=label,bg=PANEL,fg=MUTED,font=('Segoe UI',8)).pack()
            entry = tk.Entry(cell,textvariable=self.vars[key],width=5,justify='center',bg=FIELD,fg=TEXT,insertbackground=TEXT,relief='flat'); entry.pack(fill='x',ipady=5); self.hint(entry,HELP[key])
        opts=tk.Frame(settings,bg=PANEL); opts.pack(fill='x',pady=3)
        for i,(label,key,values) in enumerate([('Engine','mode',['Smart Copy','CPU Encode','Intel Quick Sync']),('Resolusi','resolution',['Original','720p','1080p','1440p','4K']),('Kecepatan','preset',['ultrafast','superfast','veryfast','fast','medium']),('Format','format',['MP4','MOV','MP3','WAV'])]):
            cell=tk.Frame(opts,bg=PANEL); cell.grid(row=0,column=i,sticky='ew',padx=2); opts.columnconfigure(i,weight=1)
            tk.Label(cell,text=label,bg=PANEL,fg=MUTED,font=('Segoe UI',8)).pack(anchor='w')
            combo=ttk.Combobox(cell,textvariable=self.vars[key],values=values,state='readonly',width=10); combo.pack(fill='x'); self.hint(combo,HELP[key])
        tk.Checkbutton(settings,text='Izinkan AAC 256k jika diperlukan',variable=self.allow_aac,bg=PANEL,fg=TEXT,selectcolor=FIELD,activebackground=PANEL,activeforeground=TEXT,font=('Segoe UI',8)).pack(anchor='w')
        lists=panel(left,'PLAYLIST & RENDER QUEUE',True)
        tabs=ttk.Notebook(lists); tabs.pack(fill='both',expand=True)
        pl=tk.Frame(tabs,bg=PANEL); ba=tk.Frame(tabs,bg=PANEL); tabs.add(ba,text='Batch Queue'); tabs.add(pl,text='Playlist Audio')
        def listing(parent):
            area=tk.Frame(parent,bg=PANEL); area.pack(fill='both',expand=True)
            lb=tk.Listbox(area,height=4,bg='#0d151f',fg=TEXT,selectbackground='#326d9c',relief='flat',exportselection=False,font=('Consolas',9)); lb.pack(side='left',fill='both',expand=True)
            sc=tk.Scrollbar(area,command=lb.yview); sc.pack(side='right',fill='y'); lb.configure(yscrollcommand=sc.set); return lb
        self.batch_list=listing(ba); self.batch_list.bind('<Double-Button-1>',lambda e:self.rename_batch())
        row=tk.Frame(ba,bg=PANEL); row.pack(fill='x')
        for label,fn in [('Retry gagal',self.retry_failed),('Rename',self.rename_batch),('Hapus',self.remove_batch),('Kosongkan',self.clear_batch)]: btn(row,label,fn).pack(side='left',padx=2,pady=3)
        self.playlist_list=listing(pl)
        row=tk.Frame(pl,bg=PANEL); row.pack(fill='x')
        for label,fn in [('Naik',lambda:self.move_track(-1)),('Turun',lambda:self.move_track(1)),('Acak',self.shuffle_preview)]: btn(row,label,fn).pack(side='left',padx=2)
        ttk.Combobox(row,textvariable=self.shuffle_mode,values=['Manual','Random sekali','Random setiap loop'],state='readonly',width=17).pack(side='left',fill='x',expand=True)
        self.shuffle_mode.trace_add('write',self.shuffle_changed)
        tk.Label(lists,textvariable=self.count,bg=PANEL,fg=ACCENT,font=('Segoe UI',8)).pack(anchor='w')
        monitor=panel(right,'SYSTEM MONITOR',True)
        self.logs=tk.Text(monitor,height=5,bg='#050a0e',fg='#65e5ac',relief='flat',wrap='word',font=('Consolas',9),state='disabled'); self.logs.pack(side='left',fill='both',expand=True)
        sc=tk.Scrollbar(monitor,command=self.logs.yview); sc.pack(side='right',fill='y'); self.logs.configure(yscrollcommand=sc.set)
        controls=panel(right,'CONTROL CENTER')
        for label,fn,color,attr in [('START SINGLE',self.start,'#df761c','start_btn'),('PREVIEW',self.preview_media,'#087eab',None),('ADD BATCH A • FILE',self.add_mode_a,'#7753cb',None),('ADD BATCH A • FOLDER',lambda:self.add_mode_a(True),'#6451aa',None),('ADD BATCH B',self.add_mode_b,'#8056c8',None),('START QUEUE',self.start_batch,'#008c70','batch_start_btn'),('CANCEL PROCESS',self.cancel,'#a33b32','cancel_btn')]:
            b=btn(controls,label,fn,color); b.pack(fill='x',pady=2,ipady=3)
            if attr: setattr(self,attr,b)
        btn(controls,'BUKA FOLDER OUTPUT',self.open_output).pack(fill='x',pady=2)
        self.cancel_btn.configure(state='disabled')
        tk.Label(right,textvariable=self.status,bg=BG,fg=ACCENT,wraplength=340,justify='left',font=('Segoe UI',9)).pack(fill='x')
        ttk.Progressbar(right,variable=self.pct,maximum=100).pack(fill='x',pady=4)
        for key,var in self.vars.items(): var.trace_add('write',lambda *_,k=key:self.changed(k))

    def hint(self, widget, description):
        widget.bind('<Enter>',lambda e:self.help_text.set(description),add='+')
        widget.bind('<FocusIn>',lambda e:self.help_text.set(description),add='+')

    def open_output(self):
        try:
            path=Path(self.vars['output'].get())
            if not path.is_dir(): raise ValueError('Folder output belum tersedia. Pilih folder yang valid.')
            os.startfile(str(path))
        except Exception as exc: messagebox.showerror('Folder output',str(exc))

    def _scroll_form(self, event):
        """Scroll only when pointer is over left form; preserve listbox wheel."""
        try:
            hovered = self.winfo_containing(self.winfo_pointerx(), self.winfo_pointery())
            if hovered is None:
                return
            node = hovered
            while node is not None:
                if node is self.playlist_list or node is self.logs:
                    return
                if node is self.form_canvas:
                    break
                node = node.master
            if node is not self.form_canvas:
                return
            if getattr(event, 'num', None) == 4:
                steps = -3
            elif getattr(event, 'num', None) == 5:
                steps = 3
            else:
                steps = -int(event.delta / 120) * 3
                if steps == 0:
                    steps = -1 if event.delta > 0 else 1
            self.form_canvas.yview_scroll(steps, 'units')
        except tk.TclError:
            return

    def field(self, parent, title, key, browse=None, placeholder=None):
        row = tk.Frame(parent, bg=PANEL)
        row.pack(fill='x', pady=4)
        tk.Label(row, text=title, bg=PANEL, fg=MUTED, width=17, anchor='w', font=('Segoe UI', 10)).pack(side='left')
        entry = tk.Entry(row, textvariable=self.vars[key], bg=FIELD, fg=TEXT, insertbackground=TEXT, relief='flat', font=('Segoe UI', 10))
        entry.pack(side='left', fill='x', expand=True, ipady=6)
        if placeholder:
            hint = placeholder
            def show_hint(*_):
                if not self.vars[key].get() and self.focus_get() != entry:
                    entry.configure(fg=MUTED)
                    entry.delete(0, 'end')
                    entry.insert(0, hint)
                    entry.configure(fg=MUTED)
            def focus_in(_):
                if entry.get() == hint and not self.vars[key].get():
                    entry.delete(0, 'end')
                entry.configure(fg=TEXT)
            def focus_out(_):
                if not entry.get():
                    show_hint()
            # Placeholder must not be stored in StringVar as an actual output name.
            entry.configure(textvariable='')
            entry.bind('<FocusIn>', focus_in)
            entry.bind('<FocusOut>', focus_out)
            def sync_name(_):
                value = entry.get()
                self.vars[key].set('' if value == hint else value)
            entry.bind('<KeyRelease>', sync_name)
            entry.insert(0, hint)
            entry.configure(fg=MUTED)
        if browse:
            tk.Button(row, text='Pilih', bg='#35485b', fg=TEXT, relief='flat', font=('Segoe UI', 9), command=lambda: self.browse(key, browse)).pack(side='left', padx=(8, 0), ipadx=9, ipady=4)

    def option(self, parent, title, key, r, c, values):
        cell = tk.Frame(parent, bg=PANEL)
        cell.grid(row=r, column=c, sticky='ew', padx=8, pady=4)
        tk.Label(cell, text=title, bg=PANEL, fg=MUTED, anchor='w', font=('Segoe UI', 9)).pack(fill='x')
        ttk.Combobox(cell, textvariable=self.vars[key], values=values, state='normal' if 'loops' in key else 'readonly', width=22).pack(fill='x', pady=(3, 0))

    def browse(self, key, kind):
        if kind == 'video':
            path = filedialog.askopenfilename(title='Pilih video master', filetypes=[('Video', '*.mp4 *.mov *.mkv *.avi *.webm'), ('Semua file', '*.*')])
        else:
            path = filedialog.askdirectory(title='Pilih ' + key)
        if path:
            self.vars[key].set(path)

    def pick_audio(self):
        if self.busy(): return
        paths=filedialog.askopenfilenames(filetypes=[('Audio','*.mp3 *.wav *.ogg *.m4a *.flac *.aac')])
        if not paths: return
        self.vars['audio'].set(str(Path(paths[0]).parent))
        if self.scan_job: self.after_cancel(self.scan_job);self.scan_job=None
        self.playlist=[Path(p) for p in paths];self.playlist_dir=Path(paths[0]).parent.resolve()
        self.preview_order=[];self.shuffle_seed=None;self.refresh_playlist();self.count.set(f'{len(paths)} audio dipilih')

    def preview_media(self):
        import os
        path=self.vars['video'].get() if self.vars['format'].get() not in ('MP3','WAV') else ''
        if not path and self.playlist: path=str(self.playlist[0])
        try:
            if not Path(path).is_file(): raise ValueError('Pilih file sumber terlebih dahulu')
            os.startfile(path)
        except Exception as exc: messagebox.showerror('Preview',str(exc))

    def changed(self, key):
        if key == 'audio':
            if self.scan_job:
                self.after_cancel(self.scan_job)
            self.scan_job = self.after(450, self.scan_audio)
        else:
            if hasattr(self, '_change_jobs') is False:
                self._change_jobs = {}
            if key in self._change_jobs:
                self.after_cancel(self._change_jobs[key])
            self._change_jobs[key] = self.after(650, lambda k=key: self.log('INPUT', f'{k}: {self.vars[k].get()}'))

    def changed_audio_only(self):
        self.log('INPUT', 'MP3 Only: ' + ('aktif' if self.vars['format'].get() in ('MP3','WAV') else 'nonaktif'))

    def refresh_playlist(self, selected=None):
        self.playlist_list.delete(0, 'end')
        displayed = self.preview_order if self.preview_order else self.playlist
        for i, p in enumerate(displayed, 1):
            self.playlist_list.insert('end', f'{i:02}. {p.name}')
        if selected is not None and 0 <= selected < len(self.playlist):
            self.playlist_list.selection_set(selected)
            self.playlist_list.activate(selected)
            self.playlist_list.see(selected)

    def shuffle_changed(self, *_):
        self.shuffle_seed = None
        self.preview_order = []
        self.refresh_playlist()
        self.log('ORDER', 'Mode urutan: ' + self.shuffle_mode.get())

    def shuffle_preview(self):
        if self.worker and self.worker.is_alive():
            return
        if not self.playlist:
            self.log('INFO', 'Pilih folder audio terlebih dahulu.')
            return
        self.shuffle_seed = random.SystemRandom().randrange(2**63)
        mode = self.shuffle_mode.get()
        self.preview_order = self.make_order(mode, self.shuffle_seed)
        self.refresh_playlist(0)
        self.log('ORDER', f'Preview {mode}; seed {self.shuffle_seed}')

    def make_order(self, mode, seed):
        order = list(self.playlist)
        if mode != 'Manual':
            random.Random(seed).shuffle(order)
        return order

    def move_track(self, direction):
        if self.worker and self.worker.is_alive():
            self.log('WARNING', 'Urutan tidak bisa diubah saat rendering.')
            return
        if self.shuffle_mode.get() != 'Manual':
            self.log('INFO', 'Tombol Naik/Turun hanya untuk mode Manual.')
            return
        selection = self.playlist_list.curselection()
        if not selection:
            self.log('INFO', 'Klik satu lagu untuk mengubah urutannya.')
            return
        index = selection[0]
        new_index = index + direction
        if not (0 <= new_index < len(self.playlist)):
            return
        self.playlist[index], self.playlist[new_index] = self.playlist[new_index], self.playlist[index]
        self.refresh_playlist(new_index)
        self.log('ORDER', f'{self.playlist[new_index].name} dipindahkan ke posisi {new_index + 1}')

    def scan_audio(self):
        path = Path(self.vars['audio'].get())
        if not str(path) or str(path) == '.':
            self.playlist = []
            self.playlist_dir = None
            self.refresh_playlist()
            self.count.set('Belum memilih folder audio')
            return
        if not path.is_dir():
            self.playlist = []
            self.playlist_dir = None
            self.refresh_playlist()
            self.count.set('Folder tidak ditemukan • 0 audio')
            self.log('WARNING', 'Folder audio tidak ditemukan: ' + str(path))
            return
        try:
            files = sorted((p for p in path.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXT), key=lambda p: p.name.casefold())
            self.playlist = files
            self.shuffle_seed = None
            self.preview_order = []
            self.playlist_dir = path.resolve()
            self.refresh_playlist(0 if files else None)
            self.count.set(f'{len(files)} file audio terdeteksi')
            self.log('SCAN', f'Folder audio: {path} | {len(files)} file terdeteksi')
            if not files:
                self.log('WARNING', 'Folder kosong: 0 audio ditemukan')
            else:
                for p in files[:15]:
                    self.log('FILE', p.name)
                if len(files) > 15:
                    self.log('INFO', f'...dan {len(files)-15} file lainnya')
        except OSError as exc:
            self.log('ERROR', str(exc))

    def log(self, level, msg):
        if level not in {'ERROR', 'WARNING', 'CANCEL', 'PROGRESS', 'BATCH', 'OK'}:
            return
        if level == 'BATCH' and not (msg.startswith('[') or msg.startswith('Selesai') or msg.startswith('Mode ') or msg.endswith('selesai')):
            return
        if threading.current_thread() is not threading.main_thread():
            self.events.put(('log', level, msg))
            return
        if (level, msg) == self._last_log_entry:
            return
        self._last_log_entry = (level, msg)
        if threading.current_thread() is not threading.main_thread():
            self.events.put(('log', level, msg))
            return
        self.logs.configure(state='normal')
        self.logs.insert('end', f'[{datetime.now():%H:%M:%S}] [{level}] {msg}\n')
        if int(self.logs.index('end-1c').split('.')[0]) > 300:
            self.logs.delete('1.0', '80.0')
        self.logs.see('end')
        self.logs.configure(state='disabled')

    def initial_check(self):
        for tool in ('ffmpeg',):
            found = locate_tool(tool)
            self.log('OK' if found else 'WARNING', tool + ': ' + (found or 'belum ditemukan'))
        self.log('INFO', 'Preserve MP3 aktif. Fallback AAC hanya jika diizinkan.')

    def current_config(self):
        cfg = {k: v.get().strip() for k, v in self.vars.items()}
        cfg.update(audio_only=self.vars['format'].get() in ('MP3','WAV'), allow_aac=self.allow_aac.get(),
                   playlist=[str(p) for p in self.playlist],
                   shuffle_mode=self.shuffle_mode.get(),
                   shuffle_seed=self.shuffle_seed if self.shuffle_seed is not None
                   else random.SystemRandom().randrange(2**63))
        if self.playlist_dir != Path(cfg['audio']).resolve():
            raise ValueError('Tunggu pemindaian folder audio selesai sebelum menambah batch.')
        return cfg

    def busy(self):
        return bool(self.worker and self.worker.is_alive())

    def load_queue(self):
        try:
            if self.queue_path.exists():
                jobs = json.loads(self.queue_path.read_text(encoding='utf-8'))
                if not isinstance(jobs,list) or any(not isinstance(j,dict) or 'name' not in j or 'playlist' not in j for j in jobs): raise ValueError('Format antrean tidak valid')
                self.batch_jobs = jobs
                for job in jobs:
                    if job.get('state') == 'running': job['state'] = 'pending'
                self.refresh_batch()
        except (OSError,ValueError,TypeError) as exc:
            self.log('ERROR', f'Antrean tidak dapat dipulihkan: {exc}')

    def save_queue(self):
        try:
            self.queue_path.parent.mkdir(parents=True,exist_ok=True)
            tmp = self.queue_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.batch_jobs,ensure_ascii=False),encoding='utf-8')
            tmp.replace(self.queue_path)
        except OSError as exc:
            self.log('ERROR', f'Gagal menyimpan antrean: {exc}')

    def retry_failed(self):
        if not self.busy(): self.start_batch(failed_only=True)

    def refresh_batch(self):
        self.batch_list.delete(0, 'end')
        for i, job in enumerate(self.batch_jobs, 1):
            self.batch_list.insert('end', f'{i:02} | {job["name"]} | {len(job["playlist"])} lagu | {job.get("state","pending")}')
        self.save_queue()

    def add_mode_b(self):
        if self.busy():
            return
        try:
            job = self.current_config()
            # For video batches, derive output from the original video filename.
            # Audio-only jobs have no master video; use the configured output name.
            if not job['audio_only']:
                job['name'] = Path(job['video']).stem
            add_job(self.batch_jobs, job)
            self.refresh_batch()
            self.log('BATCH', f'Mode B: {len(self.batch_jobs)} job dalam antrean')
            self.status.set('Mode B: pekerjaan ditambahkan dan disimpan.')
        except ValueError as exc:
            messagebox.showerror('Batch Mode B', str(exc))

    def add_mode_a(self, folder_mode=False):
        if self.busy():
            return
        try:
            cfg = self.current_config()
            if cfg['audio_only']:
                raise ValueError('Mode A memerlukan video. Matikan MP3 Only.')
            if folder_mode:
                folder=filedialog.askdirectory()
                paths=sorted(str(p) for p in Path(folder).iterdir() if p.suffix.lower() in ('.mp4','.mov','.mkv','.avi','.webm') and p.is_file()) if folder else []
            else:
                paths = filedialog.askopenfilenames(title='Mode A: pilih beberapa video',filetypes=[('Video', '*.mp4 *.mov *.mkv *.avi *.webm')])
            if not paths:
                return
            added = 0
            for number, video in enumerate(paths, 1):
                job = dict(cfg)
                job['video'] = video
                job['name'] = Path(video).stem
                try:
                    add_job(self.batch_jobs, job)
                    added += 1
                except ValueError as exc:
                    messagebox.showwarning('Nama Output Batch',
                        f'{Path(video).name}: {exc}\nVideo ini tidak ditambahkan.')
                    self.log('WARNING', f'{Path(video).name}: {exc}')
            self.refresh_batch()
            self.log('BATCH', f'Mode A: {added} video ditambahkan')
            self.status.set(f'{added} video ditambahkan. Tekan START QUEUE untuk render.')
        except ValueError as exc:
            messagebox.showerror('Batch Mode A', str(exc))

    def rename_batch(self):
        if self.busy():
            return
        selection = self.batch_list.curselection()
        if not selection:
            messagebox.showinfo('Ubah Nama Output', 'Pilih pekerjaan pada Batch Queue.')
            return
        index = selection[0]
        old_name = self.batch_jobs[index]['name']
        new_name = simpledialog.askstring('Ubah Nama Output',
            'Nama output tanpa ekstensi:', initialvalue=old_name, parent=self)
        if new_name is None:
            return
        try:
            rename_job(self.batch_jobs, index, new_name)
        except ValueError as exc:
            messagebox.showerror('Ubah Nama Output', str(exc))
            return
        self.refresh_batch()
        self.batch_list.selection_set(index)
        self.batch_list.see(index)
        self.log('BATCH', f'Nama output diubah: {old_name} -> {self.batch_jobs[index]["name"]}')

    def remove_batch(self):
        if self.busy():
            return
        selected = self.batch_list.curselection()
        if selected and messagebox.askyesno("Hapus antrean", "Hapus pekerjaan terpilih dari antrean? File asli tidak dihapus."):
            self.batch_jobs.pop(selected[0])
            self.refresh_batch()

    def clear_batch(self):
        if not self.busy() and self.batch_jobs and messagebox.askyesno("Kosongkan antrean", "Hapus seluruh antrean? File asli dan hasil render tetap aman."):
            self.batch_jobs.clear()
            self.refresh_batch()

    def start_batch(self, failed_only=False):
        if self.busy() or not self.batch_jobs:
            if not self.batch_jobs:
                messagebox.showwarning('Batch', 'Antrean batch masih kosong.')
            return
        indices = [i for i,j in enumerate(self.batch_jobs) if j.get('state','pending') in (('failed',) if failed_only else ('pending','cancelled'))]
        if not indices:
            messagebox.showinfo('Batch','Tidak ada pekerjaan yang sesuai.')
            return
        jobs = [dict(self.batch_jobs[i], playlist=list(self.batch_jobs[i]['playlist'])) for i in indices]
        self.batch_runner = BatchRunner(self.log,
            lambda idx, total, pct, msg: self.events.put(('batch_progress', idx, total, pct, msg)),
            lambda idx, status: self.events.put(('batch_status', indices[idx], status)),
            lambda completed, total, cancelled: self.events.put(('batch_done', completed, total, cancelled)))
        self.start_btn.configure(state='disabled')
        self.batch_start_btn.configure(state='disabled')
        self.cancel_btn.configure(state='normal')
        self._batch_failed=False
        self._batch_last_progress=None
        self.worker = threading.Thread(target=self.batch_runner.run, args=(jobs,), daemon=True)
        self.worker.start()

    def start(self):
        if self.worker and self.worker.is_alive():
            return
        cfg = {k: v.get().strip() for k, v in self.vars.items()}
        cfg['audio_only'] = self.vars['format'].get() in ('MP3','WAV')
        cfg['allow_aac'] = self.allow_aac.get()
        cfg['playlist'] = [str(p) for p in self.playlist]
        cfg['shuffle_mode'] = self.shuffle_mode.get()
        cfg['shuffle_seed'] = self.shuffle_seed if self.shuffle_seed is not None else random.SystemRandom().randrange(2**63)
        try:
            if not self.playlist or self.playlist_dir != Path(cfg['audio']).resolve():
                raise ValueError('Playlist belum siap. Pilih folder audio dan tunggu scan selesai.')
            if not Path(cfg['audio']).is_dir():
                raise ValueError('Pilih folder audio yang valid.')
            if not cfg['audio_only'] and not Path(cfg['video']).is_file():
                raise ValueError('Pilih video master yang valid.')
            if not 1 <= int(cfg['audio_loops']) <= 1000:
                raise ValueError('Loop harus minimal 1.')
            if not cfg['name']:
                raise ValueError('Isi nama output.')
        except ValueError as exc:
            self.log('ERROR', str(exc))
            messagebox.showerror('Validasi', str(exc))
            return
        self.pct.set(0)
        self._last_logged_percent = -1
        self._last_log_entry = None
        self._batch_failed = False
        self.status.set('Memulai...')
        self.log('PROGRESS', '0% • Memulai rendering')
        self.start_btn.configure(state='disabled')
        self.batch_start_btn.configure(state='disabled')
        self.cancel_btn.configure(state='normal')
        self.renderer = Renderer(self.log, lambda n, s: self.events.put(('progress', n, s)), lambda ok, msg: self.events.put(('done', ok, msg)))
        self.worker = threading.Thread(target=self.renderer.execute, args=(cfg,), daemon=True)
        self.worker.start()

    def cancel(self):
        if not messagebox.askyesno("Batalkan render", "Hentikan proses render aktif?"): return
        self.status.set("Menghentikan render...")
        if self.batch_runner and self.busy():
            self.batch_runner.cancel()
            self.log('INFO', 'Membatalkan batch...')
            return
        if getattr(self, 'renderer', None):
            self.log('INFO', 'Menghentikan proses...')
            self.renderer.cancel()

    def poll(self):
        try:
            for _ in range(100):
                event = self.events.get_nowait()
                if event[0] == 'log':
                    self.log(event[1], event[2])
                elif event[0] == 'progress':
                    self.pct.set(event[1])
                    self.status.set(f'{event[1]:.1f}% • {event[2]}')
                    step = int(event[1] // 10) * 10
                    if step > self._last_logged_percent:
                        self._last_logged_percent = step
                        self.log('PROGRESS', f'{event[1]:.1f}% • {event[2]}')
                elif event[0] == 'batch_progress':
                    _, idx, total, pct, msg = event
                    self.pct.set(pct)
                    self.status.set(f'Batch {idx}/{total} • {pct:.1f}% • {msg}')
                    step = int(pct // 10) * 10
                    marker = (idx, step)
                    if getattr(self, '_batch_last_progress', None) != marker:
                        self._batch_last_progress = marker
                        self.log('PROGRESS', f'Batch {idx}/{total}: {pct:.1f}% • {msg}')
                elif event[0] == 'batch_status':
                    _, idx, state = event
                    self.batch_jobs[idx]['state'] = state
                    self.refresh_batch()
                    if state == 'failed':
                        self._batch_failed = True
                        self.log('ERROR', f'Batch {idx+1} gagal. Periksa log.')
                    elif state == 'done':
                        self.log('BATCH', f'Batch {idx+1} selesai')
                elif event[0] == 'batch_done':
                    _, completed, total, cancelled = event
                    self.batch_runner = None
                    self.start_btn.configure(state='normal')
                    self.batch_start_btn.configure(state='normal')
                    self.cancel_btn.configure(state='disabled')
                    self.status.set(f'Batch selesai {completed}/{total}' + (' • dibatalkan' if cancelled else ''))
                    self.log('BATCH', f'Selesai {completed}/{total} pekerjaan')
                    if self._batch_failed:
                        messagebox.showerror('Batch Gagal', f'{completed} dari {total} pekerjaan berhasil.\nPeriksa pesan ERROR di log.')
                    else:
                        messagebox.showinfo('Batch Render', f'Berhasil: {completed} dari {total} job.\n' +
                                            ('Dibatalkan.' if cancelled else 'Selesai.'))
                    self._batch_failed = False
                elif event[0] == 'done':
                    self.start_btn.configure(state='normal')
                    self.batch_start_btn.configure(state='normal')
                    self.cancel_btn.configure(state='disabled')
                    self.status.set('Selesai' if event[1] else 'Dibatalkan / gagal')
                    self.log('PROGRESS', '100% • Selesai' if event[1] else 'Rendering dihentikan / gagal')
                    if event[1]:
                        messagebox.showinfo('Selesai', 'File berhasil dibuat:\n' + event[2])
                    elif not (self.renderer and self.renderer.stop.is_set()):
                        messagebox.showerror('Render Gagal', event[2])
        except queue.Empty:
            pass
        self.after(180, self.poll)

    def close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno('Keluar', 'Rendering masih berlangsung. Batalkan dan keluar?'):
                return
            if self.batch_runner: self.batch_runner.cancel()
            elif getattr(self, "renderer", None): self.renderer.cancel()
            self.after(250, self.wait_close)
            return
        self.destroy()

    def wait_close(self):
        if self.busy(): self.after(250,self.wait_close)
        else: self.destroy()


if __name__ == '__main__':
    App().mainloop()
