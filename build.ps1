$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONPATH = (Resolve-Path .runtime).Path
node node_modules/esbuild/bin/esbuild ui/app.js --bundle --format=esm --outfile=ui/bundle.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$engineStage = Join-Path $PSScriptRoot ('output/engine-stage-' + [guid]::NewGuid().ToString('N'))
$env:MYFONTS_ENGINE_STAGE = $engineStage
python -m PyInstaller --distpath $engineStage --noconfirm --console --name MyFontsEngine --paths .runtime --add-data 'myfonts/assets;myfonts/assets' --add-data "myfonts/sdt_worker.py;myfonts" --hidden-import myfonts.broker --hidden-import myfonts.mcp --collect-all pypdfium2 --collect-all cv2 worker.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
@'
from pathlib import Path
import json
import shutil
root=Path.cwd()
version=json.loads((root/'package.json').read_text())['version']
destination=root/'dist'/('MyFonts-'+version)
if destination.exists():
    if destination.resolve().parent != (root/'dist').resolve(): raise ValueError('Invalid staging path')
    shutil.rmtree(destination)
shutil.copytree(root/'node_modules/electron/dist',destination)
(destination/'electron.exe').rename(destination/'MyFonts.exe')
from PyInstaller.utils.win32.icon import CopyIcons_FromIco
CopyIcons_FromIco(str(destination/'MyFonts.exe'),[str(root/'ui/assets/brand/app.ico')])
resources=destination/'resources'
import os
shutil.copytree(Path(os.environ['MYFONTS_ENGINE_STAGE'])/'MyFontsEngine',resources/'engine')
shutil.copytree(root/'ui',resources/'ui',ignore=shutil.ignore_patterns('app.js'))
(resources/'app/electron').mkdir(parents=True)
shutil.copy(root/'electron/main.cjs',resources/'app/electron/main.cjs')
shutil.copy(root/'electron/preload.cjs',resources/'app/electron/preload.cjs')
shutil.copy(root/'electron/acceptance.cjs',resources/'app/electron/acceptance.cjs')
shutil.copy(root/'electron/fewshot-acceptance.cjs',resources/'app/electron/fewshot-acceptance.cjs')
shutil.copy(root/'electron/shell-acceptance.cjs',resources/'app/electron/shell-acceptance.cjs')
shutil.copy(root/'electron/window-appearance.cjs',resources/'app/electron/window-appearance.cjs')
shutil.copy(root/'electron/visual-acceptance.cjs',resources/'app/electron/visual-acceptance.cjs')
(resources/'app/package.json').write_text(json.dumps({'name':'myfonts','version':json.loads((root/'package.json').read_text())['version'],'main':'electron/main.cjs'}))
lines=[]
for file in destination.rglob('*'):
    if file.is_file(): lines.append('Delete "$INSTDIR\\'+str(file.relative_to(destination))+'"')
for folder in sorted((p for p in destination.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True):
    lines.append('RMDir "$INSTDIR\\'+str(folder.relative_to(destination))+'"')
(root/'output/uninstall-files.nsh').write_text('\n'.join(lines),encoding='utf-8')
'@ | python -
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\output\tools\nsis-3.11\makensis.exe /V2 ('/DAPP_STAGE=dist\MyFonts-' + (Get-Content package.json -Raw | ConvertFrom-Json).version) installer.nsi
exit $LASTEXITCODE
