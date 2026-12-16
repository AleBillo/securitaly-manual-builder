import json
import tempfile
import unittest
from pathlib import Path

from securitaly_manual_builder.core.blocks import Document, classify, rich_markdown, image_markdown, table_markdown
from securitaly_manual_builder.paths import PROJECTS_DIR
from securitaly_manual_builder.presentation.preview import make_preview, atomic_bytes, render_page
import pypdfium2 as pdfium
from pypdf import PdfReader


class BlockTests(unittest.TestCase):
    def test_existing_sources_are_lossless(self):
        for path in PROJECTS_DIR.glob('*/content.md'):
            with self.subTest(path=path):
                source=path.read_text(encoding='utf-8-sig')
                self.assertEqual(Document(source).source(),source)

    def test_markdown_preserves_special_constructs(self):
        source='\n# Titolo\n\nTesto [link][site].\n\n[site]: https://example.com\n\n- A\n  - B\n\n```text\nabc\n```\n'
        self.assertEqual(Document(source).source(),source)

    def test_rich_text_overlap_and_blank_lines(self):
        runs=[('A',('bold',)),('B',('bold','italic')),('C',('italic',)),('\n\n[100%] *',())]
        kind,data=classify(rich_markdown(runs))
        self.assertEqual(kind,'text')
        self.assertEqual(''.join(v for v,t in data['runs']),'ABC\n\n[100%] *')
        self.assertEqual(data['runs'][:3],runs[:3])

    def test_images_roundtrip(self):
        images=[('images/è a.png','A [b] & x'),('images/a.jpg','Seconda')]
        self.assertEqual(classify(image_markdown(images)),('images',{'images':images}))

    def test_table_roundtrip(self):
        rows=[['Funzione','Descrizione'],['Uno','Due'],['Tre','Quattro']]
        align=['','center']
        self.assertEqual(classify(table_markdown(rows,align)),('table',{'rows':rows,'align':align}))

    def test_move_duplicate_delete_whole_sections(self):
        d=Document('# A\n\nTesto A\n\n## A1\n\nDettaglio\n\n# B\n\nTesto B\n')
        new=d.move_group(0,1)
        self.assertEqual(new,2)
        self.assertTrue(d.source().startswith('# B\n\nTesto B\n\n# A'))
        self.assertEqual(d.heading_insert_after(2,2),6)
        dup=d.duplicate_group(new)
        self.assertEqual(d.source().count('## A1'),2)
        d.delete_group(dup)
        self.assertEqual(d.source().count('## A1'),1)
        self.assertEqual(d.move_group(new,-1),0)
        self.assertTrue(d.source().startswith('# A'))

    def test_preview_uses_unsaved_source_and_preserves_saved_project(self):
        p=PROJECTS_DIR/'cell_gate_5_demo'
        source=(p/'content.md').read_text(encoding='utf-8-sig')
        cfg=json.loads((p/'manual.json').read_text(encoding='utf-8-sig'))
        draft=source+'\n# Verifica anteprima\n\nTesto non salvato.\n'
        result=make_preview(p,cfg,draft)
        self.assertEqual(result.toc_page,7)
        self.assertEqual(result.pages%4,0)
        self.assertEqual((p/'content.md').read_text(encoding='utf-8-sig'),source)
        self.assertGreaterEqual(len(result.block_pages),15)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'manual.pdf';atomic_bytes(out,result.data)
            self.assertEqual(out.read_bytes(),result.data)
            pdf=PdfReader(out)
            self.assertIn('Testo non salvato.', ' '.join(x.extract_text() for x in pdf.pages))
        doc=pdfium.PdfDocument(result.data)
        try:
            image=render_page(doc,1,1.0)
            self.assertGreater(image.width,400)
        finally:doc.close()


if __name__=='__main__':unittest.main()
