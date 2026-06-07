const { app, BrowserWindow, dialog, Menu } = require('electron');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const BACKEND_DIR = path.join(__dirname, '..', 'backend');
const ASSETS_DIR = path.join(__dirname, '..', 'assets');
const BACKEND_PORT = 7777;
const DEV = process.argv.includes('--dev');

let mainWindow;
let splashWindow;
let backendProcess;
let backendReady = false;

// ── Single instance lock ──
const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
}

// ── App metadata ──
app.name = 'DUIN DAW';
app.setAppUserModelId('com.duin.daw');

// ── Icon path ──
function getIconPath() {
  const svg = path.join(ASSETS_DIR, 'icon.svg');
  if (fs.existsSync(svg)) return svg;
  // Try to generate a PNG
  return undefined;
}

// ── Splash screen ──
function createSplash() {
  splashWindow = new BrowserWindow({
    width: 480,
    height: 360,
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    resizable: false,
    skipTaskbar: true,
    icon: getIconPath(),
    backgroundColor: '#00000000',
    webPreferences: { nodeIntegration: false, contextIsolation: true },
  });

  splashWindow.loadURL(`data:text/html;charset=utf-8,
    <!DOCTYPE html>
    <html>
    <head>
      <style>
        *{margin:0;padding:0;box-sizing:border-box}
        body{
          height:100vh;display:flex;flex-direction:column;align-items:center;
          justify-content:center;background:#08080e;font-family:'Segoe UI',sans-serif;
          color:#d8d8e8;overflow:hidden;user-select:none;
          border-radius:24px;
        }
        .icon{width:80px;height:80px;margin-bottom:24px;position:relative}
        .icon .ring{width:80px;height:80px;border:4px solid #ff3366;border-radius:50%;
          border-top-color:#6633ff;animation:spin 1.5s linear infinite}
        .icon .dot{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);
          width:12px;height:12px;background:linear-gradient(135deg,#ff3366,#6633ff);border-radius:50%}
        @keyframes spin{to{transform:rotate(360deg)}}
        h1{font-weight:800;font-size:28px;background:linear-gradient(135deg,#ff3366,#6633ff);
          -webkit-background-clip:text;-webkit-text-fill-color:transparent;letter-spacing:4px;margin-bottom:8px}
        p{color:#7878a0;font-size:13px;letter-spacing:1px;margin-bottom:24px}
        .bar{width:200px;height:3px;background:#18182a;border-radius:2px;overflow:hidden}
        .bar .fill{height:100%;width:0%;background:linear-gradient(90deg,#ff3366,#6633ff);
          border-radius:2px;transition:width 0.3s}
        .status{color:#7878a0;font-size:11px;margin-top:12px;letter-spacing:0.5px}
      </style>
    </head>
    <body>
      <div class="icon"><div class="ring"></div><div class="dot"></div></div>
      <h1>DUIN</h1>
      <p>Digital Audio Workstation</p>
      <div class="bar"><div class="fill" id="fill"></div></div>
      <div class="status" id="status">Starting backend...</div>
      <script>
        let p=0;
        setInterval(()=>{
          p=Math.min(p+Math.random()*15,85);
          document.getElementById('fill').style.width=p+'%';
        },400);
        window.addEventListener('message',e=>{
          document.getElementById('status').textContent=e.data;
        });
      </script>
    </body>
    </html>
  `);
}

function updateSplash(msg) {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.webContents.executeJavaScript(`
      document.getElementById('status').textContent = ${JSON.stringify(msg)};
    `).catch(() => {});
  }
}

function closeSplash() {
  if (splashWindow && !splashWindow.isDestroyed()) {
    splashWindow.close();
    splashWindow = null;
  }
}

