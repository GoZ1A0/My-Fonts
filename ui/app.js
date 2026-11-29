import '@material/web/all.js';

const api = window.myfonts;
const $ = id => document.getElementById(id);
const escape = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const titles = ['模板生成','打印说明','导入扫描','样本校对','字体生成','预览导出'];
let state = null, root = '', page = 0, chosen = '', selectedTemplate = '', fingerprint = '', polling = false;
let previewFont = null;
const rpc = (op,args={}) => api.rpc(op,args);
function status(text) {$('status').textContent = text;}
async function attempt(action) {try {return await action();} catch(error) {status(error.message);}}
function on(id, action) {const element=$(id); if(element) element.onclick=()=>attempt(action);}
function button(id,label,kind='outlined') {return `<md-${kind}-button id="${id}">${label}</md-${kind}-button>`;}
function busy() {return state?.jobs.some(j=>['queued','running'].includes(j.status));}
function active(key) {const all=(state?.samples[key]||[]).filter(v=>!v.deleted); const approved=all.filter(v=>v.approved);return (approved.length?approved:all).at(-1);}
function complete(cp) {return [1,2,3,4,5].every(i=>active(`${cp}:${i}`)?.approved);}
async function refresh(redraw=false) {
  const result=await rpc('state');state=result.project;root=result.root;
  $('project-name').textContent=state.name;
  $('progress').hidden=!busy();
  const job=state.jobs.at(-1);
  if(job) status(job.message);
  const signature=JSON.stringify([state.templates.length,state.jobs.map(j=>[j.id,j.status]),state.fonts.length]);
  if(redraw || signature!==fingerprint){fingerprint=signature;render();}
  else if($('jobs')) jobs();
}
function navigate(index){page=index;render();}
function render(){
  $('navigation').innerHTML=titles.map((t,i)=>`<button class="${page===i?'active':''}" data-page="${i}">${t}</button>`).join('');
  document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>navigate(Number(b.dataset.page)));
  if(!state){$('main').innerHTML=`<div class="empty"><h1>写下你的字体</h1>${button('welcome-create','新建项目','filled')} ${button('welcome-open','打开项目')}</div>`;on('welcome-create',create);on('welcome-open',open);return;}
  $('main').innerHTML=`<h1>${titles[page]}</h1>`;
  [templatePage,printPage,scanPage,reviewPage,buildPage,exportPage][page]();
}
async function create(){const paths=await api.dialog({properties:['openDirectory','createDirectory']});if(paths?.length){state=await rpc('create',{path:paths[0]});chosen='';selectedTemplate='';await refresh(true);}}
async function open(){const paths=await api.dialog({properties:['openDirectory']});if(paths?.length){state=await rpc('open',{path:paths[0]});chosen='';selectedTemplate='';await refresh(true);}}
async function restore(){const paths=await api.dialog({properties:['openFile'],filters:[{name:'MyFonts',extensions:['myfonts']}]});if(!paths?.length)return;const folders=await api.dialog({properties:['openDirectory','createDirectory']});if(!folders?.length)return;state=await rpc('restore',{archive:paths[0],path:folders[0]});chosen='';selectedTemplate='';await refresh(true);}
on('create',create);on('open',open);on('restore',restore);
$('theme').value=localStorage.getItem('theme')||'light';
document.body.dataset.theme=$('theme').value;
$('theme').onchange=()=>{document.body.dataset.theme=$('theme').value;localStorage.setItem('theme',$('theme').value);};

