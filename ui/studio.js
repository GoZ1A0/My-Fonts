import {setupControls,windowIcon} from './controls.js';
import {wordmark} from './brand.js';
import {t,locale,formatTime,setLanguage,startTranslation,translate} from './i18n.js';
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let context, selectedVersion='';
const categories={uppercase:'英文大写',lowercase:'英文小写',numbers:'数字',punctuation_en:'英文标点',arithmetic:'基础运算',relations:'比较关系',calculus:'微积分',sets:'集合逻辑',arrows:'箭头',brackets:'括号',greek:'希腊字母'};
export function setup(ctx){
 context=ctx;setupControls();
 const projectPanel = $('project-panel');
 const brandButton = $('brand-open');
 const menuItems = () => [...projectPanel.querySelectorAll('[role="menuitem"]')].filter(item => !item.hidden && !item.disabled);
 const closeProjectMenu = (restoreFocus = true) => {
  if (projectPanel.matches(':popover-open')) projectPanel.hidePopover();
  projectPanel.hidden = true;
  brandButton.setAttribute('aria-expanded', 'false');
  if (restoreFocus) brandButton.focus();
 };
 const openProjectMenu = () => {
  const anchor = brandButton.getBoundingClientRect();
  projectPanel.style.left = Math.max(8, Math.min(anchor.left, innerWidth - 256)) + 'px';
  projectPanel.style.top = anchor.bottom + 8 + 'px';
  projectPanel.hidden = false;
  projectPanel.showPopover();
  brandButton.setAttribute('aria-expanded', 'true');
  menuItems()[0]?.focus();
 };
 brandButton.onclick = () => projectPanel.matches(':popover-open') ? closeProjectMenu() : openProjectMenu();
 brandButton.addEventListener('keydown', event => {
  if (event.key === 'ArrowDown') {event.preventDefault();openProjectMenu();}
 });
 projectPanel.addEventListener('toggle', () => {
  const open = projectPanel.matches(':popover-open');
  brandButton.setAttribute('aria-expanded', String(open));
  if (!open) projectPanel.hidden = true;
 });
 projectPanel.addEventListener('keydown', event => {
  if (event.key === 'Escape') {event.preventDefault();event.stopPropagation();closeProjectMenu();return;}
  if (event.key === 'Tab') {closeProjectMenu();return;}
  const items = menuItems();
  let index = items.indexOf(document.activeElement);
  if (['ArrowDown','ArrowUp','Home','End'].includes(event.key)) {
   event.preventDefault();
   index = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1 : (index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
   items[index]?.focus();
  }
 });
 for (const id of ['create','open','restore','close-project','settings-open']) {
  $(id).addEventListener('click', () => {
   closeProjectMenu(false);
   if (id !== 'settings-open' && !$('settings-panel').hidden) $('settings-back').click();
  }, true);
 }
 document.addEventListener('pointerdown', event => {
  if (projectPanel.matches(':popover-open') && !projectPanel.contains(event.target) && !brandButton.contains(event.target)) closeProjectMenu(false);
 });
 window.addEventListener('resize', () => closeProjectMenu(false));

 for(const action of ["minimize","maximize","close"])$("window-"+action).innerHTML=windowIcon(action);
 for(const action of ['minimize','maximize','close'])$('window-'+action).onclick=()=>window.myfonts.windowControl(action);
 window.myfonts.onWindowState(s=>{document.body.classList.toggle('maximized',s.maximized);$('window-maximize').innerHTML=windowIcon(s.maximized?'restore':'maximize');$('window-maximize').setAttribute('aria-label',t(s.maximized?'还原':'最大化'));});
 const applyMotion=()=>document.body.dataset.motion=localStorage.getItem('motion')||'normal';applyMotion();
 document.body.dataset.theme=localStorage.getItem('theme')||'light';
 $('settings-open').onclick=()=>{
  const panel=$('settings-panel');panel.hidden=false;document.body.classList.add('settings-mode');
  document.querySelector('.app').inert=true;
  panel.innerHTML=`<div class="settings-heading"><button id="settings-back" class="control">← ${t('返回')}</button><h1>${t('设置')}</h1></div>
  <section class="card settings-grid"><h2>外观</h2><label>主题<select id="theme"><option value="light">浅色</option><option value="dark">深色</option><option value="black">纯黑</option></select></label><h2>Language / 语言</h2><label>语言<select id="language"><option value="zh-CN">简体中文</option><option value="en">English</option></select></label><h2>动画</h2><label>动画<select id="motion"><option value="normal">正常</option><option value="reduced">减少动态效果</option></select></label><h2>通用</h2><label>操作记录<select id="history-preference"><option value="closed">默认收起</option><option value="open">默认展开</option></select></label><h2>关于</h2><div class="about-brand">${wordmark()}<span>1.5.0</span><button class="control" id="licenses">开源许可</button></div></section>`;
  panel.insertAdjacentHTML('beforeend',`<section class="card"><h2>AI 辅助</h2><div class="controls"><button class="control" id="ai-config">导入模型配置</button><button class="control" id="ai-verify">校验模型</button><label>运行设备<select id="ai-device"><option value="cpu">CPU</option><option value="cuda">CUDA</option></select></label><label>参考字数<input id="ai-reference-count" type="number" min="1" max="128" value="15"></label><label class="check-option"><input id="ai-auto-check" type="checkbox">导入后检查</label></div><div id="ai-model-status" role="status"></div></section>`);
  context.rpc('assistant_config').then(c=>{$('ai-device').value=c.device;$('ai-reference-count').value=c.reference_count;$('ai-auto-check').checked=c.auto_check;$('ai-model-status').textContent=c.model_config||'未配置模型';});
  const saveAI=()=>context.attempt(()=>context.rpc('assistant_config',{values:{device:$('ai-device').value,reference_count:Number($('ai-reference-count').value),auto_check:$('ai-auto-check').checked}}));
  for(const id of ['ai-device','ai-reference-count','ai-auto-check'])$(id).onchange=saveAI;
  $('ai-config').onclick=()=>context.attempt(async()=>{const files=await window.myfonts.dialog({properties:['openFile'],filters:[{name:'SDT',extensions:['json']}]});if(files.length){await context.rpc('assistant_config',{values:{model_config:files[0]}});$('ai-model-status').textContent=files[0];}});
  $('ai-verify').onclick=()=>context.attempt(async()=>{const r=await context.rpc('model_status');$('ai-model-status').textContent=r.ready?`就绪 · ${r.device}`:`缺少资源 ${r.missing.join(', ')}`;});
  $('theme').value=document.body.dataset.theme;$('language').value=locale();$('motion').value=localStorage.getItem('motion')||'normal';$('history-preference').value=localStorage.getItem('history-open')==='true'?'open':'closed';
  $('theme').onchange=()=>{document.body.dataset.theme=$('theme').value;localStorage.setItem('theme',$('theme').value);};
  $('language').onchange=()=>setLanguage($('language').value);
  $('motion').onchange=()=>{localStorage.setItem('motion',$('motion').value);applyMotion();};
  $('history-preference').onchange=()=>localStorage.setItem('history-open',String($('history-preference').value==='open'));
  $('licenses').onclick=()=>context.attempt(()=>context.rpc('licenses').then(text=>{let dialog=document.createElement('dialog');dialog.innerHTML='<div class="dialog-head"><h2>开源许可</h2><button class="control">关闭</button></div><pre></pre>';dialog.querySelector('pre').textContent=text;dialog.querySelector('button').onclick=()=>{dialog.close();dialog.remove();};document.body.append(dialog);dialog.showModal();}));
  $('settings-back').onclick=()=>{panel.hidden=true;document.body.classList.remove('settings-mode');document.querySelector('.app').inert=false;$('brand-open').focus();};
  translate(panel);$('settings-back').focus();
 };
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('settings-panel').hidden)$('settings-back').click();});
 startTranslation();
}
export async function mountVersionSelect(){
 const box=$('nav-versions');if(!box)return;
 const data=await context.rpc('versions');if(!$('nav-versions')||box!==$('nav-versions'))return;
 box.innerHTML=`<label><select aria-label="${t('选择版本')}" id="version-select"><option value="">${t('版本管理')}</option>${data.nodes.slice(0,100).map(n=>`<option value="${n.id}" ${n.id===data.head?'selected':''}>${esc(n.label)} · ${n.id.slice(0,6)}</option>`).join('')}</select></label>`;
 $('version-select').onchange=()=>{selectedVersion=$('version-select').value;context.navigate(6);};
}
export async function versionsPage(){
 const main=$('main');main.insertAdjacentHTML('beforeend',`<section class="card"><div class="controls"><label>版本名称<input id="version-label" maxlength="120" data-user></label><button id="version-save" class="control primary">保存版本</button></div></section><section class="card version-layout"><div id="version-graph"></div><aside id="version-detail"></aside></section>`);
 $('version-save').onclick=()=>context.attempt(async()=>{await context.rpc('version_commit',{label:$('version-label').value});await context.refresh(true);});
 const data=await context.rpc('versions');if(!$('version-graph'))return;
 const positions=new Map(data.nodes.map((n,i)=>[n.id,i]));
 // Assign each parent chain to a lane. Forks are given a separate lane.
 const lanes=new Map();let laneCount=0;
 for(const node of data.nodes){if(!lanes.has(node.id))lanes.set(node.id,laneCount++);if(node.parent&&!lanes.has(node.parent))lanes.set(node.parent,lanes.get(node.id));}
 const width=Math.max(50,Math.min(laneCount,12)*22+22),rowHeight=78;
 let svg=`<svg aria-hidden="true" width="${width}" height="${data.nodes.length*rowHeight}">`;
 for(const n of data.nodes){const x=14+(lanes.get(n.id)%12)*22,y=positions.get(n.id)*rowHeight+34,color=['#6b73da','#42a390','#cb8a42','#bd6f9d'][lanes.get(n.id)%4];
 if(positions.has(n.parent)){const px=14+(lanes.get(n.parent)%12)*22,py=positions.get(n.parent)*rowHeight+34;svg+=`<path d="M${x},${y} C${x},${y+40} ${px},${py-40} ${px},${py}" fill="none" stroke="${color}" stroke-width="2.5"/>`;}
 svg+=`<circle cx="${x}" cy="${y}" r="${n.id===data.head?7:5}" fill="${color}"/>`;
 }svg+='</svg>';
 $('version-graph').innerHTML=`<div class="graph-lines">${svg}</div><div class="graph-rows">${data.nodes.map(n=>`<button data-version="${n.id}" class="version-row ${n.id===data.head?'is-head':''}"><strong data-user>${esc(n.label)}</strong><span>${n.id.slice(0,8)} · ${formatTime(n.created*1000)}${n.id===data.head?' · '+t('当前'):''}</span></button>`).join('')}</div>`;
 const select=n=>{selectedVersion=n.id;document.querySelectorAll('[data-version]').forEach(e=>e.classList.toggle('selected',e.dataset.version===n.id));const parent=data.nodes.find(p=>p.id===n.parent);$('version-detail').innerHTML=`<h2>版本详情</h2><h3 data-user>${esc(n.label)}</h3><dl><dt>字符</dt><dd>${n.characters} (${n.characters-(parent?.characters||0)>=0?'+':''}${n.characters-(parent?.characters||0)})</dd><dt>已确认样本</dt><dd>${n.approved} (${n.approved-(parent?.approved||0)>=0?'+':''}${n.approved-(parent?.approved||0)})</dd><dt>模板</dt><dd>${n.templates.length}</dd><dt>字体</dt><dd>${n.fonts.length}</dd></dl><button id="checkout" class="control primary" ${n.id===data.head?'disabled':''}>切换版本</button>`;$('checkout').onclick=()=>context.attempt(async()=>{if(await context.confirm('切换版本','当前修改会自动保存为版本。切换后继续编辑将形成新分支。')){await context.rpc('version_checkout',{id:n.id});await context.refresh(true);}});};
 document.querySelectorAll('[data-version]').forEach(b=>b.onclick=()=>select(data.nodes.find(n=>n.id===b.dataset.version)));if(data.nodes.length)select(data.nodes.find(n=>n.id===(selectedVersion||data.head))||data.nodes[0]);
}
export async function openMerge(){
 const presets=await context.rpc('symbol_presets');let inputs={},selected=new Set(),revision=0,preview=null;
 const dialog=document.createElement('dialog');dialog.id='merge-dialog';dialog.innerHTML=`<div class="dialog-head"><h2>扩充字符 / 合并模板</h2><button id="merge-close" class="control">关闭</button></div><div class="controls"><label>字符分类<select id="symbol-category">${Object.entries(categories).map(([key,label])=>`<option value="${key}">${label}</option>`).join('')}</select></label><button id="symbol-all" class="control">分类全选</button><button id="symbol-clear" class="control">清空选择</button></div><div class="symbol-grid" id="symbol-grid" data-user></div><label>自定义字符<textarea id="merge-custom" data-user></textarea></label><div class="controls"><label>历史模板<select id="merge-history"><option value="">选择</option>${context.state().templates.map(n=>`<option value="${n.id}">${n.id.slice(0,10)} · ${n.pages}</option>`).join('')}</select></label><button id="merge-import" class="control">导入外部模板</button></div><div id="merge-source" data-user></div><div class="actions"><button id="merge-preview" class="control">合并预览</button><button id="merge-apply" class="control primary" disabled>确认合并</button></div><div id="merge-error" role="alert"></div><div id="merge-result"></div>`;
 document.body.append(dialog);dialog.showModal();
 const invalidate=()=>{revision++;preview=null;$('merge-apply').disabled=true;$('merge-result').replaceChildren();};
 const draw=()=>{$('symbol-grid').innerHTML=Array.from(presets[$('symbol-category').value]).map(c=>`<button class="symbol ${selected.has(c)?'selected':''}" data-cp="${c.codePointAt(0)}" aria-pressed="${selected.has(c)}" title="U+${c.codePointAt(0).toString(16).toUpperCase().padStart(4,'0')}">${esc(c)}</button>`).join('');document.querySelectorAll('[data-cp]').forEach(b=>b.onclick=()=>{inputs={};$('merge-history').value='';const c=String.fromCodePoint(Number(b.dataset.cp));selected.has(c)?selected.delete(c):selected.add(c);invalidate();draw();});};
 $('symbol-category').onchange=draw;$('symbol-all').onclick=()=>{inputs={};$('merge-history').value='';for(const c of presets[$('symbol-category').value])selected.add(c);invalidate();draw();};$('symbol-clear').onclick=()=>{selected.clear();$('merge-custom').value='';inputs={};invalidate();draw();};
 $('merge-custom').oninput=()=>{inputs={};$('merge-history').value='';invalidate();};
 $('merge-history').onchange=()=>{inputs=$('merge-history').value?{id:$('merge-history').value}:{};invalidate();};
 $('merge-close').onclick=()=>dialog.close();dialog.onclose=()=>dialog.remove();
 $('merge-import').onclick=()=>context.attempt(async()=>{const m=await window.myfonts.dialog({title:t('选择 manifest'),properties:['openFile'],filters:[{name:'Manifest',extensions:['json']}]});if(!m.length)return;const p=await window.myfonts.dialog({title:t('选择配套 PDF'),properties:['openFile'],filters:[{name:'PDF',extensions:['pdf']}]});if(!p.length)return;inputs={manifest:m[0],pdf:p[0]};$('merge-history').value='';$('merge-source').textContent=m[0];invalidate();await showPreview();});
 const showPreview=async()=>{const v=++revision;$('merge-apply').disabled=true;$('merge-error').textContent='';const args={...inputs,text:[...selected].join('')+$('merge-custom').value,reference:$('reference')?.value};try{const result=await context.rpc('merge_preview',args);if(v!==revision||!dialog.open)return;preview={args,result};$('merge-result').innerHTML=`<div class="merge-counts"><div><strong>${result.added_count}</strong><span>新增</span></div><div><strong>${result.overlap_count}</strong><span>重复</span></div><div><strong>${result.total}</strong><span>合并后</span></div><div><strong>${result.approved}</strong><span>已确认样本</span></div></div>${result.missing_reference.length?`<h3>缺少参考字形</h3><div class="coverage" data-user>${result.missing_reference.map(c=>`<span title="U+${c.codePointAt(0).toString(16).toUpperCase()}">${esc(c)} · U+${c.codePointAt(0).toString(16).toUpperCase()}</span>`).join('')}</div>`:''}<div class="merge-characters" data-user>${esc(result.added)}</div>`;$('merge-apply').disabled=!result.text;}catch(e){if(v===revision)$('merge-error').textContent=t(e.message);}};
 $('merge-preview').onclick=showPreview;
 $('merge-apply').onclick=async()=>{if(!preview)return;$('merge-apply').disabled=true;try{await context.rpc('merge_apply',preview.args);dialog.close();await context.refresh(true);}catch(e){$('merge-error').textContent=t(e.message);$('merge-apply').disabled=false;}};
 draw();
}
export function confirmDialog(title,message){return new Promise(resolve=>{const dialog=document.createElement('dialog');dialog.innerHTML=`<h2>${esc(t(title))}</h2><p>${esc(t(message))}</p><div class="actions"><button class="control" id="dialog-cancel">${t('取消')}</button><button class="control primary" id="dialog-confirm">${t('确定')}</button></div>`;document.body.append(dialog);let result=false;dialog.querySelector('#dialog-confirm').onclick=()=>{result=true;dialog.close();};dialog.querySelector('#dialog-cancel').onclick=()=>dialog.close();dialog.onclose=()=>{dialog.remove();resolve(result);};dialog.showModal();});}

export function chooseSampleMode(){return new Promise(resolve=>{
 const dialog=document.createElement('dialog');dialog.innerHTML=`<h2>${t('工程模式')}</h2><label>${t('工程模式')}<select id="new-sample-mode"><option value="single">${t('单字形')}</option><option value="variants">${t('五样本变体')}</option></select></label><div class="actions"><button class="control" id="mode-cancel">${t('取消')}</button><button class="control primary" id="mode-create">${t('新建')}</button></div>`;
 let mode=null;dialog.querySelector('#mode-create').onclick=()=>{mode=dialog.querySelector('select').value;dialog.close();};dialog.querySelector('#mode-cancel').onclick=()=>dialog.close();dialog.onclose=()=>{dialog.remove();resolve(mode);};document.body.append(dialog);dialog.showModal();
});}
