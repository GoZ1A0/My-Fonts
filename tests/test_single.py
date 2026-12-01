import base64
import io
import tempfile
import time
import unittest
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw

from myfonts.layout import load_manifest
from myfonts.service import Service
from myfonts.scan import page_images


class SingleGlyphTests(unittest.TestCase):
    def test_single_template_review_export_and_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            service = Service()
            root = Path(folder) / '单字形 test'
            service.dispatch('create', {'path': str(root), 'sample_mode': 'single'})

            def job(kind, payload):
                identifier = service.dispatch('start', {'kind': kind, 'payload': payload})
                service.pool.submit(lambda: None).result(timeout=90)
                result = next(j for j in service.state['jobs'] if j['id'] == identifier)
                self.assertEqual(result['status'], 'complete', result)
                return result

            try:
                job('template', {'text': '回.−', 'rows': 5, 'cols': 3})
                manifest = load_manifest(root / service.state['templates'][0]['manifest'])
                self.assertTrue(all(len(c['cells']) == 1 for p in manifest['pages'] for c in p['characters']))
                self.assertEqual(service.review_data()['totals']['slots'], 3)
                scan_files = []
                for number, pixels in page_images(root / service.state['templates'][0]['pdf'], 300):
                    scan = Image.fromarray(pixels)
                    draw = ImageDraw.Draw(scan)
                    for entry in manifest['pages'][number-1]['characters']:
                        for cell in entry['cells']:
                            x, y, width, height = [round(v*300/25400) for v in cell['ink_rect']]
                            draw.line((x+width*.25,y+height*.5,x+width*.75,y+height*.5), fill=0, width=5)
                    file = root / f'scan-{number}.png'
                    scan.save(file)
                    scan_files.append(str(file))
                job('scan', {'template': manifest['template_id'], 'files':scan_files, 'dpi':300})
                self.assertEqual(service.review_data()['totals']['scanned'], 3)
                self.assertTrue(all(key.endswith(':1') for key in service.state['samples']))

                for char in '回.−':
                    image = Image.new('L', (256, 256), 255)
                    draw = ImageDraw.Draw(image)
                    if char == '回':
                        draw.rectangle((40, 40, 215, 215), outline=0, width=15)
                        draw.rectangle((90, 90, 165, 165), outline=0, width=12)
                    elif char == '.':
                        draw.ellipse((120, 180, 130, 190), fill=0)
                    else:
                        draw.line((30, 128, 220, 128), fill=0, width=5)
                    data = io.BytesIO()
                    image.save(data, format='PNG')
                    service.sample({'action': 'edit', 'key': f'{ord(char)}:1',
                                    'data': base64.b64encode(data.getvalue()).decode()})
                job('confirm', {'codes': service.target_codes(), 'method': 'batch'})
                self.assertEqual(service.review_data()['totals']['approved'], 3)
                job('font', {'family': 'SingleProbe', 'formats': ['ttf', 'otf', 'woff2']})
                for file in service.state['fonts'][-1]['files']:
                    if Path(file).suffix in {'.ttf', '.otf', '.woff2'}:
                        with TTFont(root / file) as font:
                            self.assertTrue(all(ord(c) in font.getBestCmap() for c in '回.−'))
                            self.assertNotIn('GSUB', font)
                service.dispatch('close')
                service.open(root)
                self.assertEqual(service.sample_count(), 1)
                self.assertEqual(service.review_data()['totals']['approved'], 3)
            finally:
                service.pool.shutdown(wait=True)
