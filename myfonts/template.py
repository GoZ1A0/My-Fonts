from functools import lru_cache
import hashlib
from pathlib import Path
import tempfile

import cv2
from fontTools.pens.basePen import BasePen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
import qrcode
from reportlab.pdfgen.canvas import Canvas

from .layout import DICTIONARY, make_manifest, qr_payload, write_json, geometry_digest


ASSETS = Path(__file__).with_name("assets")
FONT_PATH = ASSETS / "NotoSansCJKsc-Regular.otf"
POINTS_PER_UM = 72 / 25_400
TRACE_GRAY = 0.80
GUIDE_GRAY = 0.85


class GlyphPath(BasePen):
    def __init__(self, glyphs, path):
        super().__init__(glyphs)
        self.path = path

    def _moveTo(self, point):
        self.path.moveTo(*point)

    def _lineTo(self, point):
        self.path.lineTo(*point)

    def _curveToOne(self, first, second, third):
        self.path.curveTo(*first, *second, *third)

    def _closePath(self):
        self.path.close()


class ReferenceFont:
    def __init__(self, font):
        self.cmap = font.getBestCmap()
        self.glyphs = font.getGlyphSet()
        self.upm = font["head"].unitsPerEm

    def paint(self, canvas, char, x, y, target_width, target_height, max_em, gray):
        name = self.cmap.get(ord(char))
        if name is None:
            return False
        glyph = self.glyphs[name]
        bounds = BoundsPen(self.glyphs)
        glyph.draw(bounds)
        if bounds.bounds is None:
            return False
        x0, y0, x1, y1 = bounds.bounds
        scale = min(max_em / self.upm, target_width / max(1, x1 - x0), target_height / max(1, y1 - y0))
        canvas.saveState()
        canvas.translate(x - scale * (x0 + x1) / 2, y - scale * (y0 + y1) / 2)
        canvas.scale(scale, scale)
        canvas.setFillGray(gray)
        path = canvas.beginPath()
        glyph.draw(GlyphPath(self.glyphs, path))
        canvas.drawPath(path, stroke=0, fill=1, fillMode=1)
        canvas.restoreState()
        return True


def pt(value):
    return value * POINTS_PER_UM


def rectangle(box, height):
    x, y, width, depth = box
    return pt(x), pt(height - y - depth), pt(width), pt(depth)


def center(box, height):
    x, y, width, depth = rectangle(box, height)
    return x + width / 2, y + depth / 2


def paint_matrix(canvas, matrix, box, height):
    x, y, width, depth = rectangle(box, height)
    cell_w, cell_h = width / len(matrix[0]), depth / len(matrix)
    path = canvas.beginPath()
    for row_index, row in enumerate(matrix):
        start = None
        for column, is_black in enumerate([*row, False]):
            if is_black and start is None:
                start = column
            elif not is_black and start is not None:
                path.rect(x + start * cell_w, y + (len(matrix) - row_index - 1) * cell_h,
                          (column - start) * cell_w, cell_h)
                start = None
    canvas.setFillGray(0)
    canvas.drawPath(path, fill=1, stroke=0, fillMode=1)


@lru_cache(maxsize=8)
def marker_pattern(marker_id):
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, DICTIONARY))
    return (cv2.aruco.generateImageMarker(dictionary, marker_id, 7) == 0).tolist()


def paint_registration(canvas, manifest, page):
    height = manifest["height_um"]
    for marker in manifest["markers"]:
        x, y = marker["corners"][0]
        paint_matrix(canvas, marker_pattern(marker["id"]), [x, y, 12_000, 12_000], height)
        cx, cy = pt(marker["cross"][0]), pt(height - marker["cross"][1])
        canvas.setStrokeGray(0)
        canvas.setLineWidth(pt(330))
        canvas.line(cx - pt(1700), cy, cx + pt(1700), cy)
        canvas.line(cx, cy - pt(1700), cx, cy + pt(1700))
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, border=4)
    qr.add_data(qr_payload(manifest, page["page_no"]))
    qr_matrix = qr.get_matrix()
    for box in manifest["qr_rects"]:
        paint_matrix(canvas, qr_matrix, box, height)
    for color, box in zip((1.0, TRACE_GRAY, 0.0), manifest["calibration_rects"], strict=True):
        canvas.setFillGray(color)
        canvas.setStrokeGray(0.55)
        canvas.setLineWidth(0.25)
        canvas.rect(*rectangle(box, height), fill=1, stroke=1)


