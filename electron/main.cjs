const {app, BrowserWindow, ipcMain, dialog, shell, Menu, nativeTheme} = require('electron');
const {spawn} = require('node:child_process');
const path = require('node:path');
const readline = require('node:readline');
if (!process.env.MYFONTS_PROFILE) {
  const fs=require('node:fs'), previous=path.join(app.getPath('appData'),'myfonts'), current=path.join(app.getPath('appData'),'myfonts-v1.5');
  fs.mkdirSync(current,{recursive:true});
  for(const file of ['recent-projects.json','ai-settings.json'])if(fs.existsSync(path.join(previous,file))&&!fs.existsSync(path.join(current,file)))fs.copyFileSync(path.join(previous,file),path.join(current,file));
  app.setPath('userData',current);
}
if (process.env.MYFONTS_PROFILE) {
  require('node:fs').mkdirSync(process.env.MYFONTS_PROFILE,{recursive:true});
  app.setPath('userData',process.env.MYFONTS_PROFILE);
  app.setPath('crashDumps',path.join(process.env.MYFONTS_PROFILE,'crashes'));
}
if (!app.requestSingleInstanceLock()) app.exit(0);
let child, window, sequence = 0;
app.on('second-instance',()=>{if(window){window.show();window.focus();}});
const pending = new Map();
const base = app.isPackaged ? process.resourcesPath : path.join(__dirname, '..');
async function rpc(op, args = {}) {
  const endpoint = JSON.parse(require('node:fs').readFileSync(path.join(app.getPath('userData'),'engine-endpoint.json'),'utf8'));
  const response = await fetch(`http://127.0.0.1:${endpoint.port}/rpc`, {
    method:'POST', headers:{Authorization:'Bearer '+endpoint.token,'Content-Type':'application/json'},
    body:JSON.stringify({op,args})
  });
  const result = await response.json();
  if(result.error) throw new Error(result.error);
  return result.result;
}
const fs = require('node:fs');
function historyPath(){return path.join(app.getPath('userData'),'recent-projects.json');}
function readRecent(){try{return JSON.parse(fs.readFileSync(historyPath(),'utf8'));}catch{return [];}}
function writeRecent(items){fs.mkdirSync(app.getPath('userData'),{recursive:true});const temp=historyPath()+'.tmp';fs.writeFileSync(temp,JSON.stringify(items,null,2));fs.renameSync(temp,historyPath());}
function rememberProject(folder,name){const resolved=path.resolve(folder);writeRecent([{path:resolved,name:name||path.basename(resolved),opened:Date.now()},...readRecent().filter(r=>r.path.toLowerCase()!==resolved.toLowerCase())].slice(0,40));}
async function projectRpc(op,args={}){
  const result=await rpc(op,args);
  if(['open','create','restore'].includes(op))rememberProject(args.path,result.name);
  return result;
}

