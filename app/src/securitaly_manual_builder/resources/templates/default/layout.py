"""SecurSCAN A5. Fixed graphics are supplied by the corporate PDF assets."""
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A5
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph

W, H = A5

class PageLayout:
    def draw_image(self, canvas, path, x, y, maxw, maxh):
        reader = ImageReader(str(path))
        iw, ih = reader.getSize()
        scale = min(maxw/iw, maxh/ih)
        dw, dh = iw*scale, ih*scale
        canvas.drawImage(reader, x+(maxw-dw)/2, y+(maxh-dh)/2, width=dw, height=dh, mask="auto")

    def fit_text(self, canvas, text, font, maxsize, minsize, color, x, y, width, maxheight, align=TA_LEFT):
        for size in range(maxsize, minsize-1, -1):
            st = ParagraphStyle("fit", fontName=font, fontSize=size, leading=size*1.15,
                                textColor=color, alignment=align, splitLongWords=1)
            p = Paragraph(escape(text), st)
            _, ph = p.wrap(width, maxheight)
            if ph <= maxheight:
                p.drawOn(canvas, x, y-ph)
                return ph
        raise ValueError(f"Testo troppo lungo per il campo del template: {text[:70]}")

    def draw_cover(self, c, doc):
        c.saveState()
        # The logo and distributor band are vector graphics merged from the original.
        if self.cover_path:
            self.draw_image(c, self.cover_path, self.margin, H-459, self.width, 315)
        self.fit_text(c, self.config['title'], self.bold, 13, 9, self.dark,
                      self.margin, H-474, self.width, 25, TA_CENTER)
        self.fit_text(c, self.config.get('cover_subtitle') or self.theme['cover_subtitle'],
                      self.font, 8, 6, self.dark, self.margin, H-502, self.width, 15, TA_CENTER)
        if self.config.get('revision'):
            self.fit_text(c, self.config['revision'], self.font, 8, 6, self.dark,
                          self.margin, H-521, self.width, 13, TA_CENTER)
        c.restoreState()

    def draw_body(self, c, doc):
        c.saveState()
        left = self.config.get('model') or self.config['title']
        right = self.config.get('document_type') or self.theme['document_type']
        # One line per field; reduce font if necessary, never let the fields overlap.
        for text, x, w, align in [(left, self.margin, self.width*.44, TA_LEFT),
                                   (right, self.margin+self.width*.44, self.width*.56, TA_RIGHT)]:
            self.fit_text(c, text, self.font, 9, 6, self.dark, x, H-15, w, 11, align)
        c.setStrokeColor(colors.black); c.setLineWidth(.55)
        c.line(self.margin,H-27,W-self.margin,H-27)
        c.setFont(self.font, 8); c.setFillColor(colors.HexColor('#7F7F7F'))
        c.drawString(self.margin, 16, 'P a g i n a')
        c.setFillColor(self.dark)
        c.drawString(self.margin+35,16,f'| {doc.page-2}')
        c.drawRightString(W-self.margin,16,self.theme['website'])
        c.restoreState()

    def draw_fixed(self, c, doc):
        # Exact vector art added as a PDF underlay after pagination is finalized.
        pass
