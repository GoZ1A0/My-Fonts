import argparse
from pathlib import Path
import sys

from .layout import MODES, PAPERS, load_manifest


EXAMPLE = "永人山水火木中你我手写字体国好A7。，"


def template(args):
    from .template import generate

    if args.example:
        text = EXAMPLE
    elif args.text_file is not None:
        text = args.text_file.read_text(encoding="utf-8-sig")
    else:
        text = args.text
    pdf, manifest_path, manifest = generate(args.output, text, args.paper, args.rows,
                                            args.cols, round(args.margin_mm * 1000), args.mode)
    print(f"模板：{pdf}\n版式：{manifest_path}")
    print(f"{len(manifest['pages'])} 页，{manifest['pages'][-1]['character_range'][-1]} 字，"
          f"每字 5 格，书写区 {manifest['side_um'] / 1000:g} mm。")
    if manifest["side_um"] < 12_000:
        print("当前可写区小于 12 mm，建议先试打一页。")
    if manifest["charset"]["ignored"]:
        print("跳过空白、组合标记与控制码：" + " ".join(manifest["charset"]["ignored"]))
    return 0


def scan(args):
    from .scan import import_scans

    if not 180 <= args.dpi <= 450:
        raise ValueError("导入 DPI 须在 180–450 范围内，建议使用 300。")

    def progress(row):
        path = Path(row["source"]).name
        prefix = f"{path} 第 {row['source_page']} 页" if row["source_page"] else path
        if row["status"] == "failed":
            print(f"{prefix}：{row['message']}", flush=True)
        elif row["status"] == "duplicate_file":
            print(f"{prefix}：跳过重复文件。", flush=True)
        else:
            review = sum(bool(sample["flags"]) for sample in row["samples"])
            print(f"{prefix} → 模板第 {row['template_page']} 页，{len(row['samples'])} 格，{review} 格待检查。", flush=True)

    manifest = load_manifest(args.manifest)
    report = import_scans(args.input, manifest, args.output, args.dpi, args.recursive, args.page, progress)
    if report["missing_template_pages"]:
        print(f"有 {len(report['missing_template_pages'])} 张模板页尚未导入，详见报告。")
    print(f"报告：{args.output / 'scan-report.json'}")
    return int(any(row["status"] == "failed" for row in report["pages"]))


def make_parser():
    parser = argparse.ArgumentParser(prog="python -m myfonts", description="MyFonts 离线打印模板与扫描分格")
    commands = parser.add_subparsers(required=True)
    generator = commands.add_parser("template", help="生成模板 PDF 与 manifest")
    characters = generator.add_mutually_exclusive_group(required=True)
    characters.add_argument("--text", help="指定书写字符")
    characters.add_argument("--text-file", type=Path, help="从 UTF-8 文本读取字符")
    characters.add_argument("--example", action="store_true", help="使用内置试打字符")
    generator.add_argument("--output", type=Path, required=True, help="输出文件基本路径")
    generator.add_argument("--paper", choices=PAPERS, default="A4")
    generator.add_argument("--mode", choices=MODES, default="blank", help="空白、临摹、描红")
    generator.add_argument("--rows", type=int, default=5)
    generator.add_argument("--cols", type=int, default=3)
    generator.add_argument("--margin-mm", type=float, default=24, help="正文字区左右边距")
    generator.set_defaults(run=template)

    importer = commands.add_parser("scan", help="导入扫描件、自动矫正和分格")
    importer.add_argument("--manifest", type=Path, required=True)
    importer.add_argument("--input", type=Path, nargs="+", required=True, help="扫描文件与文件夹")
    importer.add_argument("--output", type=Path, required=True, help="存放样本和报告的空目录")
    importer.add_argument("--recursive", action="store_true")
    importer.add_argument("--dpi", type=int, default=300)
    importer.add_argument("--page", type=int, help="确认二维码不可读的单页所对应的模板页码")
    importer.set_defaults(run=scan)
    return parser


def main():
    parser = make_parser()
    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError, OverflowError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
