import '@material/web/all.js';
import {t,locale,formatTime} from './i18n.js';
import {wordmark} from './brand.js';
import {setup,chooseSampleMode,openMerge,versionsPage,mountVersionSelect,confirmDialog} from './studio.js';

const api = window.myfonts;
const $ = id => document.getElementById(id);
const escape = text => String(text ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const titles = ['模板生成','打印说明','导入扫描','样本校对','字体生成','预览导出','版本'];
let state = null, root = '', page = 0, chosen = '', selectedTemplate = '', fingerprint = '', polling = false;
let previewFont = null, renderEpoch=0;
const rpc = (op,args={}) => api.rpc(op,args);
function status(text) {$('status').textContent = t(text);}
async function attempt(action) {try {return await action();} catch(error) {status(error.message);}}
function on(id, action) {const element=$(id); if(element) element.onclick=()=>attempt(action);}
function button(id,label,kind='outlined') {return `<button class="control ${kind==='filled'?'primary':kind==='text'?'text':''} ${id.startsWith('delete-')?'danger':''}" id="${id}">${label}</button>`;}
function busy() {return state?.jobs.some(j=>['queued','running'].includes(j.status));}
function active(key) {const all=state?.samples[key]||[];const cut=all.findLastIndex(v=>v.tombstone);return all.slice(cut+1).filter(v=>!v.deleted).at(-1);}
function sampleSlots(){return state?.sample_mode==='single'?[1]:[1,2,3,4,5];}
function complete(cp) {return sampleSlots().every(i=>active(`${cp}:${i}`)?.approved);}
async function refresh(redraw=false) {
  const result=await rpc('state');state=result.project;root=result.root;
  if(!state){render();return;}
  $('project-name').textContent=state.name;
  $('progress').hidden=!busy();
  const job=state.jobs.at(-1);
  if(job) status(job.message);
  const signature=JSON.stringify([state.templates.length,state.jobs.map(j=>[j.id,j.status]),state.fonts.length,state.version_head,state.target.version,state.experiment?.id]);
  if(!redraw&&!$('settings-panel').hidden)return;
  if(redraw || signature!==fingerprint){
    const draft=!redraw?[...$('main').querySelectorAll('input[id],textarea[id],select[id]')].map(e=>({id:e.id,value:e.value,checked:e.checked})):[];
    fingerprint=signature;render();
    for(const item of draft){const e=$(item.id);if(e){e.value=item.value;if(e.type==='checkbox')e.checked=item.checked;}}
  }
  else if($('jobs')) jobs();
}
function navigate(index){page=index;render();$('main').scrollTop=0;}
function render(){
  renderEpoch++;
  document.body.classList.toggle('home-mode',!state);
  $('navigation').hidden=!state;
  for(const id of ['create','open','restore'])$(id).hidden=false;
  $('close-project').hidden=!state;
  if(!state){homePage();return;}
  $('navigation').innerHTML=titles.map((t,i)=>`<button class="${page===i?'active':''}" data-page="${i}">${t}</button>`).join('');
  $('navigation').insertAdjacentHTML('beforeend','<div id="nav-versions"></div>');mountVersionSelect();
  document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>navigate(Number(b.dataset.page)));
  $('main').innerHTML=`<h1>${titles[page]}</h1>`;
  [templatePage,printPage,scanPage,reviewPage,buildPage,exportPage,versionsPage][page]();
}
async function create(){const paths=await api.dialog({properties:['openDirectory','createDirectory']});if(paths?.length){const mode=await chooseSampleMode();if(!mode)return;state=await rpc('create',{path:paths[0],sample_mode:mode});chosen='';selectedTemplate='';reviewSelected.clear();reviewSearch='';reviewFilter='scanned';page=0;await refresh(true);}}
async function open(){const paths=await api.dialog({properties:['openDirectory']});if(paths?.length){state=await rpc('open',{path:paths[0]});chosen='';selectedTemplate='';reviewSelected.clear();reviewSearch='';reviewFilter='scanned';page=0;await refresh(true);}}
async function restore(){const paths=await api.dialog({properties:['openFile'],filters:[{name:'MyFonts',extensions:['myfonts']}]});if(!paths?.length)return;const folders=await api.dialog({properties:['openDirectory','createDirectory']});if(!folders?.length)return;state=await rpc('restore',{archive:paths[0],path:folders[0]});chosen='';selectedTemplate='';reviewSelected.clear();reviewSearch='';reviewFilter='scanned';page=0;await refresh(true);}
on('close-project',async()=>{await rpc('close');state=null;chosen='';reviewSelected.clear();fingerprint='';render();status('');});
on('create',create);on('open',open);on('restore',restore);
setup({rpc,attempt,refresh,navigate,state:()=>state,confirm:confirmDialog});

