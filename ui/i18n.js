// Centralized UI translations. Form values and user-marked content are never translated.
const pairs = `
处理方式|Processing method
阈值提取|Threshold extraction
背景清理|Background cleanup
提取阈值|Extraction threshold
AI 辅助|AI assistance
检查样本|Check samples
提取清理候选|Create cleanup candidate
断墨修复候选|Create gap repair candidate
更新真迹参考|Update handwriting references
生成整字候选|Generate replacement glyph
待审候选|Review candidates
校验模型|Validate model
运行设备|Device
参考字数|Reference characters
导入后检查|Check after import
未配置模型|Model not configured
候选比较|Compare candidate
当前字形|Current glyph
转入待确认|Send to review
拒绝|Reject
查看整字候选|View replacement
查看处理候选|View processed candidate

工程菜单|Project menu

导出单字形|Export single glyph

需补写|Needs rewriting
真迹|Handwritten
查看 AI 候选|View AI candidate
标准字形|Reference glyph
AI 字形候选|AI candidates
就绪|Ready
任务|Task
手写补齐|Write manually
已确认参考|Confirmed references
待写|To write
请选择模型配置文件|Select a model configuration

工程模式|Project mode
单字形|Single glyph
五样本变体|Five variants
AI 补字|AI glyphs
AI 待审|AI review
已采用|Accepted
参考字数|Reference count
建议手写字单|Plan references
打印建议字单|Print references
留出字|Held-out characters
导入模型配置|Import model configuration
生成目标|Target characters
生成候选|Generate candidates
校对候选|Review candidates
生成补写模板|Print rewrites
请选择模型配置文件|Select a model configuration

默认收起|Collapsed by default
默认展开|Expanded by default
开源许可|Open source licenses
详情|Details
交换样本|Swap sample
交换到…|Swap with…
文件缺失或损坏|File missing or damaged
撤销本次确认|Undo this approval
加入工程|Include in project
已保留历史样本|Historical samples retained
当前汇总字集|Current combined scope
历史模板候选|Historical templates
暂无样本|No samples yet
已人工接受|Manually accepted
无局部证据|No regional evidence
已人工确认|Manually approved
深色笔|Dark pen
工程|Project
字符|Characters
批量|Batch
跳过|Skipped
缺失或版本已变化|Missing or version changed
五款静态字体包|Five static font files
仅导出已确认子集|Export approved subset only
变体|Variant
换一组|Shuffle
随机|Random
请先生成字体|Build a font first
请先生成模板|Generate a template first
导出日志|Export log
暂无工程|No projects yet
添加已有工程|Add existing project
选择|Choose
取消|Cancel
当前修改会自动保存为版本。切换后继续编辑将形成新分支。|Current changes will be saved as a checkpoint. Further edits will form a new branch.
没有可书写字符。|No writable characters.
PDF 与 manifest 校验值不匹配。|The PDF does not match the manifest checksum.
模板不存在。|Template not found.
模板字符编码无效。|Invalid template character encoding.
模板身份相同但内容不同。|Template identity conflict.
参考字体无效。|Invalid reference font.
请等待或暂停当前任务。|Wait for or pause the current task.
请先暂停当前任务。|Pause the current task first.
请先暂停或等待当前任务。|Pause or finish the current task first.
请等待任务结束后导出。|Wait for the current task before exporting.
所选目录没有 MyFonts 项目。|No MyFonts project in this folder.
目录已有项目。|A project already exists in this folder.
没有已确认的完整字符可生成字体。|No complete approved characters to build.
样本缺失或无有效笔迹，请编辑或补写。|Sample missing or empty; edit or rewrite it.
只能交换同一字符的五个槽位。|Only slots of the same character can be swapped.
样本图片过大。|Sample image is too large.
样本图片尺寸过大。|Sample dimensions are too large.
请选择项目目录以外的位置导出压缩包。|Export the archive outside the project folder.
文本文件超过 4 MB。|Text file exceeds 4 MB.
项目包过大。|Project archive is too large.
项目包路径无效。|Invalid archive path.
缺少项目数据库。|Project database is missing.
源文件没有该页。|Source page does not exist.
请先暂停当前项目的任务。|Pause the current project's task first.
旧项目样本路径超出目录。|Legacy sample path is outside the project.
不支持的模板 manifest 版本。|Unsupported template manifest version.
manifest 的版式校验值不匹配。|Manifest geometry checksum mismatch.
manifest 版式数据无效。|Invalid manifest layout.
manifest 页码或槽号无效。|Invalid manifest page or slot number.
manifest 缺少必要的版式数据。|Required manifest layout data is missing.
请选择空目录。|Choose an empty folder.
没有已确认的完整字符可导出。|No complete approved characters to export.
包含工程范围外字符，请选择替换或追加目标字集。|Characters are outside the project scope. Choose Replace or Append.
没有需要书写的字符。|No characters to write.
工程字集不能为空。|Project character set must not be empty.
请选择替换或追加工程字符。|Choose Replace or Append.
请打开项目。|Open a project first.
版本不存在。|Version not found.
该任务属于历史版本，请重新创建任务。|This task belongs to an old version. Create a new task.
任务已暂停|Task paused
已暂停，已完成页面已保存|Paused; completed pages saved
已恢复检查点，可继续任务|Checkpoint restored; ready to resume
没有缺少样本的字符。|No characters have missing samples.
路径超出项目目录。|Path is outside the project folder.
项目数据缺失。|Project data is missing.
不支持的项目版本。|Unsupported project version.
任务当前无法继续。|This task cannot be resumed in its current state.
已有任务运行中。|A task is already running.
请先选择四个分散的对应点。|Select four well-spaced corresponding points.
按顺序点击扫描图上的四角定位标志中心，也可选择正文格角添加局部控制点。|Select the four corner marker centers in order, or add cell corners as local control points.
原扫描缺失|Original scan missing
保留原扫描|Keep original scan
文件缺失，请重扫|Missing file; rescan
未扫描|Not scanned
前四点确定透视，增加正文格角可修正局部弯曲|The first four points define perspective; add cell corners for local correction
阈值分割后有效笔迹不足。|Insufficient ink after thresholding.
对照原图；调整提取阈值，或补写。|Compare the original; adjust extraction or rewrite.
有效连通笔迹接近写字框边缘 0.4 mm。|Ink is within 0.4 mm of the writing boundary.
对照原扫描；笔画完整可人工接受，截断则重新取样或补写。|Check the original scan. Accept intact strokes or resample clipped strokes.
相邻较大笔迹之间存在短而窄的间隙；可能是自然分笔。|A short narrow gap separates larger strokes; this may be intentional.
放大对照原图；自然分笔可人工接受，缺笔可编辑或补写。|Compare at higher zoom. Accept intentional gaps or edit incomplete strokes.
模板生成|Templates
打印说明|Printing
导入扫描|Scan import
样本校对|Review
字体生成|Build fonts
预览导出|Preview & export
版本|Versions
新建|New
打开|Open
导入项目|Import project
返回首页|Home
设置|Settings
返回|Back
外观|Appearance
主题|Theme
浅色|Light
深色|Dark
纯黑|OLED black
语言|Language
动画|Motion
正常|Normal
减少动态效果|Reduced motion
通用|General
关于|About
离线手写字体工作室|Offline handwriting font studio
手写字体工作室|Handwriting font studio
打开工程|Open project
新建工程|New project
恢复项目包|Restore project
最近工程|Recent projects
尚无工程|No projects yet
目录不可用|Directory unavailable
复制目录|Copy folder path
移除|Remove
重新定位|Locate
已复制|Copied
已移除|Removed
字符集|Character set
自定义|Custom
常用 3500|Common 3500
通用 7000|General 7000
数字|Digits
标点|Punctuation
导入文本|Import text
工程字集|Project characters
保持目标字集|Keep current scope
替换目标字集|Replace scope
追加字符|Append characters
书写字符|Characters to write
纸张|Paper
模式|Mode
空白|Blank
临摹|Copy
描红|Trace
参考字体|Reference font
思源黑体|Noto Sans CJK
思源宋体|Noto Serif CJK
字符组行数|Rows
字符组列数|Columns
边距 mm|Margin mm
预览范围|Preview range
普通模板|Standard template
缺位补写|Missing samples
生成模板 PDF|Generate template PDF
模板预览|Template preview
上一页|Previous
下一页|Next
预览页码|Page number
预览缩放|Zoom
适合页面|Fit page
适合宽度|Fit width
正在生成预览|Rendering preview
更新中|Updating
没有待补写内容|No missing samples
请输入书写字符|Enter characters
参数需要调整|Adjust parameters
实际大小|Actual size
导出模板|Export template
打开模板|Open template
模板|Template
扫描|Scan
字体|Font
样本确认|Sample approval
操作记录|Activity history
尚无任务|No tasks yet
已完成|Completed
处理中|Running
等待|Queued
等待处理|Queued
已暂停|Paused
失败|Failed
暂停|Pause
继续 / 重试|Resume / retry
加载更多|Load more
导入 PDF / 图片|Import PDF / images
导入文件夹|Import folder
手动页面矫正|Page calibration
导入后自动确认合格样本|Auto-approve eligible samples after import
扫描结果|Scan results
打开报告|Open report
尚无扫描件|No scans yet
扫描件|Scans
空白或浅墨|Blank or pale ink
笔迹靠近边缘|Ink near edge
参考线可能干扰|Possible guide interference
扫描范围不完整|Incomplete scan
疑似笔画间隙|Possible ink gap
工程全部|All project characters
已扫描|Scanned
待确认|Awaiting approval
已确认|Approved
缺样本|Missing samples
质量提示|Quality flags
筛选|Filter
搜索字符|Find characters
搜索|Search
全选筛选结果|Select all results
取消全选|Clear selection
确认所选|Approve selected
一键自动确认|Auto-approve
暂停全部任务|Pause all tasks
继续所有任务|Resume all tasks
没有匹配字符|No matching characters
确认本字全部样本|Approve all five samples
生成补写模板|Generate missing samples
确认记录|Approval history
已撤销|Undone
撤销|Undo
人工确认|Manual approval
批量确认|Batch approval
自动|Automatic
确认|Approve
样本|Sample
重写|Clear
编辑|Edit
删除|Delete
保留历史|Keep history
样本版本|Sample versions
已接受|Accepted
接受|Accept
原扫描|Original scan
旧版本质量记录，暂无局部证据。|Legacy quality record; no regional evidence.
已人工接受|Manually accepted
请对照原图复核，必要时重扫。|Compare with the original; rescan if needed.
提取笔迹 / 写字框|Extracted ink / writing cell
编辑笔迹|Edit ink
关闭|Close
画笔|Pen
橡皮|Eraser
框选|Crop
旋转|Rotate
保存|Save
页面校准|Page calibration
源页|Source page
加载|Load
模板页|Template page
撤销点|Undo point
矫正并分格|Correct & extract
左上标志中心|Top-left marker
右上标志中心|Top-right marker
左下标志中心|Bottom-left marker
右下标志中心|Bottom-right marker
基线偏移|Baseline offset
字宽比例|Width scale
平滑|Smoothing
字体名称|Font family
字体族名称|Font family
作者|Author
生成字体|Build font
仅导出完整确认子集|Export completed subset only
五款静态字体|Five static fonts
导出格式|Formats
导出|Export
已导出|Exported
导出项目包|Export project
导出样本包|Export samples
导出诊断日志|Export diagnostic log
导出预览 PDF|Export preview PDF
字体安装使用|Font installation
字号|Size
字距|Letter spacing
行距|Line spacing
字形|Glyph variant
预览文本|Preview text
主题色|Theme color
默认|Default
黑色|Black
蓝色|Blue
红色|Red
灰度|Grayscale
上下文轮换|Contextual alternates
随机变体|Random alternates
重新随机|Shuffle
字体文件|Font files
选择项目以开始|Choose a project to begin
扩充字符 / 合并模板|Extend / merge templates
扩充字符|Extend characters
合并模板|Merge templates
字符分类|Categories
英文大写|Uppercase
英文小写|Lowercase
英文标点|English punctuation
基础运算|Arithmetic
比较关系|Relations
微积分|Calculus
集合逻辑|Sets & logic
箭头|Arrows
括号|Brackets
希腊字母|Greek letters
分类全选|Select category
清空选择|Clear selection
自定义字符|Custom characters
合并预览|Preview changes
确认追加|Confirm addition
确认合并|Confirm merge
历史模板|Existing templates
导入外部模板|Import external template
选择 manifest|Choose manifest
选择配套 PDF|Choose matching PDF
新增|New
重复|Existing
合并后|Total
已确认样本|Approved samples
缺少参考字形|Reference glyph unavailable
保留已确认样本|Keep approved samples
重叠样本|Overlapping samples
作为新版本导入|Import as new active versions
版本管理|Version history
版本名称|Version name
保存版本|Save checkpoint
切换版本|Check out version
当前版本|Current version
版本详情|Version details
初始版本|Initial version
切换前自动保存|Auto-save before checkout
生成模板|Generate template
当前|Current
最小化|Minimize
最大化|Maximize
还原|Restore
保存失败|Save failed
没有新增字符|No new characters
选择版本|Select version
未扫描|Not scanned
工程目标字集|Project scope
确认目标字集|Confirm scope
修正工程范围|Adjust scope
历史模板多选|Select historical templates
当前工程字集|Current project characters
应用|Apply
已有扫描保留历史|Existing scans remain in history
确定|Confirm
查看|View
`.trim().split('\n').map(row=>row.split('|'));
const dictionary = Object.fromEntries(pairs);
let language=localStorage.getItem('language')||'zh-CN';
export const locale=()=>language;
export function t(text){
 if(language==='zh-CN')return String(text??'');
 const value=String(text??''); if(dictionary[value.trim()])return value.replace(value.trim(),dictionary[value.trim()]);
 let result=value;
 const patterns=[[/第 (\d+) 页/g,'Page $1'],[/(\d+) 个字符尚未补齐并确认五个样本。/g,'$1 characters still need five approved samples.'],[/(\d+) 字已确认/g,'$1 approved chars'],[/(\d+) 点/g,'$1 points'],[/(\d+) 字\/页/g,'$1 chars/page'],[/(\d+) 字/g,'$1 chars'],[/(\d+) 页/g,'$1 pages'],[/(\d+) 样本/g,'$1 samples'],[/已选 /g,'Selected '],[/可确认 /g,'Eligible '],[/已确认 /g,'Approved '],[/已撤销 /g,'Undone '],[/质量提示 /g,'Quality flags '],[/工程范围外/g,'Outside scope'],[/样本 (\d+)/g,'Sample $1'],[/补写/g,'Missing samples'],[/更新/g,'Updated']];
 for(const [pattern,replacement] of patterns)result=result.replace(pattern,replacement);
 for(const [zh,en] of pairs.filter(p=>p[0].length>1).sort((a,b)=>b[0].length-a[0].length))result=result.split(zh).join(en);
 return result;
}
const originals=new WeakMap();
let observer;
export function translate(root=document.body){
 observer?.disconnect();
 const walk=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 let node;
 while(node=walk.nextNode()){
   if(node.parentElement?.closest('script,style,textarea,[data-user],#project-name,#preview,.recent-open,[data-char],#characters,.symbol-grid,#merge-custom,#version-label,#font-version,#version-select,.outside-characters,#samples h2'))continue;
   const entry=originals.get(node);const source=entry&&entry.output===node.nodeValue?entry.source:node.nodeValue;
   const output=t(source);originals.set(node,{source,output});if(output!==node.nodeValue)node.nodeValue=output;
 }
 for(const el of root.querySelectorAll('[aria-label],[title],[placeholder]')){
   for(const attr of ['aria-label','title','placeholder']){
     if(!el.hasAttribute(attr))continue;
     const key='i18n'+attr.replace('-','');
     const source=el.dataset[key]||el.getAttribute(attr);el.dataset[key]=source;el.setAttribute(attr,t(source));
   }
 }
 document.documentElement.lang=language;
 observer?.observe(document.body,{childList:true,subtree:true,characterData:true});
}
export function setLanguage(value){language=value;localStorage.setItem('language',value);translate();}
export function startTranslation(){observer=new MutationObserver(()=>translate());translate();}

export function formatTime(value){return new Intl.DateTimeFormat(locale(),{year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date(value));}