function jobArea(){return '<div class="card" id="jobs"></div>';}
function jobs(){
  const area=$('jobs');if(!area)return;
  const labels={complete:'已完成',running:'处理中',queued:'等待',paused:'已暂停',failed:'失败'};
  area.innerHTML=state.jobs.slice(-8).reverse().map(job=>`<div class="row"><div><span class="pill">${labels[job.status]}</span> <span>${{template:'模板',scan:'扫描',font:'字体'}[job.kind]}</span><p>${escape(job.message)}</p></div>${job.status==='running'?button('pause-'+job.id,'暂停'):['paused','failed'].includes(job.status)?button('resume-'+job.id,'继续 / 重试'):''}</div>`).join('')||'<small>尚无任务</small>';
  state.jobs.forEach(job=>{on('pause-'+job.id,()=>rpc('pause',{id:job.id}));on('resume-'+job.id,async()=>{await rpc('resume',{id:job.id});await refresh(true);});});
}
function templatePage(){
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>字符集<select id="preset"><option value="custom">自定义</option><option value="3500">常用 3500 · 2013</option><option value="7000">通用 7000 · 1988</option><option value="gb2312">GB2312</option><option value="ascii">ASCII</option><option value="digits">数字</option><option value="punctuation">标点</option></select></label>${button('text-file','导入文本')}<span class="count" id="char-count"></span></div><textarea id="characters" aria-label="书写字符">永人山水火木中你我手写字体国好A7。，</textarea></section>
  <section class="card"><div class="controls"><label>纸张<select id="paper"><option>A4</option><option>Letter</option></select></label><label>模式<select id="mode"><option value="blank">空白</option><option value="copy">临摹</option><option value="trace">描红</option></select></label><label>参考字体<select id="reference"><option value="NotoSansCJKsc-Regular.otf">Noto Sans CJK SC</option><option value="NotoSerifCJKsc-Regular.otf">Noto Serif CJK SC</option></select></label><label>行<input id="rows" type="number" min="1" max="15" value="5"></label><label>列<input id="cols" type="number" min="1" max="10" value="3"></label><label>边距 mm<input id="margin" type="number" min="24" max="50" value="24"></label></div><div class="actions">${button('generate','生成模板 PDF','filled')}${button('missing','生成缺位补写模板')}</div></section>${jobArea()}`);
  const count=()=>{const n=new Set([...$('characters').value].filter(c=>!/[\s\p{C}\p{M}\p{Z}]/u.test(c))).size;const capacity=Math.max(1,Number($('rows').value)*Number($('cols').value));$('char-count').textContent=`${n} 字 · ${n*5} 格 · 约 ${Math.ceil(n/capacity)} 页`;};
  $('characters').oninput=()=>{$('preset').value='custom';count();};$('rows').oninput=count;$('cols').oninput=count;count();
  $('preset').onchange=()=>attempt(async()=>{if($('preset').value!=='custom')$('characters').value=await rpc('preset',{name:$('preset').value});count();});
  on('text-file',async()=>{const paths=await api.dialog({properties:['openFile'],filters:[{name:'UTF-8',extensions:['txt']}]});if(paths.length){$('characters').value=await rpc('text_file',{path:paths[0]});count();}});
  const start=async missing=>{const payload={preset:$('preset').value,text:$('characters').value,paper:$('paper').value,mode:$('mode').value,reference:$('reference').value,rows:Number($('rows').value),cols:Number($('cols').value),margin:Number($('margin').value),missing};await rpc('start',{kind:'template',payload});await refresh(true);};
  on('generate',()=>start(false));on('missing',()=>start(true));jobs();
}
function printPage(){
  $('main').insertAdjacentHTML('beforeend',`<div class="card"><div class="controls"><span class="pill">100% 实际大小</span><span>深色笔</span><span>300 DPI 灰度</span></div></div><section class="card" id="templates"></section>`);
  $('templates').innerHTML=state.templates.map(t=>`<div class="row"><div>${t.pages} 页 · ${t.mode} ${t.missing?'· 补写':''}<small> ${t.id.slice(0,10)}</small></div><div class="actions">${button('view-'+t.id,'打开 PDF')}${button('save-'+t.id,'导出 PDF')}${button('manifest-'+t.id,'导出 manifest')}</div></div>`).join('')||'<small>请先生成模板</small>';
  state.templates.forEach(t=>{on('view-'+t.id,()=>api.open(t.pdf));on('save-'+t.id,()=>exportFile(t.pdf,'pdf'));on('manifest-'+t.id,()=>exportFile(t.manifest,'json'));});
}
function templateOptions(){return state.templates.map(t=>`<option value="${t.id}">${t.id.slice(0,10)} · ${t.pages} 页${t.missing?' · 补写':''}</option>`).join('');}
function scanPage(){
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>模板<select id="scan-template">${templateOptions()}</select></label><label>DPI<input id="dpi" type="number" min="180" max="450" value="300"></label></div><div class="actions">${button('import-files','导入 PDF / 图片','filled')}${button('import-folder','导入文件夹')}${button('manual','手动页面矫正')}</div></section>${jobArea()}<section class="card"><h2>扫描结果</h2><div id="reports"></div></section>`);
  if(selectedTemplate&&state.templates.some(t=>t.id===selectedTemplate))$('scan-template').value=selectedTemplate;
  const start=async folder=>{const paths=await api.dialog({properties:folder?['openDirectory']:['openFile','multiSelections'],filters:folder?undefined:[{name:'扫描件',extensions:['pdf','png','jpg','jpeg','tif','tiff']}]});if(!paths.length)return;const files=folder?await rpc('folder_files',{path:paths[0]}):paths;selectedTemplate=$('scan-template').value;await rpc('start',{kind:'scan',payload:{files,template:selectedTemplate,dpi:Number($('dpi').value)}});await refresh(true);};
  on('import-files',()=>start(false));on('import-folder',()=>start(true));on('manual',calibrate);jobs();
  $('reports').innerHTML=state.jobs.filter(j=>j.kind==='scan').map(j=>`<div class="row"><div>${escape(j.message)}</div>${j.report?button('report-'+j.id,'打开报告'):''}</div>`).join('')||'<small>尚无扫描件</small>';
  state.jobs.filter(j=>j.report).forEach(j=>on('report-'+j.id,()=>api.open(j.report)));
}
const issueLabel={blank_or_very_pale:'空白或浅墨',touches_writing_edge:'越界风险',printed_guides_may_overlap_ink:'参考线残留',cropped:'扫描裁边',possible_ink_break:'疑似断墨'};
function reviewPage(){
  $('main').insertAdjacentHTML('beforeend',`<div class="controls"><input id="search" placeholder="搜索字符" aria-label="搜索字符"><label>筛选<select id="review-filter"><option value="all">全部</option><option value="pending">待确认</option><option value="missing">缺样本</option><option value="issues">质量提示</option></select></label></div><div class="card" style="margin-top:18px"><div class="char-picker" id="characters-list"></div><div id="samples"></div></div>`);
  const list=()=>{
    const filter=$('review-filter').value, search=$('search').value;
    const codes=Object.keys(state.characters).filter(cp=>state.characters[cp].includes(search)).filter(cp=>filter==='all'||filter==='pending'&&!complete(cp)||filter==='missing'&&[1,2,3,4,5].some(i=>!active(`${cp}:${i}`))||filter==='issues'&&[1,2,3,4,5].some(i=>active(`${cp}:${i}`)?.flags?.length));
    $('characters-list').innerHTML=codes.slice(0,600).map(cp=>`<button data-char="${cp}" class="${chosen===cp?'selected':''}" title="U+${Number(cp).toString(16).toUpperCase()}">${escape(state.characters[cp])}</button>`).join('');
    document.querySelectorAll('[data-char]').forEach(b=>b.onclick=()=>{chosen=b.dataset.char;list();showSamples();});
    if(!chosen&&codes.length){chosen=codes[0];showSamples();}
  };
  $('search').oninput=list;$('review-filter').onchange=list;list();showSamples();
}
async function showSamples(){
  const container=$('samples');if(!container||!chosen)return;const cp=chosen;
  container.innerHTML=`<h2>${escape(state.characters[cp])} <small>U+${Number(cp).toString(16).toUpperCase()}</small></h2><div class="sample-grid">${[1,2,3,4,5].map(i=>{const s=active(`${cp}:${i}`);return `<div class="sample"><small>样本 ${i} · ${s?.approved?'已确认':'待确认'}</small><img id="sample-img-${i}" alt="样本 ${i}"><small class="warning">${(s?.flags||[]).map(f=>issueLabel[f]||f).join(' · ')}</small><div class="actions">${button('edit-'+i,'编辑')}${button('confirm-'+i,'确认')}${button('delete-'+i,'删除')}</div><select id="swap-${i}" aria-label="交换样本"><option value="">交换到…</option>${[1,2,3,4,5].filter(n=>n!==i).map(n=>`<option>${n}</option>`).join('')}</select>${button('undo-'+i,'撤销')}</div>`;}).join('')}</div>`;
  for(const i of [1,2,3,4,5]){
    const key=`${cp}:${i}`, s=active(key);
    if(s){const url=await rpc('asset',{path:s.file});if($('sample-img-'+i)&&chosen===cp)$('sample-img-'+i).src=url;}
    const action=async(a,extra={})=>{state=await rpc('sample',{action:a,key,...extra});await showSamples();};
    on('edit-'+i,()=>edit(key));on('confirm-'+i,()=>action('approve'));on('delete-'+i,()=>action('delete'));on('undo-'+i,()=>action('undo'));
    if($('sample-img-'+i))$('sample-img-'+i).onclick=()=>attempt(()=>edit(key));
    $('swap-'+i).onchange=()=>attempt(()=>action('swap',{other:`${cp}:${$('swap-'+i).value}`}));
  }
}
function buildPage(){
  const ready=Object.keys(state.characters).filter(complete).length;
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>字体名称<input id="family" maxlength="80" value="${escape(state.family)}"></label><label>作者<input id="author" maxlength="80"></label><label>版本<input id="version" value="1.000"></label></div><div class="controls" style="margin-top:20px"><label>基线偏移<input id="baseline" type="number" min="-150" max="150" value="0"></label><label>字宽比例<input id="width-scale" type="number" min=".7" max="1.5" step=".05" value="1"></label><label>平滑<input id="smoothing" type="range" min="0" max="1" step=".05" value=".45"></label><label><span>导出格式</span><span><input id="ttf" type="checkbox" checked> TTF <input id="otf" type="checkbox" checked> OTF <input id="woff2" type="checkbox" checked> WOFF2</span></label></div><div class="actions"><label><span><input id="static" type="checkbox" checked> 五款静态字体包</span></label><label><span><input id="subset" type="checkbox"> 仅导出已确认子集</span></label></div><div class="actions">${button('build','生成字体','filled')}<span>${ready} / ${Object.keys(state.characters).length} 字已确认</span></div></section>${jobArea()}`);
  on('build',async()=>{await rpc('start',{kind:'font',payload:{family:$('family').value,author:$('author').value,version:$('version').value,smoothing:Number($('smoothing').value),baseline_shift:Number($('baseline').value),width_scale:Number($('width-scale').value),static:$('static').checked,subset:$('subset').checked,formats:['ttf','otf','woff2'].filter(f=>$(f).checked)}});await refresh(true);});jobs();
}
async function exportFile(source,extension){const destination=await api.dialog({save:true,defaultPath:source.split(/[\\/]/).at(-1),filters:[{name:extension.toUpperCase(),extensions:[extension]}]});if(destination){await rpc('export',{kind:'file',source,destination});status('已导出');}}
function exportPage(){
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>字体版本<select id="font-version">${state.fonts.map(f=>`<option value="${f.id}">${escape(f.family)} · ${new Date(f.created*1000).toLocaleString()}</option>`).join('')}</select></label><label>变体<select id="variant"><option value="calt">上下文轮换</option><option value="default">默认</option><option value="random">随机</option>${[2,3,4,5].map(i=>`<option value="${i}">样本 ${i}</option>`).join('')}</select></label><label>字号<input type="number" id="font-size" value="48" min="12" max="120"></label>${button('shuffle','换一组')}</div><textarea id="preview-text" rows="3" aria-label="预览文本" style="margin-top:16px">人人人人人人\n永人山水 My Handwriting 0123456789</textarea><div id="preview" class="preview"></div><div class="actions">${button('preview-pdf','导出预览 PDF')}</div></section><section class="card" id="font-files"></section><section class="card"><div class="actions">${button('project-export','导出项目包')}${button('samples-export','导出样本包')}${button('logs-export','导出日志')}</div><p>桌面安装使用 TTF / OTF。网页使用 WOFF2。应用内开启上下文替换，可使用轮换写法。</p></section>`);
  if(state.fonts.length)$('font-version').value=state.fonts.at(-1).id;
  const load=async()=>{
    const font=state.fonts.find(f=>f.id===$('font-version').value);
    if(!font){$('font-files').innerHTML='<small>请先生成字体</small>';return;}
    const file=font.files.find(p=>/\.(ttf|otf|woff2)$/.test(p));
    const url=await rpc('asset',{path:file});
    if(previewFont)document.fonts.delete(previewFont);
    previewFont=await new FontFace('MyFontsPreview',`url(${url})`).load();document.fonts.add(previewFont);
    $('font-files').innerHTML=font.files.map((f,i)=>`<div class="row"><span>${escape(f.split(/[\\/]/).at(-1))}</span>${button('font-file-'+i,'导出')}</div>`).join('');
    font.files.forEach((f,i)=>on('font-file-'+i,()=>exportFile(f,f.split('.').at(-1))));paint();
  };
  const paint=()=>{
    const area=$('preview');area.style.fontFamily='MyFontsPreview, sans-serif';area.style.fontSize=$('font-size').value+'px';
    const mode=$('variant').value;
    area.replaceChildren();
    if(mode==='random'){
      let last=0;
      for(const c of $('preview-text').value){let n=Math.floor(Math.random()*5);if(n===last)n=(n+1)%5;last=n;const span=document.createElement('span');span.textContent=c;span.style.fontFeatureSettings=`"calt" 0${n?', "ss0'+n+'" 1':''}`;area.append(span);}
    }else{
      area.textContent=$('preview-text').value;
      area.style.fontFeatureSettings=mode==='calt'?'"calt" 1':`"calt" 0${Number(mode)>=2?', "ss0'+(Number(mode)-1)+'" 1':''}`;
    }
  };
  $('font-version').onchange=()=>attempt(load);$('preview-text').oninput=paint;$('variant').onchange=paint;$('font-size').oninput=paint;on('shuffle',async()=>paint());
  on('project-export',()=>archive('project','myfonts'));on('samples-export',()=>archive('samples','zip'));
  on('logs-export',async()=>{const path=await api.dialog({save:true,defaultPath:'MyFonts-log.json'});if(path)await rpc('logs',{destination:path});});
  on('preview-pdf',async()=>{const destination=await api.dialog({save:true,defaultPath:'preview.pdf',filters:[{name:'PDF',extensions:['pdf']}]});if(destination)await api.printPreview({destination,html:$('preview').innerHTML,style:$('preview').getAttribute('style'),font:await rpc('asset',{path:state.fonts.find(f=>f.id===$('font-version').value).files[0]})});});
  attempt(load);
}
async function archive(kind,extension){const destination=await api.dialog({save:true,defaultPath:state.name+'.'+extension});if(destination){await rpc('export',{kind,destination});status('已导出');}}