function jobArea(){return '<div class="card" id="jobs"></div>';}
let historyLimit=20;
function jobs(){
  const area=$('jobs');if(!area)return;
  const labels={complete:'已完成',running:'处理中',queued:'等待',paused:'已暂停',failed:'失败'};
  const row=job=>`<div class="row job-row"><div class="job-content"><div class="job-heading"><span class="pill" data-status="${job.status}">${labels[job.status]}</span><span class="job-name">${{template:'模板',scan:'扫描',font:'字体',confirm:'样本确认',sdt:'AI 字形候选'}[job.kind]}</span></div><time>${formatTime(job.created*1000)}</time>${job.status!=='complete'?`<p>${escape(job.message)}</p>`:''}${job.status==='complete'?`<details><summary>详情</summary><div data-user>${escape(JSON.stringify(job.result||{...job.payload,text:undefined,snapshot:undefined,items:undefined},null,2))}</div></details>`:''}</div>${job.status==='running'?button('pause-'+job.id,'暂停'):['paused','failed'].includes(job.status)&&!job.version_archived?button('resume-'+job.id,'继续 / 重试'):''}</div>`;
  const attention=state.jobs.filter(j=>j.status!=='complete'&&!j.version_archived).reverse(),history=state.jobs.filter(j=>j.status==='complete'||j.version_archived).reverse();
  area.innerHTML=attention.map(row).join('')+`<details id="job-history" ${localStorage.getItem('history-open')==='true'?'open':''}><summary>操作记录 <span>${history.length}</span></summary>${history.slice(0,historyLimit).map(row).join('')}${history.length>historyLimit?button('history-more','加载更多'):''}</details>`;
  $('job-history').ontoggle=()=>localStorage.setItem('history-open',String($('job-history').open));
  on('history-more',()=>{historyLimit+=20;jobs();});
  state.jobs.forEach(job=>{on('pause-'+job.id,()=>rpc('pause',{id:job.id}));on('resume-'+job.id,async()=>{await rpc('resume',{id:job.id});await refresh(true);});});
}
function templatePage(){
  $('main').insertAdjacentHTML('beforeend',`<div class="workspace-tools">${button('merge-open','扩充字符 / 合并模板')}</div>`);on('merge-open',openMerge);
  const cfg=state.template_config||{}, defaults={text:state.target?.text||'永人山水火木中你我手写字体国好A7。，',paper:'A4',mode:'blank',reference:'NotoSansCJKsc-Regular.otf',rows:5,cols:3,margin:24,preset:'custom',scope_action:'keep',...cfg};
  $('main').insertAdjacentHTML('beforeend',`<section class="card template-config"><div class="controls"><label>字符集<select id="preset"><option value="custom">自定义</option><option value="3500">常用 3500</option><option value="7000">通用 7000</option><option value="gb2312">GB2312</option><option value="ascii">ASCII</option><option value="digits">数字</option><option value="punctuation">标点</option></select></label>${button('text-file','导入文本')}<label>工程字集<select id="scope-action"><option value="keep">保持目标字集</option><option value="replace">替换目标字集</option><option value="append">追加字符</option></select></label></div><textarea id="characters" aria-label="书写字符"></textarea><div class="controls"><label>纸张<select id="paper"><option>A4</option><option>Letter</option></select></label><label>模式<select id="mode"><option value="blank">空白</option><option value="copy">临摹</option><option value="trace">描红</option></select></label><label>参考字体<select id="reference"><option value="NotoSansCJKsc-Regular.otf">思源黑体</option><option value="NotoSerifCJKsc-Regular.otf">思源宋体</option></select></label><label>字符组行数<input id="rows" type="number" min="1" max="15"></label><label>字符组列数<input id="cols" type="number" min="1" max="10"></label><label>边距 mm<input id="margin" type="number" min="24" max="50"></label></div><div id="template-error" class="field-error" role="alert"></div><div class="actions template-generation"><label>预览范围<select id="preview-scope"><option value="normal">普通模板</option><option value="missing">缺位补写</option></select></label>${button('generate','生成模板 PDF','filled')}<span id="char-count"></span></div></section><section class="card paper-card"><div class="row"><h2>模板预览</h2><div class="controls">${button('prev-paper','上一页')}<label class="page-jump"><input id="paper-page" type="number" min="1" value="1" aria-label="预览页码"><span id="paper-total">/ 0</span></label>${button('next-paper','下一页')}<select id="paper-zoom" aria-label="预览缩放"><option value="page">适合页面</option><option value="width">适合宽度</option><option value="150">150%</option><option value="200">200%</option></select></div></div><div id="paper-status" role="status"></div><div id="paper-viewport" class="paper-viewport" data-zoom="page"><img id="paper-image" alt="模板纸张预览" hidden><div id="paper-empty">正在生成预览</div></div></section>${jobArea()}`);
  for(const id of ['paper','mode','reference','rows','cols','margin','preset'])$(id).value=defaults[id];
  $('characters').value=defaults.text;$('scope-action').value=defaults.scope_action;
  const epoch=renderEpoch;
  let revision=0,timer,valid=null;
  const snapshot=()=>({text:$('characters').value,paper:$('paper').value,mode:$('mode').value,reference:$('reference').value,rows:Number($('rows').value),cols:Number($('cols').value),margin:Number($('margin').value),preset:$('preset').value,scope_action:$('scope-action').value,missing:$('preview-scope').value==='missing'});
  const update=()=>{const version=++revision, config=snapshot(), pageNumber=Number($('paper-page').value)||1;valid=null;$('generate').disabled=true;$('paper-status').textContent='更新中';clearTimeout(timer);timer=setTimeout(async()=>{
    try{if(epoch!==renderEpoch)return;await rpc('template_config',{config});const result=await rpc('template_preview',{...config,page:pageNumber});if(version!==revision||epoch!==renderEpoch||!$('paper-image'))return;
      $('template-error').textContent='';document.querySelectorAll('.template-config [aria-invalid]').forEach(e=>e.removeAttribute('aria-invalid'));
      $('paper-total').textContent=`/ ${result.pages}`;$('paper-page').value=result.page;$('paper-page').max=Math.max(1,result.pages);
      $('char-count').textContent=`${result.count} 字 · ${result.capacity} 字/页 · ${result.pages} 页 · ${result.side_mm} mm`;
      $('prev-paper').disabled=result.page<=1;$('next-paper').disabled=result.page>=result.pages;
      $('paper-image').hidden=!result.image;$('paper-empty').hidden=!!result.image;$('paper-empty').textContent=config.missing?'没有待补写内容':'请输入书写字符';
      if(result.image)$('paper-image').src=result.image;$('paper-status').textContent='';valid=result.pages?config:null;$('generate').disabled=!valid;
    }catch(error){if(version!==revision||epoch!==renderEpoch||!$('paper-image'))return;$('template-error').textContent=error.message;$('paper-image').hidden=true;$('paper-empty').hidden=false;$('paper-empty').textContent='参数需要调整';$('paper-status').textContent='';for(const id of ['rows','cols','margin'])$(id).setAttribute('aria-invalid','true');}
  },250);};
  ['characters','paper','mode','reference','rows','cols','margin','scope-action','preview-scope'].forEach(id=>$(id).addEventListener('input',()=>{if(id==='characters')$('preset').value='custom';update();}));
  $('preset').onchange=()=>attempt(async()=>{const preset=$('preset').value;if(preset!=='custom')$('characters').value=await rpc('preset',{name:preset});update();});
  on('text-file',async()=>{const paths=await api.dialog({properties:['openFile'],filters:[{name:'UTF-8',extensions:['txt']}]});if(paths.length){$('characters').value=await rpc('text_file',{path:paths[0]});$('preset').value='custom';update();}});
  on('prev-paper',()=>{$('paper-page').value=Number($('paper-page').value)-1;update();});on('next-paper',()=>{$('paper-page').value=Number($('paper-page').value)+1;update();});$('paper-page').onchange=update;
  $('paper-zoom').onchange=()=>{$('paper-viewport').dataset.zoom=$('paper-zoom').value;};
  on('generate',async()=>{if(!valid)return;await rpc('start',{kind:'template',payload:valid});await refresh(true);});
  update();jobs();
}

