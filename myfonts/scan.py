from .quality import inspect_ink
from contextlib import closing
from functools import lru_cache
import hashlib
import itertools
import math
from pathlib import Path
import tempfile
import json
import shutil

import cv2
import numpy as np
from PIL import Image, ImageOps
import pypdfium2 as pdfium
import zxingcpp

from .layout import DICTIONARY, decode_payload, write_json


SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
MAX_PIXELS = 30_000_000


class ScanError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def page_images(path, dpi):
    if path.suffix.lower() == ".pdf":
        with closing(pdfium.PdfDocument(path)) as document:
            for index in range(len(document)):
                try:
                    with closing(document[index]) as page:
                        width, height = page.get_size()
                        if width * height * (dpi / 72) ** 2 > MAX_PIXELS:
                            raise ScanError("image_too_large", "PDF 页面超出像素上限，可降低导入 DPI。")
                        with closing(page.render(scale=dpi / 72, grayscale=True)) as bitmap:
                            yield index + 1, np.array(bitmap.to_pil().convert("L"))
                except (ValueError, pdfium.PdfiumError) as error:
                    yield index + 1, error
        return
    with Image.open(path) as image:
        for index in range(getattr(image, "n_frames", 1)):
            try:
                image.seek(index)
                if image.width * image.height > MAX_PIXELS:
                    raise ScanError("image_too_large", "扫描图片超出像素上限。")
                page = ImageOps.exif_transpose(image)
                if "A" in page.getbands() or "transparency" in page.info:
                    rgba = page.convert("RGBA")
                    page = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
                yield index + 1, np.array(page.convert("L"))
            except (ValueError, OSError) as error:
                yield index + 1, error


def matched_files(inputs, recursive):
    for path in inputs:
        if path.is_dir():
            listing = path.rglob("*") if recursive else path.iterdir()
            yield from sorted(item for item in listing if item.is_file() and item.suffix.lower() in SUPPORTED)
        else:
            yield path


def pixels(rect, scale):
    x, y, width, height = rect
    return tuple(round(value * scale) for value in (x, y, x + width, y + height))


def crop(image, box):
    x0, y0, x1, y1 = box
    return image[max(y0, 0):y1, max(x0, 0):x1]


def save_image(path, image):
    Image.fromarray(image).save(path, compress_level=3)


@lru_cache(maxsize=1)
def marker_detector():
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, DICTIONARY))
    parameters = cv2.aruco.DetectorParameters()
    parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    return cv2.aruco.ArucoDetector(dictionary, parameters)


def rectify(image, manifest, dpi):
    scale = dpi / 25_400
    width = round(manifest["width_um"] * scale)
    height = round(manifest["height_um"] * scale)
    corners, ids, _ = marker_detector().detectMarkers(image)
    expected = {marker["id"]: marker for marker in manifest["markers"]}
    matches = {}
    for shape, marker_id in zip(corners, ids.flatten() if ids is not None else (), strict=True):
        marker_id = int(marker_id)
        if marker_id in expected:
            if marker_id in matches:
                raise ScanError("ambiguous_markers", "同一定位编号出现多次，请每页只放一张模板。")
            matches[marker_id] = shape.reshape(4, 2)
    if len(matches) < 3:
        raise ScanError("too_few_markers", f"只找到 {len(matches)} 个可用定位标志，需至少 3 个。请重扫并保留纸页边缘。")
    source = np.float32(list(matches.values())).reshape(-1, 2)
    target = (np.float32([expected[key]["corners"] for key in matches]) * scale).reshape(-1, 2)
    matrix, inliers = cv2.findHomography(source, target, cv2.RANSAC, max(2, 350 * scale))
    if matrix is None or not np.isfinite(matrix).all():
        raise ScanError("invalid_geometry", "不能求出稳定的透视变换。")
    inliers = inliers.ravel().astype(bool)
    good_ids = [key for key, flags in zip(matches, inliers.reshape(-1, 4), strict=True) if flags.sum() >= 3]
    hull = cv2.convexHull(target[inliers]) if inliers.sum() >= 4 else None
    if hull is None or len(good_ids) < 3 or cv2.contourArea(hull) < width * height * 0.21:
        raise ScanError("unstable_geometry", "有效定位点分布太集中，请重扫并保留分散的页边标志。")
    normalized = cv2.warpPerspective(image, matrix, (width, height), borderValue=255)
    residuals = cross_errors(normalized, manifest, scale)
    if len(residuals) < 3:
        raise ScanError("crosses_missing", "独立十字校验点不足，请检查裁边或褶皱。")
    p95, largest = float(np.percentile(residuals, 95)), max(residuals)
    if p95 > 0.6 or largest > 1.2:
        raise ScanError("geometry_residual", f"十字定位误差偏大（P95 {p95:.2f} mm），请平整纸页重新扫描。")
    return normalized, matrix, {"marker_ids": good_ids, "cross_count": len(residuals),
                                "residual_p95_mm": round(p95, 3), "residual_max_mm": round(largest, 3)}


