"""Render the real PDF draft, without touching saved project files."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import os
import tempfile

import pypdfium2 as pdfium
from pypdf import PdfReader
from ..core.engine import build_manual


@dataclass(frozen=True)
class Preview:
    data: bytes
    pages: int
    notes: int
    block_pages: dict[int, int]
    toc_page: int


def make_preview(project: Path, config: dict, source: str) -> Preview:
    with TemporaryDirectory(prefix='securitaly-preview-') as tmp:
        result = build_manual(project, Path(tmp)/'preview.pdf', draft=(config, source))
        data = result.path.read_bytes()
    pdf = PdfReader(io.BytesIO(data))
    toc_page = next((i for i,p in enumerate(pdf.pages, 1)
                     if i >= 3 and 'Sommario' in [line.strip() for line in (p.extract_text() or '').splitlines()[:10]]), 3)
    return Preview(data, result.pages, result.notes, result.block_pages, toc_page)


def render_page(document, page_number: int, scale: float):
    page = document[page_number - 1]
    try:
        bitmap = page.render(scale=scale)
        try:
            return bitmap.to_pil().copy()
        finally:
            bitmap.close()
    finally:
        page.close()


def atomic_bytes(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