function printPage(){
  $('main').insertAdjacentHTML('beforeend',`<div class="card"><div class="controls"><span class="pill">100% 实际大小</span><span>深色笔</span><span>300 DPI 灰度</span></div></div><section class="card" id="templates"></section>`);
  $('templates').innerHTML=state.templates.map(t=>`<div class="row"><div>${t.pages} 页 · ${t.mode} ${t.missing?'· 补写':''}<small> ${t.id.slice(0,10)}</small></div><div class="actions">${button('view-'+t.id,'打开 PDF')}${button('save-'+t.id,'导出 PDF')}${button('manifest-'+t.id,'导出 manifest')}</div></div>`).join('')||'<small>请先生成模板</small>';
  state.templates.forEach(t=>{on('view-'+t.id,()=>api.open(t.pdf));on('save-'+t.id,()=>exportFile(t.pdf,'pdf'));on('manifest-'+t.id,()=>exportFile(t.manifest,'json'));});
}
function templateOptions(){return state.templates.map(t=>`<option value="${t.id}">${t.id.slice(0,10)} · ${t.pages} 页${t.missing?' · 补写':''}</option>`).join('');}
function scanPage(){
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>模板<select id="scan-template">${templateOptions()}</select></label><label>重叠样本<select id="overlap-policy"><option value="keep">保留已确认样本</option><option value="new">作为新版本导入</option></select></label><label>DPI<input id="dpi" type="number" min="180" max="450" value="300"></label></div><div class="actions">${button('import-files','导入 PDF / 图片','filled')}${button('import-folder','导入文件夹')}${button('manual','手动页面矫正')}</div><div class="import-options"><label class="auto-setting"><input id="import-auto-confirm" type="checkbox" ${state.settings?.auto_confirm?'checked':''}>导入后自动确认合格样本</label></div></section>${jobArea()}<section class="card"><h2>扫描结果</h2><div id="reports"></div></section>`);
  assistancePanel('scan');
  $('import-auto-confirm').onchange=()=>attempt(async()=>{state=await rpc('settings',{auto_confirm:$('import-auto-confirm').checked});});
  if(selectedTemplate&&state.templates.some(t=>t.id===selectedTemplate))$('scan-template').value=selectedTemplate;
  const start=async folder=>{const paths=await api.dialog({properties:folder?['openDirectory']:['openFile','multiSelections'],filters:folder?undefined:[{name:'扫描件',extensions:['pdf','png','jpg','jpeg','tif','tiff']}]});if(!paths.length)return;const files=folder?await rpc('folder_files',{path:paths[0]}):paths;selectedTemplate=$('scan-template').value;await rpc('start',{kind:'scan',payload:{files,template:selectedTemplate,dpi:Number($('dpi').value),overlap_policy:$('overlap-policy').value}});await refresh(true);};
  on('import-files',()=>start(false));on('import-folder',()=>start(true));on('manual',calibrate);jobs();
  $('reports').innerHTML=state.jobs.filter(j=>j.kind==='scan').map(j=>`<div class="row"><div>${escape(j.message)}</div>${j.report?button('report-'+j.id,'打开报告'):''}</div>`).join('')||'<small>尚无扫描件</small>';
  state.jobs.filter(j=>j.report).forEach(j=>on('report-'+j.id,()=>api.open(j.report)));
}
const issueLabel={blank_or_very_pale:'空白或浅墨',touches_writing_edge:'笔迹靠近边缘',printed_guides_may_overlap_ink:'参考线可能干扰',cropped:'扫描范围不完整',possible_ink_break:'疑似笔画间隙'};
let reviewFilter='scanned',reviewSearch='',reviewPageIndex=0,reviewSelected=new Set(),reviewRows=[],reviewVersion=0;
function targetCodes(){return state?.target?.order||Object.keys(state?.characters||{});}
function reviewPage(){
  queueMicrotask(()=>assistancePanel('review'));
  $('main').insertAdjacentHTML('beforeend',`<section class="review-summary" id="review-summary"></section><section class="card"><div class="controls"><input id="search" placeholder="搜索字符" aria-label="搜索字符" value="${escape(reviewSearch)}"><label>筛选<select id="review-filter"><option value="scanned">已扫描</option><option value="all">工程全部</option><option value="pending">待确认</option><option value="confirmed">已确认</option><option value="missing">缺样本</option><option value="issues">质量提示</option></select></label><span id="result-count"></span></div><div class="actions">${button('select-results','全选筛选结果')}${button('clear-selection','取消全选')}${button('confirm-selection','确认所选','filled')}${button('auto-confirm','一键自动确认')}<span id="selection-count"></span></div><div class="char-picker" id="characters-list"></div><div class="row">${button('review-prev','上一页')}<span id="review-pagination"></span>${button('review-next','下一页')}</div></section><section class="card" id="samples"></section><section id="scope-history"></section><section id="batch-history"></section>${jobArea()}`);
  $('review-filter').insertAdjacentHTML('beforeend','<option value="ai_pending">AI 待审</option><option value="rewrite">需补写</option><option value="genuine">真迹</option>');
  $('review-filter').value=reviewFilter;
  const change=()=>{reviewFilter=$('review-filter').value;reviewSearch=$('search').value;reviewSelected.clear();reviewPageIndex=0;drawReview();};
  $('review-filter').onchange=change;$('search').oninput=change;
  on('select-results',()=>{reviewSelected=new Set(filteredRows().map(r=>r.cp));drawReview();});on('clear-selection',()=>{reviewSelected.clear();drawReview();});
  const confirm=async(method,codes)=>{await rpc('start',{kind:'confirm',payload:{method,codes}});reviewSelected.clear();await refresh(true);};
  on('confirm-selection',()=>confirm('batch',[...reviewSelected]));on('auto-confirm',()=>confirm('auto',filteredRows().map(r=>r.cp)));
  on('review-prev',()=>{reviewPageIndex--;drawReview();});on('review-next',()=>{reviewPageIndex++;drawReview();});
  attempt(loadReview);jobs();
}
function filteredRows(){return reviewRows.filter(r=>(!reviewSearch||r.text.includes(reviewSearch)||`U+${Number(r.cp).toString(16)}`.toLowerCase().includes(reviewSearch.toLowerCase()))&&(reviewFilter==='all'||reviewFilter==='scanned'&&r.scanned||reviewFilter==='pending'&&r.pending>0||reviewFilter==='confirmed'&&r.approved===sampleSlots().length||reviewFilter==='missing'&&r.missing.length||reviewFilter==='issues'&&r.issues>0||reviewFilter==='ai_pending'&&r.ai_pending||reviewFilter==='rewrite'&&r.rewrite||reviewFilter==='genuine'&&r.genuine));}
async function loadReview(){
  const version=++reviewVersion,data=await rpc('review');if(version!==reviewVersion||!$('review-summary'))return;reviewRows=data.rows;
  const t=data.totals;$('review-summary').innerHTML=[['工程',`${t.characters} 字`],['已扫描',`${t.scanned} 字`],['已确认',`${t.approved}/${t.slots} 样本`],['缺样本',`${t.missing} 样本`]].map(([label,value])=>`<div><span>${label}</span><strong>${value}</strong></div>`).join('');
  $('scope-history').innerHTML=(state.target.needs_review?`<section class="card"><h2>修正工程范围</h2><select id="scope-candidate" aria-label="历史模板候选"><option value="">当前汇总字集</option>${(state.target.candidates||[]).map((c,i)=>`<option value="${i}">${escape(c.id.slice(0,10))} · ${[...c.text].length} 字${c.missing?' · 补写':''}</option>`).join('')}</select><textarea id="scope-text" aria-label="工程目标字集">${escape(state.target.text)}</textarea>${button('correct-scope','确认目标字集','filled')}</section>`:'')+(data.outside.length?`<section class="card"><h2>工程范围外 · ${data.outside.length} 字</h2><div class="outside-characters">${escape(data.outside.map(cp=>String.fromCodePoint(Number(cp))).join(''))}</div><div class="actions">${button('include-history','加入工程')}${button('keep-history','保留历史')}</div></section>`:'');
  on('correct-scope',async()=>{state=await rpc('scope',{text:$('scope-text').value,mode:'replace'});reviewSelected.clear();await loadReview();});
  if($('scope-candidate'))$('scope-candidate').onchange=()=>{$('scope-text').value=$('scope-candidate').value===''?state.target.text:state.target.candidates[Number($('scope-candidate').value)].text;};
  on('include-history',async()=>{state=await rpc('scope',{text:data.outside.map(cp=>String.fromCodePoint(Number(cp))).join(''),mode:'append'});await loadReview();});
  on('keep-history',()=>{$('scope-history').querySelector('.outside-characters').parentElement.remove();status('已保留历史样本');});
  const batches=(state.confirmation_batches||[]).slice(-5).reverse();
  $('batch-history').innerHTML=batches.length?`<section class="card"><h2>确认记录</h2>${batches.map(b=>`<div class="row"><details><summary>${b.method==='auto'?'自动':'批量'} · 已确认 ${b.changed.length} · 跳过 ${Object.values(b.skipped).reduce((a,n)=>a+n,0)}${b.undone?' · 已撤销':''}</summary>${Object.entries(b.skipped).map(([reason,n])=>`<p>${escape(reason)} ${n}</p>`).join('')}</details>${b.undone?'':button('undo-batch-'+b.id,'撤销本次确认')}</div>`).join('')}</section>`:'';
  batches.filter(b=>!b.undone).forEach(b=>on('undo-batch-'+b.id,async()=>{const n=await rpc('undo_batch',{id:b.id});await refresh(true);status(`已撤销 ${n} 个样本确认`);}));drawReview();
}
function drawReview(){
  const rows=filteredRows(),pages=Math.max(1,Math.ceil(rows.length/100));reviewPageIndex=Math.max(0,Math.min(reviewPageIndex,pages-1));
  if(!rows.some(r=>r.cp===chosen))chosen=rows[0]?.cp||'';
  $('characters-list').innerHTML=rows.slice(reviewPageIndex*100,(reviewPageIndex+1)*100).map(r=>`<div class="character-tile ${chosen===r.cp?'selected':''}"><input type="checkbox" data-select="${r.cp}" aria-label="选择 ${escape(r.text)}" ${reviewSelected.has(r.cp)?'checked':''}><button data-char="${r.cp}" aria-label="查看 ${escape(r.text)}">${escape(r.text)}<span>${r.approved}/${sampleSlots().length}</span></button></div>`).join('')||'<div class="empty-result">没有匹配字符</div>';
  $('result-count').textContent=`${rows.length} 字`;$('review-pagination').textContent=`${reviewPageIndex+1} / ${pages}`;$('review-prev').disabled=reviewPageIndex===0;$('review-next').disabled=reviewPageIndex===pages-1;
  const selected=rows.filter(r=>reviewSelected.has(r.cp)),count=selected.reduce((n,r)=>n+r.confirmable,0),issues=selected.reduce((n,r)=>n+r.issues,0);
  $('selection-count').textContent=`已选 ${selected.length} 字 · 可确认 ${count} 样本${issues?` · 质量提示 ${issues}`:''}`;$('confirm-selection').disabled=!count;$('auto-confirm').disabled=!rows.some(r=>r.pending);
  document.querySelectorAll('[data-char]').forEach(b=>b.onclick=()=>{chosen=b.dataset.char;drawReview();});
  document.querySelectorAll('[data-select]').forEach(c=>c.onchange=()=>{c.checked?reviewSelected.add(c.dataset.select):reviewSelected.delete(c.dataset.select);drawReview();});
  attempt(showSamples);
}
let sampleViewVersion=0;
async function showSamples(){
  const container=$('samples');if(!container)return;const cp=chosen,version=++sampleViewVersion;if(!cp){container.innerHTML='<div class="empty-result">没有匹配字符</div>';return;}
  container.innerHTML=`<div class="row"><div class="glyph-reference"><h2>${escape(String.fromCodePoint(Number(cp)))}</h2><img id="standard-glyph" alt="标准字形"></div>${button('confirm-character','确认本字全部样本')}</div><div class="sample-grid">${sampleSlots().map(i=>{const s=active(`${cp}:${i}`);return `<div class="sample"><div class="sample-title">样本 ${i} · ${!s?'未扫描':s.rejected?'需补写':s.approved?'已采用':s.source==='sdt'?'AI 待审':'待确认'}</div>${s?`<img id="sample-img-${i}" alt="样本 ${i}">`:'<div class="missing-sample">缺样本</div>'}${(s?.flags||[]).map(f=>`<button class="quality-tag" data-quality="${i}">${escape(issueLabel[f]||f)}${s.quality_accepted?' · 已接受':''}</button>`).join('')}<div class="sample-actions">${button('edit-'+i,'编辑')}${s?button('confirm-'+i,'确认')+button('delete-'+i,'删除'):''}${s?`<select id="swap-${i}" aria-label="交换样本"><option value="">交换到…</option>${sampleSlots().filter(n=>n!==i).map(n=>`<option>${n}</option>`).join('')}</select>`:''}${button('undo-'+i,'撤销')}${s?button('rewrite-'+i,'需补写'):''}${((state.candidates?.[`${cp}:${i}`]||[]).filter(c=>!c.rejected)).map(c=>button('candidate-'+c.id,c.source==='sdt'?'查看整字候选':'查看处理候选')).join('')}</div></div>`;}).join('')}</div>`;
  rpc('reference_glyph',{character:String.fromCodePoint(Number(cp))}).then(url=>{if(version===sampleViewVersion&&$('standard-glyph'))$('standard-glyph').src=url;}).catch(error=>status(error.message));
  on('confirm-character',async()=>{await rpc('start',{kind:'confirm',payload:{method:'batch',codes:[cp]}});await refresh(true);});
  for(const i of sampleSlots()){
    const key=`${cp}:${i}`,s=active(key),action=async(a,extra={})=>{state=await rpc('sample',{action:a,key,...extra});await loadReview();};
    on('edit-'+i,()=>edit(key));on('confirm-'+i,()=>action('approve'));on('delete-'+i,()=>action('delete'));on('undo-'+i,()=>action('undo'));
    on('rewrite-'+i,async()=>{state=await rpc('mark_rewrite',{project_id:state.id,version:state.version_head,key});await loadReview();});
    for(const candidate of state.candidates?.[key]||[])on('candidate-'+candidate.id,async()=>{await compareCandidate(key,candidate);});
    if($('swap-'+i))$('swap-'+i).onchange=()=>attempt(()=>action('swap',{other:`${cp}:${$('swap-'+i).value}`}));
    if(s)rpc('asset',{path:s.file}).then(url=>{if(version===sampleViewVersion&&$('sample-img-'+i))$('sample-img-'+i).src=url;}).catch(()=>{if(version===sampleViewVersion&&$('sample-img-'+i))$('sample-img-'+i).alt='文件缺失或损坏';});
  }
  document.querySelectorAll('[data-quality]').forEach(b=>b.onclick=()=>attempt(()=>qualityDetail(`${cp}:${b.dataset.quality}`)));
}
async function qualityDetail(key){
  const s=active(key);if(!s)return;const old=$('quality-dialog');if(old)old.remove();
  document.body.insertAdjacentHTML('beforeend',`<dialog id="quality-dialog"><div class="dialog-head"><h2>质量复核</h2>${button('close-quality','关闭','text')}</div><div class="quality-comparison"><figure><canvas id="quality-canvas"></canvas><figcaption>提取笔迹 · 写字框</figcaption></figure><figure><img id="quality-original" alt="原扫描样本"><figcaption>原扫描</figcaption></figure></div><div>${(s.quality?.length?s.quality:(s.flags||[]).map(f=>({flag:f,reason:'旧版本检测记录，尚无局部证据。',suggestion:'请对照原图复核，或重新扫描。'}))).map(q=>`<section><h3>${escape(issueLabel[q.flag]||q.flag)}${s.quality_accepted?' · 已人工接受':''}</h3><p>${escape(q.reason)} ${escape((q.sides||[]).join('、'))}</p><p>${escape(q.suggestion)}</p></section>`).join('')}</div><div class="actions">${button('accept-quality','人工接受','filled')}${button('edit-quality','编辑笔迹')}</div></dialog>`);
  $('quality-dialog').showModal();on('close-quality',()=>$('quality-dialog').close());
  on('accept-quality',async()=>{state=await rpc('sample',{key,action:'approve'});$('quality-dialog').close();await loadReview();});on('edit-quality',()=>{$('quality-dialog').close();return edit(key);});
  const image=new Image();image.src=await rpc('asset',{path:s.file});await image.decode();const canvas=$('quality-canvas');canvas.width=image.naturalWidth;canvas.height=image.naturalHeight;const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);ctx.strokeStyle='#d93025';ctx.lineWidth=2;ctx.strokeRect(1,1,canvas.width-2,canvas.height-2);
  for(const q of s.quality||[])for(const [x,y,w,h] of q.regions||[]){const sx=canvas.width/(q.image_size?.[0]||canvas.width),sy=canvas.height/(q.image_size?.[1]||canvas.height);ctx.strokeRect(x*sx,y*sy,w*sx,h*sy);}
  if(s.raw_file)$('quality-original').src=await rpc('asset',{path:s.raw_file});
}

function buildPage(){
  const ready=targetCodes().filter(complete).length;
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>字体名称<input id="family" maxlength="80" value="${escape(state.family)}"></label><label>作者<input id="author" maxlength="80"></label><label>版本<input id="version" value="1.000"></label></div><div class="controls" style="margin-top:20px"><label>基线偏移<input id="baseline" type="number" min="-150" max="150" value="0"></label><label>字宽比例<input id="width-scale" type="number" min=".7" max="1.5" step=".05" value="1"></label><label>平滑<input id="smoothing" type="range" min="0" max="1" step=".05" value=".45"></label></div><div class="export-options"><div class="field-label">导出格式</div><div class="option-row"><label class="check-option"><input id="ttf" type="checkbox" checked>TTF</label><label class="check-option"><input id="otf" type="checkbox" checked>OTF</label><label class="check-option"><input id="woff2" type="checkbox" checked>WOFF2</label></div><div class="option-row"><label class="check-option"><input id="single-output" type="checkbox">导出单字形</label><label class="check-option"><input id="static" type="checkbox" checked>五款静态字体包</label><label class="check-option"><input id="subset" type="checkbox">仅导出已确认子集</label></div></div><div class="actions">${button('build','生成字体','filled')}<span>${ready} / ${targetCodes().length} 字已确认</span></div></section>${jobArea()}`);
  if(state.sample_mode==='single'){$('single-output').checked=true;$('single-output').disabled=true;$('static').checked=false;$('static').disabled=true;}
  $('single-output').onchange=()=>{$('static').disabled=$('single-output').checked;if($('single-output').checked)$('static').checked=false;};
  on('build',async()=>{await rpc('start',{kind:'font',payload:{family:$('family').value,author:$('author').value,version:$('version').value,smoothing:Number($('smoothing').value),baseline_shift:Number($('baseline').value),width_scale:Number($('width-scale').value),static:$('static').checked,single:$('single-output').checked,subset:$('subset').checked,formats:['ttf','otf','woff2'].filter(f=>$(f).checked)}});await refresh(true);});jobs();
}
async function exportFile(source,extension){const destination=await api.dialog({save:true,defaultPath:source.split(/[\\/]/).at(-1),filters:[{name:extension.toUpperCase(),extensions:[extension]}]});if(destination){await rpc('export',{kind:'file',source,destination});status('已导出');}}
function exportPage(){
  $('main').insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>字体版本<select id="font-version">${state.fonts.map(f=>`<option value="${f.id}">${escape(f.family)} · ${formatTime(f.created*1000)}</option>`).join('')}</select></label><label>变体<select id="variant"><option value="calt">上下文轮换</option><option value="default">默认</option><option value="random">随机</option>${[2,3,4,5].map(i=>`<option value="${i}">样本 ${i}</option>`).join('')}</select></label><label>字号<input type="number" id="font-size" value="48" min="12" max="120"></label>${button('shuffle','换一组')}</div><textarea id="preview-text" rows="3" aria-label="预览文本" style="margin-top:16px">人人人人人人\n永人山水 My Handwriting 0123456789</textarea><div id="preview" class="preview"></div><div class="actions">${button('preview-pdf','导出预览 PDF')}</div></section><section class="card" id="font-files"></section><section class="card"><div class="actions">${button('project-export','导出项目包')}${button('samples-export','导出样本包')}${button('logs-export','导出日志')}</div></section>`);
  if(state.fonts.length)$('font-version').value=state.fonts.at(-1).id;
  const load=async()=>{
    const font=state.fonts.find(f=>f.id===$('font-version').value);
    if(!font){$('font-files').innerHTML='<small>请先生成字体</small>';return;}
    const file=font.files.find(p=>/\.(ttf|otf|woff2)$/.test(p));
    const url=await rpc('asset',{path:file});
    if(previewFont)document.fonts.delete(previewFont);
    previewFont=await new FontFace('MyFontsPreview',`url(${url})`).load();document.fonts.add(previewFont);
    $('font-files').innerHTML=font.files.map((f,i)=>`<div class="row"><span data-user>${escape(f.split(/[\\/]/).at(-1))}</span>${button('font-file-'+i,'导出')}</div>`).join('');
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
on('save-edit',async()=>{state=await rpc('sample',{action:'edit',key:editKey,data:canvas.toDataURL('image/png')});$('editor').close();await loadReview();});on('close-editor',async()=>$('editor').close());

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
setInterval(async()=>{if(polling)return;polling=true;try{if(state){await refresh();}else{const latest=await rpc('state');if(latest.project)await refresh(true);}}catch(error){status(error.message);}finally{polling=false;}},1000);
async function homePage(){
  $('project-name').textContent='';$('progress').hidden=true;
  $('main').innerHTML=`<section class="home"><h1>${wordmark()}</h1><div class="actions home-actions">${button('welcome-create','新建工程','filled')}${button('welcome-open','打开工程')}</div><div class="home-heading"><h2>最近工程</h2>${button('add-existing','添加已有工程','text')}</div><div id="recent-projects"></div><div class="actions">${button('welcome-restore','恢复项目包','text')}</div><div id="home-error" role="alert" class="field-error"></div></section>`;
  const homeAction=fn=>async()=>{try{await fn();}catch(error){if($('home-error'))$('home-error').textContent=error.message;else status(error.message);}};
  on('welcome-create',homeAction(create));on('welcome-open',homeAction(open));on('add-existing',homeAction(open));on('welcome-restore',homeAction(restore));
  const records=await api.recent('list');if(state||!$('recent-projects'))return;
  $('recent-projects').innerHTML=records.map((r,i)=>`<div class="recent-row"><button class="recent-open" data-recent="${i}" ${r.available?'':'disabled'}><strong>${escape(r.name)}</strong><span title="${escape(r.path)}">${escape(r.path)}</span><time>${r.available?formatTime(r.opened):'目录不可用'}</time></button><div class="actions">${button('copy-recent-'+i,'复制目录','text')}${!r.available?button('locate-recent-'+i,'重新定位'):''}${button('remove-recent-'+i,'移除','text')}</div></div>`).join('')||'<div class="empty-result">暂无工程</div>';
  records.forEach((r,i)=>{const el=document.querySelector(`[data-recent="${i}"]`);el.onclick=homeAction(async()=>{state=await rpc('open',{path:r.path});chosen='';selectedTemplate='';page=0;reviewFilter='scanned';reviewSearch='';reviewSelected.clear();await refresh(true);});on('copy-recent-'+i,()=>api.recent('copy',r.path));on('remove-recent-'+i,async()=>{await api.recent('remove',r.path);await homePage();});on('locate-recent-'+i,homeAction(async()=>{const paths=await api.dialog({properties:['openDirectory']});if(paths?.length){state=await rpc('open',{path:paths[0]});await api.recent('remove',r.path);page=0;await refresh(true);}}));});
}

async function assistancePanel(kind){
 const host=kind==='scan'?$('reports')?.closest('section'):$('samples');if(!host)return;
 const section=document.createElement('section');section.className='card';section.id='assistant-tools';
 section.innerHTML=`<h2>AI 辅助</h2><div class="controls"><label>处理方式<select id="ai-clean-method"><option value="threshold">阈值提取</option><option value="background">背景清理</option></select></label><label>提取阈值<input id="ai-threshold" type="number" min="1" max="254" value="180"></label></div><div class="actions">${button('ai-check','检查样本')}${button('ai-clean','提取清理候选')}${button('ai-bridge','断墨修复候选')}${button('ai-plan','更新真迹参考')}${button('ai-generate','生成整字候选')}${button('ai-rewrite','生成补写模板')}${button('ai-review','待审候选')}</div><div id="ai-plan-result" role="status"></div>`;
 host.before(section);
 if(state.experiment)$('ai-plan-result').textContent=`已确认参考 ${state.experiment.references.length} 字 · 待写 ${state.experiment.to_write}`;
 const bound=async()=>{state=(await rpc('state')).project;return {project_id:state.id,version:state.version_head};};
 const keys=()=>kind==='review'&&chosen?(reviewSelected.size?[...reviewSelected]:[chosen]).flatMap(cp=>sampleSlots().map(i=>`${cp}:${i}`)).filter(k=>active(k)):Object.keys(state.samples);
 const versions=ks=>Object.fromEntries(ks.map(k=>[k,active(k)?.id]));
 const process=async(operation,method)=>{const b=await bound(),ks=keys();await rpc(operation,{...b,keys:ks,sample_versions:versions(ks),...(method?{method,threshold:Number($('ai-threshold').value)}:{})});await refresh(true);};
 on('ai-check',()=>process('review_samples'));
 on('ai-clean',()=>process('repair_sample',$('ai-clean-method').value));
 on('ai-bridge',()=>process('repair_sample','bridge'));
 on('ai-plan',async()=>{const b=await bound(),config=await rpc('assistant_config');const plan=await rpc('plan_samples',{...b,count:config.reference_count,holdout:state.experiment?.holdout||''});$('ai-plan-result').textContent=`已确认参考 ${plan.references.length} 字 · 待写 ${plan.to_write}`;});
 on('ai-generate',async()=>{const b=await bound();const text=kind==='review'?(reviewSelected.size?[...reviewSelected]:[chosen]).filter(Boolean).map(cp=>String.fromCodePoint(Number(cp))).join(''):targetCodes().filter(cp=>!complete(cp)).map(cp=>String.fromCodePoint(Number(cp))).join('');const r=await rpc('generate_candidates',{...b,text,idempotency_key:crypto.randomUUID()});status(`生成整字候选 · 手写补齐 ${r.unsupported}`);await refresh(true);});
 on('ai-rewrite',async()=>{await rpc('build_rewrite_list',await bound());await refresh(true);});
 on('ai-review',()=>{reviewFilter='ai_pending';navigate(3);});
}
async function compareCandidate(key,candidate){
 const dialog=document.createElement('dialog');dialog.innerHTML=`<div class="dialog-head"><h2>候选比较</h2>${button('candidate-close','关闭')}</div><div class="quality-comparison"><figure><figcaption>当前字形</figcaption><img id="candidate-original" alt="当前字形"></figure><figure><figcaption>待审候选</figcaption><img id="candidate-image" alt="待审候选"></figure></div><div class="actions">${button('candidate-use','转入待确认')}${button('candidate-reject','拒绝')}</div>`;document.body.append(dialog);dialog.showModal();
 const original=active(key);if(original)dialog.querySelector('#candidate-original').src=await rpc('asset',{path:original.file});dialog.querySelector('#candidate-image').src=await rpc('asset',{path:candidate.file});
 dialog.querySelector('#candidate-close').onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();
 dialog.querySelector('#candidate-reject').onclick=async()=>{await rpc('reject_candidate',{project_id:state.id,version:state.version_head,key,candidate_id:candidate.id});dialog.close();await refresh(true);};
 dialog.querySelector('#candidate-use').onclick=async()=>{state=await rpc('select_candidate',{project_id:state.id,version:state.version_head,key,candidate_id:candidate.id});dialog.close();await loadReview();};
}
