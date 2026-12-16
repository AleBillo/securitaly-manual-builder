"""Offline visual manual editor. Markdown remains the portable source format."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, font, messagebox, simpledialog, ttk
import json
import re
import os
import shutil
import subprocess
import sys
import tkinter as tk

from PIL import Image, ImageTk
import pypdfium2 as pdfium

from ..core.blocks import Document, escape_text, rich_markdown, image_markdown, table_markdown
from ..core.engine import build_manual, load_project, local_asset
from .. import __version__
from ..paths import PROJECTS_DIR, OUTPUT_DIR, GUIDE_PATH, PACKAGE_ROOT
from .preview import make_preview, render_page, atomic_bytes

BLUE = '#087EB2'
ACCENT = '#0F9ED5'
NAVY = '#12334B'
INK = '#203849'
MUTED = '#52697B'
BG = '#F0F4F7'
WHITE = '#FFFFFF'
BORDER = '#D8E1E9'
TYPES = [('Immagini', '*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp'), ('Tutti i file', '*.*')]
FIELDS = {'title':'Titolo del manuale', 'model':'Prodotto / modello', 'revision':'Revisione', 'cover_subtitle':'Sottotitolo copertina', 'document_type':'Intestazione destra', 'cover_image':'Immagine di copertina'}
DEFAULTS = {'title':'', 'model':'', 'revision':'', 'cover_subtitle':'MANUALE UTENTE', 'document_type':'Manuale utente e installazione', 'cover_image':''}
LABELS = {'heading':'Titolo', 'text':'Testo', 'images':'Immagine', 'table':'Tabella', 'list':'Elenco', 'warning':'Avvertenza', 'separator':'Separatore', 'raw':'Avanzato'}


def slug(value):
    name = re.sub(r'[^a-zA-Z0-9_-]+', '_', value.strip()).strip('_- ') or 'manuale'
    if name.upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}:
        name = 'manuale_' + name
    return name


def open_path(path):
    if sys.platform == 'win32':
        os.startfile(str(path))
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


class ScrollPanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent, style='White.TFrame')
        self.canvas = tk.Canvas(self, bg=WHITE, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.body = ttk.Frame(self.canvas, style='White.TFrame', padding=16)
        self.window = self.canvas.create_window((0,0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda e: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        self.canvas.bind('<MouseWheel>', lambda e: self.canvas.yview_scroll(-int(e.delta/120) or (-1 if e.delta>0 else 1), 'units'))
        self.canvas.bind('<Button-4>', lambda e: self.canvas.yview_scroll(-3,'units'))
        self.canvas.bind('<Button-5>', lambda e: self.canvas.yview_scroll(3,'units'))

    def clear(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.canvas.yview_moveto(0)
        return self.body


class App:
    def __init__(self, root):
        self.root = root
        root.title(f'SECURITALY  |  Manual Builder  {__version__}')
        icon_file = PACKAGE_ROOT / 'resources' / 'manual.png'
        if icon_file.is_file():
            self.app_icon = tk.PhotoImage(file=str(icon_file), master=root)
            root.iconphoto(True, self.app_icon)
            if sys.platform == 'win32':
                try:
                    root.iconbitmap(default=str(icon_file.with_suffix('.ico')))
                except tk.TclError:
                    pass
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f'{min(1510,sw-50)}x{min(900,sh-85)}')
        root.minsize(1060, 620)
        self.project = None
        self.config = {}
        self.document = Document()
        self.saved_snapshot = None
        self.selected = 'cover'
        self.step = 'details'
        self._loading = False
        self._editing = False
        self._showing = False
        self.history = []
        self.last_pdf = None
        self.revision = 0
        self.preview_revision = -1
        self.preview = None
        self.pdf_document = None
        self.page = 1
        self.page_image = None
        self._preview_after = None
        self._resize_after = None
        self._future = None
        self._requested = False
        self._export_future = None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='manual-pdf')
        self.fields = {key:tk.StringVar() for key in FIELDS}
        self.front_matter = tk.BooleanVar(value=True)
        self.project_label = tk.StringVar(value='Nessun manuale')
        self.save_state = tk.StringVar(value='Apri o crea un manuale')
        self.preview_state = tk.StringVar(value='In attesa di un manuale')
        self.page_label = tk.StringVar(value='— / —')
        self.page_stats = tk.StringVar(value='A5 verticale · SecurSCAN')
        self.auto = tk.BooleanVar(value=True)
        self.follow = tk.BooleanVar(value=True)
        self.zoom = tk.StringVar(value='Adatta pagina')
        self.footer_status = tk.StringVar(value='Tutti i file rimangono sul computer.')
        self.build_ui()
        for var in list(self.fields.values()) + [self.front_matter]:
            var.trace_add('write', self.config_changed)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.bind('<Control-s>', lambda e: (self.save(), 'break')[1])
        root.bind('<Control-o>', lambda e: (self.open(), 'break')[1])
        root.bind('<Control-n>', lambda e: (self.new(), 'break')[1])
        root.bind('<Control-Shift-z>', lambda e: (self.undo_structure(), 'break')[1])
        PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        demo = PROJECTS_DIR/'cell_gate_5_demo'
        if (demo/'manual.json').exists():
            self.load(demo)
        else:
            self.show_step('details')
        root.after(100, self.poll_jobs)

    def style(self):
        st = ttk.Style(self.root)
        st.theme_use('clam')
        st.configure('.', font=('Segoe UI', 10), background=BG, foreground=INK)
        st.configure('TFrame', background=BG)
        st.configure('White.TFrame', background=WHITE)
        st.configure('TLabel', background=BG, foreground=INK)
        st.configure('White.TLabel', background=WHITE, foreground=INK)
        st.configure('Muted.TLabel', background=WHITE, foreground=MUTED, font=('Segoe UI', 9))
        st.configure('Heading.TLabel', background=WHITE, foreground=NAVY, font=('Segoe UI', 15, 'bold'))
        st.configure('Section.TLabel', background=WHITE, foreground=NAVY, font=('Segoe UI', 11, 'bold'))
        st.configure('TButton', padding=(8,5), background='#E8EFF4', bordercolor=BORDER, foreground=INK)
        st.map('TButton', background=[('active','#D9E7F1'),('disabled','#EDF1F4')], foreground=[('disabled','#8395A2')])
        st.configure('Primary.TButton', background=BLUE, foreground=WHITE, bordercolor=BLUE, font=('Segoe UI',10,'bold'), padding=(12,7))
        st.map('Primary.TButton', background=[('active','#066A98'),('disabled','#A9C8D6')], foreground=[('disabled',WHITE)])
        st.configure('Step.TButton', background=WHITE, foreground=MUTED, bordercolor=BORDER, padding=(12,8), font=('Segoe UI',10,'bold'))
        st.configure('ActiveStep.TButton', background='#DDEFF8', foreground='#075D89', bordercolor=BLUE, padding=(12,8), font=('Segoe UI',10,'bold'))
        st.configure('Treeview', background=WHITE, fieldbackground=WHITE, foreground=INK, rowheight=29, borderwidth=0, font=('Segoe UI', 10))
        st.map('Treeview', background=[('selected','#D4EBF7')], foreground=[('selected','#075D89')])
        st.configure('TEntry', fieldbackground=WHITE, padding=5, bordercolor=BORDER)
        st.configure('TCombobox', padding=4, fieldbackground=WHITE)
        st.configure('White.TCheckbutton', background=WHITE)
        st.configure('White.TRadiobutton', background=WHITE)
        st.configure('TSeparator', background=BORDER)
        self.normal_font = font.Font(root=self.root, family='Segoe UI', size=11)
        self.bold_font = font.Font(root=self.root, family='Segoe UI', size=11, weight='bold')
        self.italic_font = font.Font(root=self.root, family='Segoe UI', size=11, slant='italic')
        self.bolditalic_font = font.Font(root=self.root, family='Segoe UI', size=11, weight='bold', slant='italic')

    def build_ui(self):
        self.style()
        self.root.configure(bg=BG)
        top = tk.Frame(self.root, bg=NAVY, padx=18, pady=10)
        top.pack(fill='x')
        brand = tk.Frame(top, bg=NAVY); brand.pack(side='left')
        brand_line = tk.Frame(brand, bg=NAVY)
        brand_line.pack(anchor='w')
        tk.Label(brand_line, text='SECURITALY', bg=NAVY, fg='#60D4FF', font=('Segoe UI', 13, 'bold')).pack(side='left')
        tk.Frame(brand_line, bg=ACCENT, width=2, height=20).pack(side='left', padx=11)
        tk.Label(brand_line, text='Manual Builder', bg=NAVY, fg=WHITE, font=('Segoe UI', 15, 'bold')).pack(side='left')
        tk.Label(brand, textvariable=self.project_label, bg=NAVY, fg='#BBD8E9', font=('Segoe UI',9)).pack(anchor='w')
        for name,cmd,primary in [('Esporta PDF',self.export,True),('Salva',self.save,False),('Apri',self.open,False),('Nuovo',self.new,False)]:
            ttk.Button(top,text=name,command=cmd,style='Primary.TButton' if primary else 'TButton').pack(side='right',padx=(6,0))
        if GUIDE_PATH.is_file():
            ttk.Button(top, text='Guida', command=self.open_guide, width=7).pack(side='right', padx=(6, 0))
        tk.Frame(self.root, bg=ACCENT, height=3).pack(fill='x')
        steps = ttk.Frame(self.root, padding=(12,8)); steps.pack(fill='x')
        self.step_buttons = {}
        for key,title in [('details','1  Dati del manuale'),('content','2  Componi il manuale'),('export','3  Verifica ed esporta')]:
            btn=ttk.Button(steps,text=title,command=lambda k=key:self.show_step(k),style='Step.TButton')
            btn.pack(side='left',padx=(0,5)); self.step_buttons[key]=btn
        ttk.Label(steps,textvariable=self.save_state,foreground=MUTED,font=('Segoe UI',9)).pack(side='right',padx=7)
        panes = ttk.Panedwindow(self.root, orient='horizontal'); panes.pack(fill='both',expand=True,padx=12,pady=(0,8))
        self.panes=panes
        left=ttk.Frame(panes,style='White.TFrame',padding=9)
        middle=ttk.Frame(panes,style='White.TFrame')
        right=ttk.Frame(panes,padding=(7,4))
        panes.add(left,weight=2); panes.add(middle,weight=4); panes.add(right,weight=5)
        ttk.Label(left,text='STRUTTURA',style='Section.TLabel').pack(anchor='w',pady=(4,0))
        ttk.Label(left,text='Seleziona un blocco per modificarlo.',style='Muted.TLabel',wraplength=230).pack(anchor='w',pady=(3,8))
        tree_frame=ttk.Frame(left,style='White.TFrame');tree_frame.pack(fill='both',expand=True)
        self.outline=ttk.Treeview(tree_frame,show='tree',selectmode='browse')
        self.outline.column('#0',width=240,minwidth=150,stretch=True)
        vs=ttk.Scrollbar(tree_frame,orient='vertical',command=self.outline.yview)
        self.outline.configure(yscrollcommand=vs.set);vs.pack(side='right',fill='y');self.outline.pack(side='left',fill='both',expand=True)
        self.outline.tag_configure('fixed',foreground='#738899',font=('Segoe UI',9))
        self.outline.tag_configure('notes', foreground=ACCENT, font=('Segoe UI',10,'bold'))
        self.outline.tag_configure('heading',font=('Segoe UI',10,'bold'),foreground=NAVY)
        self.outline.tag_configure('block',font=('Segoe UI',9),foreground=MUTED)
        self.outline.bind('<<TreeviewSelect>>',self.outline_selected)
        controls=ttk.Frame(left,style='White.TFrame');controls.pack(fill='x',pady=(8,3))
        for label,cmd in [('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),('Duplica',self.duplicate),('Elimina',self.delete)]:
            ttk.Button(controls,text=label,command=cmd,width=3 if label in ('↑','↓') else 8).pack(side='left',padx=(0,3))
        ttk.Button(left,text='Annulla ultima operazione',command=self.undo_structure).pack(fill='x',pady=(2,0))
        ttk.Label(left,text='Sposta o duplica una sezione insieme ai suoi blocchi. Le pagine fisse sono protette.',style='Muted.TLabel',wraplength=230).pack(anchor='w',pady=(10,0))
        self.center_header=ttk.Frame(middle,style='White.TFrame',padding=(14,9));self.center_header.pack(fill='x')
        self.center_title=ttk.Label(self.center_header,text='Dati del manuale',style='Heading.TLabel');self.center_title.pack(anchor='w')
        self.center_desc=ttk.Label(self.center_header,text='',style='Muted.TLabel',wraplength=470);self.center_desc.pack(anchor='w',pady=(4,0))
        self.palette=ttk.Frame(middle,style='White.TFrame',padding=(12,5))
        for i,(label,kind) in enumerate([('+ Sezione','h1'),('+ Sottosezione','h2'),('+ Sotto-livello','h3'),('+ Testo','text'),('+ Immagini','images'),('+ Tabella','table'),('+ Elenco','list'),('+ Avvertenza','warning'),('+ Separatore','separator')]):
            ttk.Button(self.palette,text=label,command=lambda k=kind:self.add_block(k)).grid(row=i//3,column=i%3,sticky='ew',padx=2,pady=2)
            self.palette.columnconfigure(i%3,weight=1)
        self.advanced_button=ttk.Button(self.palette,text='Modifica Markdown (avanzato)',command=self.advanced)
        self.advanced_button.grid(row=3,column=0,columnspan=3,sticky='ew',padx=2,pady=(3,0))
        self.center=ScrollPanel(middle);self.center.pack(fill='both',expand=True)
        ttk.Label(right,text='ANTEPRIMA PDF',font=('Segoe UI',12,'bold'),foreground=NAVY).pack(anchor='w')
        ttk.Label(right,textvariable=self.preview_state,foreground=MUTED,font=('Segoe UI',9),wraplength=560).pack(anchor='w',pady=(2,5))
        preview_top=ttk.Frame(right);preview_top.pack(fill='x',pady=(0,5))
        ttk.Checkbutton(preview_top,text='Aggiorna automaticamente',variable=self.auto,command=self.auto_changed).pack(side='left')
        ttk.Button(preview_top,text='Aggiorna',width=9,command=lambda:self.request_preview(force=True)).pack(side='right')
        tools=ttk.Frame(right);tools.pack(fill='x',pady=(0,5))
        ttk.Button(tools,text='‹',width=3,command=lambda:self.navigate(-1)).pack(side='left')
        ttk.Label(tools,textvariable=self.page_label,width=12,anchor='center').pack(side='left',padx=4)
        ttk.Button(tools,text='›',width=3,command=lambda:self.navigate(1)).pack(side='left')
        ttk.Button(tools,text='Vai a…',width=6,command=self.goto_page).pack(side='left',padx=4)
        zoom=ttk.Combobox(tools,textvariable=self.zoom,values=['Adatta pagina','Adatta larghezza','100%','125%','150%','200%'],state='readonly',width=16)
        zoom.pack(side='right');zoom.bind('<<ComboboxSelected>>',lambda e:self.draw_preview())
        view=ttk.Frame(right);view.pack(fill='both',expand=True)
        self.canvas=tk.Canvas(view,bg='#CCD6DF',highlightthickness=0,borderwidth=0)
        ys=ttk.Scrollbar(view,orient='vertical',command=self.canvas.yview);xs=ttk.Scrollbar(view,orient='horizontal',command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
        view.rowconfigure(0,weight=1);view.columnconfigure(0,weight=1)
        self.canvas.grid(row=0,column=0,sticky='nsew');ys.grid(row=0,column=1,sticky='ns');xs.grid(row=1,column=0,sticky='ew')
        self.canvas.bind('<Configure>',self.resize_preview)
        self.canvas.bind('<MouseWheel>',self.preview_wheel)
        self.canvas.bind('<Button-4>',lambda e:self.navigate(-1) if self.zoom.get()=='Adatta pagina' else self.canvas.yview_scroll(-3,'units'))
        self.canvas.bind('<Button-5>',lambda e:self.navigate(1) if self.zoom.get()=='Adatta pagina' else self.canvas.yview_scroll(3,'units'))
        below=ttk.Frame(right);below.pack(fill='x',pady=(6,0))
        ttk.Label(below,textvariable=self.page_stats,foreground=MUTED,font=('Segoe UI',9)).pack(side='left')
        ttk.Checkbutton(below,text='Segui blocco',variable=self.follow,command=self.follow_selected).pack(side='right')
        footer=ttk.Frame(self.root,padding=(13,3));footer.pack(fill='x')
        ttk.Label(footer,textvariable=self.footer_status,foreground=MUTED,font=('Segoe UI',9)).pack(side='left',fill='x',expand=True)
        ttk.Button(footer,text='Cartella progetto',command=self.open_folder).pack(side='right')
        self.root.after(150,self.set_sashes)

    def set_sashes(self):
        w=self.panes.winfo_width()
        if w>100:
            self.panes.sashpos(0,max(245,min(300,int(w*.21))))
            self.panes.sashpos(1,int(w*.57))

    def label(self,parent,text,style='White.TLabel',**kwargs):
        return ttk.Label(parent,text=text,style=style,**kwargs)

    def section(self,parent,title,hint=''):
        self.label(parent,title,'Section.TLabel').pack(anchor='w',pady=(0,6))
        if hint:self.label(parent,hint,'Muted.TLabel',wraplength=450).pack(anchor='w',pady=(0,10))

    def snapshot(self):
        return (json.dumps(self.current_config(),ensure_ascii=False,sort_keys=True),self.document.source())

    def current_config(self):
        return {**self.config,**{k:v.get().strip() for k,v in self.fields.items()},'include_front_matter':self.front_matter.get()}

    def can_switch(self):
        if self.project and self.snapshot()!=self.saved_snapshot:
            result=messagebox.askyesnocancel('Modifiche non salvate','Salvare il manuale prima di continuare?',parent=self.root)
            if result is None:return False
            if result and not self.save():return False
        return True

    def load(self,folder):
        try:
            config,source=load_project(Path(folder))
            document=Document(source)
        except Exception as exc:
            messagebox.showerror('Impossibile aprire il manuale',str(exc),parent=self.root);return False
        self._loading=True
        self.project=Path(folder).resolve();self.config=config;self.document=document;self.history=[]
        for key,var in self.fields.items():var.set(config.get(key,DEFAULTS[key]))
        self.front_matter.set(config.get('include_front_matter',True))
        self._loading=False
        self.saved_snapshot=self.snapshot();self.last_pdf=None;self.selected='cover';self.page=1
        label = self.project.name if len(self.project.name) <= 27 else self.project.name[:26] + '…'
        self.project_label.set(label+'  ·  Template SecurSCAN A5')
        self.clear_preview();self.rebuild_outline();self.show_step('details');self.changed()
        return True

    def new(self):
        if not self.can_switch():return
        name=simpledialog.askstring('Nuovo manuale — Passaggio 1','Nome del prodotto o del modello:',parent=self.root)
        if not name or not name.strip():return
        folder=PROJECTS_DIR/slug(name)
        try:
            folder.mkdir(parents=True,exist_ok=False);(folder/'images').mkdir()
            config={**DEFAULTS,'title':'SecurSCAN '+name.strip(),'model':name.strip(),'include_front_matter':True}
            (folder/'manual.json').write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            (folder/'content.md').write_text('# Informazioni generali\n\nScrivi qui la descrizione del prodotto.\n',encoding='utf-8')
        except Exception as exc:
            messagebox.showerror('Nuovo manuale',str(exc),parent=self.root);return
        self.load(folder)
        self.footer_status.set('Completa la copertina, poi scegli Componi il manuale.')

    def open(self):
        if not self.can_switch():return
        folder=filedialog.askdirectory(initialdir=str(PROJECTS_DIR),title='Scegli una cartella progetto (con manual.json e content.md)',parent=self.root)
        if folder:self.load(folder)

    def save(self):
        if not self.project:
            messagebox.showinfo('Nessun progetto','Crea o apri un manuale.',parent=self.root);return False
        cfg=self.current_config();source=self.document.source()
        if not cfg['title'] or not source.strip():
            messagebox.showerror('Dati mancanti','Inserisci titolo e almeno un blocco di contenuto.',parent=self.root);return False
        if self.snapshot() == self.saved_snapshot:
            self.update_saved()
            return True
        try:
            # Keep previous copies for recovery if an interrupted write occurs.
            for name in ('manual.json','content.md'):
                path=self.project/name
                if path.exists():shutil.copy2(path,path.with_suffix(path.suffix+'.bak'))
            atomic_bytes(self.project/'manual.json',(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
            atomic_bytes(self.project/'content.md',source.encode('utf-8'))
        except OSError as exc:
            messagebox.showerror('Salvataggio non riuscito',str(exc),parent=self.root);return False
        self.config=cfg;self.saved_snapshot=self.snapshot();self.update_saved();self.footer_status.set('Progetto salvato.');return True

    def update_saved(self):
        self.save_state.set('Modifiche non salvate' if self.project and self.snapshot()!=self.saved_snapshot else ('Progetto salvato' if self.project else 'Nessun progetto'))

    def config_changed(self,*args):
        if self._loading:return
        if self.project:
            self.changed()
            self.outline.item('front',text='Pagine iniziali standard' if self.front_matter.get() else 'Pagine iniziali (escluse)')

    def changed(self):
        self.revision+=1;self.update_saved()
        if self._preview_after is not None:
            self.root.after_cancel(self._preview_after);self._preview_after=None
        if not self.project:return
        self.preview_state.set('Modifiche in attesa di anteprima…' if self.auto.get() else 'Anteprima non aggiornata — premi Aggiorna')
        if self.auto.get():self._preview_after=self.root.after(650,self.request_preview)

    def rebuild_outline(self):
        self._showing=True
        self.outline.delete(*self.outline.get_children())
        for id,label in [('cover','Copertina'),('logo','Pagina logo'),('front','Pagine iniziali standard' if self.front_matter.get() else 'Pagine iniziali (escluse)'),('toc','Sommario automatico')]:
            self.outline.insert('','end',iid=id,text=label,tags=('fixed',))
        parents=[]
        for i,(kind,label,level) in enumerate(self.document.outline()):
            if kind=='heading':
                while parents and parents[-1][0]>=level:parents.pop()
                parent=parents[-1][1] if parents else ''
                self.outline.insert(parent,'end',iid=f'b{i}',text=label,open=True,tags=('heading',))
                parents.append((level,f'b{i}'))
            else:
                parent=parents[-1][1] if parents else ''
                self.outline.insert(parent,'end',iid=f'b{i}',text=self.block_label(kind,label),tags=('block',))
        self.outline.insert('','end',iid='notes',text='Note automatiche',tags=('notes',))
        self.outline.insert('','end',iid='back',text='Retro copertina',tags=('fixed',))
        self.select_outline(self.selected)
        self._showing=False

    def block_label(self,kind,label):
        short=label if len(label)<=44 else label[:41]+'…'
        return LABELS.get(kind,kind)+'  ·  '+short

    def refresh_labels(self):
        for i,(kind,label,level) in enumerate(self.document.outline()):
            if self.outline.exists(f'b{i}'):
                self.outline.item(f'b{i}',text=label if kind=='heading' else self.block_label(kind,label))

    def select_outline(self,item):
        if self.outline.exists(item):
            self.outline.selection_set(item);self.outline.focus(item);self.outline.see(item)

    def outline_selected(self,event=None):
        if self._showing:return
        sel=self.outline.selection()
        if not sel:return
        item=sel[0]
        if item==self.selected:return
        self.selected=item
        self.show_step('details' if item=='cover' else 'content',keep_selection=True)
        self.follow_selected()

    def index(self):
        if self.selected.startswith('b') and self.selected[1:].isdigit():
            i=int(self.selected[1:]);return i if i<len(self.document.blocks) else None
        return None

    def show_step(self,step,keep_selection=False):
        self.step=step
        for key,b in self.step_buttons.items():b.configure(style='ActiveStep.TButton' if key==step else 'Step.TButton')
        if step=='details':
            self.palette.pack_forget();self.center_title.configure(text='1  ·  Dati del manuale');self.center_desc.configure(text='Personalizza la copertina e le informazioni fisse.')
            self.selected='cover';self.select_outline('cover');self.details_panel();self.follow_selected()
        elif step=='content':
            self.palette.pack_forget();self.palette.pack(fill='x',before=self.center)
            self.center_title.configure(text='2  ·  Componi il manuale');self.center_desc.configure(text='Aggiungi un blocco e compila i campi. La numerazione è automatica.')
            if not keep_selection and self.index() is None and self.document.blocks:
                self.selected='b0';self.select_outline(self.selected)
            self.block_panel();self.follow_selected()
        else:
            self.palette.pack_forget();self.center_title.configure(text='3  ·  Verifica ed esporta');self.center_desc.configure(text='Controlla l’impaginazione nel PDF reale e salva il risultato.')
            self.export_panel()

    def details_panel(self):
        body=self.center.clear()
        if not self.project:
            self.section(body,'Inizia qui','Crea un progetto o apri un manuale già esistente.')
            ttk.Button(body,text='Nuovo manuale',command=self.new,style='Primary.TButton').pack(fill='x',pady=4)
            ttk.Button(body,text='Apri manuale',command=self.open).pack(fill='x',pady=4);return
        for key in ('title','model','revision','cover_subtitle','document_type'):
            self.label(body,FIELDS[key],'Section.TLabel').pack(anchor='w',pady=(0,4))
            ttk.Entry(body,textvariable=self.fields[key]).pack(fill='x',pady=(0,12))
        self.section(body,'Immagine di copertina','Seleziona una fotografia del prodotto. Le proporzioni vengono mantenute.')
        row=ttk.Frame(body,style='White.TFrame');row.pack(fill='x')
        ttk.Button(row,text='Scegli immagine…',command=self.choose_cover).pack(side='left')
        ttk.Button(row,text='Rimuovi',command=lambda:self.set_cover('')).pack(side='left',padx=5)
        self.label(body,self.fields['cover_image'].get() or 'Nessuna immagine selezionata','Muted.TLabel',wraplength=430).pack(anchor='w',pady=5)
        self.thumbnail(body,self.fields['cover_image'].get(),150,100)
        ttk.Separator(body).pack(fill='x',pady=12)
        ttk.Checkbutton(body,text='Includi le pagine iniziali standard',variable=self.front_matter,style='White.TCheckbutton').pack(anchor='w')
        self.label(body,'Informazioni legali, contatti e informazioni sul manuale.','Muted.TLabel',wraplength=430).pack(anchor='w',pady=(4,10))
        ttk.Button(body,text='Continua → Componi il manuale',style='Primary.TButton',command=lambda:self.show_step('content')).pack(fill='x',pady=(8,4))

    def set_cover(self,value):
        self.fields['cover_image'].set(value);self.details_panel()

    def choose_cover(self):
        file=filedialog.askopenfilename(title='Seleziona immagine di copertina',filetypes=TYPES,parent=self.root)
        if file:
            try:self.set_cover(self.import_image(file))
            except Exception as exc:messagebox.showerror('Immagine non valida',str(exc),parent=self.root)

    def import_image(self,file):
        source=Path(file).resolve()
        if source.suffix.lower() not in {'.png','.jpg','.jpeg','.bmp','.tif','.tiff','.webp'}:
            raise ValueError('Formato immagine non supportato.')
        with Image.open(source) as im:im.verify()
        folder=self.project/'images';folder.mkdir(exist_ok=True)
        target=folder/(slug(source.stem)+source.suffix.lower());n=2
        while target.exists() and target.resolve()!=source:
            target=folder/(slug(source.stem)+f'_{n}'+source.suffix.lower());n+=1
        if target.resolve()!=source:shutil.copy2(source,target)
        return target.relative_to(self.project).as_posix()

    def thumbnail(self,parent,ref,width=100,height=90):
        if not ref:return
        try:
            path=local_asset(self.project,ref)
            with Image.open(path) as im:
                image=im.convert('RGBA');image.thumbnail((width,height))
            photo=ImageTk.PhotoImage(image,master=self.root)
            label=tk.Label(parent,image=photo,bg=WHITE,relief='solid',bd=1);label.image=photo;label.pack(anchor='w',pady=3)
        except Exception:
            self.label(parent,'Immagine non disponibile','Muted.TLabel').pack(anchor='w')

    def structure_snapshot(self):
        self.history.append((self.document.source(),self.selected))
        self.history=self.history[-30:]

    def undo_structure(self):
        if not self.history:return
        source,selected=self.history.pop();self.document=Document(source);self.selected=selected if not selected.startswith('b') or (selected[1:].isdigit() and int(selected[1:])<len(self.document.blocks)) else 'toc'
        self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed();self.footer_status.set('Operazione sui blocchi annullata.')

    def insertion_index(self):
        i=self.index()
        if i is not None:return i+1
        return 0 if self.selected in ('cover','logo','front','toc') else len(self.document.blocks)

    def add_block(self,kind):
        if not self.project:
            messagebox.showinfo('Nessun manuale','Crea prima un manuale.',parent=self.root);return
        i=self.insertion_index()
        if kind in ('h1','h2','h3'):
            level=int(kind[1]);
            if self.index() is not None:
                i=self.document.heading_insert_after(self.index(),level)
            titles={1:'Nuova sezione',2:'Nuova sottosezione',3:'Nuovo sotto-livello'}
            counters=[0,0,0]
            for block in self.document.blocks[:i]:
                k,d=block.info()
                if k=='heading':
                    l=d['level'];counters[l-1]+=1
                    for j in range(l,3):counters[j]=0
            if level>1 and not counters[level-2]:
                messagebox.showinfo('Livello titolo','Inserisci prima una sezione del livello superiore, oppure seleziona un blocco all’interno di quella sezione.',parent=self.root);return
            raw='#'*level+' '+titles[level]
        elif kind=='images':
            files=filedialog.askopenfilenames(title='Scegli 1, 2 o 3 immagini (Ctrl+clic per selezionarle)',filetypes=TYPES,parent=self.root)
            if not files:return
            if len(files)>3:
                messagebox.showinfo('Immagini','Inserisci al massimo 3 immagini per blocco.',parent=self.root);return
            try:raw=image_markdown([(self.import_image(f),'') for f in files])
            except Exception as exc:messagebox.showerror('Immagini',str(exc),parent=self.root);return
        else:
            raw={'text':'Scrivi qui il testo.', 'table':table_markdown([['Parametro','Valore'],['','']],['','']), 'list':'- Primo elemento', 'warning':'> ATTENZIONE: scrivi qui l’avvertenza.', 'separator':'---'}[kind]
        self.structure_snapshot();self.document.insert(i,raw);self.selected=f'b{i}';self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed()
        self.footer_status.set('Blocco aggiunto. Compila i campi al centro.')
        if hasattr(self,'focus_editor') and self.focus_editor is not None:
            self.focus_editor.focus_set()
            if isinstance(self.focus_editor,ttk.Entry):self.focus_editor.select_range(0,'end')
            elif isinstance(self.focus_editor,tk.Text):self.focus_editor.tag_add('sel','1.0','end-1c')

    def move(self,direction):
        i=self.index()
        if i is None:return
        self.structure_snapshot()
        new=self.document.move_group(i,direction)
        if new==i:
            self.history.pop();self.footer_status.set('Nessuna posizione disponibile in questa direzione.');return
        self.selected=f'b{new}';self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed()

    def duplicate(self):
        i=self.index()
        if i is None:return
        self.structure_snapshot();new=self.document.duplicate_group(i);self.selected=f'b{new}';self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed()

    def delete(self):
        i=self.index()
        if i is None:return
        count=self.document.group_end(i)-i
        prompt=f'Eliminare la sezione e i suoi {count-1} blocchi?' if count>1 else 'Eliminare questo blocco?'
        if not messagebox.askyesno('Elimina blocco',prompt,parent=self.root):return
        self.structure_snapshot();self.document.delete_group(i);self.selected=f'b{min(i,len(self.document.blocks)-1)}' if self.document.blocks else 'toc';self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed()

    def update_block(self,i,raw):
        if self._editing or i>=len(self.document.blocks):return
        if raw==self.document.blocks[i].raw:return
        self.document.blocks[i].raw=raw;self.refresh_labels();self.changed()

    def block_panel(self):
        body=self.center.clear();self.focus_editor=None
        if not self.project:
            self.section(body,'Nessun manuale','Crea o apri un manuale prima di aggiungere contenuti.');return
        i=self.index()
        if i is None:
            descriptions={'logo':('Pagina logo','La pagina contiene la grafica aziendale originale. È protetta.'),'front':('Pagine iniziali','Le pagine legali e informative sono gestite dal template. Puoi includerle o escluderle nei dati del manuale.'),'toc':('Sommario automatico','Il sommario si aggiorna automaticamente dai titoli e dalle sottosezioni. Non devi inserire i numeri di pagina.'),'notes':('Note automatiche','Il motore aggiunge da 0 a 3 pagine note prima del retro, per ottenere un multiplo di quattro.'),'back':('Retro copertina','L’ultima pagina usa la grafica aziendale originale ed è protetta.')}
            title,hint=descriptions.get(self.selected,('Contenuti','Aggiungi il primo blocco di contenuto.'))
            self.section(body,title,hint)
            ttk.Button(body,text='Aggiungi una sezione',command=lambda:self.add_block('h1'),style='Primary.TButton').pack(fill='x',pady=6);return
        kind,data=self.document.blocks[i].info()
        self.label(body,f'BLOCCO {i+1} DI {len(self.document.blocks)}  /  {LABELS.get(kind,kind).upper()}','Muted.TLabel').pack(anchor='w',pady=(0,10))
        if kind=='heading':self.heading_panel(body,i,data)
        elif kind in ('text','warning'):self.rich_panel(body,i,kind,data)
        elif kind=='images':self.images_panel(body,i,data)
        elif kind=='table':self.table_panel(body,i,data)
        elif kind=='list':self.list_panel(body,i,data)
        elif kind=='separator':self.section(body,'Separatore','Una linea orizzontale separa visivamente due contenuti. Non richiede configurazione.')
        else:self.raw_panel(body,i,data)
        ttk.Separator(body).pack(fill='x',pady=(18,10))
        self.label(body,'Le modifiche vengono applicate subito all’anteprima. Usa Salva per conservare il progetto.','Muted.TLabel',wraplength=430).pack(anchor='w')

    def heading_panel(self,body,i,data):
        self.section(body,'Titolo della sezione','Il numero è automatico. Sposta, duplica o elimina il titolo insieme ai suoi contenuti.')
        title=tk.StringVar(value=data['text']);entry=ttk.Entry(body,textvariable=title,font=('Segoe UI',12));entry.pack(fill='x',pady=(0,12));self.focus_editor=entry
        level=tk.StringVar(value={1:'Sezione (1)',2:'Sottosezione (1.1)',3:'Sotto-livello (1.1.1)'}[data['level']])
        self.label(body,'Livello del titolo','Section.TLabel').pack(anchor='w',pady=(0,4))
        combo=ttk.Combobox(body,textvariable=level,state='readonly',values=['Sezione (1)','Sottosezione (1.1)','Sotto-livello (1.1.1)']);combo.pack(fill='x')
        def change(*args):
            l=['Sezione (1)','Sottosezione (1.1)','Sotto-livello (1.1.1)'].index(level.get())+1
            self.update_block(i,'#'*l+' '+escape_text(title.get().replace('\n',' ').strip()))
        def change_level(event):
            change();self.rebuild_outline()
        title.trace_add('write',change);combo.bind('<<ComboboxSelected>>',change_level)

    def text_widget(self,parent,height=9,mono=False):
        frame=ttk.Frame(parent,style='White.TFrame');frame.pack(fill='both',expand=True)
        text=tk.Text(frame,height=height,wrap='word',undo=True,font=('Consolas',10) if mono else self.normal_font,bg=WHITE,fg=INK,insertbackground=INK,padx=9,pady=8,relief='solid',bd=1,highlightthickness=0)
        sb=ttk.Scrollbar(frame,orient='vertical',command=text.yview);text.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');text.pack(side='left',fill='both',expand=True)
        self.focus_editor=text;return text

    def rich_panel(self,body,i,kind,data):
        self.section(body,'Avvertenza / nota' if kind=='warning' else 'Paragrafo di testo','Scrivi o incolla il testo. Seleziona le parole da formattare e usa G o C.')
        tools=ttk.Frame(body,style='White.TFrame');tools.pack(fill='x',pady=(0,5))
        text=self.text_widget(body,height=10)
        text.tag_configure('bold',font=self.bold_font);text.tag_configure('italic',font=self.italic_font);text.tag_configure('both',font=self.bolditalic_font);text.tag_raise('both')
        for value,tags in data['runs']:
            text.insert('end',value,(*tags,'both') if len(tags)==2 else tags)
        text.edit_reset();text.edit_modified(False)
        def change():
            runs=[];active=set()
            for typ,value,pos in text.dump('1.0','end-1c',text=True,tag=True):
                if typ=='tagon' and value in ('bold','italic'):active.add(value)
                elif typ=='tagoff':active.discard(value)
                elif typ=='text':runs.append((value,tuple(sorted(active))))
            raw=rich_markdown(runs)
            if kind=='warning':raw='\n'.join('> '+line for line in raw.split('\n'))
            self.update_block(i,raw)
        def modified(e):
            if text.edit_modified():text.edit_modified(False);change()
        def toggle(tag):
            try:a=text.index('sel.first');b=text.index('sel.last')
            except tk.TclError:
                self.footer_status.set('Seleziona prima le parole da formattare.');return 'break'
            if tag in text.tag_names(a):text.tag_remove(tag,a,b)
            else:text.tag_add(tag,a,b)
            text.tag_remove('both','1.0','end')
            bold=text.tag_ranges('bold');italic=text.tag_ranges('italic')
            for x,y in zip(bold[::2],bold[1::2]):
                for z,w in zip(italic[::2],italic[1::2]):
                    start=x if text.compare(x,'>=',z) else z;end=y if text.compare(y,'<=',w) else w
                    if text.compare(start,'<',end):text.tag_add('both',start,end)
            change();text.focus_set();return 'break'
        ttk.Button(tools,text='G  Grassetto',command=lambda:toggle('bold')).pack(side='left',padx=(0,5))
        ttk.Button(tools,text='C  Corsivo',command=lambda:toggle('italic')).pack(side='left')
        text.bind('<Control-b>',lambda e:toggle('bold'));text.bind('<Control-i>',lambda e:toggle('italic'));text.bind('<<Modified>>',modified)

    def images_panel(self,body,i,data):
        self.section(body,'Immagini del manuale','Da una a tre immagini per blocco. Il PDF le affianca e le ridimensiona automaticamente.')
        items=list(data['images']);caption_vars=[]
        def read_items():return [(items[j][0],var.get()) for j,var in enumerate(caption_vars)]
        def change(*args):self.update_block(i,image_markdown(read_items()))
        def replace(j):
            file=filedialog.askopenfilename(title='Sostituisci immagine',filetypes=TYPES,parent=self.root)
            if not file:return
            try:
                updated=read_items();updated[j]=(self.import_image(file),updated[j][1]);self.update_block(i,image_markdown(updated));self.block_panel()
            except Exception as exc:messagebox.showerror('Immagine',str(exc),parent=self.root)
        def remove(j):
            updated=read_items();updated.pop(j)
            if not updated:self.delete();return
            self.update_block(i,image_markdown(updated));self.block_panel()
        for j,(path,caption) in enumerate(items):
            panel=ttk.Frame(body,style='White.TFrame');panel.pack(fill='x',pady=(3,12))
            self.label(panel,f'Immagine {j+1}','Section.TLabel').pack(anchor='w')
            self.thumbnail(panel,path,120,100)
            self.label(panel,Path(path).name,'Muted.TLabel',wraplength=380).pack(anchor='w')
            self.label(panel,'Didascalia (facoltativa)').pack(anchor='w',pady=(5,2))
            var=tk.StringVar(value=caption);caption_vars.append(var);ttk.Entry(panel,textvariable=var).pack(fill='x')
            buttons=ttk.Frame(panel,style='White.TFrame');buttons.pack(fill='x',pady=4)
            ttk.Button(buttons,text='Sostituisci…',command=lambda j=j:replace(j)).pack(side='left')
            ttk.Button(buttons,text='Rimuovi',command=lambda j=j:remove(j)).pack(side='left',padx=4)
        for var in caption_vars:var.trace_add('write',change)
        def add():
            file=filedialog.askopenfilename(title='Aggiungi immagine affiancata',filetypes=TYPES,parent=self.root)
            if file:
                try:self.update_block(i,image_markdown(read_items()+[(self.import_image(file),'')]));self.block_panel()
                except Exception as exc:messagebox.showerror('Immagine',str(exc),parent=self.root)
        if len(items)<3:ttk.Button(body,text='+ Aggiungi immagine affiancata',command=add).pack(fill='x')

    def table_panel(self,body,i,data):
        self.section(body,'Tabella','Compila le celle come in un foglio di calcolo. La prima riga è l’intestazione azzurra del PDF.')
        rows=[list(r) for r in data['rows']];align=list(data['align']);vars_grid=[]
        bar=ttk.Frame(body,style='White.TFrame');bar.pack(fill='x',pady=(0,8))
        def values():return [[v.get() for v in row] for row in vars_grid]
        def change(*args):self.update_block(i,table_markdown(values(),align))
        def resize(action,row=None):
            new=values();newalign=align[:]
            if action=='row':new.append(['']*len(new[0]))
            elif action=='delrow':new.pop(row)
            elif action=='col':
                if len(new[0])>=8:return
                for r in new:r.append('')
                newalign.append('')
            elif action=='delcol':
                if len(new[0])<=1:return
                for r in new:r.pop()
                newalign.pop()
            self.update_block(i,table_markdown(new,newalign));self.block_panel()
        for name,action in [('+ Riga','row'),('+ Colonna','col'),('− Ultima col.','delcol')]:ttk.Button(bar,text=name,command=lambda a=action:resize(a)).pack(side='left',padx=(0,4))
        grid=ttk.Frame(body,style='White.TFrame');grid.pack(fill='x')
        n=len(rows[0]);self.label(grid,'#','Muted.TLabel').grid(row=0,column=0,padx=2)
        for c in range(n):
            tk.Label(grid,text=f'Col. {c+1}',bg=BLUE,fg=WHITE,font=('Segoe UI',9,'bold'),pady=5).grid(row=0,column=c+1,sticky='ew',padx=1);grid.columnconfigure(c+1,weight=1,uniform='cols')
        for r,row in enumerate(rows):
            self.label(grid,'H' if r==0 else str(r),'Muted.TLabel').grid(row=r+1,column=0,padx=2)
            vals=[]
            for c,value in enumerate(row):
                var=tk.StringVar(value=value);vals.append(var)
                entry=ttk.Entry(grid,textvariable=var,width=max(3,18//n));entry.grid(row=r+1,column=c+1,sticky='ew',padx=1,pady=1)
                if r==0 and c==0:self.focus_editor=entry
            vars_grid.append(vals)
            if r:ttk.Button(grid,text='×',width=2,command=lambda r=r:resize('delrow',r)).grid(row=r+1,column=n+1,padx=2)
        for row in vars_grid:
            for var in row:var.trace_add('write',change)
        self.label(body,'Le tabelle lunghe continuano sulle pagine successive con intestazione ripetuta.','Muted.TLabel',wraplength=420).pack(anchor='w',pady=(8,0))

    def list_panel(self,body,i,data):
        self.section(body,'Elenco','Scrivi una voce per riga. I punti o i numeri vengono aggiunti dal programma.')
        ordered=tk.BooleanVar(value=data['ordered'])
        options=ttk.Frame(body,style='White.TFrame');options.pack(fill='x',pady=(0,8))
        text=self.text_widget(body,8);text.insert('1.0','\n'.join(data['items']));text.edit_reset();text.edit_modified(False)
        def change(*args):
            lines=[v.strip() for v in text.get('1.0','end-1c').splitlines() if v.strip()]
            self.update_block(i,'\n'.join(f'{j+data["start"]}. {v}' if ordered.get() else '- '+v for j,v in enumerate(lines)))
        ttk.Radiobutton(options,text='Puntato',variable=ordered,value=False,style='White.TRadiobutton',command=change).pack(side='left',padx=(0,12))
        ttk.Radiobutton(options,text='Numerato',variable=ordered,value=True,style='White.TRadiobutton',command=change).pack(side='left')
        def modified(e):
            if text.edit_modified():text.edit_modified(False);change()
        text.bind('<<Modified>>',modified)

    def raw_panel(self,body,i,data):
        self.section(body,'Blocco Markdown avanzato','Il blocco contiene sintassi speciale o è vuoto. Puoi modificarlo senza perdere il sorgente originale.')
        text=self.text_widget(body,10,mono=True);text.insert('1.0',self.document.blocks[i].raw);text.edit_reset();text.edit_modified(False)
        def modified(e):
            if text.edit_modified():text.edit_modified(False);self.update_block(i,text.get('1.0','end-1c'))
        text.bind('<<Modified>>',modified)

    def advanced(self):
        if not self.project:return
        win=tk.Toplevel(self.root);win.title('Sorgente Markdown — modalità avanzata');win.geometry('850x650');win.transient(self.root);win.grab_set()
        frame=ttk.Frame(win,padding=12);frame.pack(fill='both',expand=True)
        ttk.Label(frame,text='Modifica il sorgente completo. Applica per ricostruire i blocchi.',foreground=MUTED).pack(anchor='w',pady=(0,8))
        text=tk.Text(frame,wrap='word',undo=True,font=('Consolas',11));text.pack(fill='both',expand=True);text.insert('1.0',self.document.source())
        buttons=ttk.Frame(frame);buttons.pack(fill='x',pady=(8,0))
        def apply():
            try: new_document=Document(text.get('1.0','end-1c'))
            except Exception as exc:
                messagebox.showerror('Sorgente non valido',str(exc),parent=win);return
            self.structure_snapshot();self.document=new_document;self.selected='b0' if self.document.blocks else 'toc';win.destroy();self.rebuild_outline();self.show_step('content',keep_selection=True);self.changed()
        ttk.Button(buttons,text='Applica modifiche',style='Primary.TButton',command=apply).pack(side='right')
        ttk.Button(buttons,text='Annulla',command=win.destroy).pack(side='right',padx=6)

    def export_panel(self):
        body=self.center.clear()
        self.section(body,'Controllo finale','Verifica le pagine usando i controlli dell’anteprima. Il PDF esportato usa lo stesso motore e lo stesso template.')
        self.label(body,'Dati del progetto','Section.TLabel').pack(anchor='w',pady=(0,6))
        self.label(body,self.fields['title'].get() or 'Nessun titolo',wraplength=420).pack(anchor='w')
        self.label(body,f'{len(self.document.blocks)} blocchi di contenuto','Muted.TLabel').pack(anchor='w',pady=5)
        ttk.Label(body,textvariable=self.page_stats,style='White.TLabel',wraplength=410).pack(anchor='w',pady=(0,10))
        self.label(body,'Prima della pubblicazione, verifica dati tecnici, avvertenze e condizioni legali del prodotto. Le pagine note sono aggiunte automaticamente.','Muted.TLabel',wraplength=420).pack(anchor='w',pady=(0,12))
        ttk.Button(body,text='Esporta PDF…',command=self.export,style='Primary.TButton').pack(fill='x',pady=5)
        ttk.Button(body,text='Apri ultimo PDF esportato',command=self.open_pdf).pack(fill='x',pady=5)
        ttk.Button(body,text='Apri cartella progetto',command=self.open_folder).pack(fill='x',pady=5)

    def clear_preview(self):
        if self.pdf_document is not None:
            self.pdf_document.close();self.pdf_document=None
        self.preview=None;self.preview_revision=-1;self.page_image=None
        self.canvas.delete('all');self.page_label.set('— / —');self.page_stats.set('A5 verticale · SecurSCAN')

    def auto_changed(self):
        if self.auto.get():self.request_preview(force=True)
        elif self._preview_after is not None:self.root.after_cancel(self._preview_after);self._preview_after=None

    def request_preview(self,force=False):
        if self._preview_after is not None:
            self.root.after_cancel(self._preview_after)
            self._preview_after=None
        if not self.project or (not self.auto.get() and not force):return
        if self._future is not None:
            self._requested=True;return
        self._requested=False
        self.preview_state.set('Generazione dell’anteprima PDF…')
        rev=self.revision;project=self.project;config=self.current_config();source=self.document.source()
        self._future=self.executor.submit(make_preview,project,config,source)
        self._future_revision=rev

    def poll_jobs(self):
        if self._future is not None and self._future.done():
            future=self._future;rev=self._future_revision;self._future=None
            try:
                result=future.result()
                if rev==self.revision:
                    if self.pdf_document is not None:self.pdf_document.close()
                    self.preview=result;self.pdf_document=pdfium.PdfDocument(result.data);self.preview_revision=rev
                    self.preview_state.set('Anteprima aggiornata · PDF reale')
                    self.page_stats.set(f'{result.pages} pagine · {result.notes} ' + ('nota' if result.notes == 1 else 'note') + ' · A5')
                    if self.outline.exists('notes'):self.outline.item('notes',text=f'Note automatiche ({result.notes})')
                    self.page=min(max(1,self.page),result.pages)
                    if self.follow.get():self.follow_selected()
                    else:self.draw_preview()
            except Exception as exc:
                if rev==self.revision:
                    self.preview_state.set('Anteprima non aggiornata: '+str(exc).replace('\n',' ')[:280])
            if self._requested:
                self._requested=False;self.request_preview(force=True)
        if self._export_future is not None and self._export_future.done():
            future=self._export_future;self._export_future=None
            try:
                path,pages,notes=future.result();self.last_pdf=path;self.footer_status.set(f'PDF esportato · {path.name} · {pages} pagine')
                if messagebox.askyesno('PDF esportato',f'Pagine totali  {pages}\nPagine per appunti  {notes}\n\nAprire il PDF?',parent=self.root):self.open_pdf()
            except Exception as exc:
                self.footer_status.set('Esportazione non riuscita.');messagebox.showerror('Errore di esportazione',str(exc),parent=self.root)
        self.root.after(100,self.poll_jobs)

    def follow_selected(self):
        if not self.follow.get() or not self.preview:return
        p=self.preview;i=self.index();target=None
        if i is not None and self.preview_revision==self.revision:
            mapping=self.document.node_indices();node=mapping.get(i)
            if node is not None:
                target=p.block_pages.get(node)
                if target is None:
                    preceding=[key for key in p.block_pages if key<=node]
                    if preceding:target=p.block_pages[max(preceding)]
        elif self.selected=='cover':target=1
        elif self.selected=='logo':target=2
        elif self.selected=='front':target=3 if self.front_matter.get() else p.toc_page
        elif self.selected=='toc':target=p.toc_page
        elif self.selected=='notes':target=p.pages-p.notes if p.notes else p.pages
        elif self.selected=='back':target=p.pages
        if target is not None:self.page=target
        self.draw_preview()

    def navigate(self,delta):
        if self.preview:
            self.page=max(1,min(self.preview.pages,self.page+delta));self.draw_preview()

    def goto_page(self):
        if not self.preview:return
        p=simpledialog.askinteger('Vai a pagina',f'Pagina fisica del PDF (1–{self.preview.pages}):',initialvalue=self.page,minvalue=1,maxvalue=self.preview.pages,parent=self.root)
        if p:self.page=p;self.draw_preview()

    def resize_preview(self,event=None):
        if self._resize_after is not None:self.root.after_cancel(self._resize_after)
        self._resize_after=self.root.after(120,self.draw_preview)

    def preview_wheel(self,event):
        direction=-1 if event.delta>0 else 1
        if self.zoom.get()=='Adatta pagina':self.navigate(direction)
        else:self.canvas.yview_scroll(direction*3,'units')

    def draw_preview(self):
        self._resize_after=None;self.canvas.delete('all')
        w=max(100,self.canvas.winfo_width());h=max(100,self.canvas.winfo_height())
        if not self.preview or not self.pdf_document:
            self.canvas.create_text(w/2,h/2,text='L’anteprima del manuale apparirà qui.',fill=MUTED,font=('Segoe UI',11),width=w-30);return
        try:
            page=self.pdf_document[self.page-1]
            try:pw,ph=page.get_size()
            finally:page.close()
            zoom=self.zoom.get()
            scale=min((w-24)/pw,(h-24)/ph) if zoom=='Adatta pagina' else ((w-24)/pw if zoom=='Adatta larghezza' else float(zoom.rstrip('%'))/100*96/72)
            scale=max(.15,min(4,scale))
            image=render_page(self.pdf_document,self.page,scale)
            self.page_image=ImageTk.PhotoImage(image,master=self.root)
            iw,ih=image.size;x=max(12,(w-iw)/2);y=max(12,(h-ih)/2)
            self.canvas.create_rectangle(x+3,y+3,x+iw+4,y+ih+4,fill='#A9B6C2',outline='')
            self.canvas.create_image(x,y,image=self.page_image,anchor='nw')
            self.canvas.configure(scrollregion=(0,0,max(w,x+iw+13),max(h,y+ih+13)));self.canvas.xview_moveto(0);self.canvas.yview_moveto(0)
            self.page_label.set(f'{self.page} / {self.preview.pages}')
        except Exception as exc:self.preview_state.set('Errore visualizzazione: '+str(exc))

    def export(self):
        if self._export_future is not None:
            messagebox.showinfo('Esportazione','Un’esportazione è già in corso.',parent=self.root);return
        if not self.save():return
        OUTPUT_DIR.mkdir(parents=True,exist_ok=True)
        dest=filedialog.asksaveasfilename(title='Esporta manuale PDF',initialdir=str(OUTPUT_DIR),initialfile=self.project.name+'.pdf',defaultextension='.pdf',filetypes=[('PDF','*.pdf')],parent=self.root)
        if not dest:return
        dest=Path(dest);project=self.project;config=self.current_config();source=self.document.source()
        ready=self.preview if self.preview_revision==self.revision else None
        def job():
            if ready is not None:
                atomic_bytes(dest,ready.data);return dest,ready.pages,ready.notes
            result=build_manual(project,dest,draft=(config,source));return result.path,result.pages,result.notes
        self.footer_status.set('Esportazione PDF in corso…');self._export_future=self.executor.submit(job)

    def open_pdf(self):
        if not self.last_pdf:
            messagebox.showinfo('PDF','Esporta prima un PDF.',parent=self.root);return
        try:open_path(self.last_pdf)
        except OSError as exc:messagebox.showerror('PDF',str(exc),parent=self.root)

    def open_guide(self):
        try:
            open_path(GUIDE_PATH)
        except OSError:
            messagebox.showerror('Guida', 'Apri Guida_Manual_Builder.pdf dalla cartella del programma con un lettore PDF.', parent=self.root)

    def open_folder(self):
        try:open_path(self.project or PROJECTS_DIR)
        except OSError as exc:messagebox.showerror('Cartella',str(exc),parent=self.root)

    def close(self):
        if self._export_future is not None and not self._export_future.done():
            messagebox.showinfo('Esportazione','Attendi la conclusione dell’esportazione prima di chiudere.',parent=self.root);return
        if not self.can_switch():return
        if self.pdf_document is not None:self.pdf_document.close()
        self.executor.shutdown(wait=False,cancel_futures=True);self.root.destroy()


def main():
    root=tk.Tk();App(root);root.mainloop()


if __name__=='__main__':main()
