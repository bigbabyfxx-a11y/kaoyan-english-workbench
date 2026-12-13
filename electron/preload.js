const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('workbenchEnv', {
  platform: process.platform,
  version: '0.1.0'
});
