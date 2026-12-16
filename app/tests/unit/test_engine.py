import json
import tempfile
import unittest
from pathlib import Path
from pypdf import PdfReader
from securitaly_manual_builder.core.engine import build_manual, note_count
from securitaly_manual_builder.paths import PROJECTS_DIR

class EngineTests(unittest.TestCase):
    def make_project(self, root, source, front=False):
        root.mkdir(exist_ok=True)
        (root / 'manual.json').write_text(json.dumps({'title':'Manuale test','model':'TEST','revision':'Rev. 1','cover_image':'','include_front_matter':front}),encoding='utf-8')
        (root / 'content.md').write_text(source,encoding='utf-8')
        return root

    def test_padding_math(self):
        self.assertEqual([note_count(i) for i in range(4,8)],[0,3,2,1])

    def test_short_manual_three_notes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.make_project(root,'# Sezione\n\nTesto breve.\n\n## Sottosezione\n\nAltro testo.')
            result=build_manual(root,root/'out.pdf')
            self.assertEqual((result.pages,result.notes),(8,3))
            pdf=PdfReader(result.path)
            self.assertAlmostEqual(float(pdf.pages[0].mediabox.width),419.53,places=1)
            self.assertIn('Sommario',pdf.pages[2].extract_text())
            self.assertIn('| 1',pdf.pages[2].extract_text())
            self.assertIn('1.1',pdf.pages[3].extract_text())
            self.assertIn('NOTE',pdf.pages[4].extract_text())
            self.assertNotIn('NOTE',pdf.pages[5].extract_text())
            self.assertNotIn('NOTE',pdf.pages[-1].extract_text())

    def test_standard_front_matter_and_outline(self):
        with tempfile.TemporaryDirectory() as d:
            result=build_manual(PROJECTS_DIR/'cell_gate_5_demo',Path(d)/'out.pdf')
            pdf=PdfReader(result.path)
            self.assertEqual(result.pages%4,0)
            self.assertIn(result.notes,range(4))
            self.assertIn('Questo manuale contiene',pdf.pages[2].extract_text())
            self.assertIn('CELL GATE 5',pdf.pages[5].extract_text())
            self.assertIn('Sommario',pdf.pages[6].extract_text())
            self.assertGreater(len(pdf.outline),0)
            self.assertTrue(pdf.pages[6].get('/Annots'))
            self.assertNotIn('NOTE',pdf.pages[-1].extract_text())
            # Product and dimensional headings must share their page with an image.
            for heading in ['1.1 Aspetto','1.2 Dimensioni']:
                pages=[p for p in pdf.pages[7:-1] if heading in ' '.join(p.extract_text().split())]
                self.assertEqual(len(pages),1)
                self.assertGreater(len(pages[0].images),0)

    def test_long_index(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source='\n\n'.join(f'# Sezione {i}\n\nParagrafo dimostrativo.\n\n## Dettaglio {i}\n\nTesto.' for i in range(1,45))
            self.make_project(root,source)
            result=build_manual(root,root/'out.pdf'); pdf=PdfReader(result.path)
            self.assertEqual(result.pages%4,0)
            self.assertIn('44.1 Dettaglio 44',' '.join(' '.join(p.extract_text().split()) for p in pdf.pages))
            self.assertGreater(result.pages,8)
            self.assertTrue(pdf.pages[3].get('/Annots'))

    def test_missing_image(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.make_project(root,'# Sezione\n\n![Schema](images/mancante.png)')
            with self.assertRaisesRegex(ValueError,'Immagine non trovata'):build_manual(root,root/'out.pdf')
            self.assertFalse((root/'out.pdf').exists())

    def test_invalid_heading(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); self.make_project(root,'# Sezione\n\n### Livello saltato\n\nTesto.')
            with self.assertRaisesRegex(ValueError,'Livello titolo non valido'):build_manual(root,root/'out.pdf')

    def test_no_notes(self):
        with tempfile.TemporaryDirectory() as d:
            result=build_manual(PROJECTS_DIR/'esempio',Path(d)/'out.pdf')
            self.assertEqual(result.notes,0)
            self.assertEqual(result.pages%4,0)

if __name__=='__main__':unittest.main()
