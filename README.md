# MyFonts 1.1.0

离线手写字体工作室。安装 `output/MyFonts-Setup.exe` 后，从左侧六步导航完成模板、打印、扫描、校对、字体生成和预览导出。窄窗口使用底部导航。

每个字符保留五个真实样本。支持 TTF、CFF OTF、WOFF2、五款静态字体、模板 PDF、manifest、预览 PDF、样本包和 `.myfonts` 项目包。内置 3500／7000／GB2312／ASCII 字表和两款 OFL 开源参考字体。支持浅色、深色和纯黑主题。

模板按 100% 实际大小打印，建议用深色笔书写、300 DPI 灰度扫描。通过外部设备取得 PDF 或图片后导入。识别失败时打开页面矫正，依次选择定位中心或正文格角。前四点确定透视，添加局部控制点可处理轻度弯曲。自动去畸变仅在留出定位点的误差降低时应用。

扫描任务逐页保存，暂停或异常退出后打开原项目，点击继续恢复。重扫与编辑建立新的活动版本，确认状态不沿用；原样本保留在版本历史中。补写模板用于补齐缺位。字体生成使用五个已确认样本，可以选择只导出已齐全的子集。

字体的上下文轮换依赖目标软件的 OpenType 支持。内置预览使用实际生成字体，可切换指定样本、上下文轮换和随机变体。字体生成前可调整基线、字宽比例与轮廓平滑。

## 本次更新（2026-11-30）

- 独立目标字集统一模板、校对、补写及字体导出范围，明确替换/追加；旧工程提供范围修正，范围外扫描保留历史。
- 默认查看已扫描，提供工程全部、待确认、已确认、缺样本、质量提示；每页 100 字，全部结果均可访问和选择。
- 批量确认、本字确认、自动确认及批次撤销；自动确认记录图像规则、时间和具体样本版本。导入后自动确认默认关闭。
- 首页集中新建、打开和最近工程；支持复制目录、移除历史、重新定位以及返回首页。
- 模板参数下方直接显示白纸预览，250 ms 防抖；按需绘制可见页，与 PDF 共用绘制函数；支持分页、跳页和缩放。
- 质量标签按需展开局部证据与原图对比，人工接受与复检结果分别记录。

可直接运行 `dist/MyFontsDesktop/MyFonts.exe`，或使用 `output/MyFonts-Setup.exe` 安装。交付验证记录位于 `output/delivery-20261130/VERIFICATION.txt`。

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

当前安装包面向 Windows x64。真实纸面扫描质量取决于打印浓度、分辨率与纸张平整程度，严重折皱或被裁掉的笔迹需要重新扫描或补写。笔画间隙和靠边检测是图像质量提示，需在校对页确认。