def cross_errors(image, manifest, scale):
    arms = round(1700 * scale)
    patch = np.full((2 * arms + 1, 2 * arms + 1), 255, np.uint8)
    thick = max(1, round(330 * scale))
    cv2.line(patch, (0, arms), (2 * arms, arms), 0, thick)
    cv2.line(patch, (arms, 0), (arms, 2 * arms), 0, thick)
    radius = arms + round(2100 * scale)
    residuals = []
    for marker in manifest["markers"]:
        x, y = (round(value * scale) for value in marker["cross"])
        search = crop(image, (x - radius, y - radius, x + radius + 1, y + radius + 1))
        response = cv2.matchTemplate(search, patch, cv2.TM_CCOEFF_NORMED)
        _, strength, _, (px, py) = cv2.minMaxLoc(response)
        if strength >= 0.65:
            residuals.append(math.hypot(px + arms - radius, py + arms - radius) / (1000 * scale))
    return residuals


def read_page(image, manifest, scale, fallback):
    decoder = cv2.QRCodeDetector()
    payloads = set()
    for rect in manifest["qr_rects"]:
        box = pixels(rect, scale)
        qr = crop(image, box)
        decoded = zxingcpp.read_barcodes(qr, formats=zxingcpp.BarcodeFormat.QRCode)
        if decoded:
            payloads.update(result.text for result in decoded if result.valid)
            continue
        try:
            value, _, _ = decoder.detectAndDecode(qr)
            if not value:
                for multiplier in (1.5, 2.0, 0.75):
                    resized=cv2.resize(qr,None,fx=multiplier,fy=multiplier,interpolation=cv2.INTER_CUBIC)
                    value,_,_=decoder.detectAndDecode(resized)
                    if value:
                        break
        except (cv2.error, UnicodeDecodeError):
            value = ""
        if value:
            payloads.add(value)
    if len(payloads) > 1:
        raise ScanError("qr_conflict", "页面两处二维码的内容冲突。")
    if not payloads:
        if fallback is not None:
            return fallback, "manual"
        raise ScanError("qr_missing", "未读到页码二维码，重新扫描或核对后对单页使用 --page。")
    payload = decode_payload(payloads.pop())
    if (payload is None or payload[0] != manifest["template_id"] or
            payload[2] != manifest["geometry_sha256"][:12] or not 1 <= payload[1] <= len(manifest["pages"])):
        raise ScanError("wrong_template", "二维码与所选 manifest 不匹配。")
    if fallback is not None and fallback != payload[1]:
        raise ScanError("page_conflict", "指定页码与二维码不一致。")
    return payload[1], "qr"


def ink_threshold(image, manifest, scale):
    levels = []
    for x, y, width, height in manifest["calibration_rects"]:
        inset = 750
        inner = [x + inset, y + inset, width - 2 * inset, height - 2 * inset]
        levels.append(float(np.median(crop(image, pixels(inner, scale)))))
    white, gray, black = levels
    bad_print = (white - black < 60 or white - gray < 12 or
                 gray - black < (white - black) * 0.38)
    threshold = black + (gray - black) * 0.83
    if white - black < 60 or bad_print:
        threshold = min(170, white - 45)
    return int(max(60, min(230, threshold))), levels, bad_print


