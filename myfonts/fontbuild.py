from dataclasses import dataclass
import hashlib
import re
from pathlib import Path
import tempfile
import unicodedata

import cv2
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
import numpy as np
from PIL import Image


FORMATS = ("ttf", "otf", "woff2")
UPM = 1000
MAX_CHARACTERS = (65535 - 4) // 5


@dataclass(frozen=True)
class Glyph:
    contours: tuple
    advance: int
    bearing: int


def outlines(path, smoothing):
    with Image.open(path) as image:
        if image.width * image.height > 4_000_000:
            raise ValueError(f"字形样本尺寸过大：{path.name}")
        mask = np.asarray(image.convert("L")) < 128
    bitmap = mask.astype(np.uint8) * 255
    # Contours trace pixel centers. Supersampling keeps a one-pixel dot or thin stroke drawable.
    doubled = cv2.resize(bitmap, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    contours, _ = cv2.findContours(doubled, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    paths = []
    segment = max(bitmap.shape) * 0.0045 * smoothing
    for contour in contours:
        if abs(cv2.contourArea(contour)) < 1:
            continue
        approx = cv2.approxPolyDP(contour, segment, True) if segment else contour
        if len(approx) < 3:
            approx = contour
        if len(approx) >= 3:
            paths.append(approx.reshape(-1, 2) / (2 * max(bitmap.shape)))
    if not paths:
        raise ValueError(f"样本中没有可用轮廓：{path.name}")
    return paths


def normalize(codepoint, masks, smoothing, baseline_shift=0, width_scale=1):
    paths = [outlines(mask, smoothing) for mask in masks]
    edges = np.array([(min(p[:, 0].min() for p in glyph), max(p[:, 0].max() for p in glyph),
                       min(p[:, 1].min() for p in glyph), max(p[:, 1].max() for p in glyph)) for glyph in paths])
    left, right, _, bottom = np.median(edges, axis=0)
    char = chr(codepoint)
    full_width = unicodedata.east_asian_width(char) in {"W", "F"}
    punctuation = unicodedata.category(char).startswith("P")
    height_scale = 850
    if full_width:
        advance, baseline = 1000, 0.83
    else:
        advance = int(np.clip((right - left) * height_scale + 105, 240, 1000))
        baseline = 0.77 if punctuation or char in "gjpqy" else float(np.clip(bottom, 0.59, 0.88))
    advance=round(advance*width_scale)
    offset = advance / 2 - (left + right) / 2 * height_scale
    glyphs = []
    for glyph in paths:
        new_paths = []
        for contour in glyph:
            points = tuple(dict.fromkeys((round(x * height_scale + offset), round((baseline - y) * height_scale + baseline_shift))
                                         for x, y in contour))
            if len(points) >= 3:
                new_paths.append(points)
        if not new_paths:
            raise ValueError(f"U+{codepoint:04X} 的一个样本轮廓退化。")
        bearing = min(x for path in new_paths for x, _ in path)
        glyphs.append(Glyph(tuple(new_paths), advance, bearing))
    return glyphs


def glyph_names(codepoint):
    base = f"uni{codepoint:04X}" if codepoint <= 0xFFFF else f"u{codepoint:05X}"
    return [base, *(f"{base}.alt{index}" for index in range(2, 6))]


def feature_source(names):
    lines = ["languagesystem DFLT dflt;", "languagesystem hani dflt;", "languagesystem latn dflt;",
             "languagesystem kana dflt;", "languagesystem grek dflt;", "languagesystem cyrl dflt;"]
    for index, group in enumerate(zip(*names, strict=True), 1):
        lines.append(f"@V{index} = [{ ' '.join(group) }];")
    for index in range(2, 6):
        lines += [f"lookup To{index} useExtension {{", f"  sub @V1 by @V{index};", f"}} To{index};",
                  f"feature ss{index - 1:02d} {{ lookup To{index}; }} ss{index - 1:02d};"]
    lines += ["feature salt {", "  lookup Alternates useExtension {"]
    for start in range(0, len(names), 1200):
        if start:
            lines.append("    subtable;")
        for base, *alternates in names[start:start + 1200]:
            lines.append(f"    sub {base} from [{' '.join(alternates)}];")
    lines += ["  } Alternates;", "} salt;", "feature calt {", "  lookup Rotate useExtension {"]
    for index in range(1, 5):
        lines.append(f"    sub @V{index} @V1' lookup To{index + 1};")
    lines += ["  } Rotate;", "} calt;"]
    return "\n".join(lines)


def draw_glyph(glyph, cff):
    if cff:
        pen = T2CharStringPen(width=glyph.advance, glyphSet=None)
    else:
        pen = TTGlyphPen(None)
    for points in glyph.contours:
        pen.moveTo(points[0])
        for x, y in points[1:]:
            pen.lineTo((x, y))
        pen.closePath()
    return pen.getCharString() if cff else pen.glyph()


def make_font(family, glyphs, mapping, author, version, cff, features):
    key = hashlib.sha256(family.encode("utf-8")).hexdigest()[:8]
    latin = re.sub(r"[^A-Za-z0-9]", "", family)[:37]
    postscript = f"{latin or 'MyFonts'}-{key}"
    names = {"familyName": family, "styleName": "Regular", "uniqueFontIdentifier": f"{postscript};{version}",
             "fullName": family, "psName": postscript, "version": f"Version {version}"}
    if author:
        names["designer"] = author
    builder = FontBuilder(UPM, isTTF=not cff)
    builder.setupGlyphOrder(list(glyphs))
    builder.setupCharacterMap(mapping)
    contours = {name: draw_glyph(glyph, cff) for name, glyph in glyphs.items()}
    if cff:
        builder.setupCFF(postscript, {"FullName": postscript, "FamilyName": postscript,
                                      "Weight": "Regular"}, contours, {})
    else:
        builder.setupGlyf(contours)
    builder.setupHorizontalMetrics({name: (glyph.advance, glyph.bearing) for name, glyph in glyphs.items()})
    builder.setupHorizontalHeader(ascent=900, descent=-300)
    builder.setupNameTable(names)
    builder.setupOS2(sTypoAscender=900, sTypoDescender=-300, usWinAscent=900, usWinDescent=300)
    builder.setupPost(keepGlyphNames=False)
    if features:
        addOpenTypeFeaturesFromString(builder.font, features, tables=["GSUB"])
    return builder.font


def build_fonts(samples, directory, family, *, author="", version="1.000", formats=FORMATS,
                smoothing=0.45, static=False, progress=None, baseline_shift=0, width_scale=1):
    family = family.strip()
    if not family or len(family) > 80 or len(author) > 80:
        raise ValueError("请填写 1–80 字符的字体名称，作者最多 80 字符。")
    if not re.fullmatch(r"\d{1,4}\.\d{1,3}", version):
        raise ValueError("版本号格式例如 1.000。")
    if not 0 <= smoothing <= 1:
        raise ValueError("平滑度须为 0–1。")
    if not -150 <= baseline_shift <= 150 or not .7 <= width_scale <= 1.5:
        raise ValueError('基线偏移须为 -150 至 150，字宽比例须为 0.7 至 1.5。')
    if not formats or set(formats) - set(FORMATS):
        raise ValueError("请至少选择一种受支持的字体格式。")
    if not 1 <= len(samples) <= MAX_CHARACTERS:
        raise ValueError(f"每个字体包须包含 1–{MAX_CHARACTERS} 个可书写字符。")

    mapping = {32: "space", 0x3000: "uni3000"}
    glyphs = {".notdef": Glyph((((60, 0), (60, 690), (500, 690), (500, 0)),
                               ((130, 75), (430, 75), (430, 615), (130, 615))), 560, 60),
              "space": Glyph((), 300, 0), "uni3000": Glyph((), 1000, 0)}
    counts = {len(masks) for masks in samples.values()}
    if counts not in ({1}, {5}):
        raise ValueError("所有字符须具有一致的一个或五个样本。")
    single = counts == {1}
    if single and static:
        raise ValueError("单字形字体无五款变体包。")
    names = []
    for index, (codepoint, masks) in enumerate(sorted(samples.items()), 1):
        if not 0 < codepoint <= 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF or codepoint in mapping or len(masks) not in (1, 5):
            raise ValueError(f"U+{codepoint:04X} 必须有五个来自不同槽位的手写样本。")
        variants = glyph_names(codepoint)[:len(masks)]
        mapping[codepoint] = variants[0]
        names.append(variants)
        for name, outline in zip(variants, normalize(codepoint, masks, smoothing, baseline_shift, width_scale), strict=True):
            glyphs[name] = outline
        if progress and (index % 25 == 0 or index == len(samples)):
            progress(f"提取轮廓 {index}/{len(samples)}")

    features = None if single else feature_source(names)
    directory.mkdir(parents=True, exist_ok=True)
    written = []
    with tempfile.TemporaryDirectory(dir=directory) as temporary:
        staging = Path(temporary)
        if "ttf" in formats or "woff2" in formats:
            if progress:
                progress("编译 TrueType 字形和 GSUB")
            true_type = make_font(family, glyphs, mapping, author, version, False, features)
            if "ttf" in formats:
                true_type.save(staging / "MyFonts.ttf")
                written.append("MyFonts.ttf")
            if "woff2" in formats:
                true_type.flavor = "woff2"
                true_type.save(staging / "MyFonts.woff2")
                written.append("MyFonts.woff2")
        if "otf" in formats:
            if progress:
                progress("编译 OpenType CFF 字形和 GSUB")
            make_font(family, glyphs, mapping, author, version, True, features).save(staging / "MyFonts.otf")
            written.append("MyFonts.otf")
        if static:
            base = {name: glyphs[name] for name in (".notdef", "space", "uni3000")}
            for index in range(5):
                name = f"MyFonts-Style{index + 1}.ttf"
                fixed = {**base, **{options[0]: glyphs[options[index]] for options in names}}
                make_font(f"{family} Style {index + 1}", fixed, mapping, author, version, False, None).save(staging / name)
                written.append(name)
        expected = len(glyphs)
        for name in written:
            with TTFont(staging / name) as font:
                required = len(samples) + 3 if "-Style" in name else expected
                if font["maxp"].numGlyphs != required or font.getBestCmap().keys() != mapping.keys():
                    raise ValueError(f"字体没有保留预期的字形映射：{name}")
                if not single and "-Style" not in name and "GSUB" not in font:
                    raise ValueError(f"字体缺少变体表：{name}")
        for name in written:
            (staging / name).replace(directory / name)
    return written