// ── Backend ──
function startBackend() {
  return new Promise((resolve, reject) => {
    updateSplash('Starting Python backend...');

    backendProcess = spawn('python3', ['-u', 'server.py'], {
      cwd: BACKEND_DIR,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONUNBUFFERED: '1' },
    });

    let output = '';

    backendProcess.stdout.on('data', (d) => {
      output += d.toString();
      if (!DEV) return;
      process.stdout.write(`[backend] ${d}`);
    });

    backendProcess.stderr.on('data', (d) => {
      const text = d.toString();
      output += text;
      process.stderr.write(`[backend:err] ${text}`);
      if (text.includes('Uvicorn running') || text.includes('Application startup complete')) {
        backendReady = true;
        resolve();
      }
    });

    backendProcess.on('error', (err) => {
      reject(new Error(`Failed to start Python backend: ${err.message}`));
    });

    backendProcess.on('exit', (code) => {
      if (!backendReady) {
        reject(new Error(`Python backend exited with code ${code} before ready.\nOutput:\n${output}`));
      }
    });

    // Fallback: poll the server
    let attempts = 0;
    const maxAttempts = 40;
    const check = () => {
      attempts++;
      if (backendReady) return;
      const http = require('http');
      const req = http.get(`http://localhost:${BACKEND_PORT}/`, (res) => {
        backendReady = true;
        resolve();
      });
      req.on('error', () => {
        if (attempts >= maxAttempts) {
          reject(new Error('Backend did not start within 20 seconds'));
        } else {
          setTimeout(check, 500);
        }
      });
      req.end();
    };
    setTimeout(check, 1000);
  });
}

// ── Main window ──
function createWindow() {
  updateSplash('Loading interface...');

  const iconPath = getIconPath();

  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1024,
    minHeight: 700,
    backgroundColor: '#08080e',
    title: 'DUIN DAW',
    icon: iconPath,
    show: false,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });

  const menu = Menu.buildFromTemplate([
    {
      label: 'DUIN DAW',
      submenu: [
        { label: 'About DUIN DAW', role: 'about' },
        { type: 'separator' },
        { label: 'Quit', accelerator: 'CmdOrCtrl+Q', click: () => app.quit() },
      ],
    },
    {
      label: 'File',
      submenu: [
        {
          label: 'New Project',
          accelerator: 'CmdOrCtrl+N',
          click: () => mainWindow.webContents.executeJavaScript('newProj()'),
        },
        {
          label: 'Export WAV',
          accelerator: 'CmdOrCtrl+E',
          click: () => mainWindow.webContents.executeJavaScript('exportWav()'),
        },
        { type: 'separator' },
        { label: 'Developer Tools', accelerator: 'F12', role: 'toggleDevTools' },
      ],
    },
    {
      label: 'View',
      submenu: [
        { label: 'Reload', accelerator: 'CmdOrCtrl+R', role: 'reload' },
        { label: 'Toggle Fullscreen', accelerator: 'F11', role: 'togglefullscreen' },
        { type: 'separator' },
        { label: 'Zoom In', accelerator: 'CmdOrCtrl+=', role: 'zoomIn' },
        { label: 'Zoom Out', accelerator: 'CmdOrCtrl+-', role: 'zoomOut' },
        { label: 'Reset Zoom', accelerator: 'CmdOrCtrl+0', role: 'resetZoom' },
      ],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'About DUIN DAW',
          click: () => {
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: 'About DUIN DAW',
              message: 'DUIN DAW v2.0',
              detail: 'AI-Powered Digital Audio Workstation\n\nBuilt with Electron, Tone.js, and FastAPI.',
            });
          },
        },
      ],
    },
  ]);
  Menu.setApplicationMenu(menu);

  mainWindow.loadURL(`http://localhost:${BACKEND_PORT}`);

  mainWindow.once('ready-to-show', () => {
    closeSplash();
    mainWindow.show();
    if (DEV) mainWindow.webContents.openDevTools();
  });

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  mainWindow.webContents.on('did-fail-load', (event, errorCode, errorDescription) => {
    closeSplash();
    dialog.showErrorBox('Connection Error', `Failed to load the DAW interface.\n\n${errorDescription}\n\nMake sure the backend server is running on port ${BACKEND_PORT}.`);
  });
}

// ── Error dialog ──
function showFatalError(title, message) {
  closeSplash();
  dialog.showErrorBox(title, message);
  app.quit();
}

// ── Lifecycle ──
app.whenReady().then(async () => {
  createSplash();

  try {
    await startBackend();
  } catch (e) {
    showFatalError('Backend Error', e.message);
    return;
  }

  createWindow();
});

app.on('window-all-closed', () => {
  if (backendProcess) {
    backendProcess.kill('SIGTERM');
    setTimeout(() => backendProcess.kill('SIGKILL'), 3000);
  }
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindow === null) {
    createWindow();
  }
});

app.on('before-quit', () => {
  if (backendProcess) {
    backendProcess.kill('SIGTERM');
  }
});

// ── Handle uncaught exceptions ──
process.on('uncaughtException', (err) => {
  console.error('Uncaught exception:', err);
  if (backendProcess) backendProcess.kill('SIGTERM');
});
