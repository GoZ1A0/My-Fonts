"""Single-page, memory-only previews using the production PDF renderer."""
import base64
import hashlib
import io
from functools import lru_cache
from fontTools.ttLib import TTFont
from reportlab.pdfgen.canvas import Canvas
import pypdfium2 as pdfium
from .layout import characters, make_manifest, geometry_digest
from .template import ASSETS, ReferenceFont, paint_page, pt

@lru_cache(maxsize=2)
def reference(name):
    if name not in {'NotoSansCJKsc-Regular.otf','NotoSerifCJKsc-Regular.otf'}:
        raise ValueError('请选择内置参考字体。')
    path = ASSETS/name
    face = TTFont(path)
    return ReferenceFont(face), {'name':path.stem, 'version':face['name'].getDebugName(5),
                                'license':'OFL-1.1','sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def preview(config):
    text = config.get('text','')
    try: chars, _ = characters(text)
    except ValueError: chars = []
    paper = config.get('paper','A4')
    if paper not in {'A4','Letter'}: raise ValueError('纸张：请选择 A4 或 Letter。')
    mode = config.get('mode','blank')
    if mode not in {'blank','copy','trace'}: raise ValueError('模式无效。')
    try:
        rows,cols,margin = int(config.get('rows',5)),int(config.get('cols',3)),int(float(config.get('margin',24))*1000)
    except (ValueError, TypeError, OverflowError):
        raise ValueError('行列与边距：请输入有效数值。')
    font_name = config.get('reference','NotoSansCJKsc-Regular.otf')
    font, metadata = reference(font_name)
    count = len(chars)
    total = (count+max(1,rows*cols)-1)//max(1,rows*cols)
    number = min(max(1,int(config.get('page',1))),max(1,total))
    manifest = make_manifest(text if chars else "永",paper,rows,cols,margin,mode,metadata,preview_page=number, sample_count=config.get("sample_count",5))
    result = dict(count=count, capacity=rows*cols, pages=total, page=number, side_mm=manifest['side_um']/1000,
                  width_mm=manifest['width_um']/1000,height_mm=manifest['height_um']/1000)
    if config.get('metadata_only') or not total: return result
    manifest['template_id'] = 'DRAFT-PREVIEW'
    # A visibly non-importable draft identity occupies the same registration boxes.
    manifest['geometry_sha256'] = geometry_digest(manifest)
    result['image'] = render_page(text,paper,rows,cols,margin,mode,font_name,number,config.get("sample_count",5))
    return result

@lru_cache(maxsize=16)
def render_page(text,paper,rows,cols,margin,mode,font_name,number,sample_count=5):
    font, metadata = reference(font_name)
    manifest = make_manifest(text,paper,rows,cols,margin,mode,metadata,preview_page=number,sample_count=sample_count)
    manifest['template_id'] = 'DRAFT-PREVIEW'
    manifest['geometry_sha256'] = geometry_digest(manifest)
    stream = io.BytesIO()
    canvas = Canvas(stream,pagesize=(pt(manifest['width_um']),pt(manifest['height_um'])))
    paint_page(canvas,font,manifest,manifest['pages'][0])
    canvas.showPage()
    canvas.save()
    with pdfium.PdfDocument(stream.getvalue()) as doc:
        page = doc[0]
        bitmap = page.render(scale=2)
        image = bitmap.to_pil()
        output = io.BytesIO()
        image.save(output,format='PNG')
        bitmap.close()
        page.close()
    return 'data:image/png;base64,'+base64.b64encode(output.getvalue()).decode()
