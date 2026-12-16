"""Editor Markdown classico per la compatibilità con i vecchi progetti."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from ..core.engine import build_manual, load_project
from ..paths import OUTPUT_DIR, PROJECTS_DIR

PROJECTS = PROJECTS_DIR
OUTPUT = OUTPUT_DIR
TYPES = [("Immagini", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"), ("Tutti i file", "*.*")]


def slug(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_- ") or "manuale"


def open_path(path: Path):
    if sys.platform == "win32":
        os.startfile(str(path))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class App:
    def __init__(self, root):
        self.root = root
        root.title("Securitaly | Manual Builder")
        root.geometry("1040x760")
        root.minsize(800, 570)
        self.project: Path | None = None
        self.config = {}
        self.saved_snapshot = None
        self.last_pdf = None
        self.fields = {key: tk.StringVar() for key in ("title", "model", "revision", "cover_image", "document_type", "cover_subtitle")}
        self.front_matter = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Aprire o creare un manuale.")
        self.project_label = tk.StringVar(value="Nessun manuale aperto")
        self.build_ui()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-s>", lambda event: self.save())
        root.bind("<Control-b>", lambda event: self.wrap_selection("**"))
        if (PROJECTS / "cell_gate_5_demo" / "manual.json").exists():
            self.load(PROJECTS / "cell_gate_5_demo")
        elif (PROJECTS / "esempio" / "manual.json").exists():
            self.load(PROJECTS / "esempio")

    def build_ui(self):
        style = ttk.Style(self.root)
        style.configure("Title.TLabel", font=("Segoe UI", 17, "bold"), foreground="#0F9ED5")
        style.configure("Action.TButton", font=("Segoe UI", 10, "bold"))
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="MANUAL BUILDER", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, textvariable=self.project_label).pack(anchor="w", pady=(2, 10))
        commands = ttk.Frame(outer)
        commands.pack(fill="x", pady=(0, 10))
        for text, command in [("Nuovo manuale", self.new), ("Apri manuale", self.open), ("Salva", self.save), ("Apri cartella", self.open_folder)]:
            ttk.Button(commands, text=text, command=command).pack(side="left", padx=(0, 6))
        self.open_pdf_button = ttk.Button(commands, text="Apri PDF", command=self.open_pdf, state="disabled")
        self.open_pdf_button.pack(side="right", padx=(6, 0))
        ttk.Button(commands, text="Genera PDF", command=self.generate, style="Action.TButton").pack(side="right")
        details = ttk.LabelFrame(outer, text="Dati copertina", padding=10)
        details.pack(fill="x", pady=(0, 10))
        details.columnconfigure(1, weight=1)
        for row, (key, label) in enumerate([("title", "Titolo manuale"), ("model", "Prodotto / modello"), ("revision", "Revisione"), ("cover_image", "Immagine copertina"), ("document_type", "Header destro"), ("cover_subtitle", "Sottotitolo copertina")]):
            ttk.Label(details, text=label).grid(row=row, column=0, sticky="w", padx=(0,10), pady=3)
            ttk.Entry(details, textvariable=self.fields[key], state="readonly" if key=="cover_image" else "normal").grid(row=row, column=1, sticky="ew", pady=3)
            if key == "cover_image":
                ttk.Button(details, text="Scegli...", command=lambda: self.add_image(cover=True)).grid(row=row, column=2, padx=(8, 3))
                ttk.Button(details, text="Rimuovi", command=lambda: self.fields["cover_image"].set("")).grid(row=row, column=3, padx=(3, 0))
        ttk.Checkbutton(details, text="Includi le pagine iniziali standard (legali, contatti e informazioni)", variable=self.front_matter).grid(row=6,column=0,columnspan=4,sticky="w",pady=(4,0))
        editor_box = ttk.LabelFrame(outer, text="Contenuto del manuale", padding=8)
        editor_box.pack(fill="both", expand=True)
        toolbar = ttk.Frame(editor_box)
        toolbar.pack(fill="x", pady=(0, 6))
        buttons = [("Sezione", lambda: self.heading(1)), ("Sottosezione", lambda: self.heading(2)),
                   ("Sotto-livello", lambda: self.heading(3)), ("Grassetto", lambda: self.wrap_selection("**")),
                   ("Corsivo", lambda: self.wrap_selection("*")), ("Elenco", lambda: self.insert_block("- Primo punto\n- Secondo punto")),
                   ("Tabella", lambda: self.insert_block("| Parametro | Valore |\n| --- | --- |\n| Da compilare | Da compilare |")),
                   ("Avvertenza", lambda: self.insert_block("> ATTENZIONE: inserire il testo.")),
                   ("Immagine", lambda: self.add_image(cover=False)), ("2-3 immagini", self.add_gallery)]
        # Two rows fit on smaller screens.
        for i, (text, command) in enumerate(buttons):
            ttk.Button(toolbar, text=text, command=command).grid(row=i//5, column=i%5, sticky="ew", padx=2, pady=2)
        text_area = ttk.Frame(editor_box)
        text_area.pack(fill="both", expand=True)
        self.editor = tk.Text(text_area, undo=True, wrap="word", font=("Consolas", 11), padx=10, pady=8)
        self.editor.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(text_area, orient="vertical", command=self.editor.yview)
        scroll.pack(side="right", fill="y")
        self.editor.configure(yscrollcommand=scroll.set)
        ttk.Label(editor_box, text="I pulsanti inseriscono la formattazione. Il PDF impagina e numera automaticamente.", wraplength=690).pack(anchor="w", pady=(5,0))
        ttk.Label(outer, textvariable=self.status, wraplength=850).pack(fill="x", pady=(8,0))

    def snapshot(self):
        return (tuple(self.fields[k].get() for k in self.fields), self.front_matter.get(), self.editor.get("1.0", "end-1c"))

    def can_switch(self):
        if self.project and self.snapshot() != self.saved_snapshot:
            reply = messagebox.askyesnocancel("Modifiche non salvate", "Salvare le modifiche prima di continuare?")
            if reply is None:
                return False
            if reply and not self.save():
                return False
        return True

    def load(self, folder):
        try:
            config, source = load_project(folder)
        except Exception as exc:
            messagebox.showerror("Impossibile aprire il manuale", str(exc)); return
        self.project, self.config = folder.resolve(), config
        for key in self.fields:
            self.fields[key].set(config.get(key, {"document_type":"Manuale utente e installazione", "cover_subtitle":"MANUALE UTENTE"}.get(key,"")))
        self.front_matter.set(config.get("include_front_matter", True))
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", source)
        self.editor.edit_reset()
        self.saved_snapshot = self.snapshot()
        self.last_pdf = None
        self.open_pdf_button.configure(state="disabled")
        self.project_label.set(f"Progetto: {self.project.name}")
        self.status.set(str(self.project))

    def new(self):
        if not self.can_switch(): return
        name = simpledialog.askstring("Nuovo manuale", "Nome del prodotto o del progetto:", parent=self.root)
        if not name or not name.strip(): return
        folder = PROJECTS / slug(name)
        try:
            folder.mkdir(parents=True, exist_ok=False)
            (folder / "images").mkdir()
            config = {"title": "SecurSCAN " + name.strip(), "model": name.strip(), "revision": "", "cover_image": "", "document_type":"Manuale utente e installazione", "cover_subtitle":"MANUALE UTENTE", "include_front_matter":True}
            (folder / "manual.json").write_text(json.dumps(config, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
            (folder / "content.md").write_text("# Informazioni generali\n\nInserire la descrizione del prodotto.\n", encoding="utf-8")
        except FileExistsError:
            messagebox.showerror("Progetto esistente", "Esiste gia un progetto con questo nome. Usare Apri manuale o scegliere un altro nome."); return
        except OSError as exc:
            messagebox.showerror("Errore", str(exc)); return
        self.load(folder)

    def open(self):
        if not self.can_switch(): return
        folder = filedialog.askdirectory(initialdir=str(PROJECTS), title="Seleziona la cartella del manuale")
        if folder: self.load(Path(folder))

    def save(self):
        if not self.project:
            messagebox.showinfo("Nessun progetto", "Creare o aprire un manuale."); return False
        values = {key: var.get().strip() for key, var in self.fields.items()}
        source = self.editor.get("1.0", "end-1c")
        if not values["title"] or not source.strip():
            messagebox.showerror("Dati mancanti", "Inserire titolo e contenuto del manuale."); return False
        try:
            values["include_front_matter"] = self.front_matter.get()
            self.config.update(values)
            (self.project / "manual.json").write_text(json.dumps(self.config, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
            (self.project / "content.md").write_text(source, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Salvataggio non riuscito", str(exc)); return False
        self.saved_snapshot = self.snapshot()
        self.status.set("Modifiche salvate.")
        return True

    def open_folder(self):
        try: open_path(self.project or PROJECTS)
        except OSError as exc: messagebox.showerror("Errore", str(exc))

    def heading(self, level):
        text = simpledialog.askstring("Titolo", "Inserire il titolo, senza numerazione:", parent=self.root)
        if text and text.strip(): self.insert_block("#"*level+" "+text.strip())

    def insert_block(self, text):
        self.editor.insert("insert", "\n\n"+text+"\n\n")
        self.editor.focus_set()

    def wrap_selection(self, marker):
        try:
            start, end = self.editor.index("sel.first"), self.editor.index("sel.last")
            text = self.editor.get(start,end)
            self.editor.delete(start,end); self.editor.insert(start,marker+text+marker)
        except tk.TclError:
            self.editor.insert("insert", marker+"testo"+marker)
        self.editor.focus_set()

    def add_image(self, cover):
        if not self.project:
            messagebox.showinfo("Nessun progetto", "Creare o aprire un manuale."); return
        file = filedialog.askopenfilename(title="Seleziona immagine", filetypes=TYPES)
        if not file: return
        source = Path(file)
        if source.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}:
            messagebox.showerror("Formato non supportato", "Selezionare un'immagine PNG, JPG o altro formato supportato."); return
        try:
            folder = self.project / "images"
            folder.mkdir(exist_ok=True)
            target = folder / (slug(source.stem)+source.suffix.lower())
            n = 2
            while target.exists() and target.resolve() != source.resolve():
                target = folder / (slug(source.stem)+f"_{n}"+source.suffix.lower()); n += 1
            if target.resolve() != source.resolve(): shutil.copy2(source,target)
            rel = target.relative_to(self.project).as_posix()
            if cover:
                self.fields["cover_image"].set(rel)
            else:
                caption = simpledialog.askstring("Didascalia", "Inserire la didascalia (facoltativa):", parent=self.root)
                if caption is None: return
                caption = caption.replace("\\", "\\\\").replace("[", "\\[").replace("]", "\\]")
                self.insert_block(f"![{caption}]({rel})")
            self.status.set(f"Immagine importata: {rel}")
        except OSError as exc:
            messagebox.showerror("Importazione non riuscita", str(exc))

    def add_gallery(self):
        if not self.project:
            messagebox.showinfo("Nessun progetto", "Creare o aprire un manuale."); return
        files = filedialog.askopenfilenames(title="Seleziona 2 o 3 immagini", filetypes=TYPES)
        if not files: return
        if len(files) not in (2,3):
            messagebox.showerror("Numero immagini", "Selezionare due o tre immagini."); return
        refs=[]
        try:
            folder=self.project/"images"; folder.mkdir(exist_ok=True)
            for file in files:
                src=Path(file)
                if src.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}:
                    raise ValueError("Formato immagine non supportato: "+src.name)
                target=folder/(slug(src.stem)+src.suffix.lower()); n=2
                while target.exists() and target.resolve()!=src.resolve():
                    target=folder/(slug(src.stem)+f"_{n}"+src.suffix.lower()); n+=1
                if target.resolve()!=src.resolve(): shutil.copy2(src,target)
                refs.append(f"![]({target.relative_to(self.project).as_posix()})")
            self.insert_block(" ".join(refs))
            self.status.set("Immagini affiancate importate.")
        except (OSError,ValueError) as exc: messagebox.showerror("Errore importazione", str(exc))

    def generate(self):
        if not self.save(): return
        OUTPUT.mkdir(parents=True, exist_ok=True)
        dest = filedialog.asksaveasfilename(title="Salva PDF", initialdir=str(OUTPUT), initialfile=self.project.name+".pdf", defaultextension=".pdf", filetypes=[("Documento PDF", "*.pdf")])
        if not dest: return
        self.status.set("Generazione del manuale...")
        self.root.update_idletasks()
        try:
            result = build_manual(self.project, dest)
        except Exception as exc:
            self.status.set("Generazione non riuscita.")
            messagebox.showerror("Errore di generazione", str(exc)); return
        self.last_pdf = result.path
        self.open_pdf_button.configure(state="normal")
        self.status.set(f"PDF generato | {result.pages} pagine | {result.notes} pagine note | {result.path}")
        if messagebox.askyesno("PDF generato", f"Pagine totali: {result.pages}\nPagine note aggiunte: {result.notes}\n\nAprire il PDF?"):
            self.open_pdf()

    def open_pdf(self):
        if self.last_pdf:
            try: open_path(self.last_pdf)
            except OSError as exc: messagebox.showerror("Errore", str(exc))

    def close(self):
        if self.can_switch(): self.root.destroy()


def main():
    PROJECTS.mkdir(parents=True, exist_ok=True)
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