let editKey='',tool='pen',last=null,undo=[],cropStart=null;
const canvas=$('edit-canvas'), context=canvas.getContext('2d');
function checkpoint(){undo.push(context.getImageData(0,0,480,480));if(undo.length>20)undo.shift();}
function white(){context.fillStyle='#fff';context.fillRect(0,0,480,480);}
async function edit(key){editKey=key;undo=[];white();const s=active(key);if(s){const image=new Image();image.src=await rpc('asset',{path:s.file});await image.decode();context.drawImage(image,0,0,480,480);} $('editor-title').textContent=`${String.fromCodePoint(Number(key.split(':')[0]))} · 样本 ${key.split(':')[1]}`;$('editor').showModal();}
const point=event=>{const r=canvas.getBoundingClientRect();return [(event.clientX-r.left)*480/r.width,(event.clientY-r.top)*480/r.height];};
canvas.onpointerdown=e=>{checkpoint();last=point(e);cropStart=last;canvas.setPointerCapture(e.pointerId);};
canvas.onpointermove=e=>{if(!last)return;const p=point(e);if(tool==='crop'){context.putImageData(undo.at(-1),0,0);context.strokeStyle='#4563cb';context.lineWidth=1;context.strokeRect(cropStart[0],cropStart[1],p[0]-cropStart[0],p[1]-cropStart[1]);}else{context.strokeStyle=tool==='erase'?'#fff':'#000';context.lineWidth=tool==='erase'?20:5;context.lineCap='round';context.beginPath();context.moveTo(...last);context.lineTo(...p);context.stroke();}last=p;};
canvas.onpointerup=e=>{if(!last)return;if(tool==='crop'){context.putImageData(undo.at(-1),0,0);const p=point(e);const x=Math.max(0,Math.min(cropStart[0],p[0])),y=Math.max(0,Math.min(cropStart[1],p[1]));const w=Math.min(480-x,Math.abs(p[0]-cropStart[0])),h=Math.min(480-y,Math.abs(p[1]-cropStart[1]));if(w>4&&h>4){const region=context.getImageData(x,y,w,h);white();context.putImageData(region,x,y);}}else if(Math.hypot(last[0]-cropStart[0],last[1]-cropStart[1])<1){context.fillStyle=tool==='erase'?'#fff':'#000';context.beginPath();context.arc(...last,tool==='erase'?10:2.5,0,Math.PI*2);context.fill();}last=null;};
on('pen',async()=>{tool='pen';});on('eraser',async()=>{tool='erase';});on('crop',async()=>{tool='crop';});
on('clear-edit',async()=>{checkpoint();white();});on('undo-edit',async()=>{if(undo.length)context.putImageData(undo.pop(),0,0);});
on('rotate',async()=>{checkpoint();const copy=document.createElement('canvas');copy.width=copy.height=480;copy.getContext('2d').drawImage(canvas,0,0);white();context.save();context.translate(240,240);context.rotate(Math.PI/2);context.drawImage(copy,-240,-240);context.restore();});
on('save-edit',async()=>{state=await rpc('sample',{action:'edit',key:editKey,data:canvas.toDataURL('image/png')});$('editor').close();await showSamples();});on('close-editor',async()=>$('editor').close());

