const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('myfonts', {
  recent:(action,folder)=>ipcRenderer.invoke('recent',action,folder),
  rpc:(op,args)=>ipcRenderer.invoke('rpc',op,args),
  dialog:options=>ipcRenderer.invoke('dialog',options),
  open:path=>ipcRenderer.invoke('open',path),
  printPreview:args=>ipcRenderer.invoke('print-preview',args)
});
