// Zelpophai Mini: the Ctrl+Shift+Z screen agent.
// - Takes a screenshot of the screen under the mouse the moment the shortcut is
//   pressed (before the panel appears), then shows a small always-on-top panel
//   that loads SITE/mini.
// - Gives that panel: fresh screenshots, "select an area", the clipboard,
//   copy / paste-into-the-app, and (Do mode) mouse + keyboard control.
// - Control only works after the user allows it, only during a task the user
//   started, and Esc stops it at any moment.
const { BrowserWindow, desktopCapturer, screen, clipboard, dialog, globalShortcut, ipcMain, shell } = require('electron');
const path = require('path');
const input = require('./input');
const fs = require('fs');
const { execFile, spawn } = require('child_process');

const MAX_SIDE = 1366;           // screenshots sent to the AI are at most this wide
const PANEL = { width: 430, height: 640 };
const MAX_ACTIONS = 120;         // per task

let opts = null;                 // { SITE, isOurs, ICON, getSetting, setSetting, showMain, loadMain }
let panel = null;
let last = null;                 // { image(nativeImage, full res), display, sent:{w,h} }
let control = null;              // { task, actions } while a Do task runs
let pinned = false;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function displayUnderMouse() {
    try { return screen.getDisplayNearestPoint(screen.getCursorScreenPoint()); } catch (e) { return screen.getPrimaryDisplay(); }
}

async function grab(display) {
    const sf = display.scaleFactor || 1;
    const full = { width: Math.round(display.size.width * sf), height: Math.round(display.size.height * sf) };
    const sources = await desktopCapturer.getSources({ types: ['screen'], thumbnailSize: full });
    const src = sources.find((s) => String(s.display_id) === String(display.id)) || sources[0];
    if (!src || src.thumbnail.isEmpty()) throw new Error('Couldn\'t take a screenshot. On Windows, check Settings → Privacy → Screen capture.');
    return src.thumbnail;
}

function forAI(img, maxSide = MAX_SIDE) {
    const s = img.getSize();
    let out = img;
    if (s.width > maxSide) out = img.resize({ width: maxSide, quality: 'good' });
    const o = out.getSize();
    return { image: 'data:image/jpeg;base64,' + out.toJPEG(78).toString('base64'), width: o.width, height: o.height };
}

async function hidePanelFor(fn) {
    const wasVisible = panel && !panel.isDestroyed() && panel.isVisible();
    if (wasVisible) { panel.hide(); await sleep(180); }
    try { return await fn(); }
    finally { if (wasVisible && !control && panel && !panel.isDestroyed()) panel.showInactive(); }
}

async function captureNow(display) {
    display = display || (last && last.display) || displayUnderMouse();
    const img = await grab(display);
    const sent = forAI(img);
    last = { image: img, display, sent: { w: sent.width, h: sent.height } };
    return sent;
}

// Screenshot pixel (in the image the AI saw) → physical screen pixel.
function toScreen(x, y) {
    if (!last) throw new Error('No screenshot yet');
    const d = last.display;
    const dip = { x: d.bounds.x + (x + 0.5) * d.bounds.width / last.sent.w, y: d.bounds.y + (y + 0.5) * d.bounds.height / last.sent.h };
    const p = process.platform === 'win32' && screen.dipToScreenPoint ? screen.dipToScreenPoint(dip) : dip;
    return { x: Math.round(p.x), y: Math.round(p.y) };
}

function placePanel(display) {
    const wa = display.workArea;
    // Where the person last left it (moved / resized), if that's on this screen.
    const saved = opts.getSetting('miniBounds', null);
    if (saved && saved.display === String(display.id) && saved.width >= 340 && saved.height >= 420 &&
        saved.x >= wa.x - 8 && saved.y >= wa.y - 8 && saved.x + saved.width <= wa.x + wa.width + 8 && saved.y + saved.height <= wa.y + wa.height + 8) {
        panel.setBounds({ x: saved.x, y: saved.y, width: saved.width, height: saved.height });
        return;
    }
    const w = Math.min(PANEL.width, wa.width - 24), h = Math.min(PANEL.height, wa.height - 24);
    panel.setBounds({ x: wa.x + wa.width - w - 16, y: wa.y + wa.height - h - 16, width: w, height: h });
}
let saveT = null;
function rememberBounds() {
    clearTimeout(saveT);
    saveT = setTimeout(() => {
        if (!panel || panel.isDestroyed() || !panel.isVisible()) return;
        const b = panel.getBounds();
        opts.setSetting('miniBounds', Object.assign({ display: String(screen.getDisplayMatching(b).id) }, b));
    }, 400);
}

