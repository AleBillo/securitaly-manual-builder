"""Local, reusable Markdown-to-PDF manual engine. No network services."""
from __future__ import annotations

import io
import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.sax.saxutils import escape, quoteattr

from markdown_it import MarkdownIt
from markdown_it.tree import SyntaxTreeNode
from PIL import Image as PILImage
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, PageBreak,
    NextPageTemplate, Image, KeepTogether, LongTable, TableStyle,
    ListFlowable, ListItem, HRFlowable, Table,
)
from reportlab.platypus.tableofcontents import TableOfContents
from ..paths import DEFAULT_THEME_PATH
from .blocks import markdown_parser
from ..resources.templates.default.layout import PageLayout

THEME_PATH = DEFAULT_THEME_PATH
W, H = A5


@dataclass(frozen=True)
class BuildResult:
    path: Path
    pages: int
    notes: int
    block_pages: dict[int, int] = field(default_factory=dict)


def note_count(total_without_notes: int) -> int:
    return (-total_without_notes) % 4


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Impossibile leggere {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Il file {path.name} deve contenere un oggetto JSON.")
    return data


def load_project(project: Path) -> tuple[dict, str]:
    config = read_json(project / "manual.json")
    for key in ("title", "model", "revision", "cover_image", "document_type", "cover_subtitle"):
        if not isinstance(config.get(key, ""), str):
            raise ValueError(f"Il campo {key} deve essere un testo.")
    if not isinstance(config.get("include_front_matter", True), bool):
        raise ValueError("include_front_matter deve essere true o false.")
    if not config.get("title", "").strip():
        raise ValueError("Inserire il titolo del manuale.")
    try:
        source = (project / "content.md").read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError(f"File content.md non disponibile: {exc}") from exc
    if not source.strip():
        raise ValueError("Il contenuto del manuale e vuoto.")
    return config, source


def local_asset(base: Path, src: str) -> Path:
    src = unquote(src)
    if urlsplit(src).scheme or src.startswith(("/", "\\")):
        raise ValueError(f"Usare un percorso relativo locale per l'immagine: {src}")
    path = (base / src).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError(f"L'immagine deve trovarsi nella cartella del manuale: {src}")
    if not path.is_file():
        raise ValueError(f"Immagine non trovata: {src}\nCartella: {base}")
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}:
        raise ValueError(f"Formato immagine non supportato: {src}. Usare PNG o JPG.")
    return path


