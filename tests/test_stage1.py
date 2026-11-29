from pathlib import Path
import shutil
import tempfile
import unittest

import cv2
import numpy as np
from PIL import Image

from myfonts.layout import load_manifest
from myfonts.scan import import_scans, page_images, pixels
from myfonts.template import generate


DPI = 300
SCALE = DPI / 25_400


def draw_samples(image, page, skip_first=False):
    sheet = image.copy()
    for entry in page["characters"]:
        for cell in entry["cells"]:
            slot = cell["slot_no"]
            if skip_first and entry["index"] == 1 and slot == 1:
                continue
            x0, y0, x1, y1 = pixels(cell["ink_rect"], SCALE)
            mid_x = x0 + (x1 - x0) * slot // 6
            mid_y = (y0 + y1) // 2
            cv2.line(sheet, (mid_x, mid_y - 21), (mid_x, mid_y + 21), 20, 5)
            cv2.line(sheet, (mid_x - 6, mid_y - 10), (mid_x + 6, mid_y + 5), 20, 4)
    return sheet


def distort(image):
    height, width = image.shape
    source = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
    target = np.float32([[27, 65], [width + 60, 4], [width + 23, height + 40], [5, height - 26]])
    matrix = cv2.getPerspectiveTransform(source, target)
    warped = cv2.warpPerspective(image, matrix, (width + 65, height + 50), borderValue=255)
    return cv2.rotate(warped[31:-29, 32:-30], cv2.ROTATE_90_CLOCKWISE)


class StageOneTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def build(self, text, **options):
        pdf, manifest_path, manifest = generate(self.root / "sheets", text, **options)
        images = [image for _, image in page_images(pdf, DPI)]
        self.assertTrue(all(isinstance(image, np.ndarray) for image in images))
        return pdf, manifest_path, manifest, images

    def test_raster_pdf_wrong_order_perspective_crop_and_all_slots(self):
        _, manifest_path, manifest, originals = self.build("永人山水火木中你我手写字体国好A7。，")
        self.assertEqual(len(originals), 2)
        first, second = [draw_samples(image, page, skip_first=True)
                         for image, page in zip(originals, manifest["pages"], strict=True)]
        first = distort(first)
        second = cv2.rotate(second, cv2.ROTATE_180)
        scan_path = self.root / "raster-scan.pdf"
        Image.fromarray(second).convert("RGB").save(scan_path, save_all=True,
                                                     append_images=[Image.fromarray(first).convert("RGB")],
                                                     resolution=DPI, quality=91)
        out = self.root / "imported"
        report = import_scans([scan_path], load_manifest(manifest_path), out, DPI)
        rows = report["pages"]
        self.assertEqual([r.get("template_page") for r in rows], [2, 1], rows)
        self.assertFalse(report["missing_template_pages"])
        self.assertEqual(sum(len(row["samples"]) for row in rows), 95)
        for row in rows:
            self.assertLessEqual(row["geometry"]["residual_p95_mm"], 0.6)
            for sample in row["samples"]:
                with Image.open(out / row["folder"] / sample["mask"]) as image:
                    mask = np.array(image)
                if sample["character_index"] == 1 and sample["slot_no"] == 1:
                    self.assertEqual(sample["flags"], ["blank_or_very_pale"])
                    self.assertTrue((mask == 255).all())
                    continue
                self.assertEqual(sample["flags"], [], sample)
                _, xs = np.where(mask == 0)
                self.assertGreater(len(xs), 160)
                self.assertAlmostEqual(xs.mean() / mask.shape[1], sample["slot_no"] / 6, delta=0.05)

    def test_letter_copy_and_trace_keep_print_guides_out_of_masks(self):
        for mode in ("copy", "trace"):
            with self.subTest(mode=mode):
                _, _, manifest, images = self.build("永i。", paper="Letter", mode=mode)
                sheet = draw_samples(images[0], manifest["pages"][0], skip_first=True)
                path = self.root / f"{mode}.png"
                Image.fromarray(sheet).save(path)
                result = import_scans([path], manifest, self.root / f"out-{mode}", DPI)["pages"][0]
                self.assertEqual(result["status"], "needs_review", result)
                self.assertEqual(result["samples"][0]["flags"], ["blank_or_very_pale"])
                self.assertLess(result["samples"][0]["ink_pixels"], 6)
                self.assertTrue(all(s["ink_pixels"] > 160 for s in result["samples"][1:]))

    def test_marker_and_qr_redundancy(self):
        _, _, manifest, images = self.build("山水")
        image = draw_samples(images[0], manifest["pages"][0])
        for rect in [manifest["qr_rects"][0], [9_000, 9_000, 14_000, 14_000]]:
            x0, y0, x1, y1 = pixels(rect, SCALE)
            image[y0:y1, x0:x1] = 255
        image = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
        path = self.root / "missing-marks.png"
        Image.fromarray(image).save(path)
        row = import_scans([path], manifest, self.root / "out", DPI)["pages"][0]
        self.assertEqual(row["status"], "imported", row)
        self.assertEqual(len(row["geometry"]["marker_ids"]), 7)

    def test_page_conflicts_and_manual_fallback(self):
        _, _, manifest, pages = self.build("永人", rows=1, cols=1)
        path = self.root / "conflict.png"
        mixed = pages[0].copy()
        x0, y0, x1, y1 = pixels(manifest["qr_rects"][1], SCALE)
        mixed[y0:y1, x0:x1] = pages[1][y0:y1, x0:x1]
        Image.fromarray(mixed).save(path)
        row = import_scans([path], manifest, self.root / "conflict", DPI)["pages"][0]
        self.assertEqual(row.get("code"), "qr_conflict", row)
        for rect in manifest["qr_rects"]:
            x0, y0, x1, y1 = pixels(rect, SCALE)
            mixed[y0:y1, x0:x1] = 255
        Image.fromarray(mixed).save(path)
        row = import_scans([path], manifest, self.root / "manual", DPI, fallback=1)["pages"][0]
        self.assertEqual(row.get("page_match"), "manual", row)
        self.assertEqual(row["status"], "needs_review")

    def test_folder_skips_identical_files_and_reports_bad_file(self):
        _, _, manifest, images = self.build("A")
        folder = self.root / "scans"
        folder.mkdir()
        first = folder / "01.png"
        Image.fromarray(images[0]).save(first)
        shutil.copyfile(first, folder / "02.png")
        (folder / "03.pdf").write_text("invalid PDF", encoding="ascii")
        report = import_scans([folder], manifest, self.root / "out", DPI)
        self.assertEqual([row["status"] for row in report["pages"]], ["needs_review", "duplicate_file", "failed"])


if __name__ == "__main__":
    unittest.main()
