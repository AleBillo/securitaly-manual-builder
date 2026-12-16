"""Install the local Python environment on first use and open Manual Builder."""
import hashlib
import os
from pathlib import Path
import queue
import struct
import subprocess
import sys
import threading
import traceback

APP = Path(__file__).resolve().parent
PROJECT = APP / "pyproject.toml"
ENV = APP / ".venv"
WINDOWS = os.name == "nt"
PYTHON = ENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
EDITOR = PYTHON.with_name("pythonw.exe") if WINDOWS else PYTHON
ICON = APP / "src/securitaly_manual_builder/resources/manual.ico"
STAMP = ENV / "manual-builder.ready"
LOG = APP / "installazione.log"
GUIDE = APP.parent / "Guida_Manual_Builder.pdf"
TITLE = "SECURITALY  |  Manual Builder"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def supported():
    return sys.version_info[:2] in ((3, 12), (3, 13)) and struct.calcsize("P") == 8


def fingerprint():
    return hashlib.sha256(PROJECT.read_bytes() + sys.executable.encode("utf-8")).hexdigest()


def installed():
    try:
        return (PYTHON.is_file() and EDITOR.is_file()
                and STAMP.read_text("ascii") == fingerprint())
    except OSError:
        return False


def record_problem():
    try:
        with LOG.open("a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
    except OSError:
        pass


def start_editor():
    return subprocess.Popen([str(EDITOR), "-I", "-B", str(Path(__file__).resolve()), "--editor"],
                            cwd=APP, creationflags=FLAGS)


def configure(events):
    """Run only the pinned project dependencies. User documents are never passed to pip."""
    try:
        import tomllib
        python = Path(sys.executable)
        if WINDOWS:
            python = python.with_name("python.exe")
        deps = tomllib.loads(PROJECT.read_text("utf-8"))["project"]["dependencies"]
        verify = ("import sys; sys.path.insert(0,'src'); import tkinter, PIL.ImageTk, "
                  "pypdfium2, pypdf, reportlab, markdown_it; "
                  "import securitaly_manual_builder.presentation.desktop")
        stages = [
            ("Preparo la cartella di lavoro…", [python, "-I", "-m", "venv", ENV]),
            ("Scarico e installo i componenti…",
             [PYTHON, "-I", "-m", "pip", "install", "--disable-pip-version-check",
              "--only-binary=:all:", "--no-input", *deps]),
            ("Controllo l’installazione…", [PYTHON, "-I", "-B", "-c", verify]),
        ]
        with LOG.open("w", encoding="utf-8") as stream:
            STAMP.unlink(missing_ok=True)
            for i, (label, cmd) in enumerate(stages, 1):
                events.put(("progress", f"{i} di 3    {label}"))
                print(label, file=stream, flush=True)
                subprocess.run([str(s) for s in cmd], cwd=APP, stdout=stream, stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL, check=True, creationflags=FLAGS)
        STAMP.write_text(fingerprint(), encoding="ascii")
        events.put(("done", ""))
    except OSError:
        record_problem()
        events.put(("error", "Controlla di aver estratto tutto lo ZIP in una cartella modificabile, ad esempio Documenti."))
    except Exception:
        record_problem()
        events.put(("error", "Controlla la connessione Internet e riprova. Se il problema continua, invia al supporto IT il file app\\installazione.log."))


def wizard(tk, ttk, messagebox):
    root = tk.Tk()
    root.title(TITLE)
    root.configure(bg="white")
    root.resizable(False, False)
    if WINDOWS and ICON.is_file():
        try:
            root.iconbitmap(str(ICON))
        except tk.TclError:
            pass
    head = tk.Frame(root, bg="#12334B", padx=26, pady=17)
    head.pack(fill="x")
    tk.Label(head, text="SECURITALY", font=("Segoe UI", 13, "bold"), fg="#60D4FF",
             bg="#12334B").pack(side="left")
    tk.Label(head, text="   |   Manual Builder", font=("Segoe UI", 13, "bold"),
             fg="white", bg="#12334B").pack(side="left")
    tk.Frame(root, bg="#0F9ED5", height=3).pack(fill="x")
    body = tk.Frame(root, padx=26, pady=23, bg="white")
    body.pack(fill="both")
    tk.Label(body, text="Prima configurazione", bg="white", fg="#12334B",
             font=("Segoe UI", 16, "bold")).pack(anchor="w")
    info = ("Ti serve Internet per scaricare i componenti del programma. "
            "Il manuale di esempio si aprirà al termine. Dalla prossima volta potrai lavorare anche offline.")
    tk.Label(body, text=info, wraplength=440, justify="left", bg="white",
             font=("Segoe UI", 11), fg="#283F51").pack(anchor="w", pady=(8, 15))
    status = tk.StringVar(value="Per iniziare scegli Installa e avvia.")
    tk.Label(body, textvariable=status, wraplength=440, justify="left", fg="#0877A4",
             bg="white", font=("Segoe UI", 10, "bold")).pack(anchor="w")
    bar = ttk.Progressbar(body, mode="indeterminate", length=440)
    bar.pack(fill="x", pady=(8, 20))
    actions = tk.Frame(body, bg="white")
    actions.pack(fill="x")
    events = queue.Queue()
    busy = False

    def close():
        if not busy:
            root.destroy()
        else:
            messagebox.showinfo(TITLE, "Attendi la fine dell’installazione.", parent=root)

    def poll():
        nonlocal busy
        try:
            event, text = events.get_nowait()
        except queue.Empty:
            root.after(100, poll)
            return
        if event == "progress":
            status.set(text)
            root.after(100, poll)
            return
        busy = False
        bar.stop()
        if event == "done":
            try:
                start_editor()
                root.destroy()
                return
            except OSError:
                record_problem()
                text = "Non riesco ad aprire l’editor. Riprova o contatta il supporto IT."
        status.set(text)
        install.config(text="Riprova", state="normal")
        cancel.config(state="normal")

    def open_guide():
        try:
            os.startfile(str(GUIDE))
        except OSError:
            messagebox.showerror("Guida", "Apri Guida_Manual_Builder.pdf dalla cartella del programma con un lettore PDF.", parent=root)

    def install_now():
        nonlocal busy
        if busy:
            return
        busy = True
        install.config(state="disabled")
        cancel.config(state="disabled")
        bar.start(16)
        threading.Thread(target=configure, args=(events,), daemon=True).start()
        root.after(100, poll)

    install = tk.Button(actions, text="Installa e avvia", command=install_now, bg="#087EB2",
                        activebackground="#066889", fg="white", activeforeground="white",
                        font=("Segoe UI", 11, "bold"), bd=0, padx=16, pady=8)
    install.pack(side="right")
    cancel = ttk.Button(actions, text="Annulla", command=close)
    cancel.pack(side="right", padx=8)
    if WINDOWS and GUIDE.is_file():
        ttk.Button(actions, text="Guida", command=open_guide).pack(side="left")
    root.protocol("WM_DELETE_WINDOW", close)
    root.update_idletasks()
    left = max(0, (root.winfo_screenwidth()-root.winfo_reqwidth())//2)
    top = max(0, (root.winfo_screenheight()-root.winfo_reqheight())//2)
    root.geometry(f"+{left}+{top}")
    root.mainloop()


def main():
    if not supported():
        return 2
    try:
        import tkinter as tk
        from tkinter import messagebox, ttk
    except ImportError:
        return 2
    if WINDOWS:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Securitaly.ManualBuilder")
    if "--editor" in sys.argv:
        sys.path.insert(0, str(APP / "src"))
        try:
            from securitaly_manual_builder.presentation.desktop import main as launch
            launch()
        except Exception:
            record_problem()
            try:
                STAMP.unlink(missing_ok=True)
            except OSError:
                pass
            messagebox.showerror(TITLE, "Impossibile aprire l’editor. Riapri Manual Builder per ripristinare i componenti. I progetti restano nella cartella data.")
        return 0
    if installed():
        try:
            child = start_editor()
            try:
                code = child.wait(timeout=1.5)
            except subprocess.TimeoutExpired:
                return 0
            if code == 0:
                return 0
        except OSError:
            record_problem()
    wizard(tk, ttk, messagebox)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
