import hashlib
import json
import re
import unicodedata
import uuid
import zlib


VERSION = 1
PAPERS = {"A4": (210_000, 297_000), "Letter": (215_900, 279_400)}
MODES = ("blank", "copy", "trace")
DICTIONARY = "DICT_5X5_100"
PAYLOAD = re.compile(r"MF1:([0-9a-f]{32}):([1-9a-z][0-9a-z]{0,5}):([0-9a-f]{12}):([0-9a-f]{8})")


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def characters(text):
    ordered = tuple(dict.fromkeys(text))
    writable = [char for char in ordered if not char.isspace() and unicodedata.category(char)[0] not in "CMZ"]
    writable_set = set(writable)
    ignored = [f"U+{ord(char):04X}" for char in ordered if char not in writable_set]
    if not writable:
        raise ValueError("没有可书写字符。")
    return writable, ignored


def marker_layout(width, height):
    inset, offset, half = 16_000, 11_000, 6_000
    centers = [(inset, inset), (width // 2, inset), (width - inset, inset),
               (width - inset, height // 2), (width - inset, height - inset),
               (width // 2, height - inset), (inset, height - inset), (inset, height // 2)]
    offsets = [(offset, 0), (offset, 0), (-offset, 0), (0, offset),
               (-offset, 0), (-offset, 0), (offset, 0), (0, -offset)]
    return [{"id": index,
             "corners": [[x - half, y - half], [x + half, y - half],
                         [x + half, y + half], [x - half, y + half]],
             "cross": [x + dx, y + dy]}
            for index, ((x, y), (dx, dy)) in enumerate(zip(centers, offsets, strict=True))]


def _base36(number):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    encoded = ""
    while number:
        number, digit = divmod(number, 36)
        encoded = digits[digit] + encoded
    return encoded


def qr_payload(manifest, page_number):
    prefix = f"MF1:{manifest['template_id']}:{_base36(page_number)}:{manifest['geometry_sha256'][:12]}"
    return f"{prefix}:{zlib.crc32(prefix.encode('ascii')):08x}"


def decode_payload(payload):
    match = PAYLOAD.fullmatch(payload)
    if not match:
        return None
    template_id, page, geometry, checksum = match.groups()
    if f"{zlib.crc32(payload.rsplit(':', 1)[0].encode('ascii')):08x}" != checksum:
        return None
    return template_id, int(page, 36), geometry


def make_manifest(text, paper, rows, cols, margin, mode, reference, preview_page=None, sample_count=5):
    if sample_count not in (1, 5):
        raise ValueError("样本数须为 1 或 5。")
    grid_cols, grid_rows = (2, 1) if sample_count == 1 else (3, 2)
    width, height = PAPERS[paper]
    if not 1 <= rows <= 15 or not 1 <= cols <= 10:
        raise ValueError("行列数超出范围。")
    if not 24_000 <= margin <= 50_000:
        raise ValueError("正文字区的左右边距须为 24–50 mm。")
    top, bottom = 36_000, height - 32_000
    group_width = (width - margin * 2) // cols
    group_height = (bottom - top) // rows
    gap, label, frame = 1300, 2600, 500
    side = min(15_000, (group_width - (grid_cols + 1) * gap) // grid_cols - 2 * frame,
               (group_height - (grid_rows + 1) * gap) // grid_rows - label - 2 * frame)
    if side < 8000:
        raise ValueError("格位太小，调整行列或边距，使可写区域至少为 8 mm。")
    chars, ignored = characters(text)
    markers = marker_layout(width, height)
    qr_rects = [[43_000, 11_000, 22_000, 22_000], [width - 65_000, height - 32_000, 22_000, 22_000]]
    calibration = [[76_000 + 6000 * i, height - 23_000, 4000, 3000] for i in range(3)]
    manifest = {"schema_version": VERSION, "template_version": VERSION,
                "template_id": uuid.uuid4().hex, "paper": paper, "width_um": width, "height_um": height,
                "coordinate_system": "top-left-x-right-y-down-um", "mode": mode,
                "charset": {"id": "custom", "version": 1, "sha256": digest(chars), "ignored": ignored},
                "reference": reference, "rows": rows, "cols": cols, "margin_um": margin,
                "recommended_dpi": 300, "side_um": side, "marker_dictionary": DICTIONARY,
                "markers": markers, "qr_rects": qr_rects, "calibration_rects": calibration, "pages": []}
    if sample_count == 1:
        manifest["sample_count"] = 1
    cell_width, cell_height = side + 2 * frame, side + 2 * frame + label
    capacity = rows * cols
    total_pages = (len(chars) + capacity - 1) // capacity
    starts = range(0, len(chars), capacity) if preview_page is None else ([min(max(1, preview_page), total_pages)*capacity-capacity] if total_pages else [])
    for first in starts:
        page_chars = []
        for position, char in enumerate(chars[first:first + capacity]):
            group_row, group_col = divmod(position, cols)
            left = margin + group_col * group_width + (group_width - grid_cols * cell_width - (grid_cols - 1) * gap) // 2
            upper = top + group_row * group_height + (group_height - grid_rows * cell_height - (grid_rows - 1) * gap) // 2
            boxes = []
            for number in range(sample_count + 1):
                row, col = divmod(number, grid_cols)
                x, y = left + col * (cell_width + gap), upper + row * (cell_height + gap)
                boxes.append({"slot_no": number, "outer_rect": [x, y, cell_width, cell_height],
                              "ink_rect": [x + frame, y + label + frame, side, side],
                              "label_rect": [x + frame, y, side, label]})
            page_chars.append({"index": first + position + 1, "text": char, "codepoint": ord(char),
                               "reference_cell": boxes[0], "cells": boxes[1:]})
        manifest["pages"].append({"page_no": first // capacity + 1,
                                  "character_range": [first + 1, first + len(page_chars)],
                                  "characters": page_chars})
    for page in manifest["pages"]:
        page["page_count"] = total_pages
    manifest["geometry_sha256"] = geometry_digest(manifest)
    return manifest


def geometry_digest(manifest):
    return digest({key: value for key, value in manifest.items()
                   if key not in {"pdf_sha256", "geometry_sha256"}})


def load_manifest(path):
    with path.open(encoding="utf-8") as source:
        manifest = json.load(source)
    if not isinstance(manifest, dict) or manifest.get("schema_version") != VERSION:
        raise ValueError("不支持的模板 manifest 版本。")
    if manifest.get("geometry_sha256") != geometry_digest(manifest):
        raise ValueError("manifest 的版式校验值不匹配。")
    try:
        if (manifest["marker_dictionary"] != DICTIONARY or
                (manifest["width_um"], manifest["height_um"]) != PAPERS[manifest["paper"]] or
                not manifest["pages"] or not re.fullmatch(r"[0-9a-f]{32}", manifest["template_id"])):
            raise ValueError("manifest 版式数据无效。")
        if manifest.get("sample_count", 5) not in (1, 5):
            raise ValueError("样本数无效。")
        for index, page in enumerate(manifest["pages"], 1):
            if page["page_no"] != index or any([cell["slot_no"] for cell in entry["cells"]] != list(range(1, manifest.get("sample_count", 5) + 1))
                                                for entry in page["characters"]):
                raise ValueError("manifest 页码或槽号无效。")
    except (KeyError, TypeError) as error:
        raise ValueError("manifest 缺少必要的版式数据。") from error
    return manifest


def write_json(path, value):
    temp_path = path.with_name(path.name + ".tmp")
    temp_path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp_path.replace(path)
