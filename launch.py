import sys

from myfonts.desktop import main

if __name__ == '__main__':
    if '--self-test' in sys.argv:
        from pathlib import Path
        from PIL import Image, ImageDraw
        from myfonts.template import generate
        from myfonts.fontbuild import build_fonts
        folder = Path(sys.argv[sys.argv.index('--self-test') + 1])
        folder.mkdir(parents=True, exist_ok=True)
        try:
            generate(folder / 'test', 'A')
            paths = []
            for index in range(5):
                image = Image.new('L', (180, 180), 255)
                ImageDraw.Draw(image).line([(40+index*8, 30), (90, 150)], fill=0, width=5)
                path = folder / f'{index}.png'
                image.save(path)
                paths.append(path)
            build_fonts({65: paths}, folder, 'Package Check')
            (folder / 'result.txt').write_text('OK', encoding='utf-8')
        except Exception:
            import traceback
            (folder / 'result.txt').write_text(traceback.format_exc(), encoding='utf-8')
            raise
    else:
        main()
