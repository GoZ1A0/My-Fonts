# MyFonts

MyFonts 是 Windows 离线手写字体工作室：打印模板、填写笔迹并扫描，在校对后生成可安装的个人字体。支持单字形工程和五样本变体工程。

## 功能

- 根据目标字符生成带定位标记的 PDF 模板，支持分页预览、补写和模板合并。
- 导入扫描 PDF 或图片，定位、分格并提示空白、触边和疑似断墨；支持手动校准和可恢复任务。
- 校对样本、比较清理或断墨处理候选，确认、撤销并保留工程版本历史。
- 从已确认真迹选择参考字，使用本地 SDT 模型生成整字候选；候选需要人工确认。模型配置位于左上角 MyFonts 菜单的设置中。
- 导出 TTF、OTF 和 WOFF2；五样本工程可生成变体，支持的软件可使用 OpenType 上下文轮换。
- 提供本地 stdio MCP 服务，支持 Agent 规划参考样本、检查、生成候选、制作补写清单和导出已批准字体。
- 支持简体中文、英文，浅色、深色和 OLED 主题。

## 安装与使用

从 [Releases](https://github.com/GoZ1A0/My-Fonts/releases) 下载 Windows x64 安装包并运行。新建工程后选择单字形或五样本模式，设置目标字符，打印模板并按实际大小书写；以建议 300 DPI 扫描，导入后逐字校对，再生成字体。

AI 功能需要单独准备 SDT 代码、权重、内容字库及兼容的 Python/PyTorch 环境，在设置中导入配置并校验。代码许可见 [SDT 官方仓库](https://github.com/dailenson/SDT)；权重和数据的再分发条件尚待确认，本项目发布包不包含这些资源。没有模型时仍可扫描、手工校对与导出。

SDT 生成的是整字替代候选，图像清理和断墨处理也会产生待审候选。自动检查提供图像质量提示，字符正确性和个人笔迹相似度仍需本人判断。数学字符按 Unicode 普通字形导出，不包含 OpenType MATH 表。

## MCP 配置

安装后将下列路径改为实际安装位置；客户端与桌面程序默认共享本机工程引擎。自定义 `MYFONTS_PROFILE` 时两端应使用相同目录。

```json
{
  "mcpServers": {
    "myfonts": {
      "command": "C:\\Users\\YOUR_NAME\\AppData\\Local\\Programs\\MyFonts\\resources\\engine\\MyFontsEngine.exe",
      "args": ["--mcp"]
    }
  }
}
```

## 从源码构建

需要 Windows x64、Python 3.11+、Node.js 和 NSIS 3.11。构建脚本使用 `.runtime` 作为 Python 依赖目录，并调用 `output/tools/nsis-3.11/makensis.exe`；需先将 NSIS 安放到该位置。

```powershell
python -m pip install --target .runtime -r requirements-dev.txt
npm.cmd ci
.\build.ps1
```

```powershell
$env:PYTHONPATH = (Resolve-Path .runtime).Path
python -m unittest discover -s tests -v
```

工程数据库、扫描原件、样本修订及字体输出保存在用户选择的工程目录。参考字体和许可信息位于 `myfonts/assets`。请以实际打印、扫描和字体安装环境检查结果。

## 更新记录

### 1.5.0

- AI 配置移至设置，扫描与校对工作区集中检查、处理候选和整字生成。
- 真迹参考跨样本槽位选择并追踪来源；生成任务冻结参考快照。候选须人工采用。
- 新增 MCP 参考池、样本检查和处理候选接口，修复滚动条与工作区圆角干涉。

### 1.4.1

- 工作区统一四角圆弧，接入新的应用图标和随主题切换的文字标志。

### 1.4.0

- 新增单字形工程、本地 SDT 候选生成和 MCP 工作流，保留五样本工程兼容性。
- 工程操作与设置集中到左上角弹出菜单。

### 1.3.0

- 统一无描边色块界面、表单控件、窗口图标和紧凑样本操作区。

### 1.2.1

- 修复原生窗口四角与客户区衔接。

### 1.2.0

- 增加字符扩充、模板合并、工程版本图和扫描任务恢复。
