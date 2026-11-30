module.exports=async({window,rpc,output})=>{
 const fs=require('node:fs'),path=require('node:path');fs.mkdirSync(output,{recursive:true});
 const checks=[];const run=code=>window.webContents.executeJavaScript(`(async()=>{${code}})()`);
 const delay=ms=>new Promise(r=>setTimeout(r,ms));
 const wait=async code=>{for(let i=0;i<100;i++){if(await run(`return !!(${code})`))return;await delay(100);}throw Error('Visual timeout '+code);};
 const check=async(name,code)=>{if(!await run(`return !!(${code})`))throw Error(name);checks.push(name);};
 const shot=async name=>fs.writeFileSync(path.join(output,name+'.png'),(await window.webContents.capturePage()).resize({width:Math.min(window.getBounds().width,1400)}).toPNG());
 const page=async n=>{await run(`document.querySelector('[data-page="${n}"]').click()`);await delay(450);};
 await run(`document.querySelector('#settings-open').click();document.querySelector('#language').value='zh-CN';document.querySelector('#language').dispatchEvent(new Event('change'));document.querySelector('#settings-back').click();`);
 window.setSize(1180,820);
 await page(0);await wait(`document.querySelector("#preview-scope")?.nextElementSibling?.classList.contains("select-trigger")`);await check("template generation button aligns with selector",`Math.abs(document.querySelector("#generate").getBoundingClientRect().bottom-document.querySelector("#preview-scope").nextElementSibling.getBoundingClientRect().bottom)<1`);await shot("template-alignment");
 await page(3);await run(`const s=document.querySelector('#search');s.value='';s.dispatchEvent(new Event('input'));const f=document.querySelector('#review-filter');f.value='all';f.dispatchEvent(new Event('change'));`);await wait(`document.querySelector('#edit-1')`);
 for(const n of [1,2]){
  await run(`document.querySelector('#edit-${n}').click()`);await wait(`document.querySelector('#editor').open`);
  await run(`const c=document.querySelector('#edit-canvas').getContext('2d');c.fillStyle='#000';c.fillRect(${80+n*35},80,25,300);c.fillRect(100,280,230,20);document.querySelector('#save-edit').click()`);await wait(`!document.querySelector('#editor').open`);await delay(300);
 }
 await wait(`document.querySelector('.sample-actions .select-trigger')`);
 await check('sample operations use compact grid',`getComputedStyle(document.querySelector('.sample-actions')).display==='grid' && document.querySelector('.sample-actions .select-trigger')`);
 const before=await run(`const cp=document.querySelector('#samples h2').textContent.codePointAt(0);const s=(await window.myfonts.rpc('state')).project.samples;return {key:cp+':1',file:s[cp+':2'].at(-1).file};`);
 await run(`document.querySelector('#swap-1').nextElementSibling.scrollIntoView({block:'center'});document.querySelector('#swap-1').nextElementSibling.click()`);await delay(150);
 await check('themed sample selector opens above cards',`document.querySelector('.select-menu:popover-open [role=option]')`);await shot('sample-swap-menu');
 await run(`document.querySelector('.select-menu:popover-open [role=option]:nth-child(2)').click()`);await delay(350);
 await check('sample exchange updates real slots',`(await window.myfonts.rpc('state')).project.samples[${JSON.stringify(before.key)}].at(-1).file===${JSON.stringify(before.file)}`);
 for(const theme of ['light','dark','black']){
  await run(`document.body.dataset.theme='${theme}'`);
  for(const narrow of [false,true]){
   window.setSize(narrow?560:1180,narrow?780:820);await delay(250);
   for(const n of [2,3,4,6]){
    await page(n);
    if(n===3)await run(`document.querySelector('#samples').scrollIntoView({block:'start'})`);
    if(n===4)await run(`const h=document.querySelector('#job-history');if(h)h.open=true`);
    await check(`${theme} ${narrow?'narrow':'wide'} page ${n} fits`, `document.documentElement.scrollWidth<=innerWidth && document.querySelector('#main').scrollWidth<=document.querySelector('#main').clientWidth`);
    await check(`${theme} page ${n} surfaces have no borders`,`[...document.querySelectorAll('.card,.sample,.control,input:not([type=checkbox]),.select-trigger')].filter(e=>e.getBoundingClientRect().width).every(e=>parseFloat(getComputedStyle(e).borderTopWidth)===0)`);
    await shot(`${theme}-${narrow?'narrow':'wide'}-page-${n}`);
   }
  }
 }
 await page(4);
 await check('all export checkboxes have aligned labels',`[...document.querySelectorAll('.check-option')].length===5 && [...document.querySelectorAll('.check-option')].every(e=>getComputedStyle(e).alignItems==='center')`);
 await page(2);await check('auto approval inside scan controls',`document.querySelector('#scan-template').closest('.card')===document.querySelector('#import-auto-confirm').closest('.card')`);
 await check('times display minutes only',`[...document.querySelectorAll('.job-row time')].every(e=>!/\d{1,2}:\d{2}:\d{2}/.test(e.textContent))`);
 await check('job time under task name',`[...document.querySelectorAll('.job-row')].every(e=>{const name=e.querySelector('.job-name').getBoundingClientRect(),time=e.querySelector('time').getBoundingClientRect();return Math.abs(name.x-time.x)<1&&time.y>=name.bottom;})`);
 await check('window controls share SVG dimensions',`[...document.querySelectorAll('.window-controls svg')].length===3 && [...document.querySelectorAll('.window-controls svg')].every(e=>e.getAttribute('viewBox')==='0 0 20 20')`);
 await page(6);await run(`document.querySelector('#version-select').nextElementSibling.click()`);await delay(100);await shot('version-selector');
 await run(`const menu=document.querySelector('.select-menu:popover-open');menu.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));`);
 await check('selector Escape restores focus',`document.activeElement===document.querySelector('#version-select').nextElementSibling`);
 window.setSize(1180,820);await run(`document.body.dataset.theme='dark'`);
 fs.writeFileSync(path.join(output,'visual-results.json'),JSON.stringify({checks,dpr:await run('return devicePixelRatio')},null,2));return checks;
};