let calibrationFile='',sourceInfo=null,calibrationManifest=null,controlPoints=[],anchors=[],sourceImage=null;
async function calibrate(){
  const paths=await api.dialog({properties:['openFile'],filters:[{name:'扫描件',extensions:['pdf','png','jpg','jpeg','tif','tiff']}]});if(!paths.length)return;
  calibrationFile=paths[0];selectedTemplate=$('scan-template').value;calibrationManifest=await rpc('template_info',{id:selectedTemplate});
  const m=calibrationManifest,w=m.width_um,h=m.height_um;
  anchors=[{label:'左上标志中心',point:[16000,16000]},{label:'右上标志中心',point:[w-16000,16000]},
    {label:'右下标志中心',point:[w-16000,h-16000]},{label:'左下标志中心',point:[16000,h-16000]}];
  $('target-page').max=m.pages.length;buildAnchors();controlPoints=[];$('calibrator').showModal();await loadSource();
}
function buildAnchors(){
  anchors=anchors.slice(0,4);
  const p=calibrationManifest.pages[Number($('target-page').value)-1];if(!p)return;
  for(const ch of p.characters)for(const cell of [ch.reference_cell,...ch.cells]){
    const [x,y,w,h]=cell.outer_rect;
    for(const [label,point] of [['左上',[x,y]],['右上',[x+w,y]],['右下',[x+w,y+h]],['左下',[x,y+h]]])anchors.push({label:`${ch.text} · ${cell.slot_no?'格 '+cell.slot_no:'参考格'} · ${label}`,point});
  }
  $('anchor').innerHTML=anchors.map((a,i)=>`<option value="${i}">${escape(a.label)}</option>`).join('');
}
async function loadSource(){sourceInfo=await rpc('source_page',{path:calibrationFile,page:Number($('source-page').value)});sourceImage=new Image();sourceImage.src=sourceInfo.data;await sourceImage.decode();const c=$('calibration-canvas');c.width=sourceInfo.width;c.height=sourceInfo.height;controlPoints=[];drawCalibration();}
function drawCalibration(){const c=$('calibration-canvas'),ctx=c.getContext('2d');ctx.drawImage(sourceImage,0,0);ctx.font='24px sans-serif';for(const [i,p] of controlPoints.entries()){ctx.fillStyle='#e11d48';ctx.beginPath();ctx.arc(...p.source,8,0,Math.PI*2);ctx.fill();ctx.fillText(String(i+1),p.source[0]+12,p.source[1]);}$('point-status').textContent=`已选 ${controlPoints.length} 点 · 前四点确定透视，增加正文格角可修正局部弯曲`};
$('calibration-canvas').onclick=e=>{if(!sourceInfo)return;const c=$('calibration-canvas'),r=c.getBoundingClientRect(),index=Number($('anchor').value);const anchor=anchors[index];controlPoints=controlPoints.filter(p=>p.anchor!==index);controlPoints.push({source:[(e.clientX-r.left)*c.width/r.width,(e.clientY-r.top)*c.height/r.height],target:anchor.point,anchor:index});if(index<3)$('anchor').value=String(index+1);drawCalibration();};
on('load-source',loadSource);$('target-page').onchange=()=>{controlPoints=[];buildAnchors();if(sourceInfo)drawCalibration();};
on('remove-point',async()=>{controlPoints.pop();drawCalibration();});on('close-calibrator',async()=>$('calibrator').close());
on('apply-calibration',async()=>{if(controlPoints.length<4)throw Error('至少选择四个分散的对应点。');const dpi=300;await rpc('start',{kind:'scan',payload:{files:[calibrationFile],template:selectedTemplate,dpi,corrections:[{file_index:0,source_page:Number($('source-page').value),page:Number($('target-page').value),points:controlPoints.map(p=>({source:p.source.map(v=>v*sourceInfo.scale_to_300),target:p.target}))}]}});$('calibrator').close();await refresh(true);});

render();
window.addEventListener('myfonts-project-opened',()=>attempt(()=>refresh(true)));
setInterval(async()=>{if(!state||polling)return;polling=true;try{await refresh();}catch(error){status(error.message);}finally{polling=false;}},1000);
