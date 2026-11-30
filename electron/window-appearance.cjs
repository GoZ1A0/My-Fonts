// Regression coverage for the actual Electron renderer, including its corner pixels.
module.exports = async ({window, output}) => {
  const fs = require('node:fs'), path = require('node:path');
  fs.mkdirSync(output, {recursive:true});
  const run = code => window.webContents.executeJavaScript(`(async()=>{${code}})()`);
  const pause = () => new Promise(resolve => setTimeout(resolve, 350));
  const bounds = window.getBounds();
  const originalTheme = await run('return document.body.dataset.theme;');
  const results = [];
  window.show();
  try {
    for (const theme of ['light','dark','black']) {
      await run(`document.body.dataset.theme=${JSON.stringify(theme)};`);
      for (const mode of ['normal','narrow','maximized']) {
        window.unmaximize();
        if (mode === 'maximized') window.maximize();
        else window.setSize(mode === 'narrow' ? 560 : 1180, mode === 'narrow' ? 780 : 820);
        await pause();
        const viewport = await run(`const b=document.body.getBoundingClientRect();return {width:innerWidth,height:innerHeight,dpr:devicePixelRatio,radius:getComputedStyle(document.body).borderTopLeftRadius,body:{x:b.x,y:b.y,width:b.width,height:b.height},maximized:document.body.classList.contains('maximized'),overflow:document.documentElement.scrollWidth>innerWidth};`);
        const image = (await window.webContents.capturePage()).resize({width:viewport.width,height:viewport.height});
        fs.writeFileSync(path.join(output, `${theme}-${mode}.png`), image.toPNG());
        const bitmap = image.toBitmap(), w=viewport.width, h=viewport.height;
        const pixel = (x,y) => [...bitmap.subarray((y*w+x)*4,(y*w+x)*4+4)];
        const corners = [[2,2,32,2],[w-3,2,w-33,2],[2,h-3,32,h-3],[w-3,h-3,w-33,h-3]].map(([x,y,rx,ry])=>({position:[x,y],actual:pixel(x,y),expected:pixel(rx,ry),pass:pixel(x,y).every((value,i)=>Math.abs(value-pixel(rx,ry)[i])<=1)}));
        const fillsWindow=viewport.body.x===0 && viewport.body.y===0 && viewport.body.width===w && viewport.body.height===h;
        results.push({theme,mode,...viewport,corners,pass:corners.every(c=>c.pass)&&fillsWindow&&!viewport.overflow&&viewport.maximized===(mode==='maximized')});
      }
    }
  } finally {
    window.unmaximize();window.setBounds(bounds);
    await run(`document.body.dataset.theme=${JSON.stringify(originalTheme)};`);
    await pause();
  }
  const passed=results.filter(r=>r.pass).length;
  const summary=`${passed===results.length?'PASS':'FAIL'}: window corners; ${passed}/${results.length} theme/size states; ${results.flatMap(r=>r.corners).filter(c=>c.pass).length}/36 corner pixels; DPI=${results[0].dpr}`;
  fs.writeFileSync(path.join(output,'corners-results.json'),JSON.stringify({summary,results},null,2));
  console.log(summary);
  if (passed!==results.length) throw new Error(summary);
  return results.map(r=>`window corners ${r.theme} ${r.mode}`);
};