def register_fonts() -> tuple[str, str, str, str]:
    if "Manual-Regular" in pdfmetrics.getRegisteredFontNames():
        return ("Manual-Regular", "Manual-Bold", "Manual-Italic", "Manual-BoldItalic")
    windows = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    candidates = [
        (windows, ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf")),
        (Path("/usr/share/fonts/truetype/crosextra"), ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf")),
        (windows, ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf")),
        (Path("/usr/share/fonts/truetype/dejavu"), ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf")),
        (Path("/Library/Fonts"), ("Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf")),
    ]
    names = ("Manual-Regular", "Manual-Bold", "Manual-Italic", "Manual-BoldItalic")
    for folder, files in candidates:
        if all((folder / f).is_file() for f in files):
            for name, file in zip(names, files):
                pdfmetrics.registerFont(TTFont(name, str(folder / file)))
            pdfmetrics.registerFontFamily(names[0], normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3])
            return names
    return ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique")


def plain(node) -> str:
    if node.type in ("text", "text_special", "code_inline"):
        return node.content
    if node.type in ("softbreak", "hardbreak"):
        return " "
    if node.type == "html_inline":
        return "" if node.content in ("<b>","</b>","<i>","</i>") else node.content
    return "".join(plain(child) for child in node.children)


def inline(node) -> str:
    kind = node.type
    if kind in ("text", "text_special"):
        return escape(node.content)
    if kind == "html_inline":
        return node.content if node.content in ("<b>","</b>","<i>","</i>") else escape(node.content)
    if kind == "code_inline":
        return '<font face="Courier">' + escape(node.content) + '</font>'
    if kind == "softbreak":
        return " "
    if kind == "hardbreak":
        return "<br/>"
    if kind == "image":
        raise ValueError("Inserire ogni immagine su una riga separata, con una riga vuota prima e dopo.")
    content = "".join(inline(c) for c in node.children)
    if kind == "strong":
        return f"<b>{content}</b>"
    if kind == "em":
        return f"<i>{content}</i>"
    if kind == "link":
        url = str(node.attrs.get("href", ""))
        if urlsplit(url).scheme.lower() in ("http", "https", "mailto"):
            return f'<link href={quoteattr(url)} color="#154478"><u>{content}</u></link>'
    return content


class ManualDoc(BaseDocTemplate):
    def __init__(self, out, renderer, total_pages):
        self.renderer = renderer
        self.total_pages = total_pages
        super().__init__(out, pagesize=A5, title=renderer.config["title"],
                         author=renderer.theme["brand"],
                         subject="Manuale tecnico", allowSplitting=1)
        r = renderer
        def full_frame(name):
            return Frame(r.margin, r.bottom, r.width, H-r.top-r.bottom,
                         id=name, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([
            PageTemplate(id="cover", frames=[full_frame("cover")], onPage=r.draw_cover),
            PageTemplate(id="body", frames=[full_frame("body")], onPage=r.draw_body),
            PageTemplate(id="inside", frames=[full_frame("inside")], onPage=r.draw_fixed),
            PageTemplate(id="notes", frames=[full_frame("notes")], onPage=r.draw_fixed),
            PageTemplate(id="back", frames=[full_frame("back")], onPage=r.draw_fixed),
        ])

    def beforeDocument(self):
        self.block_pages = {}

    def afterFlowable(self, flowable):
        index = getattr(flowable, "manual_block_index", None)
        if index is not None:
            self.block_pages.setdefault(index, self.page)
        if hasattr(flowable, "toc_entry"):
            level, text, key = flowable.toc_entry
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=False)
            self.notify("TOCEntry", (level, escape(text), self.page-2, key))


class Renderer(PageLayout):
    def __init__(self, project: Path, theme_path: Path, draft: tuple[dict, str] | None = None):
        self.project = project
        self.config, self.source = load_project(project) if draft is None else draft
        if not self.config.get("title", "").strip():
            raise ValueError("Inserire il titolo del manuale.")
        self.theme = read_json(theme_path)
        self.theme_path = theme_path
        t = self.theme
        self.blue, self.dark, self.light = (colors.HexColor(t[k]) for k in ("blue", "dark", "light"))
        self.margin = float(t["margin_mm"]) * mm
        self.top = float(t["top_mm"]) * mm
        self.bottom = float(t["bottom_mm"]) * mm
        self.width = W - 2*self.margin
        if self.width < 80*mm or H-self.top-self.bottom < 100*mm or min(self.margin, self.top, self.bottom) < 10*mm:
            raise ValueError("Margini del template non validi.")
        self.font, self.bold, self.italic, self.bolditalic = register_fonts()
        base = ParagraphStyle("body", fontName=self.font, fontSize=float(t["body_font_pt"]),
                              leading=float(t["body_leading_pt"]), textColor=self.dark,
                              spaceAfter=7, splitLongWords=1, allowWidows=0, allowOrphans=0, alignment=TA_JUSTIFY)
        self.styles = {"body": base}
        def style(name, **kwargs):
            self.styles[name] = ParagraphStyle(name, parent=base, **kwargs)
        style("h1", fontName=self.bold, fontSize=16, leading=20, textColor=self.dark,
              spaceBefore=15, spaceAfter=9, keepWithNext=True)
        style("h2", fontName=self.bold, fontSize=14, leading=18, textColor=self.dark,
              spaceBefore=12, spaceAfter=6, keepWithNext=True)
        style("h3", fontName=self.bold, fontSize=12, leading=16, textColor=self.dark,
              spaceBefore=10, spaceAfter=5, keepWithNext=True)
        style("toc_title", fontName=self.bold, fontSize=14, leading=18, textColor=self.dark, alignment=TA_CENTER, spaceAfter=14, keepWithNext=True)
        style("front_title", fontName=self.font, fontSize=12, leading=16, textColor=self.blue, spaceAfter=10, keepWithNext=True)
        for level in range(3):
            style(f"toc{level}", fontName=self.bold if level < 2 else self.font,
                  fontSize=10, leading=14, leftIndent=level*11,
                  spaceBefore=3 if level == 0 else 1, spaceAfter=4, alignment=TA_LEFT)
        style("caption", fontName=self.italic, fontSize=9, leading=12, alignment=TA_CENTER,
              spaceBefore=5, spaceAfter=8)
        style("cell", fontSize=9, leading=12, spaceAfter=0, alignment=TA_LEFT)
        style("cell_first", fontName=self.bold, fontSize=9, leading=12, spaceAfter=0, alignment=TA_CENTER)
        style("th", fontName=self.bold, fontSize=9, leading=12, textColor=colors.white, spaceAfter=0, alignment=TA_CENTER)
        style("quote", backColor=self.light, borderColor=self.blue, borderWidth=0.5,
              borderPadding=8, leftIndent=9, rightIndent=9, spaceBefore=4, spaceAfter=8)
        style("code", fontName="Courier", fontSize=8.5, leading=12, backColor=self.light,
              borderPadding=6, leftIndent=7, rightIndent=7, spaceBefore=4, spaceAfter=7)
        self.tree = SyntaxTreeNode(markdown_parser().parse(self.source))
        if not any(n.type == "heading" and n.tag == "h1" for n in self.tree.children):
            raise ValueError("Il manuale deve contenere almeno una sezione con '# Titolo'.")
        self.cover_path = local_asset(project, self.config["cover_image"]) if self.config.get("cover_image", "").strip() else None
        self.fixed_path = theme_path.parent / t["fixed_pages"]
        if not self.fixed_path.is_file():
            raise ValueError("File grafico fisso mancante: " + str(self.fixed_path))

    def p(self, text, style="body"):
        return Paragraph(text, self.styles[style])

    def picture(self, image_node, max_width):
        path = local_asset(self.project, str(image_node.attrs.get("src", "")))
        with PILImage.open(path) as im:
            iw, ih = im.size
        maxw = min(max_width, float(self.theme["image_max_width_mm"])*mm)
        maxh = min(float(self.theme["image_max_height_mm"])*mm, H-self.top-self.bottom-25*mm)
        scale = min(maxw/iw, maxh/ih)
        item = Image(str(path), width=iw*scale, height=ih*scale, hAlign="CENTER")
        caption = plain(image_node).strip()
        item.spaceBefore = 4
        item.spaceAfter = 7
        item.keepWithNext = bool(caption)
        return [item, self.p(escape(caption), "caption")] if caption else [item]

    def gallery(self, images, width):
        if len(images)>3:
            raise ValueError("Affiancare al massimo tre immagini per riga.")
        gap = 8
        cellw = (width-gap*(len(images)-1))/len(images)
        cells = []
        for node in images:
            path = local_asset(self.project, str(node.attrs.get("src", "")))
            with PILImage.open(path) as im: iw, ih = im.size
            scale = min(cellw/iw, float(self.theme["gallery_max_height_mm"])*mm/ih)
            item = Image(str(path), width=iw*scale, height=ih*scale, hAlign="CENTER")
            cell = [item]
            caption = plain(node).strip()
            if caption: cell.append(self.p(escape(caption), "caption"))
            cells.append(cell)
        row=[]; widths=[]
        for i,cell in enumerate(cells):
            if i: row.append(""); widths.append(gap)
            row.append(cell); widths.append(cellw)
        table=Table([row],colWidths=widths,hAlign="CENTER",spaceBefore=5,spaceAfter=8)
        table.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
            ("ALIGN",(0,0),(-1,-1),"CENTER"), ("LEFTPADDING",(0,0),(-1,-1),0),
            ("RIGHTPADDING",(0,0),(-1,-1),0), ("TOPPADDING",(0,0),(-1,-1),0),
            ("BOTTOMPADDING",(0,0),(-1,-1),0)]))
        return table

    def blocks(self, nodes, width, nested=False):
        out = []
        for node in nodes:
            kind = node.type
            if kind == "heading":
                if nested:
                    raise ValueError("I titoli devono essere fuori dagli elenchi e dai riquadri.")
                level = int(node.tag[1:])
                if not plain(node).strip():
                    raise ValueError("Compilare il titolo della sezione.")
                if not 1 <= level <= 3:
                    raise ValueError("Usare al massimo tre livelli di titolo (#, ##, ###).")
                if level > 1 and self.counters[level-2] == 0:
                    raise ValueError(f"Livello titolo non valido: {plain(node)}. Non saltare livelli.")
                self.counters[level-1] += 1
                for idx in range(level, 3):
                    self.counters[idx] = 0
                prefix = ".".join(str(x) for x in self.counters[:level])
                title = prefix + "  " + plain(node).strip()
                p = self.p(f'<font color="{self.theme["blue"]}">{escape(prefix)}</font>  {escape(plain(node).strip())}', f"h{level}")
                p.toc_entry = (level-1, title, "section-"+prefix.replace(".", "-"))
                out.append(p)
            elif kind == "paragraph":
                children = node.children[0].children
                elements = [c for c in children if not (c.type in ("softbreak","hardbreak") or (c.type=="text" and not c.content.strip()))]
                if elements and all(c.type=="image" for c in elements):
                    if nested:
                        raise ValueError("Inserire le immagini fuori dagli elenchi e dai riquadri.")
                    if len(elements)==1: out.extend(self.picture(elements[0], width))
                    else: out.append(self.gallery(elements, width))
                else:
                    out.append(self.p(inline(node)))
            elif kind in ("bullet_list", "ordered_list"):
                items = [ListItem(self.blocks(item.children, width-18, nested=True)) for item in node.children]
                opts = {"bulletType": "bullet" if kind == "bullet_list" else "1",
                        "leftIndent": 18, "bulletFontName": self.font, "bulletFontSize": 9,
                        "spaceBefore": 2, "spaceAfter": 6}
                if kind == "ordered_list":
                    opts["start"] = str(node.attrs.get("start", 1))
                out.append(ListFlowable(items, **opts))
            elif kind == "table":
                rows = []
                for section in node.children:
                    for row in section.children:
                        cells = []
                        for index, cell in enumerate(row.children):
                            style_name = "th" if cell.type == "th" else ("cell_first" if index == 0 else "cell")
                            cell_style = self.styles[style_name]
                            if cell.attrs.get("style") in ("text-align:right", "text-align:center"):
                                cell_style = ParagraphStyle("aligned", parent=cell_style,
                                    alignment=TA_RIGHT if cell.attrs["style"].endswith("right") else TA_CENTER)
                            cells.append(Paragraph(inline(cell), cell_style))
                        rows.append(cells)
                if rows:
                    table = LongTable(rows, colWidths=([width*.38,width*.62] if len(rows[0])==2 else [width/len(rows[0])]*len(rows[0])), repeatRows=1,
                                      hAlign="LEFT", splitByRow=1, splitInRow=1, spaceBefore=5, spaceAfter=10)
                    table.setStyle(TableStyle([
                        ("BACKGROUND", (0,0), (-1,0), self.blue),
                        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white]),
                        ("GRID", (0,0), (-1,-1), .35, self.blue),
                        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                        ("LEFTPADDING", (0,0), (-1,-1), 7), ("RIGHTPADDING", (0,0), (-1,-1), 7),
                        ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6),
                    ]))
                    out.append(table)
            elif kind == "blockquote":
                for child in node.children:
                    if child.type != "paragraph":
                        raise ValueError("I riquadri con '>' supportano solo paragrafi di testo.")
                    out.append(self.p(inline(child), "quote"))
            elif kind in ("fence", "code_block"):
                for line in node.content.rstrip("\n").split("\n"):
                    # Preserve indentation without preventing wrapping of long code lines.
                    out.append(self.p(escape(line).replace(" ", "&#160;") or "&#160;", "code"))
            elif kind == "hr":
                out.append(HRFlowable(width="100%", thickness=.5, color=self.blue, spaceBefore=7, spaceAfter=7))
            else:
                raise ValueError(f"Elemento Markdown non supportato: {kind}")
        return out

    def story(self, notes):
        self.counters = [0,0,0]
        toc = TableOfContents()
        toc.levelStyles = [self.styles[f"toc{i}"] for i in range(3)]
        toc.dotsMinLevel = 0
        flow = [Spacer(1,1), NextPageTemplate("inside"), PageBreak(), Spacer(1,1),
                NextPageTemplate("body"), PageBreak()]
        if self.config.get("include_front_matter", True):
            front = self.project / "frontmatter"
            if not front.is_dir(): front = self.theme_path.parent / "frontmatter"
            for path in sorted(front.glob("*.md")):
                source = path.read_text(encoding="utf-8-sig").replace("{{MODEL_UPPER}}", (self.config.get("model") or self.config["title"]).upper())
                for node in SyntaxTreeNode(MarkdownIt("commonmark", {"html":False}).parse(source)).children:
                    if node.type == "heading": flow.append(self.p(escape(plain(node)), "front_title"))
                    elif node.type == "paragraph": flow.append(self.p(inline(node)))
                    else: raise ValueError(f"Blocco non supportato nelle pagine iniziali: {node.type}")
                flow.append(PageBreak())
        flow.extend([self.p("Sommario", "toc_title"), toc, PageBreak()])
        for index, node in enumerate(self.tree.children):
            items = self.blocks([node], self.width)
            for item in items:
                item.manual_block_index = index
            flow.extend(items)
        for i in range(notes):
            flow.extend([NextPageTemplate("notes"), PageBreak(), Spacer(1,1)])
        flow.extend([NextPageTemplate("back"), PageBreak(), Spacer(1,1)])
        return flow

    def render(self, notes, total_pages=None):
        buffer = io.BytesIO()
        doc = ManualDoc(buffer, self, total_pages)
        doc.multiBuild(self.story(notes), maxPasses=15)
        self.last_block_pages = dict(doc.block_pages)
        data = buffer.getvalue()
        return data, len(PdfReader(io.BytesIO(data)).pages)