function createPanel() {
    panel = new BrowserWindow({
        width: PANEL.width, height: PANEL.height, show: false, frame: false, resizable: true,
        minWidth: 340, minHeight: 420, alwaysOnTop: true, skipTaskbar: true, fullscreenable: false,
        maximizable: false, minimizable: false, backgroundColor: '#0b1020', title: 'Zelpophai Mini', icon: opts.ICON,
        webPreferences: { preload: path.join(__dirname, 'mini-preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true, spellcheck: true },
    });
    panel.setAlwaysOnTop(true, 'floating');
    panel.webContents.setUserAgent(panel.webContents.getUserAgent() + ' ZelpophaiDesktop/' + require('electron').app.getVersion() + ' ZelpophaiMini');
    panel.loadURL(opts.SITE + '/mini');
    panel.webContents.on('did-fail-load', (e, code, desc, url, isMain) => {
        if (isMain && code !== -3) panel.loadFile(path.join(__dirname, 'offline.html'), { query: { to: opts.SITE + '/mini' } });
    });
    panel.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });
    panel.webContents.on('will-navigate', (e, url) => { if (!opts.isOurs(url) && !url.startsWith('file:')) { e.preventDefault(); shell.openExternal(url); } });
    panel.on('blur', () => { if (!pinned && !control && panel && panel.isVisible() && !regionOpen) panel.hide(); });
    panel.on('closed', () => { panel = null; });
    panel.on('moved', rememberBounds);
    panel.on('resized', rememberBounds);
    panel.on('show', () => bubbleVisible(false));
    panel.on('hide', () => bubbleVisible(true));
}

