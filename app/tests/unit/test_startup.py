"""Headless tests. The installer uses temporary files and a simulated pip."""
import queue
import runpy
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pypdf import PdfReader
from securitaly_manual_builder.paths import DEFAULT_TEMPLATE_DIR
from securitaly_manual_builder.presentation.desktop import App

APP = Path(__file__).resolve().parents[2]


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "Cartella di prova"
        env = root / ".venv"
        scripts = env / "Scripts"
        scripts.mkdir(parents=True)
        self.boot = runpy.run_path(str(APP / "avvio.pyw"))["main"].__globals__
        self.boot.update(APP=root, ENV=env, STAMP=env/"ready", LOG=root/"log",
                         PYTHON=scripts/"python.exe", EDITOR=scripts/"pythonw.exe",
                         WINDOWS=True)
        self.events = queue.Queue()

    def test_setup_deps_and_offline_reopen(self):
        b = self.boot
        self.assertFalse(b["installed"]())
        with patch.object(subprocess, "run") as run:
            b["configure"](self.events)
        self.assertEqual([self.events.get_nowait()[0] for _ in range(4)],
                         ["progress", "progress", "progress", "done"])
        self.assertEqual(run.call_count, 3)
        deps = tomllib.loads(b["PROJECT"].read_text("utf-8"))["project"]["dependencies"]
        self.assertEqual(run.call_args_list[1].args[0][-len(deps):], deps)
        for key in ["PYTHON", "EDITOR"]:
            b[key].touch()
        self.assertTrue(b["installed"]())
        with patch.object(subprocess, "Popen") as popen:
            b["start_editor"]()
        cmd = popen.call_args.args[0]
        self.assertEqual(cmd[0], str(b["EDITOR"]))
        self.assertEqual(cmd[-1], "--editor")
        self.assertIn("-I", cmd)
        self.assertNotIn("pip", cmd)
        b["STAMP"].write_text("vecchio", encoding="ascii")
        self.assertFalse(b["installed"]())

    def test_failed_install_keeps_retry_available(self):
        b = self.boot
        b["STAMP"].touch()
        with patch.object(subprocess, "run", side_effect=[None, subprocess.CalledProcessError(1, "pip")]):
            b["configure"](self.events)
        self.assertEqual(self.events.get_nowait()[0], "progress")
        self.assertEqual(self.events.get_nowait()[0], "progress")
        self.assertEqual(self.events.get_nowait()[0], "error")
        self.assertFalse(b["STAMP"].exists())
        self.assertIn("CalledProcessError", b["LOG"].read_text("utf-8"))

    def test_missing_metadata_reports_error(self):
        self.boot["PROJECT"] = self.boot["APP"] / "missing.toml"
        self.boot["configure"](self.events)
        self.assertEqual(self.events.get_nowait()[0], "error")

    def test_repeat_save_keeps_previous_backup(self):
        app = App.__new__(App)
        app.project = self.boot["APP"]
        app.saved_snapshot = None
        app.current_config = lambda: {"title": "Prova"}
        app.document = Mock()
        app.document.source.return_value = "# Nuovo"
        app.save_state = Mock()
        app.footer_status = Mock()
        (app.project / "content.md").write_text("# Prima")
        (app.project / "manual.json").write_text("{}")
        self.assertTrue(app.save())
        self.assertTrue(app.save())
        self.assertEqual((app.project / "content.md.bak").read_text(), "# Prima")
        self.assertEqual((app.project / "manual.json.bak").read_text(), "{}")

    def test_note_colors(self):
        pdf = PdfReader(DEFAULT_TEMPLATE_DIR / "fixed_pages.pdf")
        for page in [pdf.pages[2], pdf.pages[3]]:
            stream = page.get_contents().get_data()
            self.assertIn(b"0.058824 0.619608 0.835294", stream)
            self.assertNotIn(b"0.529 0.533 0.529 rg", stream)


if __name__ == "__main__":
    unittest.main()
