module.exports = async ({window, rpc, folder, output}) => {
  const fs = require('node:fs'), path = require('node:path');
  fs.mkdirSync(output,{recursive:true});window.show();
  const checks=[],pixels=[];
  const pause=(ms=250)=>new Promise(r=>setTimeout(r,ms));
  const run=code=>window.webContents.executeJavaScript(`(async()=>{${code}})()`);
  async function check(name,expression){if(!await run(`return !!(${expression})`))throw Error(name);checks.push(name);}
  async function wait(expression){for(let i=0;i<200;i++){if(await run(`return !!(${expression})`))return;await pause(100);}throw Error('Timeout '+expression);}
  async function shot(name){await pause();const size=await run('return {width:innerWidth,height:innerHeight}');const image=(await window.webContents.capturePage()).resize(size);fs.writeFileSync(path.join(output,name+'.png'),image.toPNG());return image;}
  await wait('document.querySelector("#welcome-create")');
  await check('idle caption removed and footer collapsed',`document.querySelector('#status').textContent===''&&getComputedStyle(document.querySelector('footer')).display==='none'`);
  await wait(`[...document.querySelectorAll('.home .wordmark img')].every(i=>i.complete&&i.naturalWidth>0)`);
  await shot('home-light');
  await check('custom scroll arrows removed',`getComputedStyle(document.querySelector('#main'),'::-webkit-scrollbar-button').display==='none'`);
  await rpc('create',{path:folder,sample_mode:'single'});await rpc('scope',{text:'永回−',mode:'replace'});
  await run(`window.dispatchEvent(new Event('myfonts-project-opened'))`);
  await wait(`document.querySelector('#paper-image')?.getAttribute('src')`);
  for(const language of ['zh-CN','en']){
    await run(`document.querySelector('#settings-open').click();const l=document.querySelector('#language');l.value='${language}';l.dispatchEvent(new Event('change'));document.querySelector('#settings-back').click()`);
    for(const theme of ['light','dark','black']){
      await run(`document.body.dataset.theme='${theme}';document.querySelector('#status').textContent=''`);
      for(const mode of ['normal','narrow','maximized']){
        window.unmaximize();if(mode==='maximized')window.maximize();else window.setSize(mode==='narrow'?560:1180,820);await pause(350);
        await check(`${language} ${theme} ${mode} one rounded workspace`,`(()=>{const w=document.querySelector('.workspace'),b=w.getBoundingClientRect(),s=getComputedStyle(w);return b.x===8&&b.y===64&&Math.abs(b.bottom-(innerHeight-8))<1&&['borderTopLeftRadius','borderTopRightRadius','borderBottomLeftRadius','borderBottomRightRadius'].every(k=>s[k]==='24px')&&s.overflow==='hidden'&&document.querySelector('#main').closest('.workspace')===w&&document.documentElement.scrollWidth===innerWidth})()`);
        await check(`${language} ${theme} ${mode} correct wordmark`,`(()=>{const imgs=[...document.querySelectorAll('#brand-open img')],v=imgs.filter(i=>getComputedStyle(i).display!=='none');return v.length===1&&v[0].complete&&v[0].naturalWidth>0&&v[0].getAttribute('src').includes('${theme==='light'?'wordmark-dark':'wordmark-white'}')})()`);
        await check(`${language} ${theme} ${mode} navigation stays in block`,`(()=>{const w=document.querySelector('.workspace').getBoundingClientRect(),n=document.querySelector('nav').getBoundingClientRect();return n.left>=w.left&&n.right<=w.right&&n.bottom<=w.bottom})()`);
        if(mode==='normal'){await run(`document.querySelector('#main').scrollTop=document.querySelector('#main').scrollHeight/2`);await shot(`scroll-middle-${language}-${theme}`);await run(`document.querySelector('#main').scrollTop=document.querySelector('#main').scrollHeight`);await shot(`scroll-bottom-${language}-${theme}`);await run(`document.querySelector('#main').scrollTop=0`);}
        const image=await shot(`workspace-${language}-${theme}-${mode}`);
        const g=await run(`const b=document.querySelector('.workspace').getBoundingClientRect();return {x:b.x,y:b.y,width:innerWidth}`),bitmap=image.toBitmap();
        const pixel=(x,y)=>[...bitmap.subarray((y*g.width+x)*4,(y*g.width+x)*4+3)],outer=pixel(g.x,g.y),inner=pixel(g.x+35,g.y+1);
        if(!outer.some((v,i)=>Math.abs(v-inner[i])>3))throw Error('Workspace top corner lacks a visible curve: '+theme+' '+mode);
        pixels.push({language,theme,mode,outer,inner});
      }
      window.unmaximize();window.setSize(1180,820);await pause(350);
      await run(`document.querySelector('#brand-open').click()`);
      await check(`${language} ${theme} popup remains a menu`,`document.querySelector('#project-panel').matches(':popover-open')&&!document.querySelector('.app').inert`);
      await shot(`menu-${language}-${theme}`);
      await run(`document.querySelector('#settings-open').click()`);
      await wait(`[...document.querySelectorAll('.about-brand img')].every(i=>i.complete&&i.naturalWidth>0)`);
      await pause();
      await check(`${language} ${theme} about logo and inset settings`,`(()=>{const p=document.querySelector('#settings-panel').getBoundingClientRect(),w=document.querySelector('.workspace').getBoundingClientRect();return p.left===w.left+6&&p.top===w.top+18&&p.right===w.right-6&&p.bottom===w.bottom-18&&!!document.querySelector('.about-brand .wordmark')})()`);
      await shot(`settings-${language}-${theme}`);
      await run(`document.querySelector('#settings-back').click()`);
    }
  }
  await run(`document.querySelector('#close-project').click()`);await wait(`document.querySelector('#welcome-create')`);
  await run(`document.body.dataset.theme='light'`);await shot('home-final');
  fs.writeFileSync(path.join(output,'shell-results.json'),JSON.stringify({checks,pixels},null,2));
  console.log(`PASS: ${checks.length} shell checks; ${pixels.length} actual rounded-corner screenshots; wordmarks and popup preserved`);
};