app.whenReady().then(async () => {
  app.setAppUserModelId('MyFonts');
  Menu.setApplicationMenu(null);
  const engine = app.isPackaged ? path.join(base, 'engine', 'MyFontsEngine.exe') : path.join(base,'dist','MyFontsEngine','MyFontsEngine.exe');
  try { await rpc('state'); }
  catch {
    child = spawn(engine, ['--broker'], {windowsHide:true, detached:true, stdio:'ignore',env:{...process.env,MYFONTS_PROFILE:app.getPath('userData'),PYTHONUTF8:'1'}});
    child.on('error',error=>dialog.showErrorBox('MyFonts',error.message));child.unref();
    let ready=false;
    for(let i=0;i<200;i++) {try {await rpc('state');ready=true;break;} catch {await new Promise(r=>setTimeout(r,100));}}
    if(!ready) throw new Error('工程引擎启动超时。');
  }
  ipcMain.handle('rpc', (_, op, args) => projectRpc(op,args));
  ipcMain.handle('recent', (_, action, folder) => {
    if(action==='remove')writeRecent(readRecent().filter(r=>r.path.toLowerCase()!==path.resolve(folder).toLowerCase()));
    if(action==='copy')require('electron').clipboard.writeText(path.resolve(folder));
    return readRecent().map(r=>({...r,available:fs.existsSync(path.join(r.path,'project.sqlite'))||fs.existsSync(path.join(r.path,'project.myfonts.json'))}));
  });
  ipcMain.handle('dialog', async (_, options) => {
    if (options.save) return (await dialog.showSaveDialog(window, options)).filePath;
    const result = await dialog.showOpenDialog(window, options);
    return result.canceled ? [] : result.filePaths;
  });
  ipcMain.handle('open', async (_, relative) => {
    const state = await rpc('state');
    const file = path.resolve(state.root, relative);
    if (!file.startsWith(path.resolve(state.root) + path.sep)) throw new Error('路径超出项目目录');
    if (!['.pdf','.json','.txt'].includes(path.extname(file).toLowerCase())) throw new Error('请从导出目录打开字体。');
    return shell.openPath(file);
  });
  ipcMain.handle('print-preview', async (_, data) => {
    const preview = new BrowserWindow({show:false,webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false}});
    try {
      await preview.loadFile(path.join(base,'ui','preview.html'));
      await preview.webContents.executeJavaScript(`(async()=>{
        const data=${JSON.stringify(data)};
        const font=await new FontFace('MyFontsPreview','url('+data.font+')').load();document.fonts.add(font);
        const area=document.getElementById('preview');area.innerHTML=data.html;area.setAttribute('style',data.style||'');
        await document.fonts.ready;
      })()`);
      const pdf=await preview.webContents.printToPDF({pageSize:'A4',printBackground:true,preferCSSPageSize:true});
      require('node:fs').writeFileSync(data.destination,pdf);
      return true;
    } finally {preview.destroy();}
  });
  window = new BrowserWindow({width:1180,height:820,minWidth:480,minHeight:620,frame:false,roundedCorners:true,title:'MyFonts',show:!process.argv.includes('--smoke-test')&&!process.argv.includes('--acceptance-test'),
    icon:path.join(base,'ui/assets/brand',nativeTheme.shouldUseDarkColors?'app-white.ico':'app.ico'),
    backgroundColor:'#ffffff', webPreferences:{preload:path.join(__dirname,'preload.cjs'),contextIsolation:true,nodeIntegration:false,sandbox:true}});
  nativeTheme.on('updated',()=>{if(!window.isDestroyed())window.setIcon(path.join(base,'ui/assets/brand',nativeTheme.shouldUseDarkColors?'app-white.ico':'app.ico'));});
  ipcMain.handle('window-control', (_, action) => {
    if(action==='minimize') window.minimize();
    if(action==='maximize') window.isMaximized()?window.unmaximize():window.maximize();
    if(action==='close') window.close();
    return {maximized:window.isMaximized()};
  });
  const windowState=()=>window.webContents.send('window-state',{maximized:window.isMaximized()});
  window.on('maximize',windowState); window.on('unmaximize',windowState);
  let closing=false;
  window.on('close', event=>{
    if(closing)return;
    event.preventDefault();
    (async()=>{try {const data=await rpc('state');if(data.project)await rpc('close');closing=true;window.close();}
    catch(error){dialog.showErrorBox('MyFonts',error.message);}})();
  });
  window.webContents.setWindowOpenHandler(() => ({action:'deny'}));
  window.webContents.on('will-navigate', event => event.preventDefault());
  await window.loadFile(path.join(base,'ui','index.html'));
  if (process.argv.includes('--acceptance-test')) {
    const offset=process.argv.indexOf('--acceptance-test');
    try {
      await require(process.argv.includes('--shell-test')?'./shell-acceptance.cjs':process.argv.includes('--fewshot-test')?'./fewshot-acceptance.cjs':'./acceptance.cjs')({window,rpc:projectRpc,folder:process.argv[offset+1],output:process.argv[offset+2]});
      app.quit();
    } catch(error) {
      fs.mkdirSync(process.argv[offset+2],{recursive:true});
      fs.writeFileSync(path.join(process.argv[offset+2],'ui-failure.txt'),error.stack);
      app.exit(1);
    }
    return;
  }
  if (process.argv.includes('--smoke-test')) {
    const results = await window.webContents.executeJavaScript(`(async()=>{await customElements.whenDefined('md-filled-button');return {material:!!customElements.get('md-filled-button'), title:document.title, navigation:document.querySelectorAll('nav button').length}})()`);
    const args=process.argv.indexOf('--smoke-test');
    const folder=process.argv[args+1];
    if(folder){
      await rpc('create',{path:folder});
      await rpc('start',{kind:'template',payload:{text:'永人山水A7。，',paper:'A4',mode:'blank'}});
      for(let tries=0;tries<100;tries++){
        const state=await rpc('state');const job=state.project.jobs.at(-1);
        if(job.status==='failed')throw new Error(job.message);
        if(job.status==='complete')break;
        await new Promise(resolve=>setTimeout(resolve,100));
      }
      await window.webContents.executeJavaScript(`document.getElementById('open').disabled=true`);
      const data=await rpc('state');results.templatePages=data.project.templates[0]?.pages;
      await window.webContents.executeJavaScript(`window.dispatchEvent(new Event('myfonts-project-opened'))`);
      await new Promise(resolve=>setTimeout(resolve,400));
    }
    require('node:fs').writeFileSync(path.join(path.dirname(process.execPath),'smoke-result.json'),JSON.stringify(results));
    const picture=await window.webContents.capturePage();
    require('node:fs').writeFileSync(path.join(path.dirname(process.execPath),'smoke.png'),picture.toPNG());
    window.setSize(560,780);
    await new Promise(resolve=>setTimeout(resolve,200));
    const narrow=await window.webContents.capturePage();
    require('node:fs').writeFileSync(path.join(path.dirname(process.execPath),'smoke-narrow.png'),narrow.toPNG());
    app.quit();
  }
});
app.on('window-all-closed', () => app.quit());
