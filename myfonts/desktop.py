"""Launch the Material 3 desktop application."""
from pathlib import Path
import subprocess


def main():
    root = Path(__file__).resolve().parent.parent
    executable = root / "node_modules/electron/dist/electron.exe"
    if not executable.exists():
        raise RuntimeError("请先安装桌面依赖并运行 build.ps1，或直接运行 MyFonts 安装包。")
    raise SystemExit(subprocess.call([str(executable), str(root)], cwd=root))
