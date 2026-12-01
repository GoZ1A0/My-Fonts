module.exports = async ({window, rpc, folder, output}) => {
  const fs = require('node:fs');
  const path = require('node:path');
  fs.mkdirSync(output, {recursive: true});
  window.show();
  const checks = [];
  const run = code => window.webContents.executeJavaScript(`(async()=>{${code}})()`);
  const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
  async function wait(expression) {
    for (let attempt = 0; attempt < 200; attempt++) {
      if (await run(`return !!(${expression})`)) return;
      await delay(100);
    }
    throw new Error('Timeout ' + expression);
  }
  async function check(name, expression) {
    if (!await run(`return !!(${expression})`)) throw new Error(name);
    checks.push(name);
  }
  async function shot(name) {
    const picture = await window.webContents.capturePage();
    fs.writeFileSync(path.join(output, name + '.png'), picture.resize({width:window.getBounds().width}).toPNG());
  }
  await wait(`document.querySelector('#welcome-create')`);
  await rpc('create', {path:folder, sample_mode:'single'});
  await rpc('scope', {text:'回.−永',mode:'replace'});
  await run(`window.dispatchEvent(new Event('myfonts-project-opened'))`);
  await wait(`document.querySelector('#paper-image')?.getAttribute('src')`);
  await check('single project opened', `(await window.myfonts.rpc('state')).project.sample_mode==='single'`);
  await run(`document.querySelector('#brand-open').click()`);
  await check('project actions and settings in popup menu',`document.querySelector('#project-panel').matches(':popover-open') && !document.querySelector('header #create') && !document.querySelector('.app').inert && document.querySelector('#project-panel #settings-open') && document.querySelector('#project-panel').getBoundingClientRect().height<300`);
  await delay(240);
  await shot('project-menu');
  await run(`document.querySelector('#project-panel').dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))`);
  await check('popup Escape returns to workspace',`document.querySelector('#project-panel').hidden&&!document.querySelector('.app').inert`);
  await run(`document.querySelector('#brand-open').click();document.querySelector('#brand-open').click()`);
  await check('brand toggles popup closed',`document.querySelector('#project-panel').hidden`);
  await run(`document.querySelector('#brand-open').click();document.querySelector('#main').dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))`);
  await check('outside pointer closes popup',`document.querySelector('#project-panel').hidden`);
  await run(`document.querySelector('#brand-open').click();document.querySelector('#settings-open').click()`);
  await check('settings opens from popup',`!document.querySelector('#settings-panel').hidden&&document.querySelector('#project-panel').hidden`);
  await run(`document.querySelector('#settings-back').click()`);

  await shot('single-template');
  await run(`document.querySelector('[data-page="3"]').click()`);
  await wait(`document.querySelector('#review-summary')`);
  await run(`const filter=document.querySelector('#review-filter');filter.value='all';filter.dispatchEvent(new Event('change'));`);
  await wait(`document.querySelector('#edit-1')`);
  await check('one slot per character', `document.querySelectorAll('.sample').length===1`);
  await run(`document.querySelector('#edit-1').click()`);
  await wait(`document.querySelector('#editor').open`);
  await run(`const context=document.querySelector('#edit-canvas').getContext('2d');context.fillStyle='#000';context.fillRect(120,120,30,280);context.fillRect(120,350,230,30);document.querySelector('#save-edit').click()`);
  await wait(`!document.querySelector('#editor').open`);
  await wait(`document.querySelector('#confirm-1')`);
  await run(`document.querySelector('#confirm-1').click()`);
  await wait(`document.querySelector('#review-summary').textContent.includes('1/4')`);
  await wait(`document.querySelector('#standard-glyph').naturalWidth===128`);
  await shot('single-review');
  await run(`document.querySelector('[data-page="4"]').click()`);
  await wait(`document.querySelector('#static')`);
  await check('single mode disables five static variants', `document.querySelector('#static').disabled&&!document.querySelector('#static').checked`);
  await run(`document.querySelector('#subset').checked=true;document.querySelector('#family').value='InstalledSingle';document.querySelector('#build').click()`);
  await wait(`(await window.myfonts.rpc('state')).project.fonts.length===1`);
  await wait(`(await window.myfonts.rpc('state')).project.jobs.at(-1).status==='complete'`);
  await run(`document.querySelector('[data-page="5"]').click()`);
  await wait(`document.fonts.size>0`);
  await check('single font loads for rendering',`[...document.fonts].some(f=>f.family==='MyFontsPreview'&&f.status==='loaded')`);
  await shot('single-font-preview');
  await run(`document.querySelector('[data-page="3"]').click()`);
  await wait(`document.querySelector('#ai-plan')`);
  await run(`document.querySelector('#ai-plan').click()`);
  await wait(`document.querySelector('#ai-plan-result').textContent.includes('已确认参考 0')`);
  await shot('ai-workspace');
  await check('AI integrated; versions last',`document.querySelectorAll('nav [data-page]').length===7&&document.querySelector('nav [data-page="6"]').textContent.includes('版本')`);
  await run(`document.querySelector('#ai-threshold').value='150';document.querySelector('#ai-clean').click()`);
  await wait(`(await window.myfonts.rpc('state')).project.jobs.at(-1).status==='complete'&&document.querySelector('[id^="candidate-"]')`);
  await run(`document.querySelector('[id^="candidate-"]').click()`);
  await wait(`document.querySelector('#candidate-image')?.naturalWidth>0`);
  await delay(240);
  await shot('cleanup-comparison');
  await run(`document.querySelector('#candidate-use').click()`);
  await wait(`!document.querySelector('#candidate-use')`);
  await check('cleanup remains pending until user approval',`!(await window.myfonts.rpc('state')).project.samples[Object.keys((await window.myfonts.rpc('state')).project.samples)[0]].at(-1).approved`);
  await run(`document.querySelector('#confirm-1').click()`);
  await wait(`(await window.myfonts.rpc('state')).project.samples[Object.keys((await window.myfonts.rpc('state')).project.samples)[0]].at(-1).approved`);
  await run(`document.querySelector('#undo-1').click()`);
  await wait(`(await window.myfonts.rpc('state')).project.samples[Object.keys((await window.myfonts.rpc('state')).project.samples)[0]].at(-1).source==='editor'`);
  checks.push('cleanup comparison, user adoption and undo');

  if(process.env.MYFONTS_SHARED_CLIENT){
    const spawn=require('node:child_process').spawn;
    await new Promise((resolve,reject)=>{const child=spawn('node',[process.env.MYFONTS_SHARED_CLIENT],{windowsHide:true,env:{...process.env,MYFONTS_TEST_ENGINE:path.join(process.resourcesPath,'engine','MyFontsEngine.exe')},stdio:['ignore','pipe','pipe']});let messages='';child.stdout.on('data',chunk=>messages+=chunk);child.stderr.on('data',chunk=>messages+=chunk);child.on('error',reject);child.on('exit',code=>{fs.writeFileSync(path.join(output,'shared-client.txt'),messages);code===0?resolve():reject(Error(messages));});});
    await wait(`document.querySelector('#ai-plan-result')&&!document.querySelector('#ai-plan-result').textContent.includes('−')`);
    checks.push('desktop reflects shared MCP plan from two clients');
  }

  if(process.env.MYFONTS_REVIEW_PROJECT){
    await rpc('close');await rpc('open',{path:process.env.MYFONTS_REVIEW_PROJECT});
    await run(`window.dispatchEvent(new Event('myfonts-project-opened'))`);
    await delay(300);
    await run(`document.querySelector('[data-page="3"]').click();document.querySelector('#ai-review').click()`);
    await wait(`document.querySelector('#result-count')?.textContent==='100 字'`);
    await check('AI review entry shows 100 pending candidates',`document.querySelector('#review-filter').value==='ai_pending'&&(await window.myfonts.rpc('state')).project.target.count===115`);
    await shot('real-ai-review');
  }
  await run(`document.querySelector('#brand-open').click();document.querySelector('#close-project').click()`);
  await wait(`document.querySelector('.recent-open')`);
  for (const language of ['zh-CN','en']) {
    await run(`document.querySelector('#settings-open').click();document.querySelector('#language').value='${language}';document.querySelector('#language').dispatchEvent(new Event('change'));document.querySelector('#settings-back').click()`);
    for (const theme of ['light','dark','black']) {
      await run(`document.body.dataset.theme='${theme}'`);
      for (const width of [1180,560]) {
        window.setSize(width,820);
        await delay(300);
        await check(`${language} ${theme} ${width} heading gap`, `document.querySelector('.recent-row').getBoundingClientRect().top-document.querySelector('.home-heading').getBoundingClientRect().bottom>=12`);
        await check(`${language} ${theme} ${width} rounded focus`, `parseFloat(getComputedStyle(document.querySelector('.recent-open')).borderRadius)>=12 && parseFloat(getComputedStyle(document.querySelector('.recent-open')).paddingLeft)>=12`);
        await check(`${language} ${theme} ${width} no overflow`, `document.documentElement.scrollWidth<=innerWidth`);
        await check(`${language} ${theme} ${width} recent actions align`, `(()=>{const info=document.querySelector('.recent-open').getBoundingClientRect();const actions=document.querySelector('.recent-row>.actions').getBoundingClientRect();return innerWidth>740?Math.abs((info.y+info.height/2)-(actions.y+actions.height/2))<1:Math.abs(info.right-actions.right)<1;})()`);
        const rectangle = await run(`const b=document.querySelector('.recent-open').getBoundingClientRect();return {x:b.x+30,y:b.y+25}`);
        window.webContents.sendInputEvent({type:'mouseMove',x:Math.round(rectangle.x),y:Math.round(rectangle.y)});
        await delay(100);
        await shot(`home-hover-${language}-${theme}-${width}`);
        await run(`document.querySelector('.recent-open').focus()`);
        window.webContents.sendInputEvent({type:'keyDown',keyCode:'Tab'});
        window.webContents.sendInputEvent({type:'keyUp',keyCode:'Tab'});
        await delay(100);
        await check(`${language} ${theme} ${width} separate actions focus`, `document.activeElement.id.startsWith('copy-recent-')`);
      }
    }
  }
  fs.writeFileSync(path.join(output,'fewshot-ui-results.json'),JSON.stringify({checks},null,2));
};
