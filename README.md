# MyFonts

离线手写字体工作室。安装 `output/MyFonts-Setup.exe` 后，从左侧六步导航完成模板、打印、扫描、校对、字体生成和预览导出。窄窗口使用底部导航。

每个字符保留五个真实样本。支持 TTF、CFF OTF、WOFF2、五款静态字体、模板 PDF、manifest、预览 PDF、样本包和 `.myfonts` 项目包。内置 3500／7000／GB2312／ASCII 字表和两款 OFL 开源参考字体。支持浅色、深色和纯黑主题。

模板按 100% 实际大小打印，建议用深色笔书写、300 DPI 灰度扫描。通过外部设备取得 PDF 或图片后导入。识别失败时打开页面矫正，依次选择定位中心或正文格角。前四点确定透视，添加局部控制点可处理轻度弯曲。自动去畸变仅在留出定位点的误差降低时应用。

扫描任务逐页保存，暂停或异常退出后打开原项目，点击继续恢复。已确认样本在再次导入时保留优先级，补写模板用于补齐缺位。字体生成使用五个已确认样本，可以选择只导出已齐全的子集。

字体的上下文轮换依赖目标软件的 OpenType 支持。内置预览使用实际生成字体，可切换指定样本、上下文轮换和随机变体。字体生成前可调整基线、字宽比例与轮廓平滑。

## 从源码运行

需要 Windows x64、Python 3.11+、Node.js 和 NSIS。安装依赖后运行 `build.ps1`。构建脚本使用项目内 `.runtime` 作为 Python 依赖目录，并从 `output/tools/nsis-3.11/makensis.exe` 生成安装包。

```powershell
python -m pip install --target .runtime -r requirements-dev.txt
npm.cmd ci
.\build.ps1
```

开发界面可以运行 `npm.cmd start`。打印与导入命令保留在 `python -m myfonts --help`。

```powershell
$env:PYTHONPATH = (Resolve-Path .runtime).Path
python -m unittest discover -s tests -v
```

## 数据与许可

项目数据库、模板、原扫描、样本修订和字体版本保存在所选项目目录。项目包能在另一位置恢复。首次打开旧 JSON 项目时迁移到 SQLite，原文件保留。参考字体及许可位于 `myfonts/assets`，字表来源见 `CHARSET-SOURCES.txt`。

当前环境对根目录 `.git` 设置了只读权限，本地提交保存在 `output/local-history.git`，工作目录仍为本项目。查看提交可以运行 `git --git-dir=output/local-history.git log --oneline`。

当前安装包面向 Windows x64。真实纸面扫描质量取决于打印浓度、分辨率与纸张平整程度，严重折皱或被裁掉的笔迹需要重新扫描或补写。断墨和越界检测是质量提示，需在校对页确认。
