from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw
from fontTools.ttLib import TTFont
import uharfbuzz as hb

from myfonts.fontbuild import build_fonts


class FontTests(unittest.TestCase):
    def test_three_formats_five_outlines_and_context_rotation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            paths=[]
            for index in range(5):
                image=Image.new('L',(180,180),255)
                ImageDraw.Draw(image).line([(30+index*10,20),(75+index*5,150)],fill=0,width=index+4)
                path=root/f'{index}.png'
                image.save(path);paths.append(path)
            written=build_fonts({65:paths,0x20000:paths},root,'Font Regression',static=True)
            self.assertEqual(len(written),8)
            for extension in ['ttf','otf','woff2']:
                with TTFont(root/f'MyFonts.{extension}') as font:
                    self.assertEqual(font['maxp'].numGlyphs,13)
                    self.assertEqual(set(font.getBestCmap()),{32,0x3000,65,0x20000})
                    if extension=='otf':self.assertIn('CFF ',font)
                    self.assertIn('GSUB',font)
                    font.flavor=None
                    normalized=root/f'{extension}-uncompressed.otf'
                    font.save(normalized)
                face=hb.Face(normalized.read_bytes())
                buffer=hb.Buffer();buffer.add_str('AAAAAA');buffer.guess_segment_properties()
                hb.shape(hb.Font(face),buffer,{'calt':True})
                indices=[info.codepoint for info in buffer.glyph_infos]
                self.assertEqual(indices[:5],list(range(indices[0],indices[0]+5)))
                self.assertEqual(indices[0],indices[5])
                fixed=hb.Buffer();fixed.add_str('AA');fixed.guess_segment_properties()
                hb.shape(hb.Font(face),fixed,{'calt':False,'ss04':True})
                self.assertEqual([i.codepoint for i in fixed.glyph_infos],[indices[4]]*2)


if __name__=='__main__':unittest.main()