/* ─────────────────────────── the bubble ── */
// A small round Zelpophai button that floats at the edge of the screen while
// Mini is closed: click it to open Mini, drag it anywhere, right-click to hide.
let bubble = null;
function bubbleOn() { return opts && opts.getSetting('miniBubble', true); }
function makeBubble() {
    if (bubble || !bubbleOn()) return;
    const wa = screen.getPrimaryDisplay().workArea;
    const at = opts.getSetting('miniBubbleAt', null);
    bubble = new BrowserWindow({
        width: 58, height: 58, x: at ? at.x : wa.x + wa.width - 74, y: at ? at.y : wa.y + Math.round(wa.height * 0.62),
        frame: false, transparent: true, resizable: false, movable: true, alwaysOnTop: true, skipTaskbar: true, focusable: false,
        fullscreenable: false, hasShadow: false, show: false, backgroundColor: '#00000000',
        webPreferences: { preload: path.join(__dirname, 'bubble-preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
    });
    bubble.setAlwaysOnTop(true, 'floating');
    bubble.loadFile(path.join(__dirname, 'bubble.html'));
    bubble.once('ready-to-show', () => { if (bubble && !(panel && panel.isVisible())) bubble.showInactive(); });
    bubble.on('moved', () => { if (bubble) opts.setSetting('miniBubbleAt', bubble.getBounds()); });
    bubble.on('closed', () => { bubble = null; });
}
function bubbleVisible(on) {
    if (!bubble || bubble.isDestroyed()) return;
    if (on && bubbleOn() && !control) bubble.showInactive(); else bubble.hide();
}
function setBubble(on) {
    opts.setSetting('miniBubble', !!on);
    if (on) { makeBubble(); bubbleVisible(true); } else if (bubble) { bubble.destroy(); bubble = null; }
}

async function toggle() {
    if (control) { stopControl('shortcut'); return; }
    if (panel && panel.isVisible() && panel.isFocused()) { panel.hide(); return; }
    const display = displayUnderMouse();
    let shot = null;
    try {
        if (panel && panel.isVisible()) { panel.hide(); await sleep(150); }
        if (bubble && !bubble.isDestroyed() && bubble.isVisible()) { bubble.hide(); await sleep(60); }
        shot = await captureNow(display);
    } catch (e) { shot = { error: String(e.message || e) }; }
    if (!panel) createPanel();
    listApps().catch(() => {});   // warm the installed-apps list in the background
    placePanel(display);
    panel.show();
    panel.focus();
    const send = () => panel.webContents.send('mini-shown', { hasShot: !!(shot && shot.image), error: shot && shot.error });
    if (panel.webContents.isLoading()) panel.webContents.once('did-finish-load', send); else send();
}

/* ─────────────────────────── select an area ── */
let regionOpen = false;
async function selectArea() {
    const display = (panel && screen.getDisplayMatching(panel.getBounds())) || displayUnderMouse();
    return hidePanelFor(async () => {
        const img = await grab(display);
        regionOpen = true;
        const ov = new BrowserWindow({
            x: display.bounds.x, y: display.bounds.y, width: display.bounds.width, height: display.bounds.height,
            frame: false, show: false, alwaysOnTop: true, skipTaskbar: true, resizable: false, movable: false,
            fullscreenable: false, enableLargerThanScreen: true, backgroundColor: '#000000',
            webPreferences: { preload: path.join(__dirname, 'region-preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
        });
        ov.setAlwaysOnTop(true, 'screen-saver');
        ov.setBounds(display.bounds);
        await ov.loadFile(path.join(__dirname, 'region.html'));
        const preview = img.getSize().width > 2560 ? img.resize({ width: 2560 }) : img;
        ov.webContents.send('region-image', 'data:image/jpeg;base64,' + preview.toJPEG(85).toString('base64'));
        ov.show(); ov.focus();
        const rect = await new Promise((resolve) => {
            const onDone = (e, r) => { if (e.sender === ov.webContents) finish(r); };
            const finish = (r) => { ipcMain.removeListener('region-done', onDone); resolve(r); };
            ipcMain.on('region-done', onDone);
            ov.on('closed', () => finish(null));
        });
        regionOpen = false;
        if (!ov.isDestroyed()) ov.destroy();
        if (!rect) return null;
        const s = img.getSize();
        const crop = {
            x: Math.max(0, Math.round(rect.x * s.width)), y: Math.max(0, Math.round(rect.y * s.height)),
            width: Math.round(rect.w * s.width), height: Math.round(rect.h * s.height),
        };
        crop.width = Math.max(4, Math.min(crop.width, s.width - crop.x));
        crop.height = Math.max(4, Math.min(crop.height, s.height - crop.y));
        const part = img.crop(crop);
        return forAI(part, 1600);
    });
}

/* ─────────────────────────── installed apps ── */
// Everything in the Start menu (desktop programs and Store apps, e.g. Roblox,
// Minecraft Launcher, VPN apps) plus shortcuts on the desktop. Mini can only
// launch things from this list — never an arbitrary command.
let appsCache = null, appsAt = 0, appsLoading = null;
const norm = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '');

function startApps() {
    return new Promise((resolve) => {
        const cmd = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress";
        execFile('powershell.exe', ['-NoLogo', '-NoProfile', '-NonInteractive', '-Command', cmd],
            { windowsHide: true, timeout: 25000, maxBuffer: 16 * 1024 * 1024 }, (err, out) => {
                try {
                    const j = JSON.parse(String(out || '').trim() || '[]');
                    resolve((Array.isArray(j) ? j : [j]).filter((a) => a && a.Name && a.AppID).map((a) => ({ name: String(a.Name), id: String(a.AppID) })));
                } catch (e) { resolve([]); }
            });
    });
}

function shortcutApps() {
    const env = process.env, out = [];
    const roots = [
        path.join(env.ProgramData || 'C:\\ProgramData', 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
        path.join(env.APPDATA || '', 'Microsoft', 'Windows', 'Start Menu', 'Programs'),
        path.join(env.USERPROFILE || '', 'Desktop'),
        path.join(env.PUBLIC || 'C:\\Users\\Public', 'Desktop'),
        path.join(env.USERPROFILE || '', 'OneDrive', 'Desktop'),
    ];
    const walk = (dir, depth) => {
        let items = [];
        try { items = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { return; }
        for (const it of items) {
            const full = path.join(dir, it.name);
            if (it.isDirectory()) { if (depth < 3) walk(full, depth + 1); continue; }
            if (/\.(lnk|url)$/i.test(it.name)) out.push({ name: it.name.replace(/\.(lnk|url)$/i, ''), path: full });
        }
    };
    roots.forEach((r) => r && walk(r, 0));
    return out;
}

async function listApps() {
    if (process.platform !== 'win32') return [];
    if (appsCache && Date.now() - appsAt < 10 * 60 * 1000) return appsCache;
    if (appsLoading) return appsLoading;
    appsLoading = (async () => {
        const seen = new Set(), list = [];
        const add = (a) => { const k = norm(a.name); if (!k || seen.has(k)) return; seen.add(k); list.push(a); };
        (await startApps()).forEach(add);
        shortcutApps().forEach(add);
        list.sort((a, b) => a.name.localeCompare(b.name));
        appsCache = list; appsAt = Date.now(); appsLoading = null;
        return list;
    })();
    return appsLoading;
}

async function launchApp(name) {
    const want = norm(name);
    if (!want) throw new Error('Which app?');
    const apps = await listApps();
    let hit = apps.find((a) => norm(a.name) === want)
        || apps.filter((a) => norm(a.name).startsWith(want)).sort((a, b) => a.name.length - b.name.length)[0]
        || apps.filter((a) => norm(a.name).includes(want) || want.includes(norm(a.name)) && norm(a.name).length >= 4)
            .sort((a, b) => a.name.length - b.name.length)[0];
    if (!hit) throw new Error(`"${name}" isn't installed (or isn't in the Start menu)`);
    if (hit.id) {
        const p = spawn('explorer.exe', ['shell:AppsFolder\\' + hit.id], { detached: true, stdio: 'ignore', windowsHide: true });
        p.on('error', () => {}); p.unref();
    } else {
        const err = await shell.openPath(hit.path);
        if (err) throw new Error(err);
    }
    return hit.name;
}

/* ───────────────────── windows: bring to front, find programs (1.7) ── */
// Small PowerShell helpers. The app name / search words travel in environment variables, never inside the
// script text, so nothing in them can run as a command.
function ps(script, env, timeout) {
    return new Promise((resolve) => {
        execFile('powershell.exe', ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', '[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; ' + script],
            { windowsHide: true, timeout: timeout || 20000, maxBuffer: 8 * 1024 * 1024, env: Object.assign({}, process.env, env || {}) },
            (err, out) => resolve(String(out || '').trim()));
    });
}
const FOCUS_PS = `
Add-Type -TypeDefinition @"
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public class ZPW {
 public delegate bool EnumProc(IntPtr h, IntPtr l);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc f, IntPtr l);
 [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
 [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
 [DllImport("user32.dll")] static extern IntPtr GetWindow(IntPtr h, uint c);
 [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
 [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int a, out int v, int s);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr h);
 [DllImport("user32.dll")] static extern bool AttachThreadInput(uint a, uint b, bool f);
 [DllImport("user32.dll")] static extern void SwitchToThisWindow(IntPtr h, bool f);
 [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
 [DllImport("user32.dll")] static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
 // every normal window on screen: handle, process id, title, and whether Windows hides it (another virtual desktop)
 public static List<object[]> Windows() {
  var list = new List<object[]>();
  EnumWindows((h, l) => {
   if (!IsWindowVisible(h) || GetWindow(h, 4) != IntPtr.Zero) return true;
   if ((GetWindowLong(h, -20) & 0x80) != 0) return true;
   var sb = new StringBuilder(512); GetWindowText(h, sb, 512); if (sb.Length == 0) return true;
   uint pid; GetWindowThreadProcessId(h, out pid);
   int cloaked = 0; DwmGetWindowAttribute(h, 14, out cloaked, 4);
   list.Add(new object[] { h, (int)pid, sb.ToString(), cloaked != 0 });
   return true; }, IntPtr.Zero);
  return list;
 }
 // Windows only lets the app you're using pick the front window, so borrow its input queue for a moment,
 // and if that still doesn't work, minimise and restore the window (that always brings it forward)
 public static bool Front(IntPtr h) {
  if (IsIconic(h)) ShowWindow(h, 9);
  uint p; IntPtr fg = GetForegroundWindow();
  uint ft = GetWindowThreadProcessId(fg, out p), tt = GetWindowThreadProcessId(h, out p), me = GetCurrentThreadId();
  keybd_event(0x12, 0, 0, UIntPtr.Zero); keybd_event(0x12, 0, 2, UIntPtr.Zero);
  if (ft != me) AttachThreadInput(me, ft, true);
  if (tt != me && tt != ft) AttachThreadInput(me, tt, true);
  BringWindowToTop(h); ShowWindow(h, 5); SetForegroundWindow(h); SwitchToThisWindow(h, true);
  if (ft != me) AttachThreadInput(me, ft, false);
  if (tt != me && tt != ft) AttachThreadInput(me, tt, false);
  System.Threading.Thread.Sleep(200);
  if (GetForegroundWindow() != h) { ShowWindow(h, 6); System.Threading.Thread.Sleep(150); ShowWindow(h, 9); System.Threading.Thread.Sleep(250); SetForegroundWindow(h); }
  System.Threading.Thread.Sleep(100);
  return GetForegroundWindow() == h;
 }
}
"@
$name = ($env:ZP_NAME + '').ToLower()
$norm = { param($x) (($x + '').ToLower() -replace '[^a-z0-9]', '') }
$words = @($name -split '[^a-z0-9]+' | Where-Object { $_.Length -ge 2 } | ForEach-Object { & $norm $_ })
if ($words.Count -eq 0) { $words = @(& $norm $name) }
$since = [long]$env:ZP_SINCE
$t0 = if ($since -gt 0) { [DateTimeOffset]::FromUnixTimeMilliseconds($since).LocalDateTime } else { $null }
$skip = '^(powershell|pwsh|conhost|ApplicationFrameHost|SearchHost|SearchApp|ShellExperienceHost|StartMenuExperienceHost|TextInputHost|Zelpophai AI|electron|LockApp)$'
$procs = @{}
$wins = foreach ($w in [ZPW]::Windows()) {
  $pid2 = $w[1]
  if (-not $procs.ContainsKey($pid2)) { $procs[$pid2] = Get-Process -Id $pid2 -ErrorAction SilentlyContinue }
  $p = $procs[$pid2]; if (-not $p -or $p.ProcessName -match $skip -or $pid2 -eq $PID) { continue }
  if ($p.ProcessName -eq 'explorer' -and $w[2] -match '^(Program Manager)$') { continue }
  $t = & $norm ($w[2] + ' ' + $p.ProcessName); $n = 0; foreach ($x in $words) { if ($t.Contains($x)) { $n++ } }
  $st = try { $p.StartTime } catch { [DateTime]::MinValue }
  [pscustomobject]@{ h = $w[0]; title = $w[2]; proc = $p.ProcessName; score = $n; fresh = ($t0 -and $st -ge $t0); cloaked = $w[3]; start = $st }
}
$need = [Math]::Max(1, [Math]::Ceiling($words.Count / 2))
# 1) a window that just opened and matches the name, 2) the best name match (on this desktop first), 3) any window that just opened
$hit = $wins | Where-Object { $_.fresh -and $_.score -ge 1 } | Sort-Object cloaked, @{ Expression = 'score'; Descending = $true } | Select-Object -First 1
if (-not $hit) { $hit = $wins | Where-Object { $_.score -ge $need } | Sort-Object cloaked, @{ Expression = 'score'; Descending = $true }, @{ Expression = 'start'; Descending = $true } | Select-Object -First 1 }
if (-not $hit) { $hit = $wins | Where-Object { $_.fresh -and -not $_.cloaked } | Sort-Object @{ Expression = 'start'; Descending = $true } | Select-Object -First 1 }
if ($hit) {
  $ok = $false
  if (-not $hit.cloaked) { $ok = [ZPW]::Front([IntPtr]$hit.h) }
  @{ title = $hit.title; proc = $hit.proc; ok = $ok; other_desktop = [bool]$hit.cloaked } | ConvertTo-Json -Compress
}`;
function frontNote(w, none) {
    if (!w) return none || 'no window found';
    const n = `"${w.title || w.proc}"`;
    if (w.ok) return `${n} is now in front (confirmed)`;
    if (w.other_desktop) return `${n} is open on another virtual desktop — switch desktops (win+ctrl+left/right) or ask the user`;
    return `${n} is open but Windows wouldn't bring it to the front — click its button on the taskbar, or use alt+tab`;
}
async function focusWindow(name, since) {
    if (process.platform !== 'win32') return null;
    const out = await ps(FOCUS_PS, { ZP_NAME: String(name || '').slice(0, 120), ZP_SINCE: String(since || 0) }, 15000);
    try { return out ? JSON.parse(out.split(/\r?\n/).pop()) : null; } catch (e) { return null; }
}
// keep checking for the new window for a while (games and launchers can be slow), then bring it forward
async function waitAndFocus(name, since, maxMs) {
    const end = Date.now() + (maxMs || 15000);
    let last = null;
    await sleep(1500);
    while (Date.now() < end) {
        if (!control) return null;
        const w = await focusWindow(name, since);
        if (w && (w.ok || w.other_desktop || Date.now() > end - 4000)) { await sleep(400); return w; }
        if (w) last = w;
        await sleep(1500);
    }
    return last;
}
// Look for a program (.exe) or shortcut by name in the places people keep them, on every drive.
const FIND_PS = `
$name = ($env:ZP_NAME + '').ToLower()
$norm = { param($x) (($x + '').ToLower() -replace '[^a-z0-9]', '') }
$words = @($name -split '[^a-z0-9]+' | Where-Object { $_.Length -ge 2 } | ForEach-Object { & $norm $_ })
if ($words.Count -eq 0) { return }
$roots = New-Object System.Collections.Generic.List[string]
foreach ($p in @("$env:USERPROFILE\\Desktop", "$env:USERPROFILE\\OneDrive\\Desktop", "$env:PUBLIC\\Desktop", "$env:USERPROFILE\\Downloads", "$env:USERPROFILE\\Documents", "$env:USERPROFILE\\OneDrive\\Documents", "$env:LOCALAPPDATA\\Programs", "$env:ProgramFiles", "\${env:ProgramFiles(x86)}")) { if ($p -and (Test-Path -LiteralPath $p)) { $roots.Add($p) } }
foreach ($d in Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue) {
  $r = $d.Root; if (-not $r -or -not (Test-Path -LiteralPath $r)) { continue }
  foreach ($sub in 'Games', 'Game', 'XboxGames', 'SteamLibrary\\steamapps\\common', 'Program Files\\Steam\\steamapps\\common', 'Program Files (x86)\\Steam\\steamapps\\common', 'Epic Games', 'Program Files\\Epic Games', 'Riot Games', 'GOG Games') {
    $p = Join-Path $r $sub; if (Test-Path -LiteralPath $p) { $roots.Add($p) } }
  if ($r -ne ($env:SystemDrive + '\\')) { $roots.Add($r) }
}
$bad = '^(unins|setup|install|crash|report|update|updater|helper|redist|vc_redist|dxsetup|dotnet|uninstall|cleanup|eac|easyanticheat|be_|battleye)'
$seen = @{}; $hits = New-Object System.Collections.Generic.List[object]
$stop = (Get-Date).AddSeconds(25)
foreach ($root in ($roots | Select-Object -Unique)) {
  if ((Get-Date) -gt $stop) { break }
  $depth = if ($root -match '^[A-Za-z]:\\\\?$' -or $root -like '*Program Files*') { 3 } else { 4 }
  Get-ChildItem -LiteralPath $root -Recurse -Depth $depth -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension -in '.exe', '.lnk', '.url' } | ForEach-Object {
      $b = & $norm $_.BaseName; $dir = & $norm $_.Directory.Name; $pdir = & $norm $_.Directory.Parent.Name
      $all = $b + ' ' + $dir + ' ' + $pdir
      $ok = $true; foreach ($w in $words) { if (-not $all.Contains($w)) { $ok = $false; break } }
      if ($ok -and $_.BaseName.ToLower() -notmatch $bad -and -not $seen.ContainsKey($_.FullName.ToLower())) {
        $seen[$_.FullName.ToLower()] = 1
        $s = 0; foreach ($w in $words) { if ($b.Contains($w)) { $s += 2 } }
        if ($_.Extension -eq '.exe') { $s += 1 }
        $hits.Add([pscustomobject]@{ path = $_.FullName; mb = [Math]::Round($_.Length / 1MB, 1); s = $s })
      }
    }
}
$hits | Sort-Object -Property @{ Expression = 's'; Descending = $true }, @{ Expression = 'mb'; Descending = $true } | Select-Object -First 8 -Property path, mb | ConvertTo-Json -Compress`;
async function findFiles(name) {
    if (process.platform !== 'win32' || !String(name).trim()) return [];
    const out = await ps(FIND_PS, { ZP_NAME: String(name) }, 40000);
    try { const j = JSON.parse(out || '[]'); return (Array.isArray(j) ? j : [j]).filter((f) => f && f.path).map((f) => ({ path: String(f.path), mb: f.mb })); } catch (e) { return []; }
}

/* ─────────────────────────────── control ── */
function stopControl() {
    if (!control) return;
    control = null;
    bubbleVisible(!(panel && panel.isVisible()));
    try { globalShortcut.unregister('Escape'); } catch (e) {}
    if (panel && !panel.isDestroyed()) {
        panel.webContents.send('mini-stop');
        if (!panel.isVisible()) panel.showInactive();
    }
}

async function runAction(a) {
    if (control && !control.found) control.found = new Set();
    if (!control) throw new Error('Stopped');
    if (++control.actions > MAX_ACTIONS) throw new Error('Too many actions for one task');
    if (!a || typeof a !== 'object') throw new Error('Bad action');
    const t = String(a.type || '');
    const num = (v) => { const n = Number(v); if (!Number.isFinite(n)) throw new Error('Bad position'); return n; };
    const within = (x, y) => {
        if (!last) throw new Error('No screenshot');
        if (x < 0 || y < 0 || x >= last.sent.w || y >= last.sent.h) throw new Error('Position is off the screen');
        return toScreen(x, y);
    };
    if (t === 'wait') { await sleep(Math.max(100, Math.min(3000, num(a.ms || 800)))); return; }
    if (t === 'launch') {
        // 1.7: wait for its window and bring it to the front (it often opens behind Chrome or another app)
        const since = Date.now() - 1500, name = await launchApp(String(a.app || '').slice(0, 120));
        const w = await waitAndFocus(name, since, 20000);
        return { note: frontNote(w, 'no window appeared yet (it may still be loading — wait and look again)') };
    }
    if (t === 'focus') {
        const w = await focusWindow(String(a.app || '').slice(0, 120), 0);
        if (!w) throw new Error(`no open window matching "${a.app}" — it may be closed; launch it again`);
        await sleep(300);
        if (!w.ok) throw new Error(frontNote(w));
        return { note: frontNote(w) };
    }
    if (t === 'find_file') {
        const found = await findFiles(String(a.name || a.app || '').slice(0, 80));
        found.forEach((f) => control.found.add(f.path.toLowerCase()));
        if (!found.length) return { note: 'nothing found with that name in the usual folders (Desktop, Downloads, Documents, Program Files, game folders on every drive)' };
        return { note: 'found: ' + found.map((f) => `${f.path} (${f.mb} MB)`).join(' | ') };
    }
    if (t === 'run_file') {
        const fp = String(a.path || '');
        if (!control.found.has(fp.toLowerCase())) throw new Error('run_file only runs a file that find_file found in this task');
        const since = Date.now() - 1500;
        if (/\.exe$/i.test(fp)) {
            const p = spawn(fp, [], { cwd: path.dirname(fp), detached: true, stdio: 'ignore', windowsHide: false });
            p.on('error', () => {}); p.unref();
        } else { const err = await shell.openPath(fp); if (err) throw new Error(err); }
        const w = await waitAndFocus(path.basename(fp).replace(/\.(exe|lnk|url)$/i, ''), since, 25000);
        return { note: frontNote(w, 'started — no window yet (games can take a while; wait and look again)') };
    }
    if (t === 'open') {
        const url = String(a.url || '');
        if (!/^https?:\/\/[^\s]+$/i.test(url)) throw new Error('Only web addresses can be opened');
        await shell.openExternal(url); await sleep(1200); return;
    }
    if (panel && panel.isVisible()) { panel.hide(); await sleep(160); }
    if (t === 'click') { const p = within(num(a.x), num(a.y)); await input.send({ op: 'click', x: p.x, y: p.y, button: a.button === 'right' ? 'right' : 'left', double: !!a.double }); }
    else if (t === 'move') { const p = within(num(a.x), num(a.y)); await input.send({ op: 'move', x: p.x, y: p.y }); }
    else if (t === 'drag') { const p = within(num(a.x), num(a.y)), q = within(num(a.x2), num(a.y2)); await input.send({ op: 'drag', x: p.x, y: p.y, x2: q.x, y2: q.y }); }
    else if (t === 'scroll') { const p = within(num(a.x), num(a.y)); await input.send({ op: 'scroll', x: p.x, y: p.y, amount: Math.max(-10, Math.min(10, Math.round(num(a.amount || -3)))) }); }
    else if (t === 'type') { const text = String(a.text || '').slice(0, 2000); if (text) await input.send({ op: 'type', text }); }
    else if (t === 'key') { const keys = String(a.keys || '').toLowerCase().replace(/\s+/g, ''); if (!/^[a-z0-9+\-]{1,40}$/.test(keys)) throw new Error('Bad keys'); await input.send({ op: 'keys', keys }); }
    else throw new Error('Unknown action');
    await sleep(t === 'type' ? 180 : 320);
}

function fromPanel(e) {
    return panel && !panel.isDestroyed() && e.sender === panel.webContents && opts.isOurs(e.senderFrame.url);
}

function setup(o) {
    opts = o;
    ipcMain.on('bubble-click', (e) => { if (bubble && e.sender === bubble.webContents) toggle(); });
    ipcMain.on('bubble-hide', (e) => { if (bubble && e.sender === bubble.webContents) setBubble(false); });
    ipcMain.on('bubble-drag', (e, d) => {
        if (!bubble || e.sender !== bubble.webContents || !d) return;
        const b = bubble.getBounds();
        bubble.setBounds({ x: Math.round(b.x + (Number(d.dx) || 0)), y: Math.round(b.y + (Number(d.dy) || 0)), width: 58, height: 58 });
    });
    ipcMain.on('bubble-dragged', (e) => { if (bubble && e.sender === bubble.webContents) opts.setSetting('miniBubbleAt', bubble.getBounds()); });
    setTimeout(makeBubble, 1500);
    const guard = (fn) => async (e, ...args) => { if (!fromPanel(e)) throw new Error('Not allowed'); return fn(e, ...args); };

    ipcMain.handle('mini-last-capture', guard(async () => {
        if (!last) return null;
        const s = forAI(last.image);
        return s;
    }));
    ipcMain.handle('mini-capture', guard(async () => hidePanelFor(() => captureNow())));
    ipcMain.handle('mini-select-area', guard(async () => {
        const r = await selectArea();
        if (panel && !panel.isDestroyed()) { panel.show(); panel.focus(); }
        return r;
    }));
    ipcMain.handle('mini-crop', guard(async (e, r) => {
        // A close-up of the last screenshot at full resolution, around (x, y) in
        // the coordinates the AI saw. Returned at 2× so small things are clear.
        if (!last || !r) return null;
        const w = Math.max(40, Math.min(600, Number(r.w) || 320)), h = Math.max(40, Math.min(400, Number(r.h) || 220));
        const ox = Math.max(0, Math.min(last.sent.w - w, Number(r.x) - w / 2)), oy = Math.max(0, Math.min(last.sent.h - h, Number(r.y) - h / 2));
        const full = last.image.getSize(), fx = full.width / last.sent.w, fy = full.height / last.sent.h;
        const part = last.image.crop({ x: Math.round(ox * fx), y: Math.round(oy * fy), width: Math.round(w * fx), height: Math.round(h * fy) });
        const out = part.resize({ width: w * 2, height: h * 2, quality: 'best' });
        return { image: 'data:image/jpeg;base64,' + out.toJPEG(90).toString('base64'), width: w * 2, height: h * 2, ox, oy, scale: 2 };
    }));
    ipcMain.handle('mini-apps', guard(async () => (await listApps()).map((a) => a.name).slice(0, 400)));
    ipcMain.handle('mini-clipboard', guard(async () => String(clipboard.readText() || '').slice(0, 20000)));
    ipcMain.handle('mini-copy', guard(async (e, text) => { clipboard.writeText(String(text || '')); return true; }));
    ipcMain.handle('mini-paste', guard(async (e, text) => {
        // Put it on the clipboard, step out of the way and paste into the app underneath.
        clipboard.writeText(String(text || ''));
        if (process.platform !== 'win32') return false;
        panel.hide(); await sleep(250);
        await input.send({ op: 'keys', keys: 'ctrl+v' });
        return true;
    }));
    ipcMain.handle('mini-control-start', guard(async (e, task) => {
        if (process.platform !== 'win32') throw new Error('Controlling the PC only works on Windows.');
        if (!o.getSetting('miniControlOk', false)) {
            const r = await dialog.showMessageBox(panel, {
                type: 'question', buttons: ['Allow', 'Cancel'], defaultId: 0, cancelId: 1, icon: o.ICON,
                title: 'Let Zelpophai Mini use your PC?',
                message: 'Allow Zelpophai Mini to move the mouse and type for you?',
                detail: 'It only acts during a task you start, asks you before risky steps (and before every step unless you choose otherwise), and stops the moment you press Esc. It never types passwords or payment details.',
                checkboxLabel: 'Don\'t ask me again', checkboxChecked: false,
            });
            if (r.response !== 0) return false;
            if (r.checkboxChecked) o.setSetting('miniControlOk', true);
        }
        await input.start();
        control = { task: String(task || '').slice(0, 300), actions: 0 };
        try { globalShortcut.register('Escape', () => stopControl()); } catch (err) {}
        return true;
    }));
    ipcMain.handle('mini-act', guard(async (e, a) => { const r = await runAction(a); return Object.assign({ ok: true }, r || {}); }));
    ipcMain.handle('mini-control-end', guard(async () => { stopControl(); return true; }));
    ipcMain.handle('mini-show', guard(async () => { if (panel && !panel.isVisible()) panel.showInactive(); return true; }));
    ipcMain.handle('mini-hide', guard(async () => { if (panel) panel.hide(); return true; }));
    ipcMain.handle('mini-pin', guard(async (e, on) => { pinned = !!on; return pinned; }));
    ipcMain.handle('mini-open-app', guard(async (e, p) => {
        const url = String(p || '/app');
        if (!url.startsWith('/')) throw new Error('Bad path');
        if (panel) panel.hide();
        o.loadMain(o.SITE + url);
        return true;
    }));
}

function register(accel) {
    try { return globalShortcut.register(accel || 'Control+Shift+Z', toggle); } catch (e) { return false; }
}
function unregister(accel) { try { globalShortcut.unregister(accel || 'Control+Shift+Z'); } catch (e) {} }

module.exports = { setup, toggle, register, unregister, setBubble, bubbleOn, stop: () => { stopControl(); input.stop(); } };
