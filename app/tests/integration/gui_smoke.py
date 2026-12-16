"""Desktop smoke test; requires a display (on Linux use xvfb-run)."""
import os
import shutil
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import tkinter as tk
from tkinter import ttk

from securitaly_manual_builder.paths import PROJECTS_DIR
from securitaly_manual_builder.presentation.desktop import App


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button(widget,label):
    return next(w for w in descendants(widget) if isinstance(w,ttk.Button) and w.cget('text')==label)


def wait(root,predicate,timeout=25):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        root.update();time.sleep(.03)
        if predicate():return
    raise AssertionError('Timeout')


def main():
    with tempfile.TemporaryDirectory() as tmp:
        source=PROJECTS_DIR/'cell_gate_5_demo';folder=Path(tmp)/'manuale_test';shutil.copytree(source,folder)
        initial=(folder/'content.md').read_bytes()
        root=tk.Tk();app=App(root);root.update()
        root.geometry('1400x850');root.update()
        assert app.load(folder)
        def current():return app.preview is not None and app.preview_revision==app.revision
        wait(root,current)
        assert app.preview.pages==12 and app.preview.toc_page==7
        app.show_step('content')
        def select(index):
            app.selected=f'b{index}';app.select_outline(app.selected);app.block_panel();app.follow_selected();root.update()
        select(11)
        text=app.focus_editor;text.delete('1.0','end');text.insert('1.0','ABC\n\nSeconda riga [100%].');root.update()
        text.tag_add('sel','1.0','1.2');button(app.center.body,'G  Grassetto').invoke();root.update()
        text.tag_remove('sel','1.0','end');text.tag_add('sel','1.1','1.3');button(app.center.body,'C  Corsivo').invoke();root.update()
        kind,data=app.document.blocks[11].info()
        assert kind=='text' and ''.join(v for v,t in data['runs'])=='ABC\n\nSeconda riga [100%].',data
        assert ('B',('bold','italic')) in data['runs'],data
        wait(root,current)
        assert (folder/'content.md').read_bytes()==initial
        select(7);button(app.center.body,'+ Riga').invoke();root.update()
        assert len(app.document.blocks[7].info()[1]['rows'])==7
        # Real form entry updates the underlying Markdown and schedules a fresh PDF.
        entries=[w for w in descendants(app.center.body) if isinstance(w,ttk.Entry)]
        entries[-2].insert(0,'Test GUI');entries[-1].insert(0,'OK');root.update()
        assert ['Test GUI','OK'] in app.document.blocks[7].info()[1]['rows']
        wait(root,current)
        select(12);captions=[w for w in descendants(app.center.body) if isinstance(w,ttk.Entry)]
        captions[0].delete(0,'end');captions[0].insert(0,'Didascalia [test]');root.update()
        assert app.document.blocks[12].info()[1]['images'][0][1]=='Didascalia [test]'
        wait(root,current)
        select(0);app.move(1);root.update();assert app.document.source().startswith('# Guida al menù');app.undo_structure();root.update()
        assert app.document.source().startswith('# Panoramica');wait(root,current)
        app.show_step('details');app.fields['revision'].set('GUI test');root.update();wait(root,current)
        assert app.save();assert (folder/'content.md.bak').exists();assert (folder/'content.md').read_bytes()!=initial
        dest=Path(tmp)/'export.pdf';expected=app.preview.data
        with patch('securitaly_manual_builder.presentation.desktop.filedialog.asksaveasfilename',return_value=str(dest)), patch('securitaly_manual_builder.presentation.desktop.messagebox.askyesno',return_value=False):
            app.export();wait(root,lambda:app._export_future is None)
        assert dest.read_bytes()==expected
        assert app.load(folder);wait(root,current)
        assert app.fields['revision'].get()=='GUI test'
        assert app.document.blocks[12].info()[1]['images'][0][1]=='Didascalia [test]'
        app.executor.shutdown(wait=True,cancel_futures=True);root.destroy()
        print('GUI smoke: apertura, anteprima, grassetto/corsivo, tabella, didascalia, spostamento, annulla, salvataggio, export identico, riapertura: OK')

if __name__=='__main__':main()