def box_within_source(box, inverse, source_shape):
    x0, y0, x1, y1 = box
    corners = np.float32([[[x0, y0], [x1 - 1, y0], [x1 - 1, y1 - 1], [x0, y1 - 1]]])
    points = cv2.perspectiveTransform(corners, inverse)[0]
    return bool(np.isfinite(points).all() and (points[:, 0] >= 0).all() and (points[:, 0] < source_shape[1]).all()
                and (points[:, 1] >= 0).all() and (points[:, 1] < source_shape[0]).all())


def sample_cells(normalized, original, matrix, page, manifest, dpi, location):
    scale = dpi / 25_400
    inverse = np.linalg.inv(matrix)
    threshold, levels, bad_print = ink_threshold(normalized, manifest, scale)
    samples = []
    for char in page["characters"]:
        for cell in char["cells"]:
            slot = cell["slot_no"]
            box = pixels(cell["ink_rect"], scale)
            sample = {"character": char["text"], "codepoint": char["codepoint"], "character_index": char["index"],
                      "slot_no": slot, "ink_rect_um": cell["ink_rect"], "pixel_rect": box, "flags": []}
            flags = sample["flags"]
            samples.append(sample)
            if not box_within_source(box, inverse, original.shape):
                flags.append("cropped")
                x0,y0,x1,y1 = box
                points = cv2.perspectiveTransform(np.float32([[[x0,y0],[x1-1,y0],[x1-1,y1-1],[x0,y1-1]]]), inverse)[0]
                sides = [name for name,test in [('左',(points[:,0]<0).any()),('右',(points[:,0]>=original.shape[1]).any()),
                         ('上',(points[:,1]<0).any()),('下',(points[:,1]>=original.shape[0]).any())] if test] if np.isfinite(points).all() else ['定位异常']
                sample['quality'] = [{'flag':'cropped','reason':'槽位反投影超出原扫描覆盖范围。', 'sides':sides,
                    'regions':[], 'suggestion':'保留完整页边后重扫，或重新裁切导入。', 'rules':'image-quality-2'}]
            raw = crop(normalized, box)
            ink = raw < threshold
            count = int(np.count_nonzero(ink))
            evidence = sample.get('quality', []) + inspect_ink(raw, dpi, threshold)
            if bad_print and manifest["mode"] != "blank":
                evidence.append({'flag':'printed_guides_may_overlap_ink','reason':'页面灰阶校准显示印刷参考与手写墨迹区分度不足。',
                                 'regions':[], 'suggestion':'对照原图与提取笔迹；这是页面级风险。', 'rules':'image-quality-2'})
            flags[:] = list(dict.fromkeys([*flags, *(item['flag'] for item in evidence)]))
            sample['quality'] = evidence
            sample['rules'] = 'image-quality-2'
            stem = f"{char['index']:05d}-U{char['codepoint']:04X}-{slot}"
            raw_name, mask_name = f"{stem}.png", f"{stem}-ink.png"
            save_image(location / raw_name, raw)
            save_image(location / mask_name, np.where(ink, 0, 255).astype(np.uint8))
            sample.update(raw=raw_name, mask=mask_name, ink_pixels=count)
    return samples, {"white_gray_black": levels, "ink_threshold": threshold, "low_guidance_contrast": bad_print}