def build_manual(project: str | Path, output: str | Path, theme: str | Path = THEME_PATH, *, draft: tuple[dict, str] | None = None) -> BuildResult:
    project, output, theme = Path(project).resolve(), Path(output).resolve(), Path(theme).resolve()
    if output.suffix.lower() != ".pdf":
        raise ValueError("Il file di destinazione deve avere estensione .pdf.")
    renderer = Renderer(project, theme, draft)
    _, base_count = renderer.render(0)
    notes = note_count(base_count)
    expected = base_count+notes
    final, count = renderer.render(notes, expected)
    if count != expected or count % 4:
        raise RuntimeError(f"Impaginazione non stabile: attese {expected} pagine, ottenute {count}.")
    # Add original vector graphics without changing page count or internal links.
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(final)))
    assets = PdfReader(renderer.fixed_path)
    if len(assets.pages) != 5: raise ValueError("Il template grafico deve contenere 5 pagine.")
    placements = [(0,0),(1,1),(count-1,4)]
    placements += [(count-1-notes+i, 2 if i==0 else 3) for i in range(notes)]
    for dest, asset in placements:
        page, art = writer.pages[dest], assets.pages[asset]
        scale_x = float(page.mediabox.width)/float(art.mediabox.width)
        scale_y = float(page.mediabox.height)/float(art.mediabox.height)
        page.merge_transformed_page(art, Transformation().scale(scale_x,scale_y), over=False)
    merged = io.BytesIO(); writer.write(merged); final = merged.getvalue()
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tempname = tempfile.mkstemp(suffix=".pdf", dir=output.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(final)
        os.replace(tempname, output)
    finally:
        if os.path.exists(tempname):
            os.unlink(tempname)
    return BuildResult(output, count, notes, renderer.last_block_pages)
