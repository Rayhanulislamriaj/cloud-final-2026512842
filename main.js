const { app, BrowserWindow } = require('electron');
const { spawn } = require('child_process');
const http = require('http');
const path = require('path');

let flaskProcess;
let mainWindow;

function startFlask() {
  const isPackaged = app.isPackaged;

  const executable = isPackaged
    ? path.join(process.resourcesPath, 'backend', 'AzureIoTBackend')
    : '/Users/riaj/jupyter-env/bin/python';

  const args = isPackaged ? [] : ['app.py'];

  flaskProcess = spawn(executable, args, {
    cwd: isPackaged ? process.resourcesPath : __dirname,
    env: process.env,
    stdio: 'inherit'
  });

  flaskProcess.on('error', (error) => {
    console.error('Backend startup failed:', error);
  });

  flaskProcess.on('exit', (code) => {
    console.log('Backend exited with code:', code);
  });
}

function waitForServer(attempts = 30) {
  return new Promise((resolve, reject) => {
    const check = () => {
      const req = http.get('http://127.0.0.1:5000', (res) => {
        res.resume();
        resolve();
      });

      req.on('error', () => {
        if (attempts <= 0) {
          reject(new Error('Dashboard server did not start.'));
          return;
        }

        attempts -= 1;
        setTimeout(check, 1000);
      });

      req.setTimeout(1000, () => req.destroy());
    };

    check();
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 950,
    minWidth: 1000,
    minHeight: 700,
    title: 'Azure IoT Dashboard',
    webPreferences: {
      contextIsolation: true,
      nodeIntegration: false
    }
  });

  mainWindow.loadURL('http://127.0.0.1:5000');
}

app.whenReady().then(async () => {
  startFlask();

  try {
    await waitForServer();
    createWindow();
  } catch (error) {
    console.error(error);
    app.quit();
  }
});

app.on('before-quit', () => {
  if (flaskProcess) {
    flaskProcess.kill();
  }
});