def paint_labels(canvas, manifest, page):
    height = manifest["height_um"]
    canvas.setFillGray(0)
    canvas.setFont("Helvetica-Bold", 14)
    canvas.drawString(pt(69_000), pt(height - 14_000), "MyFonts")
    canvas.setFont("Helvetica", 8)
    canvas.drawString(pt(69_000), pt(height - 24_500),
                      f"{manifest['paper']}  /  {manifest['mode'].upper()}  /  Page {page['page_no']} of {page['page_count']}")
    canvas.setFont("Helvetica", 7)
    canvas.drawString(pt(69_000), pt(height - 29_000),
                      f"Template {manifest['template_id'][:12]}  |  {manifest['charset']['id']} v{manifest['charset']['version']}  |  Characters {page['character_range'][0]}-{page['character_range'][1]}")
    canvas.drawString(pt(69_000), pt(height - 33_000), "Print at actual size (100%). Write with a dark pen. Scan in grayscale at 300 DPI.")
    canvas.setStrokeGray(0)
    canvas.setLineWidth(0.6)
    y = pt(24_000)
    for endpoint in [28_000, 48_000]:
        canvas.line(pt(endpoint), y - pt(1000), pt(endpoint), y + pt(1000))
    canvas.line(pt(28_000), y, pt(48_000), y)
    canvas.setFont("Helvetica", 7)
    canvas.drawString(pt(50_000), y - pt(600), "20 mm")
    canvas.drawString(pt(29_000), pt(14_000), "ArUco 5x5/100: 0-7  |  CAL1  |  300 DPI")


def paint_cell(canvas, font, char, index, cell, manifest):
    height = manifest["height_um"]
    slot = cell["slot_no"]
    canvas.setStrokeGray(0.57 if slot else 0.40)
    canvas.setLineWidth(0.5)
    canvas.rect(*rectangle(cell["outer_rect"], height))
    lx, ly, lw, lh = rectangle(cell["label_rect"], height)
    canvas.setFillGray(0.20)
    canvas.setFont("Helvetica", 5.4)
    label = f"{index} / {slot}" if slot else f"{index}  U+{ord(char):04X}"
    canvas.drawString(lx + 0.4, ly + 1.3, label)
    if slot:
        font.paint(canvas, char, lx + lw - 3.8, ly + lh / 2 - 0.1, 5.8, 5.8, 6.7, 0.20)
    x, y, width, depth = rectangle(cell["ink_rect"], height)
    cx, cy = x + width / 2, y + depth / 2
    if slot == 0:
        if not font.paint(canvas, char, cx, cy, width * 0.78, depth * 0.78, width * 0.91, 0.13):
            canvas.setFont("Helvetica", 6)
            canvas.drawCentredString(cx, cy, "No reference")
    elif manifest["mode"] == "trace":
        font.paint(canvas, char, cx, cy, width * 0.72, depth * 0.72, width * 0.88, TRACE_GRAY)
    elif manifest["mode"] == "copy":
        canvas.setLineWidth(0.35)
        canvas.setStrokeGray(GUIDE_GRAY)
        canvas.setDash(1.2, 2.1)
        canvas.line(cx, y, cx, y + depth)
        canvas.line(x, cy, x + width, cy)
        canvas.setDash()


def paint_page(canvas, font, manifest, page):
    paint_registration(canvas, manifest, page)
    paint_labels(canvas, manifest, page)
    for entry in page["characters"]:
        for cell in [entry["reference_cell"], *entry["cells"]]:
            paint_cell(canvas, font, entry["text"], entry["index"], cell, manifest)


def generate(output, text, paper="A4", rows=5, cols=3, margin=24_000, mode="blank", font_path=None, progress=None, charset='custom', sample_count=5):
    selected_font = Path(font_path) if font_path else FONT_PATH
    if not (ASSETS / "OFL-NotoCJK.txt").is_file():
        raise ValueError("缺少内置参考字体的许可文件。")
    pdf_path = output.with_suffix(".pdf")
    json_path = output.with_suffix(".manifest.json")
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    with selected_font.open("rb") as stream:
        font_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    with TTFont(selected_font) as face:
        font = ReferenceFont(face)
        manifest = make_manifest(text, paper, rows, cols, margin, mode, {
            "name": selected_font.stem, "version": face['name'].getDebugName(5), "license": "OFL-1.1",
            "sha256": font_sha}, sample_count=sample_count)
        identity={'3500':('TGHZ-L1',2013),'7000':('XDTY',1988),'gb2312':('GB2312',1980),
                  'ascii':('ASCII',1),'digits':('digits',1),'punctuation':('punctuation',1)}
        charset_id,charset_version=identity.get(charset,('custom',1))
        manifest['charset'].update(id=charset_id,version=charset_version)
        manifest['missing_reference_codepoints']=list(dict.fromkeys(ch['codepoint'] for p in manifest['pages']
            for ch in p['characters'] if ch['codepoint'] not in font.cmap))
        manifest['geometry_sha256']=geometry_digest(manifest)
        with tempfile.TemporaryDirectory(dir=pdf_path.parent) as directory:
            temporary_pdf = Path(directory) / pdf_path.name
            temporary_manifest = Path(directory) / json_path.name
            canvas = Canvas(str(temporary_pdf), pagesize=(pt(manifest["width_um"]), pt(manifest["height_um"])),
                            pageCompression=1)
            canvas.setTitle("MyFonts handwriting sheets")
            for page in manifest["pages"]:
                if progress:
                    progress(f"模板第 {page['page_no']} / {page['page_count']} 页")
                paint_page(canvas, font, manifest, page)
                canvas.showPage()
            canvas.save()
            with temporary_pdf.open("rb") as stream:
                manifest["pdf_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
            write_json(temporary_manifest, manifest)
            temporary_pdf.replace(pdf_path)
            temporary_manifest.replace(json_path)
    return pdf_path, json_path, manifest
