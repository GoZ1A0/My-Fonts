const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('myfonts', {
  windowControl:action=>ipcRenderer.invoke('window-control',action),
  onWindowState:callback=>ipcRenderer.on('window-state',(_,state)=>callback(state)),
  recent:(action,folder)=>ipcRenderer.invoke('recent',action,folder),
  rpc:(op,args)=>ipcRenderer.invoke('rpc',op,args),
  dialog:options=>ipcRenderer.invoke('dialog',options),
  open:path=>ipcRenderer.invoke('open',path),
  printPreview:args=>ipcRenderer.invoke('print-preview',args)
});
