import {t} from './i18n.js';

export function windowIcon(kind){
 const paths={minimize:'M5 10h10',maximize:'M5 5h10v10H5z',restore:'M7 5V3h10v10h-2 M3 7h10v10H3z',close:'M5 5l10 10 M15 5L5 15'};
 return `<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="${paths[kind]}"/></svg>`;
}

// Native selects retain the value/change contract; a themed popover supplies the UI.
export function setupControls(){
 const enhanced=new Map();let active=null;
 const close=()=>{if(active){active.menu.hidePopover();active.trigger.setAttribute('aria-expanded','false');active=null;}};
 const sync=()=>{
  for(const [select,item] of enhanced){
   if(!select.isConnected){item.menu.remove();enhanced.delete(select);continue;}
   const text=select.selectedOptions[0]?.textContent||'';
   if(item.caption.textContent!==text)item.caption.textContent=text;
   item.trigger.title=text;item.trigger.disabled=select.disabled;
  }
  document.querySelectorAll('input[type=range]').forEach(el=>el.style.setProperty('--range-fill',`${100*(Number(el.value)-Number(el.min||0))/(Number(el.max||100)-Number(el.min||0))}%`));
 };
 const enhance=()=>{
  document.querySelectorAll('select:not([data-enhanced])').forEach(select=>{
   select.dataset.enhanced='true';select.tabIndex=-1;select.setAttribute('aria-hidden','true');
   const wrap=document.createElement('span');wrap.className='select-wrap';select.before(wrap);wrap.append(select);
   const trigger=document.createElement('button');trigger.type='button';trigger.className='select-trigger';trigger.setAttribute('aria-haspopup','listbox');trigger.setAttribute('aria-expanded','false');
   trigger.setAttribute('aria-label',select.getAttribute('aria-label')||select.closest('label')?.firstChild?.textContent?.trim()||t('选择版本'));
   trigger.innerHTML='<span data-user></span><svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 8 5 5 5-5"/></svg>';wrap.append(trigger);
   const menu=document.createElement('div');menu.className='select-menu';menu.popover='auto';menu.setAttribute('role','listbox');document.body.append(menu);
   const item={trigger,menu,caption:trigger.firstElementChild};enhanced.set(select,item);
   const open=()=>{
    close();menu.replaceChildren();
    for(const option of select.options){const button=document.createElement('button');button.type='button';button.dataset.user='';button.textContent=option.textContent;button.setAttribute('role','option');button.setAttribute('aria-selected',String(option.selected));button.disabled=option.disabled;button.onclick=()=>{select.value=option.value;select.dispatchEvent(new Event('input',{bubbles:true}));select.dispatchEvent(new Event('change',{bubbles:true}));close();sync();trigger.focus();};menu.append(button);}
    trigger.scrollIntoView({block:"nearest"});const rect=trigger.getBoundingClientRect();menu.style.width=`${Math.max(rect.width,180)}px`;menu.style.left=`${Math.max(8,Math.min(rect.left,innerWidth-Math.max(rect.width,180)-8))}px`;menu.style.top=`${Math.min(rect.bottom+6,innerHeight-200)}px`;menu.style.maxHeight=`${Math.max(160,innerHeight-rect.bottom-16)}px`;
    menu.showPopover();active=item;trigger.setAttribute('aria-expanded','true');(menu.querySelector('[aria-selected=true]')||menu.firstElementChild)?.focus();
   };
   trigger.onclick=()=>active===item?close():open();
   trigger.onkeydown=e=>{if(['ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();open();}};
   menu.onkeydown=e=>{const items=[...menu.querySelectorAll('button:not(:disabled)')];let i=items.indexOf(document.activeElement);if(['ArrowDown','ArrowUp','Home','End'].includes(e.key)){e.preventDefault();i=e.key==='Home'?0:e.key==='End'?items.length-1:(i+(e.key==='ArrowDown'?1:-1)+items.length)%items.length;items[i]?.focus();}if(e.key==='Escape'){e.preventDefault();close();trigger.focus();}if(e.key==='Tab')close();};
   menu.addEventListener('toggle',e=>{if(e.newState==='closed'){trigger.setAttribute('aria-expanded','false');if(active===item)active=null;}});
  });sync();
 };
 let scheduled=false;new MutationObserver(()=>{if(!scheduled){scheduled=true;requestAnimationFrame(()=>{scheduled=false;enhance();});}}).observe(document.body,{childList:true,subtree:true});
 document.addEventListener('input',sync);document.addEventListener('change',sync);window.addEventListener('resize',close);setInterval(sync,300);enhance();
}