def import_scans(inputs, manifest, output, dpi, recursive=False, fallback=None, progress=None,
                 resume=False, cancelled=None, corrections=None, reference_pdf=None):
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()) and not resume:
        raise ValueError("导出目录已有内容，请选一个空目录，以保留前一次导入结果。")
    report = {"schema_version": 1, "template_id": manifest["template_id"], "geometry_sha256": manifest["geometry_sha256"],
              "dpi": dpi, "template_page_count": len(manifest["pages"]), "pages": []}
    usable = {}
    if resume and (output / 'scan-report.json').exists():
        saved = json.loads((output / 'scan-report.json').read_text(encoding='utf-8'))
        if saved['geometry_sha256'] != manifest['geometry_sha256']:
            raise ValueError('恢复任务的模板版本不匹配。')
        report = saved
        for row in report['pages']:
            if row.get('template_page') and row['status'] != 'failed':
                usable[row['template_page']] = 1
    completed = {(r.get('source_sha256'), r['source_page']) for r in report['pages']
                 if r['status'] not in {'failed', 'duplicate_file'}}

    def record(row):
        report['pages'] = [r for r in report['pages'] if not
                           (r.get('source_sha256') == row.get('source_sha256') and r['source_page'] == row['source_page'])]
        report["pages"].append(row)
        write_json(output / 'scan-report.json', report)
        if progress:
            progress(row)

    paths = list(matched_files(inputs, recursive))
    if not paths:
        raise ValueError("没有找到可导入的 PDF 或图片。")
    if fallback is not None and (len(paths) != 1 or not 1 <= fallback <= len(manifest["pages"])):
        raise ValueError("--page 只接受一个单页文件和 manifest 中的有效页码。")
    seen_files = set()
    for file_number, path in enumerate(paths, 1):
        source_info = {"source": str(path), "source_page": 0}
        try:
            if path.suffix.lower() not in SUPPORTED:
                raise ScanError("unsupported_file", "不支持的扫描文件类型。")
            with path.open("rb") as stream:
                source_info["source_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
            if source_info["source_sha256"] in seen_files:
                record({**source_info, "status": "duplicate_file"})
                continue
            seen_files.add(source_info["source_sha256"])
            with closing(page_images(path, dpi)) as pages:
                if fallback is None:
                    sequence = pages
                else:
                    sequence = list(itertools.islice(pages, 2))
                    if len(sequence) != 1:
                        raise ScanError("manual_page_count", "--page 仅支持单页输入。")
                for index, image in sequence:
                    if cancelled and cancelled():
                        raise InterruptedError('任务已暂停，可继续。')
                    if (source_info['source_sha256'], index) in completed:
                        continue
                    row = {**source_info, "source_page": index}
                    try:
                        if isinstance(image, Exception):
                            raise image
                        correction = (corrections or {}).get(f'{path.resolve()}::{index}')
                        if correction:
                            from .geometry import manual_rectify
                            normalized, matrix, check = manual_rectify(image, manifest, dpi, correction['points'])
                            number, source_method = correction['page'], 'manual'
                            if not 1 <= number <= len(manifest['pages']):
                                raise ValueError('指定页码超出模板范围。')
                        else:
                            normalized, matrix, check = rectify(image, manifest, dpi)
                            number, source_method = read_page(normalized, manifest, dpi / 25_400, fallback)
                        template_page = manifest["pages"][number - 1]
                        if reference_pdf and not correction:
                            from .geometry import auto_dewarp
                            with closing(pdfium.PdfDocument(reference_pdf)) as reference:
                                with closing(reference[number-1]) as refpage:
                                    with closing(refpage.render(scale=dpi/72, grayscale=True)) as bitmap:
                                        normalized, check['dewarp'] = auto_dewarp(normalized, np.array(bitmap.to_pil().convert('L')), template_page, dpi)
                        result_name = f"page-{number:04d}-file-{file_number:03d}-{index:03d}"
                        with tempfile.TemporaryDirectory(dir=output) as directory:
                            location = Path(directory)
                            save_image(location / "rectified.png", normalized)
                            samples, calibration = sample_cells(normalized, image, matrix, template_page,
                                                                manifest, dpi, location)
                            destination=output/result_name
                            if destination.exists() and resume:
                                if destination.resolve().parent != output.resolve():
                                    raise ValueError('扫描缓存路径无效。')
                                shutil.rmtree(destination)
                            location.rename(destination)
                        status = "needs_review" if source_method == "manual" or any(s["flags"] for s in samples) else "imported"
                        row.update(status=status, template_page=number, page_match=source_method, folder=result_name,
                                   geometry=check, calibration=calibration, homography=matrix.tolist(), samples=samples,
                                   alternate_scan=number in usable)
                        usable[number] = usable.get(number, 0) + 1
                    except (OSError, ValueError, cv2.error, pdfium.PdfiumError, np.linalg.LinAlgError) as error:
                        row.update(status="failed", code=getattr(error, "code", "page_processing"), message=str(error))
                    record(row)
        except InterruptedError:
            raise
        except (OSError, ValueError, pdfium.PdfiumError, Image.DecompressionBombError) as error:
            record({**source_info, "status": "failed", "code": getattr(error, "code", "source_read"), "message": str(error)})
    report["missing_template_pages"] = [index for index in range(1, len(manifest["pages"]) + 1) if index not in usable]
    write_json(output / "scan-report.json", report)
    return report
