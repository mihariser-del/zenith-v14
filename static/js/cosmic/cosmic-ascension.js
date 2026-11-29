/* Zelpophai Vault — "Cosmic Ascension" (26.7)
 *
 * The cinematic that plays after a successful, server-verified Vault PIN. It is purely
 * visual: it never grants anything. Callers start it only after /api/auth/admin/pin-verify
 * has returned a token, and the dashboard keeps using that token (and its normal expiry).
 *
 * Shots (seconds, also used by the soundtrack so picture and sound stay in sync):
 *   0.0  the page fades to black                 7.4  drop out of hyperspace near the station
 *   0.8  an enormous starfield and galaxies       9.6  approach the lit entrance (Zelpophai emblem)
 *   3.0  the camera starts to accelerate         10.5  the entrance opens
 *   5.0  hyperspace                              11.2  fly through the docking tunnel
 *  12.4  the command centre over the planet      13.0  WELCOME TO THE VAULT, then name and role
 *  15.4  hand-over to the dashboard (16.2 done)
 *
 * Three.js + WebGL with bloom, adaptive quality, reduced-motion and no-WebGL fallbacks,
 * mute/volume/fullscreen/skip controls, and full clean-up afterwards.
 */
import * as THREE from '../../vendor/three-0.160/three.module.min.js';
import { EffectComposer } from '../../vendor/three-0.160/EffectComposer.js';
import { RenderPass } from '../../vendor/three-0.160/RenderPass.js';
import { UnrealBloomPass } from '../../vendor/three-0.160/UnrealBloomPass.js';
import { OutputPass } from '../../vendor/three-0.160/OutputPass.js';
import { ShaderPass } from '../../vendor/three-0.160/ShaderPass.js';
import { Score } from './cosmic-audio.js?v=26.7.15';
import { makeDeck, fetchStats } from './cosmic-deck.js?v=26.7.15';

const ART = '/static/img/cosmic/';
// 26.7.8: the whole soundtrack (37 s) is used. Film time = soundtrack time = original video time + 0.99 s;
// every shot starts on a cut in the original video, so picture and music move together.
export const T = { fade: 2.6, reveal: 2.36, accel: 2.36, hyper: 4.39, hyperPeak: 5.6, emerge: 6.6, approach: 9.5, open: 11.9, enter: 12.62, command: 14.72, sunrise: 18.06, whiteFold: 21.52, sever: 23.52, ascend: 24.49, ring: 28.16, folded: 29.4, welcome: 29.8, name: 31.42, outro: 34.3, unlock: 35.45, handover: 36.7, end: 37.5 };
// the original video's cuts (each one a light/camera punch); the ascension tunnel cuts on the dense ones
export const HITS = [2.36, 4.39, 6.6, 12.62, 14.72, 18.06, 18.22, 21.52, 21.66, 23.52, 23.92, 24.36, 24.49, 24.99, 25.12, 25.46, 25.86, 26.06, 26.22, 26.62, 26.82, 27.06, 27.42, 27.72, 28.16, 28.32, 28.49, 28.86, 29.16, 29.32, 29.4, 31.42];
const CUTS = [24.49, 24.99, 25.46, 25.86, 26.22, 26.62, 27.06, 27.42, 27.72, 28.16];
const pulseAt = (t) => { let p = 0; for (const h of HITS) { if (h > t) break; const d = t - h; if (d < 0.5) p = Math.max(p, Math.exp(-d / 0.11)); } return p; };
export const ASSETS = ['nebula.jpg', 'galaxy.webp', 'planet.webp', 'station.webp', 'command.jpg', 'emblem.png', 'band.jpg', 'white.jpg', 'prism.jpg', 'folded.jpg', 'intro.jpg', 'shards.jpg', 'neon.jpg', 'boot-iris.jpg', 'boot-circuit.jpg', 'boot-door.jpg', 'space-hq.jpg', 'planet-hq.webp', 'station-hq.webp'];
export const TRACK = '/static/audio/cosmic-ascension-full.mp3?v=2';   // the owner's soundtrack (rights confirmed by the owner)

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const lerp = (a, b, k) => a + (b - a) * k;
const ease = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));
const easeIn = (k) => clamp(k, 0, 1) ** 2.2;
const span = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

/* ───────────────────────────── assets ───────────────────────────── */
const imgCache = new Map();
let trackP = null;
export function preload() {
    if (!trackP) trackP = fetch(TRACK, { cache: 'force-cache' }).then((r) => r.ok && r.arrayBuffer()).catch(() => null);   // warm the browser cache
    return Promise.all(ASSETS.map((f) => {
        if (imgCache.has(f)) return imgCache.get(f);
        const p = new Promise((res) => { const i = new Image(); i.decoding = 'async'; i.onload = () => res(i); i.onerror = () => res(null); i.src = ART + f; });
        imgCache.set(f, p); return p;
    }));
}

/* ───────────────────────────── quality ───────────────────────────── */
function pickQuality() {
    let gpu = '';
    try {
        const c = document.createElement('canvas'), gl = c.getContext('webgl2') || c.getContext('webgl');
        if (!gl) return null;
        const ext = gl.getExtension('WEBGL_debug_renderer_info');
        gpu = ext ? String(gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) || '') : '';
        const lose = gl.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
    } catch (e) { return null; }
    if (window.__zvCineTier !== undefined) { const t = +window.__zvCineTier; return t >= 2 ? { tier: 2, dpr: 1, stars: 7000, bloom: true, bloomScale: 1, gpu } : t === 1 ? { tier: 1, dpr: 1, stars: 4200, bloom: true, bloomScale: 0.5, gpu } : { tier: 0, dpr: 0.75, stars: 2200, bloom: false, gpu }; }   // for testing
    const integrated = /intel|uhd|iris|mali|adreno|powervr|apple gpu|swiftshader|llvmpipe|software|microsoft basic/i.test(gpu);
    const small = Math.min(screen.width, screen.height) < 700 || (navigator.hardwareConcurrency || 4) <= 4;
    if (/swiftshader|llvmpipe|software|basic render/i.test(gpu)) return { tier: 0, dpr: 0.75, stars: 2200, bloom: false, gpu };
    if (integrated || small) return { tier: 1, dpr: Math.min(1, devicePixelRatio || 1), stars: 4200, bloom: true, bloomScale: 0.5, gpu };
    return { tier: 2, dpr: Math.min(1.75, devicePixelRatio || 1), stars: 4500, bloom: true, bloomScale: 1, gpu };
}

/* ───────────────────────────── overlay (DOM) ───────────────────────────── */
const CSS = `
#ca{position:fixed;inset:0;z-index:2147483000;background:#000;color:#e8ecf8;font-family:Inter,-apple-system,'Segoe UI',sans-serif;opacity:0;transition:opacity 1s cubic-bezier(.4,0,.2,1);user-select:none;-webkit-user-select:none;overflow:hidden}
#ca.on{opacity:1} #ca.boot{background:transparent;opacity:1;transition:none}
#ca canvas.boot{position:absolute;inset:0;width:100%;height:100%;z-index:25;pointer-events:none} #ca.bye{opacity:0;transform:scale(1.06);transition:opacity 1.1s ease,transform 1.2s cubic-bezier(.5,0,.2,1)}
#ca{will-change:opacity,transform}
#ca canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
#ca .bars:before,#ca .bars:after{content:'';position:absolute;left:0;right:0;height:9vh;background:#000;z-index:3;transition:transform 1.4s cubic-bezier(.6,0,.2,1)}
#ca .bars:before{top:0} #ca .bars:after{bottom:0}
#ca.wide .bars:before{transform:translateY(-100%)} #ca.wide .bars:after{transform:translateY(100%)}
#ca .flash{position:absolute;inset:0;background:#eef4ff;opacity:0;z-index:4;pointer-events:none;transition:opacity .35s ease}
#ca .title{position:absolute;left:0;right:0;bottom:calc(9vh + 26px);text-align:center;z-index:5;font:500 11px/1 Inter,sans-serif;letter-spacing:.6em;color:rgba(200,210,240,.0);transition:color 1.2s ease;text-indent:.6em}
#ca .title.on{color:rgba(200,210,240,.55)}
#ca .cap{position:absolute;left:50%;bottom:calc(9vh + 7vh);transform:translateX(-50%);text-align:center;z-index:5;padding:16px 70px 14px;opacity:0;pointer-events:none;background:radial-gradient(closest-side,rgba(10,12,20,.62),rgba(10,12,20,0));white-space:nowrap}
#ca .cap b{display:block;font:500 clamp(15px,1.75vw,24px)/1 Inter,sans-serif;letter-spacing:.62em;text-indent:.62em;color:#fff;text-shadow:0 0 14px rgba(170,190,255,.55)}
#ca .cap small{display:block;margin-top:9px;font:500 9px/1 Inter,sans-serif;letter-spacing:.4em;text-indent:.4em;color:rgba(220,226,245,.7)}
#ca .outro{position:absolute;inset:0;z-index:6;opacity:0;pointer-events:none;display:flex;flex-direction:column;align-items:center;justify-content:center;background:radial-gradient(ellipse at center,#16204a 0%,#070b1c 55%,#02030a 100%)}
#ca .outro img{width:min(22vmin,150px);height:auto;border-radius:24%;box-shadow:0 0 60px rgba(120,150,255,.65),0 0 140px rgba(150,90,255,.35);will-change:transform}
#ca .outro .ot{margin-top:28px;font:500 clamp(18px,2.4vw,32px)/1 Inter,sans-serif;letter-spacing:.6em;text-indent:.6em;color:#fff;text-shadow:0 0 20px rgba(140,170,255,.8)}
#ca .outro .os{margin-top:12px;font:500 10px/1 Inter,sans-serif;letter-spacing:.42em;text-indent:.42em;color:rgba(210,220,250,.75)}
#ca .outro .or{position:absolute;left:50%;top:50%;width:30vmin;height:30vmin;margin:-15vmin 0 0 -15vmin;border-radius:50%;border:2px solid rgba(170,190,255,.7);box-shadow:0 0 30px rgba(120,150,255,.6),inset 0 0 30px rgba(120,150,255,.3)}
#ca .ring{position:absolute;left:50%;top:50%;width:60vmin;height:60vmin;margin:-30vmin 0 0 -30vmin;border-radius:50%;z-index:4;pointer-events:none;opacity:0;background:conic-gradient(#ff2d55,#ff9f0a,#ffd60a,#30d158,#64d2ff,#0a84ff,#bf5af2,#ff2d55);-webkit-mask:radial-gradient(closest-side,transparent 78%,#000 82%,#000 92%,transparent 97%);mask:radial-gradient(closest-side,transparent 78%,#000 82%,#000 92%,transparent 97%);mix-blend-mode:screen;will-change:transform,opacity}
#ca canvas.gl{z-index:2;pointer-events:none;image-rendering:pixelated}
#ca .wel{position:absolute;left:50%;top:auto;bottom:calc(6vh + 4vh);transform:translateX(-50%);text-align:center;z-index:5;width:min(94vw,980px);pointer-events:none}
#ca .wel .k{font:400 clamp(10px,1.05vw,13px)/1 Inter,sans-serif;letter-spacing:.7em;text-indent:.7em;color:#cfd8f4;opacity:0;filter:blur(8px);transform:translateY(10px);transition:all 1.4s cubic-bezier(.2,.7,.2,1)}
#ca .wel .rule{width:0;height:1px;margin:16px auto 14px;background:linear-gradient(90deg,transparent,rgba(190,205,255,.85),transparent);transition:width 1.6s cubic-bezier(.2,.7,.2,1) .2s}
#ca .wel:before{content:'';position:absolute;left:-6%;right:-6%;top:-35%;bottom:-35%;background:radial-gradient(closest-side,rgba(8,10,18,.72),rgba(8,10,18,0));z-index:-1;opacity:0;transition:opacity 1.4s}
#ca .wel.k1:before{opacity:1}
#ca .wel .t{margin-top:12px;font:500 clamp(24px,3.5vw,50px)/1.05 Inter,-apple-system,'Segoe UI',sans-serif;letter-spacing:.42em;text-indent:.42em;color:#f4f7ff;opacity:0;transform:scale(1.03);transition:opacity 1.2s ease,transform 1.6s cubic-bezier(.2,.7,.2,1);text-shadow:0 0 2px rgba(255,255,255,.6),0 0 24px rgba(120,170,255,.55),0 2px 10px rgba(0,0,0,.6);-webkit-font-smoothing:antialiased}
#ca .wel.k1 .t{opacity:1;transform:none}
#ca .wel .t{position:relative;white-space:nowrap}
#ca .wel .t i{font-style:normal;display:inline-block}
#ca .wel .t .fl{position:absolute;left:50%;top:52%;width:0;height:2px;transform:translate(-50%,-50%);background:linear-gradient(90deg,transparent,rgba(140,180,255,.9) 30%,#fff 50%,rgba(140,180,255,.9) 70%,transparent);box-shadow:0 0 18px 3px rgba(120,160,255,.7);opacity:0;z-index:-1;pointer-events:none}
#ca .wel .t .sh{position:absolute;top:-10%;bottom:-10%;left:-30%;width:9%;background:linear-gradient(100deg,transparent,rgba(255,255,255,.55),transparent);mix-blend-mode:screen;opacity:0;pointer-events:none;filter:blur(2px)}
#ca .wel .t .rg{position:absolute;left:50%;top:50%;width:46vmin;height:46vmin;margin:-23vmin 0 0 -23vmin;border-radius:50%;border:2px solid rgba(200,220,255,.8);box-shadow:0 0 30px rgba(140,170,255,.6),inset 0 0 30px rgba(140,170,255,.4);opacity:0;pointer-events:none;z-index:-1}
#ca.driven .wel *,#ca.driven .wel:before{transition:none!important}
#ca .wel .n{font:500 clamp(12px,1.3vw,17px)/1.1 Inter,sans-serif;letter-spacing:.32em;text-indent:.32em;color:#fff;opacity:0;transform:translateY(6px);transition:all 1.2s cubic-bezier(.2,.7,.2,1);text-shadow:0 1px 8px rgba(0,0,0,.7);word-break:break-word}
#ca .wel .r{display:inline-block;margin-top:12px;font:600 11px/1 Inter,sans-serif;letter-spacing:.5em;text-indent:.5em;color:#d7dcf0;padding:9px 16px;border:1px solid rgba(200,210,255,.35);border-radius:2px;background:rgba(10,14,30,.35);opacity:0;transition:opacity 1.2s ease .5s;backdrop-filter:blur(6px)}
#ca .wel.k1 .k{opacity:1;filter:none;transform:none} #ca .wel.k1 .rule{width:min(420px,60vw)}
#ca .wel.k2 .n{opacity:1;transform:none} #ca .wel.k2 .r{opacity:1}
#ca .ctl{position:absolute;right:18px;bottom:calc(9vh + 14px);z-index:6;display:flex;align-items:center;gap:8px;opacity:.55;transition:opacity .3s}
#ca .ctl:hover,#ca .ctl:focus-within{opacity:1}
#ca .ctl button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:7px;height:34px;padding:0 12px;border-radius:17px;font:600 11px/1 Inter,sans-serif;letter-spacing:.12em;color:#e8ecf8;background:rgba(14,18,34,.55);border:1px solid rgba(190,200,240,.22);backdrop-filter:blur(8px)}
#ca .ctl button:focus-visible{outline:2px solid #9fb3ff;outline-offset:2px}
#ca .ctl button svg{width:15px;height:15px}
#ca .ctl input[type=range]{width:86px;accent-color:#b9c4ff}
#ca .ctl .hint{font:500 11px/1 Inter,sans-serif;color:#c6cdea;letter-spacing:.06em;margin-right:4px;opacity:0;transition:opacity .4s}
#ca .ctl .hint.on{opacity:1}
#ca .black{position:absolute;inset:0;background:#000;z-index:20;opacity:0;pointer-events:none;transition:opacity .85s ease}
#ca .fb{position:absolute;inset:-4%;background-position:center;background-size:cover;opacity:0;transition:opacity 1.2s ease,transform 6s ease-out}
@media (max-width:600px){#ca .ctl input[type=range]{display:none}#ca .bars:before,#ca .bars:after{height:6vh}}
@media (prefers-reduced-motion:reduce){#ca .wel *{transition-duration:.01s!important}}
`;
const ICON = {
    snd: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>',
    mute: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="m22 9-6 6"/><path d="m16 9 6 6"/></svg>',
    full: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/></svg>',
    skip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 4 10 8-10 8z"/><path d="M19 5v14"/></svg>',
};
function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }

function buildOverlay(name, role) {
    if (!document.getElementById('ca-css')) { const s = document.createElement('style'); s.id = 'ca-css'; s.textContent = CSS; document.head.appendChild(s); }
    if (!document.getElementById('ca-font')) { const l = document.createElement('link'); l.id = 'ca-font'; l.rel = 'stylesheet'; l.href = 'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap'; document.head.appendChild(l); }
    const el = document.createElement('div');
    el.id = 'ca'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-label', 'Entering the Vault');
    el.innerHTML = `
      <div class="black" aria-hidden="true"></div><div class="bars" aria-hidden="true"></div><div class="flash" aria-hidden="true"></div>
      <div class="title" aria-hidden="true">ZELPOPHAI VAULT · COSMIC ASCENSION</div>
      <div class="cap" aria-hidden="true"><b></b><small></small></div><div class="outro" aria-hidden="true"><div class="or"></div><div class="or b"></div><img src="${ART}emblem.png" alt=""><div class="ot">VAULT UNLOCKED</div><div class="os">WELCOME BACK, ${esc(name)}</div></div><div class="ring" aria-hidden="true"></div>
      <div class="wel" aria-live="polite" aria-label="Welcome to the Zelpophai Vault, ${esc(name)}, ${esc(role)}"><div class="k">WELCOME TO THE</div><div class="t" aria-hidden="true">${'ZELPOPHAI VAULT'.split('').map((c) => `<i>${c === ' ' ? '&nbsp;' : c}</i>`).join('')}<span class="fl"></span><span class="sh"></span><span class="rg"></span></div><div class="rule"></div><div class="n">${esc(name)}</div><div class="r">${esc(role)}</div></div>
      <div class="ctl">
        <span class="hint" data-hint>Sound is off — tap the speaker</span>
        <button type="button" data-mute aria-label="Mute">${ICON.snd}</button>
        <input type="range" min="0" max="100" step="1" data-vol aria-label="Volume">
        <button type="button" data-full aria-label="Full screen">${ICON.full}</button>
        <button type="button" data-skip aria-label="Skip the intro">${ICON.skip}<span>SKIP · SPACE</span></button>
      </div>`;
    document.body.appendChild(el);
    return el;
}

/* ───────────────────────────── textures made in code ───────────────────────────── */
function glowTexture(stops) {
    const c = document.createElement('canvas'); c.width = c.height = 256;
    const g = c.getContext('2d'), gr = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    stops.forEach(([o, col]) => gr.addColorStop(o, col));
    g.fillStyle = gr; g.fillRect(0, 0, 256, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
// The station's entrance door: a brushed-metal iris plate carrying the Zelpophai emblem.
function doorTexture(emblem) {
    const S = 1024, c = document.createElement('canvas'); c.width = c.height = S;
    const g = c.getContext('2d'), m = S / 2;
    g.save(); g.beginPath(); g.arc(m, m, m - 4, 0, Math.PI * 2); g.clip();
    const base = g.createRadialGradient(m * 0.8, m * 0.7, 40, m, m, m);
    base.addColorStop(0, '#8b93a8'); base.addColorStop(0.45, '#3c4256'); base.addColorStop(1, '#141826');
    g.fillStyle = base; g.fillRect(0, 0, S, S);
    for (let i = 0; i < 900; i++) {   // brushed metal
        const r = Math.random() * m, a = Math.random() * Math.PI * 2;
        g.strokeStyle = `rgba(255,255,255,${Math.random() * 0.05})`; g.lineWidth = 1;
        g.beginPath(); g.arc(m, m, r, a, a + Math.random() * 0.8); g.stroke();
    }
    [[0.96, 'rgba(180,195,255,.55)', 6], [0.82, 'rgba(120,140,255,.35)', 3], [0.42, 'rgba(170,140,255,.55)', 4]].forEach(([r, col, w]) => {
        g.strokeStyle = col; g.lineWidth = w; g.beginPath(); g.arc(m, m, m * r, 0, Math.PI * 2); g.stroke();
    });
    for (let i = 0; i < 12; i++) {   // bolts
        const a = i / 12 * Math.PI * 2, x = m + Math.cos(a) * m * 0.89, y = m + Math.sin(a) * m * 0.89;
        const bg = g.createRadialGradient(x - 4, y - 4, 1, x, y, 16); bg.addColorStop(0, '#dfe5f5'); bg.addColorStop(1, '#2a3042');
        g.fillStyle = bg; g.beginPath(); g.arc(x, y, 14, 0, Math.PI * 2); g.fill();
    }
    g.strokeStyle = 'rgba(0,0,0,.55)'; g.lineWidth = 5; g.beginPath(); g.moveTo(m, 0); g.lineTo(m, S); g.stroke();   // the seam where it splits
    if (emblem) {
        const e = m * 0.62;
        g.shadowColor = 'rgba(150,170,255,.9)'; g.shadowBlur = 50;
        g.drawImage(emblem, m - e / 2, m - e / 2, e, e);
        g.shadowBlur = 0;
    }
    g.restore();
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}

/* ───────────────────────────── the WebGL film ───────────────────────────── */
function createFilm(canvas, Q, imgs) {
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: Q.tier >= 2, powerPreference: 'high-performance', alpha: false });
    // 26.7.13: render to a fixed pixel budget. Before, a 1.75× screen rendered ~6 million pixels a frame through
    // bloom and the light-shaft pass — far too much for most graphics chips, which is what made the film lag.
    const BUDGET = Q.tier >= 2 ? 2.1e6 : Q.tier === 1 ? 1.2e6 : 0.6e6;
    let scale = Math.min(Q.dpr, Math.sqrt(BUDGET / Math.max(1, innerWidth * innerHeight)));
    renderer.setPixelRatio(scale); renderer.setSize(innerWidth, innerHeight, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
    const scene = new THREE.Scene(); scene.background = new THREE.Color(0x000000);
    const camera = new THREE.PerspectiveCamera(58, innerWidth / innerHeight, 0.5, 9000);
    const disposables = [];
    const maxAniso = renderer.capabilities.getMaxAnisotropy ? renderer.capabilities.getMaxAnisotropy() : 4;
    const tex = (img) => { if (!img) return null; const t = new THREE.Texture(img); t.colorSpace = THREE.SRGBColorSpace; t.needsUpdate = true; t.anisotropy = Math.min(16, maxAniso); t.minFilter = THREE.LinearMipmapLinearFilter; disposables.push(t); return t; };
    const [iNeb, iGal, iPlan0, iStat0, iCmd, iEmb, iBand, iWhite, iPrism, iFold, iIntro, iShards, iNeon] = imgs; const iOrbit = null;
    // 26.7.15: high-quality pictures for the station shot (sharper station, a real photographic planet and star field)
    const pick = (f) => imgs[ASSETS.indexOf(f)] || null;
    const iSpace = pick('space-hq.jpg'), iPlan = pick('planet-hq.webp') || iPlan0, iStat = (Q.tier >= 1 && pick('station-hq.webp')) || iStat0;
    const vh = (z) => 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * z;   // visible height at distance z

    // deep-space backdrop that rides with the camera, with a slow drift
    const back = new THREE.Group(); camera.add(back); scene.add(camera);
    let neb = null;
    if (iNeb) {
        const h = vh(6000) * 1.25, w = h * (iNeb.width / iNeb.height);
        const m = new THREE.MeshBasicMaterial({ map: tex(iNeb), transparent: true, opacity: 0, depthWrite: false, toneMapped: true });
        neb = new THREE.Mesh(new THREE.PlaneGeometry(Math.max(w, h * camera.aspect * 1.25), h), m); neb.position.z = -6000; back.add(neb); neb.renderOrder = -3;
        disposables.push(neb.geometry, m);
    }
    // 26.7.15: a crisp photographic Milky Way behind the station shot
    let space = null;
    if (iSpace) {
        const h = vh(6000) * 1.15, w = h * (iSpace.width / iSpace.height);
        const m = new THREE.MeshBasicMaterial({ map: tex(iSpace), transparent: true, opacity: 0, depthWrite: false });
        space = new THREE.Mesh(new THREE.PlaneGeometry(Math.max(w, h * camera.aspect * 1.15), h), m); space.position.z = -5990; back.add(space); space.renderOrder = -3;
        disposables.push(space.geometry, m);
    }
    // 26.7.5: a glittering galactic band in front of the nebula, drifting at its own depth (parallax)
    let band = null;
    if (iBand) {
        const h = vh(4200) * 1.3, w = h * (iBand.width / iBand.height);
        const m = new THREE.MeshBasicMaterial({ map: tex(iBand), transparent: true, opacity: 0, depthWrite: false, blending: THREE.AdditiveBlending });
        band = new THREE.Mesh(new THREE.PlaneGeometry(Math.max(w, h * camera.aspect * 1.3), h), m); band.position.set(0, -200, -4200); back.add(band); band.renderOrder = -2;   // always behind the planet and the station
        disposables.push(band.geometry, m);
    }
    // golden dust: soft bokeh particles drifting past, out of focus when close (depth of field)
    const DN = Q.tier >= 2 ? 1600 : Q.tier === 1 ? 800 : 300, DP = new Float32Array(DN * 3), DC = new Float32Array(DN * 3), DS = new Float32Array(DN);
    function dust(i, any) {
        const z = any ? -(30 + Math.random() * 2400) : -(2200 + Math.random() * 300), spread = Math.tan(THREE.MathUtils.degToRad(38)) * -z;
        DP[i * 3] = (Math.random() * 2 - 1) * spread * 1.7;
        DP[i * 3 + 1] = (-0.35 + (Math.random() + Math.random() + Math.random() - 1.5) * 0.35) * spread;   // a band below the middle, like a galactic plane
        DP[i * 3 + 2] = z;
    }
    for (let i = 0; i < DN; i++) {
        dust(i, true);
        const k = Math.random(), c = k < 0.6 ? [1, 0.72, 0.32] : k < 0.85 ? [1, 0.86, 0.55] : k < 0.95 ? [0.6, 0.75, 1] : [0.9, 0.6, 1];
        const b = 0.5 + Math.random() * 0.8; DC.set([c[0] * b, c[1] * b, c[2] * b], i * 3); DS[i] = 0.6 + Math.random() * 1.8;
    }
    const dg = new THREE.BufferGeometry();
    dg.setAttribute('position', new THREE.BufferAttribute(DP, 3)); dg.setAttribute('aColor', new THREE.BufferAttribute(DC, 3)); dg.setAttribute('aSize', new THREE.BufferAttribute(DS, 1));
    const dm = new THREE.ShaderMaterial({
        uniforms: { uPix: { value: renderer.getPixelRatio() }, uOpacity: { value: 0 }, uTime: { value: 0 } },
        vertexShader: `attribute float aSize; attribute vec3 aColor; uniform float uPix; uniform float uTime; varying vec3 vC; varying float vA; varying float vBokeh;
          void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); gl_Position = projectionMatrix * mv; float d = -mv.z;
            float s = aSize * 900.0 / d; vBokeh = smoothstep(4.0, 26.0, s);
            gl_PointSize = clamp(s, 1.2, 70.0) * uPix;
            vC = aColor * (0.85 + 0.15 * sin(uTime * 2.0 + position.x)); vA = smoothstep(2500.0, 1700.0, d) * mix(1.0, 0.28, vBokeh); }`,
        fragmentShader: `uniform float uOpacity; varying vec3 vC; varying float vA; varying float vBokeh;
          void main(){ vec2 c = gl_PointCoord - 0.5; float r = length(c) * 2.0; if (r > 1.0) discard;
            float core = pow(1.0 - r, 2.2); float disc = smoothstep(1.0, 0.86, r) * (0.55 + 0.45 * smoothstep(0.55, 0.95, r));
            float a = mix(core, disc, vBokeh); gl_FragColor = vec4(vC * 1.35, a * vA * uOpacity); }`,
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const dustPts = new THREE.Points(dg, dm); dustPts.frustumCulled = false; scene.add(dustPts);
    disposables.push(dg, dm);

    // distant galaxies
    const galaxies = [];
    if (iGal) {
        const gt = tex(iGal);
        [[-1400, 620, -5200, 520, 0.4], [1700, -520, -5600, 360, -0.6], [600, 900, -5800, 240, 1.2]].forEach(([x, y, z, s, r]) => {
            const m = new THREE.SpriteMaterial({ map: gt, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, rotation: r });
            const sp = new THREE.Sprite(m); sp.position.set(x, y, z); sp.scale.set(s * 1.8, s, 1); scene.add(sp); galaxies.push(sp); sp.renderOrder = -1; disposables.push(m);
        });
    }

    // stars: soft points that stretch into hyperspace streaks
    const N = Q.stars, P = new Float32Array(N * 3), C = new Float32Array(N * 3), SZ = new Float32Array(N), L = new Float32Array(N * 6), LC = new Float32Array(N * 6), TINT = new Float32Array(N * 3);
    const FAR = 2600;
    function spawn(i, anyDepth) {
        const z = anyDepth ? -(20 + Math.random() * FAR) : -(FAR * (0.85 + Math.random() * 0.15));
        const spread = Math.tan(THREE.MathUtils.degToRad(40)) * -z;
        P[i * 3] = (Math.random() * 2 - 1) * spread * Math.max(1.2, camera.aspect); P[i * 3 + 1] = (Math.random() * 2 - 1) * spread; P[i * 3 + 2] = z;
    }
    for (let i = 0; i < N; i++) {
        spawn(i, true);
        const k = Math.random(), b = 0.55 + Math.random() * 0.45;
        const col = k < 0.62 ? [1, 1, 1] : k < 0.86 ? [0.78, 0.86, 1] : k < 0.96 ? [1, 0.92, 0.8] : [0.85, 0.75, 1];
        C[i * 3] = col[0] * b; C[i * 3 + 1] = col[1] * b; C[i * 3 + 2] = col[2] * b;
        const tk = Math.random(); const tint = tk < 0.45 ? [0.55, 0.75, 1] : tk < 0.75 ? [0.75, 0.6, 1] : tk < 0.93 ? [1, 1, 1] : [0.6, 1, 0.95];
        TINT[i * 3] = tint[0]; TINT[i * 3 + 1] = tint[1]; TINT[i * 3 + 2] = tint[2];
        SZ[i] = Math.random() < 0.97 ? 0.6 + Math.random() * 1.2 : 2 + Math.random() * 2.5;
    }
    const pg = new THREE.BufferGeometry();
    pg.setAttribute('position', new THREE.BufferAttribute(P, 3)); pg.setAttribute('aColor', new THREE.BufferAttribute(C, 3)); pg.setAttribute('aSize', new THREE.BufferAttribute(SZ, 1));
    const pm = new THREE.ShaderMaterial({
        uniforms: { uPix: { value: renderer.getPixelRatio() }, uOpacity: { value: 0 }, uTime: { value: 0 } },
        vertexShader: `attribute float aSize; attribute vec3 aColor; uniform float uPix; uniform float uTime; varying vec3 vC; varying float vA;
          void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); gl_Position = projectionMatrix * mv; float d = -mv.z;
            gl_PointSize = clamp(aSize * uPix * 520.0 / d, 0.8 * uPix, 7.0 * uPix);
            float tw = 0.82 + 0.18 * sin(uTime * (1.3 + fract(aSize * 7.1) * 2.0) + position.x * 0.07);
            vC = aColor * tw; vA = smoothstep(${FAR.toFixed(1)}, ${(FAR * 0.7).toFixed(1)}, d); }`,
        fragmentShader: `uniform float uOpacity; varying vec3 vC; varying float vA;
          void main(){ vec2 c = gl_PointCoord - 0.5; float r = length(c); float a = smoothstep(0.5, 0.0, r); a *= a; gl_FragColor = vec4(vC * 1.25, a * vA * uOpacity); }`,
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    const points = new THREE.Points(pg, pm); points.frustumCulled = false; scene.add(points);
    const lg = new THREE.BufferGeometry();
    lg.setAttribute('position', new THREE.BufferAttribute(L, 3)); lg.setAttribute('color', new THREE.BufferAttribute(LC, 3));
    const lm = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const lines = new THREE.LineSegments(lg, lm); lines.frustumCulled = false; scene.add(lines);
    disposables.push(pg, pm, lg, lm);

    // the bright heart of hyperspace
    const coreTex = glowTexture([[0, 'rgba(255,255,255,1)'], [0.08, 'rgba(225,238,255,.95)'], [0.25, 'rgba(140,175,255,.45)'], [0.55, 'rgba(110,90,255,.12)'], [1, 'rgba(0,0,0,0)']]);
    disposables.push(coreTex);
    const coreM = new THREE.SpriteMaterial({ map: coreTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const core = new THREE.Sprite(coreM); core.position.set(0, 0, -1500); core.scale.set(900, 900, 1); scene.add(core); disposables.push(coreM);

    // the planet and the station
    const world = new THREE.Group(); scene.add(world); world.visible = false;
    let planet = null;
    if (iPlan) {
        const m = new THREE.MeshBasicMaterial({ map: tex(iPlan), transparent: true, depthWrite: false, color: iPlan === iPlan0 ? 0xffffff : 0x9ea4b0 });   // the photo planet is toned down so its sunlit side doesn't bloom out
        const s = iPlan === iPlan0 ? 2600 : 2900; planet = new THREE.Mesh(new THREE.PlaneGeometry(s * iPlan.width / iPlan.height, s), m);
        planet.position.set(-2300, -900, -5200); world.add(planet); disposables.push(planet.geometry, m);
    }
    const station = new THREE.Group(); world.add(station);
    const ringSpin = new THREE.Group(); ringSpin.position.y = -9; station.add(ringSpin);
    let stW = 1200;
    if (iStat) {
        const m = new THREE.MeshBasicMaterial({ map: tex(iStat), transparent: true, depthWrite: false, color: 0xc9ccd4 });   // a touch darker so the bloom only catches the lights
        const s = 1200; stW = s * iStat.width / iStat.height;
        // the ring turns slowly around its hub, like a real rotating station (the door stays still)
        const mesh = new THREE.Mesh(new THREE.PlaneGeometry(stW, s), m); mesh.position.y = 9; ringSpin.add(mesh); disposables.push(mesh.geometry, m);
    }
    const lightTex = glowTexture([[0, 'rgba(255,255,255,1)'], [0.2, 'rgba(220,232,255,.95)'], [0.45, 'rgba(130,160,255,.4)'], [1, 'rgba(0,0,0,0)']]);
    disposables.push(lightTex);
    const lightM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0.22, blending: THREE.AdditiveBlending, depthWrite: false });
    const HUB_Y = -9;   // the docking entrance sits just below the middle of the station picture
    const light = new THREE.Sprite(lightM); light.scale.set(520, 520, 1); light.position.set(0, HUB_Y, 1); station.add(light); disposables.push(lightM);
    // the door: two halves of one plate so it can open
    const DOOR = 150, doorT = doorTexture(iEmb); disposables.push(doorT);
    const halves = [0, 1].map((side) => {
        const g = new THREE.PlaneGeometry(DOOR / 2, DOOR);
        const uv = g.attributes.uv; for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * 0.5 + side * 0.5);
        const m = new THREE.MeshBasicMaterial({ map: doorT, transparent: true, depthWrite: false });
        const mesh = new THREE.Mesh(g, m); mesh.position.set((side ? 1 : -1) * DOOR / 4, HUB_Y, 2); station.add(mesh); disposables.push(g, m); return mesh;
    });
    const emM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0x9fb0ff });
    const emGlow = new THREE.Sprite(emM); emGlow.scale.set(240, 240, 1); emGlow.position.set(0, HUB_Y, 3); station.add(emGlow); disposables.push(emM);

    // docking tunnel: heavy metal ribs lit by a lamp that travels with us, with light strips between
    const tunnel = new THREE.Group(); scene.add(tunnel); tunnel.visible = false;
    const amb = new THREE.AmbientLight(0x3a4060, 0.35), lamp = new THREE.PointLight(0xc4ceff, 5000, 0, 2), lamp2 = new THREE.PointLight(0x9a7cff, 12000, 0, 2);
    lamp.position.set(0, 0, -30); lamp2.position.set(0, 0, -420); scene.add(amb); scene.add(lamp); scene.add(lamp2);
    const RINGS = 30, ringGap = 80;
    const ribG = new THREE.TorusGeometry(62, 5, 14, 72), stripG = new THREE.TorusGeometry(55, 0.7, 6, 96);
    disposables.push(ribG, stripG);
    for (let i = 0; i < RINGS; i++) {
        const m = new THREE.MeshStandardMaterial({ color: 0x5a6280, metalness: 0.8, roughness: 0.4, transparent: true, opacity: 1 });
        const r = new THREE.Mesh(ribG, m); r.position.z = -i * ringGap - 60; r.userData.base = r.position.z; tunnel.add(r); disposables.push(m);
        if (i % 2 === 0) {
            const sm = new THREE.MeshBasicMaterial({ color: new THREE.Color().setHSL(i % 4 === 0 ? 0.7 : 0.6, 0.85, 0.7), transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false });
            const st = new THREE.Mesh(stripG, sm); st.position.z = r.position.z - ringGap / 2; st.userData.base = st.position.z; tunnel.add(st); disposables.push(sm);
        }
    }
    const endM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const endGlow = new THREE.Sprite(endM); endGlow.position.z = -RINGS * ringGap; endGlow.scale.set(900, 900, 1); tunnel.add(endGlow); disposables.push(endM);

    // command centre
    let cmd = null;
    if (iCmd) {
        const m = new THREE.MeshBasicMaterial({ map: tex(iCmd), transparent: true, opacity: 0, depthWrite: false });
        cmd = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), m); cmd.position.z = -60; camera.add(cmd); disposables.push(cmd.geometry, m);
    }
    // 26.7.6: the epic opening — a sun rises over the planet's rim in the window, with an anamorphic lens streak
    const sunM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0xfff1dc });
    const sun = new THREE.Sprite(sunM); sun.position.z = -59.5; camera.add(sun); disposables.push(sunM);
    const streakTex = glowTexture([[0, 'rgba(255,255,255,1)'], [0.35, 'rgba(170,200,255,.55)'], [1, 'rgba(0,0,0,0)']]); disposables.push(streakTex);
    const strM = new THREE.SpriteMaterial({ map: streakTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0x9fc0ff });
    const streak = new THREE.Sprite(strM); streak.position.z = -59.4; camera.add(streak); disposables.push(strM);
    const sunAt = new THREE.Vector3();
    function fitCmd(scale) {
        if (!cmd || !iCmd) return;
        const h = vh(60), w = h * camera.aspect, ia = iCmd.width / iCmd.height;
        const W = Math.max(w, h * ia), H = W / ia;
        cmd.scale.set(W * scale, H * scale, 1);
    }
    // 26.7.8: the folded finale, shot on real pictures — a white tesseract void, a rainbow prism tunnel,
    // and the folded city with its ring of light — each a full-screen plate that the camera moves through
    function plate(img, z) {
        if (!img) return null;
        const m = new THREE.MeshBasicMaterial({ map: tex(img), transparent: true, opacity: 0, depthWrite: false });
        const p = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), m); p.position.z = z; p.userData.ia = img.width / img.height; p.visible = false; camera.add(p); disposables.push(p.geometry, m);
        return p;
    }
    function fit(p, scale, ox, oy) {
        const z = -p.position.z, h = vh(z), w = h * camera.aspect, ia = p.userData.ia;
        const W = Math.max(w, h * ia) * scale, H = W / ia;
        p.scale.set(W, H, 1); p.position.x = (ox || 0) * w; p.position.y = (oy || 0) * h;
    }
    const pWhite = plate(iWhite, -58), pFold = plate(iFold, -56), pIntro = plate(iIntro, -55), pOrbit = plate(iOrbit, -55.5);
    const DOCK = 9.0;
    // the hub's light that swallows the camera as it dives into the station
    const hubM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0xdfeaff });
    const hub = new THREE.Sprite(hubM); hub.position.set(0, 0, -55.4); camera.add(hub); disposables.push(hubM);
    // 26.7.13: the wormhole between the station and the command deck — a shader tunnel whose walls are the
    // real galaxy and nebula pictures, twisting and pouring past towards a blinding light at the far end
    const wrap = (img) => { if (!img) return null; const t = new THREE.Texture(img); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.needsUpdate = true; disposables.push(t); return t; };
    const whM = new THREE.ShaderMaterial({
        uniforms: { tA: { value: wrap(iBand) }, tB: { value: wrap(iNeb) }, uT: { value: 0 }, uAsp: { value: camera.aspect }, uO: { value: 0 }, uP: { value: 0 }, uTw: { value: 0 }, uRot: { value: 0 } },
        vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
        fragmentShader: `uniform sampler2D tA; uniform sampler2D tB; uniform float uT; uniform float uAsp; uniform float uO; uniform float uP; uniform float uTw; uniform float uRot; varying vec2 vUv;
          void main(){
            vec2 p = (vUv - 0.5) * vec2(uAsp, 1.0); float r = length(p) + 1e-4; float a = atan(p.y, p.x) / 6.2831853 + uRot;
            float z = 0.32 / r;                                   // depth down the tunnel
            float tw = uTw * z * 0.08;                            // the walls twist the deeper you look
            vec2 q = vec2(a * 2.0 + tw + uT * 0.06, z * 0.55 + uT * 1.9);
            vec3 c1 = texture2D(tA, q).rgb, c2 = texture2D(tB, q * vec2(1.0, 0.6) + vec2(0.37, uT * 0.5)).rgb;
            vec3 col = mix(c1, c2, 0.45 + 0.25 * sin(z * 2.0 - uT * 3.0)) * vec3(0.75, 0.85, 1.35);
            float rib = pow(abs(sin(z * 5.0 - uT * 14.0)), 24.0);                 // rings of light rushing past
            float str = pow(abs(sin(a * 6.2831853 * 11.0 + tw * 6.0)), 140.0) * smoothstep(0.05, 0.5, r);   // streaks along the walls
            col += vec3(0.55, 0.7, 1.0) * rib * 0.28 * smoothstep(0.08, 0.4, r) + vec3(0.8, 0.75, 1.0) * str * 0.18;
            col *= smoothstep(0.0, 0.18, r) * 0.9 + 0.1;
            col += vec3(0.95, 0.92, 1.0) * exp(-r * 16.0) * 1.1;                // the bright far end
            col += vec3(0.45, 0.35, 1.0) * smoothstep(0.55, 1.2, r) * 0.35;       // violet rim
            col *= 1.0 + uP * 0.7;
            gl_FragColor = vec4(col * uO, uO);
          }`,
        transparent: true, depthWrite: false,
    });
    const worm = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), whM); worm.position.z = -30; worm.visible = false; camera.add(worm); disposables.push(worm.geometry, whM);
    // 26.7.10: the ascension is cut at random — a new random schedule every time the film plays:
    // extra cuts between the beats, a random picture each time, zooming in or out, spinning, mirrored,
    // panned, a random colour, now and then an inverted or white flash frame
    const ascPlates = [plate(iPrism, -57), plate(iShards, -57.1), plate(iNeon, -57.2)].filter(Boolean);
    const R = Math.random, rnd = (a, b) => a + R() * (b - a);
    const ascSegs = [];
    if (ascPlates.length) {
        const bounds = [...CUTS, T.folded]; let prev = -1;
        for (let i = 0; i < bounds.length - 1; i++) {
            const a0 = bounds[i], b0 = bounds[i + 1], n = Math.max(1, Math.min(4, Math.floor((b0 - a0) / 0.13 * R()) || 1));
            const cutsIn = [a0]; for (let k = 1; k < n; k++) cutsIn.push(a0 + (b0 - a0) * (k / n + rnd(-0.08, 0.08)));
            cutsIn.push(b0);
            for (let k = 0; k < cutsIn.length - 1; k++) {
                let pi = Math.floor(R() * ascPlates.length); if (pi === prev && ascPlates.length > 1) pi = (pi + 1 + Math.floor(R() * (ascPlates.length - 1))) % ascPlates.length; prev = pi;
                const z0 = rnd(1.05, 1.45), zin = R() < 0.7;
                ascSegs.push({ a: cutsIn[k], b: cutsIn[k + 1], p: ascPlates[pi], z0, z1: zin ? z0 * rnd(1.15, 1.45) : z0 * rnd(0.8, 0.9), r0: rnd(-0.45, 0.45), rv: rnd(-0.7, 0.7),
                    fx: R() < 0.4 ? -1 : 1, fy: R() < 0.15 ? -1 : 1, px: rnd(-0.07, 0.07), py: rnd(-0.06, 0.06), hue: R() < 0.55 ? 0 : rnd(-0.7, 0.7), inv: R() < 0.05, flash: R() < 0.1 });   // mostly true colour, so the pictures read clearly
            }
        }
    }
    let ascNow = null;
    // the opening: a real orbital sunrise, the camera rising off the planet as the sun breaks the horizon
    const iSunM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0xffe2b8 });
    const iSun = new THREE.Sprite(iSunM); iSun.position.z = -54.5; camera.add(iSun); disposables.push(iSunM);
    const iStrM = new THREE.SpriteMaterial({ map: lightTex, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false, color: 0x9fc0ff });
    const iStr = new THREE.Sprite(iStrM); iStr.position.z = -54.4; camera.add(iStr); disposables.push(iStrM);
    const iSunAt = new THREE.Vector3();
    // a golden tesseract (a 4-D cube) of light, slowly turning through the fourth dimension
    const TV = []; for (let i = 0; i < 16; i++) TV.push([i & 1 ? 1 : -1, i & 2 ? 1 : -1, i & 4 ? 1 : -1, i & 8 ? 1 : -1]);
    const TE = []; for (let a = 0; a < 16; a++) for (let b = a + 1; b < 16; b++) { const d = a ^ b; if (d && !(d & (d - 1))) TE.push([a, b]); }
    const tg = new THREE.BufferGeometry(), TP = new Float32Array(TE.length * 6); tg.setAttribute('position', new THREE.BufferAttribute(TP, 3));
    const tm = new THREE.LineBasicMaterial({ color: 0xffd27a, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const tess = new THREE.LineSegments(tg, tm); tess.position.z = -40; tess.frustumCulled = false; tess.visible = false; camera.add(tess); disposables.push(tg, tm);
    function tesseract(t, size, cx, cy) {
        const a = t * 0.45, b = t * 0.3, ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
        const P = TV.map(([x, y, z, w]) => { const x1 = x * ca - w * sa, w1 = x * sa + w * ca, y1 = y * cb - w1 * sb, w2 = y * sb + w1 * cb; const k = 1 / (2.6 - w2); const z1 = z * Math.cos(t * 0.2) - x1 * Math.sin(t * 0.2), x2 = z * Math.sin(t * 0.2) + x1 * Math.cos(t * 0.2); return [x2 * k * size + cx, y1 * k * size + cy, z1 * k * size]; });
        TE.forEach(([u, v], i) => { TP.set(P[u], i * 6); TP.set(P[v], i * 6 + 3); });
        tg.attributes.position.needsUpdate = true;
    }

    // post-processing: bloom for the light sources
    let composer = null, bloom = null, grade = null;
    const lightV = new THREE.Vector3();
    if (Q.bloom) {
        composer = new EffectComposer(renderer);
        composer.setPixelRatio(scale);
        composer.setSize(innerWidth, innerHeight);
        composer.addPass(new RenderPass(scene, camera));
        bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.8, 0.5, 0.6);
        composer.addPass(bloom);
        composer.addPass(new OutputPass());
        // 26.7.5: the film look — light shafts from the brightest source, a colour grade (deep teal-blue
        // shadows, warm highlights), slight lens fringing at the edges, vignette and fine film grain
        grade = new ShaderPass({
            uniforms: { tDiffuse: { value: null }, uLight: { value: new THREE.Vector2(0.5, 0.5) }, uRays: { value: 0 }, uTime: { value: 0 }, uCA: { value: 0.0015 }, uGrain: { value: 0.035 }, uAspect: { value: camera.aspect }, uGlitch: { value: 0 }, uSeed: { value: 0 }, uHue: { value: 0 }, uPoster: { value: 0 }, uWhite: { value: 0 }, uInvert: { value: 0 } },
            vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
            fragmentShader: `uniform sampler2D tDiffuse; uniform vec2 uLight; uniform float uRays; uniform float uTime; uniform float uCA; uniform float uGrain; uniform float uAspect; uniform float uGlitch; uniform float uSeed; uniform float uHue; uniform float uPoster; uniform float uWhite; uniform float uInvert; varying vec2 vUv;
              vec3 hsv(float h){ return clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0); }
              vec3 hueRot(vec3 c, float a){ const vec3 k = vec3(0.57735); float ca = cos(a); return c * ca + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - ca); }
              float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453); }
              void main(){
                vec2 uv = vUv;
                if (uGlitch > 0.001) {        // tear the frame into shifted horizontal slices (no read-back, all on the GPU)
                  float band = floor(uv.y * 34.0 + uSeed * 7.0), r = h(vec2(band, floor(uSeed * 13.0)));
                  if (r > 0.55) uv.x += (h(vec2(band, uSeed)) - 0.5) * 0.35 * uGlitch;
                  uv.x = fract(uv.x);
                }
                vec2 dir = uv - 0.5; float dist = length(dir * vec2(uAspect, 1.0));
                float ca = uCA + uGlitch * 0.012;
                vec3 col = vec3(texture2D(tDiffuse, uv - dir * ca * dist * 2.0 - vec2(uGlitch * 0.008, 0.0)).r, texture2D(tDiffuse, uv).g, texture2D(tDiffuse, uv + dir * ca * dist * 2.0 + vec2(uGlitch * 0.008, 0.0)).b);
                if (uHue != 0.0) col = max(hueRot(col, uHue), 0.0);
                if (uPoster > 0.001) {        // the psychedelic rainbow posterise from the original's big moments
                  float lp = dot(col, vec3(0.299, 0.587, 0.114));
                  vec3 rb = hsv(fract(lp * 3.0 + uTime * 0.8 + vUv.x * 0.5)) * (0.35 + lp * 0.9);
                  col = mix(col, rb, uPoster);
                }
                if (uRays > 0.001) {
                  vec2 st = (vUv - uLight) / float(${Q.tier >= 2 ? 18 : 10}) * 0.9; vec2 p = vUv; float w = 1.0; vec3 acc = vec3(0.0);
                  for (int i = 0; i < ${Q.tier >= 2 ? 18 : 10}; i++) { p -= st; vec3 s = texture2D(tDiffuse, p).rgb; acc += max(s - 0.55, 0.0) * w; w *= 0.91; }
                  col += acc * uRays * 0.09 * vec3(0.85, 0.92, 1.0);
                }
                col = clamp(col, 0.0, 1.0);                                        // keep the grade stable on very bright light
                float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
                col = mix(vec3(l), col, 1.14);                                     // a little richer colour
                col = mix(col * vec3(0.88, 0.97, 1.12), col * vec3(1.06, 1.0, 0.93), smoothstep(0.15, 0.85, l));   // teal shadows, warm highlights
                col = col * col * (3.0 - 2.0 * col) * 0.35 + col * 0.65;          // gentle S-curve
                col *= mix(1.0, smoothstep(1.25, 0.35, dist), 0.55);               // vignette
                col += (h(vUv * 1024.0 + fract(uTime * 7.13)) - 0.5) * uGrain;     // film grain
                col = mix(col, 1.0 - col, uInvert);
                col = mix(col, vec3(1.0), uWhite);
                gl_FragColor = vec4(col, 1.0);
              }`,
        });
        composer.addPass(grade);
    }

    function resize() {
        camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
        renderer.setSize(innerWidth, innerHeight, false);
        if (composer) composer.setSize(innerWidth, innerHeight);
        if (grade) grade.uniforms.uAspect.value = camera.aspect;
    }

    // speed of travel (world units per second) through the film
    function speedAt(t) {
        if (t < T.accel) return 22;
        if (t < T.hyper) return lerp(22, 700, easeIn(span(t, T.accel, T.hyper)));
        if (t < T.hyperPeak) return lerp(700, 5200, ease(span(t, T.hyper, T.hyperPeak)));
        if (t < T.emerge) return lerp(5200, 3800, span(t, T.hyperPeak, T.emerge));
        return lerp(320, 30, ease(span(t, T.emerge, T.emerge + 1.2)));
    }

    let last = 0, shake = 0;
    function frame(t, dt) {
        const v = speedAt(t);
        const hyperK = t < T.hyper ? span(t, T.accel + 1.0, T.hyper) * 0.35 : t < T.emerge ? 1 : Math.max(0, 1 - (t - T.emerge) / 0.35);
        const punch = pulseAt(t);
        // backdrop
        const reveal = ease(span(t, T.reveal, T.reveal + 0.5));   // the stars cut in on the beat
        const spaceK = space ? span(t, T.emerge - 0.4, T.emerge + 0.3) * (1 - span(t, T.enter - 0.1, T.enter + 0.2)) : 0;
        if (space) { space.visible = spaceK > 0.001; space.material.opacity = spaceK; space.position.x = Math.sin(t * 0.07) * 60; space.rotation.z = -0.02 + t * 0.002; }
        if (neb) { neb.material.opacity = reveal * (1 - hyperK * 0.75) * (1 - spaceK) * (t > T.enter + 0.2 ? 0 : 1); neb.rotation.z = t * 0.004; neb.position.x = Math.sin(t * 0.07) * 60; }
        if (band) { band.material.opacity = reveal * 0.85 * (1 - hyperK * 0.85) * (1 - 0.8 * spaceK) * (t > T.enter + 0.2 ? 0 : 1); band.position.x = Math.sin(t * 0.09) * 140 - t * 6; band.rotation.z = -0.04 + t * 0.002; }
        {   // golden dust
            const dv = v * (hyperK > 0.5 ? 0.4 : 0.9);
            for (let i = 0; i < DN; i++) { let z = DP[i * 3 + 2] + dv * dt; if (z > -8) { dust(i, false); z = DP[i * 3 + 2]; } DP[i * 3 + 2] = z; }
            dg.attributes.position.needsUpdate = true;
            dm.uniforms.uOpacity.value = reveal * (1 - hyperK) * (t > T.enter ? 0 : 1) * (t > T.emerge ? 0.85 : 1);
            dm.uniforms.uTime.value = t;
            dustPts.visible = t < T.enter + 0.1;
        }
        galaxies.forEach((g, i) => { g.material.opacity = reveal * 0.55 * (1 - hyperK) * (t > T.enter ? 0 : 1); g.position.z += v * dt * 0.02; if (g.position.z > -800) g.position.z = -5800; g.material.rotation += dt * 0.01 * (i % 2 ? -1 : 1); });
        // stars and streaks
        const inSpace = t < T.enter + 0.2;
        points.visible = lines.visible = inSpace;
        if (inSpace) {
            const len = clamp(v * 0.055, 0, 1400), lineK = clamp((v - 140) / 1200, 0, 1);
            for (let i = 0; i < N; i++) {
                let z = P[i * 3 + 2] + v * dt;
                if (z > -6) { spawn(i, false); z = P[i * 3 + 2]; }
                P[i * 3 + 2] = z;
                const x = P[i * 3], y = P[i * 3 + 1], j = i * 6;
                L[j] = x; L[j + 1] = y; L[j + 2] = z; L[j + 3] = x; L[j + 4] = y; L[j + 5] = z - len;
                const fade = clamp((FAR + z) / 500, 0, 1) * (0.8 + 0.6 * lineK);
                const r = lerp(C[i * 3], TINT[i * 3], lineK), g = lerp(C[i * 3 + 1], TINT[i * 3 + 1], lineK), b = lerp(C[i * 3 + 2], TINT[i * 3 + 2], lineK);
                LC[j] = r * fade; LC[j + 1] = g * fade; LC[j + 2] = b * fade; LC[j + 3] = 0; LC[j + 4] = 0; LC[j + 5] = 0;
            }
            pg.attributes.position.needsUpdate = true; lg.attributes.position.needsUpdate = true; lg.attributes.color.needsUpdate = true;
            pm.uniforms.uOpacity.value = reveal * (1 - lineK * 0.85) * (t > T.enter ? Math.max(0, 1 - (t - T.enter) * 4) : 1);
            pm.uniforms.uTime.value = t;
            lm.opacity = lineK * 0.85 * (t > T.enter ? 0 : 1);
        }
        coreM.opacity = hyperK * (0.42 + 0.06 * Math.sin(t * 9)) * (t < T.emerge ? 1 : 0);
        core.scale.setScalar(700 + hyperK * 900 + Math.sin(t * 13) * 40);

        // the station sequence
        world.visible = t > T.emerge - 0.05 && t < T.enter + 0.6;   // 26.7.14: back to the original station (with the Zelpophai door)
        if (world.visible) {
            const k = span(t, T.emerge, T.enter);                       // 0 → 1 across the approach
            const zz = lerp(-4600, -70, Math.pow(ease(k), 1.35));
            station.position.set(lerp(260, 0, ease(k)), lerp(60, 0, ease(k)), zz);
            station.rotation.z = lerp(-0.12, 0, ease(k));
            ringSpin.rotation.z = (t - T.emerge) * 0.07;
            if (planet) { planet.position.z = lerp(-5600, -3900, k); planet.position.x = lerp(-2100, -2700, k); planet.visible = t < T.enter; }
            light.material.opacity = 0.22 + 0.5 * span(t, T.approach, T.enter);
            emM.opacity = 0.12 + 0.35 * span(t, T.approach, T.open) * (0.75 + 0.25 * Math.sin(t * 6));
            const open = ease(span(t, T.open, T.enter - 0.15));
            halves[0].position.x = -DOOR / 4 - open * DOOR * 0.62; halves[1].position.x = DOOR / 4 + open * DOOR * 0.62;
            light.scale.setScalar(380 + open * 160); light.material.opacity = Math.min(0.5, light.material.opacity);
            // after the door opens, everything but the light falls away as we pass through
            if (t > T.enter) station.position.z = lerp(-70, 120, span(t, T.enter, T.enter + 0.5));
        }
        // tunnel
        tunnel.visible = false; amb.visible = lamp.visible = lamp2.visible = false;   // replaced by the wormhole
        hub.visible = false;
        worm.visible = t > T.enter - 0.12 && t < T.command + 0.25;
        if (worm.visible) {
            const h = vh(30) * 1.1; worm.scale.set(h * camera.aspect * 1.05, h, 1);
            whM.uniforms.uAsp.value = camera.aspect; whM.uniforms.uT.value = t - T.enter;
            whM.uniforms.uO.value = ease(span(t, T.enter - 0.12, T.enter + 0.15)) * (1 - ease(span(t, T.command - 0.1, T.command + 0.25)));
            whM.uniforms.uP.value = punch; whM.uniforms.uTw.value = 6 * Math.sin((t - T.enter) * 1.3);
            whM.uniforms.uRot.value = (t - T.enter) * 0.08;   // the tunnel turns (inside the shader, so no edges ever show)
        }
        if (tunnel.visible) {
            const tk = span(t, T.enter, T.command), travel = tk * RINGS * ringGap * 0.9;
            tunnel.children.forEach((r) => { if (r.userData.base !== undefined) { r.position.z = r.userData.base + travel; r.visible = r.position.z < 30; r.material.opacity = clamp(1 + r.position.z / 1900, 0, 1) * clamp(-r.position.z / 50, 0, 1); } });
            endGlow.position.z = -RINGS * ringGap + travel * 0.6; endM.opacity = 0.3 + 0.7 * tk;
            tunnel.rotation.z = t * 0.25;
        }
        // command centre
        if (cmd) {
            const ck = span(t, T.command - 0.05, T.command + 0.9);
            cmd.visible = t > T.command - 0.1 && t < T.whiteFold + 0.6;
            cmd.material.opacity = ease(ck) * (1 - ease(span(t, T.whiteFold, T.whiteFold + 0.5)));
            fitCmd(lerp(1.12, 1.0, ease(span(t, T.command, T.whiteFold))));
            cmd.position.y = lerp(-1.4, 0.6, ease(span(t, T.command, T.whiteFold)));
            // the planet's top rim in the picture sits 11% above the middle
            sun.position.set(cmd.position.x, cmd.position.y + cmd.scale.y * 0.115, -59.5); streak.position.copy(sun.position); streak.position.z = -59.4;
            const inCmd = t > T.command && t < T.whiteFold ? 1 - span(t, T.whiteFold - 0.4, T.whiteFold) : 0;
            const rise = ease(span(t, T.sunrise - 0.25, T.sunrise + 0.5)), glow = rise * (0.75 + 0.25 * Math.exp(-Math.max(0, t - T.sunrise) * 1.6));
            sunM.opacity = inCmd * (0.08 * ease(span(t, T.command + 0.8, T.sunrise)) + glow * 0.75);
            sun.scale.setScalar(3 + rise * 7 + punch * 2);
            const sk = Math.max(ease(span(t, T.command + 1.0, T.command + 1.8)) * 0.35, glow);
            strM.opacity = inCmd * sk * 0.9;
            streak.scale.set(18 + 95 * sk, 1.1 + 1.6 * glow, 1);
            sunAt.copy(sun.position).applyMatrix4(camera.matrixWorld).project(camera);
        }
        // the white tesseract void (and the SEVERED tear across it)
        if (pWhite) {
            pWhite.visible = t > T.whiteFold - 0.1 && t < T.ascend + 0.2;
            pWhite.material.opacity = ease(span(t, T.whiteFold - 0.05, T.whiteFold + 0.45));
            fit(pWhite, lerp(1.04, 1.22, span(t, T.whiteFold, T.ascend)), Math.sin(t * 0.4) * 0.02, 0);
            pWhite.rotation.z = lerp(0.02, -0.05, span(t, T.whiteFold, T.ascend));
        }
        // ascension: random cuts (see ascSegs)
        ascNow = null;
        ascPlates.forEach((pl) => { pl.visible = false; });
        if (t > T.ascend - 0.05 && t < T.folded + 0.1 && ascSegs.length) {
            const g = ascSegs.find((x) => t >= x.a && t < x.b) || (t < T.ascend ? ascSegs[0] : ascSegs[ascSegs.length - 1]);
            ascNow = g; const k = span(t, g.a, g.b), pl = g.p;
            pl.visible = true;
            pl.material.opacity = t < T.folded - 0.15 ? 1 : 1 - span(t, T.folded - 0.15, T.folded);
            fit(pl, lerp(g.z0, g.z1, ease(k)) + (t > T.ring ? span(t, T.ring, T.folded) * 1.5 : 0), g.px, g.py);
            pl.scale.x *= g.fx; pl.scale.y *= g.fy;
            pl.rotation.z = g.r0 + g.rv * (t - g.a) + (t > T.ring ? t * 1.4 : 0);
        }
        // dropping out of hyperspace: a real wide shot of Zelpophai Station above its planet, pushing in on the hub
        if (pOrbit) {
            pOrbit.visible = false;   // the second (photo) station is no longer used
            if (pOrbit.visible) {
                const ok = span(t, T.emerge, T.enter);
                pOrbit.material.opacity = 1;
                // a slow drift towards the station, then the camera dives straight into its glowing hub
                const z = t < T.approach ? lerp(1.04, 1.32, ease(span(t, T.emerge, T.approach))) : lerp(1.32, 9.0, Math.pow(span(t, T.approach, T.enter), 2.3));
                fit(pOrbit, z, 0, 0);
                pOrbit.position.x = -(0.494 - 0.5) * pOrbit.scale.x; pOrbit.position.y = -(0.5 - 0.48) * pOrbit.scale.y;   // keep the hub in the middle
                pOrbit.rotation.z = lerp(0.03, -0.02, ok);
                hubM.opacity = Math.pow(span(t, T.enter - 0.5, T.enter), 2) * 0.7; hub.scale.setScalar(4 + 40 * Math.pow(span(t, T.enter - 0.5, T.enter), 2));
            }
        }
        // the opening sunrise
        if (pIntro) {
            pIntro.visible = t < T.accel + 0.05;
            if (pIntro.visible) {
                const ik = span(t, 0, T.accel);
                pIntro.material.opacity = ease(span(t, 0.05, 0.9));
                fit(pIntro, lerp(1.2, 1.06, ease(ik)), 0, lerp(0.03, -0.06, ease(ik)));
                const sx = pIntro.position.x + (0.4956 - 0.5) * pIntro.scale.x, sy = pIntro.position.y + (0.5 - 0.5508) * pIntro.scale.y;
                iSun.position.set(sx, sy, -54.5); iStr.position.set(sx, sy, -54.4);
                const rise = ease(span(t, 0.4, T.accel)), burst = Math.pow(span(t, T.accel - 0.45, T.accel), 2);
                iSunM.opacity = pIntro.material.opacity * (0.25 + 0.75 * rise + burst);
                iSun.scale.setScalar(1.5 + rise * 5 + burst * 30);
                iStrM.opacity = pIntro.material.opacity * (0.2 + 0.6 * rise + burst);
                iStr.scale.set(12 + rise * 70 + burst * 140, 0.5 + rise * 0.9 + burst * 3, 1);
                iSunAt.copy(iSun.position).applyMatrix4(camera.matrixWorld).project(camera);
            }
            iSun.visible = iStr.visible = pIntro.visible;
        }
        // the folded city: a slow drift down towards the ring of light, with the golden tesseract turning above it
        if (pFold) {
            pFold.visible = t > T.folded - 0.2;
            pFold.material.opacity = ease(span(t, T.folded - 0.1, T.folded + 0.35));
            const fk = span(t, T.folded, T.outro), dk = Math.pow(span(t, T.outro, T.unlock), 2.2);
            const sc = lerp(1.1, 1.0, ease(fk)) * (1 + dk * 5.5);
            fit(pFold, sc, 0, lerp(0.05, 0.0, ease(fk)));
            pFold.position.y += (0.86 - 0.5) * pFold.scale.y * Math.min(1, dk * 1.4);   // the outro: dive down into the ring of light
            pFold.rotation.z = lerp(-0.03, 0, ease(fk)) + dk * 0.25;
            pFold.visible = pFold.visible && t < T.unlock + 0.3;
        }
        tess.visible = (t > T.whiteFold && t < T.ascend) || t > T.folded;
        if (tess.visible) {
            const sz = vh(40) * (t > T.folded ? 0.2 : 0.26);
            tesseract(t, sz, 0, t > T.folded ? vh(40) * 0.12 : 0);
            tm.opacity = t > T.folded ? 0.85 * ease(span(t, T.folded + 0.3, T.folded + 1.4)) * (1 - span(t, T.outro, T.outro + 0.5)) : 0.7 * ease(span(t, T.whiteFold + 0.4, T.whiteFold + 1.2)) * (1 - span(t, T.sever, T.ascend));
        }
        // camera: slow cinematic drift, a little roll and shake in hyperspace
        shake = hyperK * (t < T.emerge ? 1 : 0);
        camera.rotation.z = Math.sin(t * 0.35) * 0.02 + shake * Math.sin(t * 31) * 0.004;
        camera.rotation.x = Math.sin(t * 0.21) * 0.012 + shake * Math.sin(t * 27) * 0.003;
        camera.rotation.y = Math.sin(t * 0.17) * 0.015;
        camera.fov = 58 + hyperK * 14 + (t > T.enter && t < T.command ? 10 * Math.sin(span(t, T.enter, T.command) * Math.PI) : 0) - punch * (t < T.command ? 4 : 1.5);
        camera.updateProjectionMatrix();
        renderer.toneMappingExposure = (t < T.accel ? 0.95 : t > T.emerge && t < T.enter ? 1.0 : t >= T.enter && t < T.command ? 0.85 : t > T.folded ? 0.82 : t > T.ascend ? 0.62 : t > T.whiteFold ? 0.74 : 1.0) + (t > T.command && t < T.whiteFold ? 0.05 : 0) + punch * (t < T.command ? 0.35 : 0.12);
        if (bloom) {
            bloom.strength = (t < T.accel ? 0.7 : t > T.emerge + 0.3 && t < T.enter ? 0.7 + 0.5 * span(t, T.open, T.enter) : t >= T.enter && t < T.command ? 0.22 : t < T.emerge ? lerp(0.75, 1.2, hyperK) : t < T.enter ? 0.7 + 0.6 * span(t, T.open, T.enter) : t < T.command ? 1.3 : t < T.whiteFold ? 0.45 : t < T.ascend ? 0.18 : t < T.folded ? 0.12 : 0.2) + punch * (t < T.command ? 0.9 : t < T.whiteFold ? 0.3 : 0.15);
            bloom.radius = t < T.command ? 0.6 : 0.45;
            if (grade) {
                // where the light shafts come from, and how strong they are, shot by shot
                let rays = 0.12, lx = 0.5, ly = 0.5;
                if (t < T.accel) { lx = iSunAt.x * 0.5 + 0.5; ly = iSunAt.y * 0.5 + 0.5; rays = 0.3 + 0.9 * ease(span(t, 0.5, T.accel)); }
                else if (t >= T.accel && t < T.emerge) rays = 0.2 + 0.7 * hyperK;
                else if (t >= T.emerge && t < T.enter) {
                    lightV.set(0, -9, 0).applyMatrix4(station.matrixWorld).project(camera);
                    lx = lightV.x * 0.5 + 0.5; ly = lightV.y * 0.5 + 0.5; rays = 0.3 + 0.7 * span(t, T.approach, T.enter);
                }
                else if (t >= T.enter && t < T.command) { lx = 0.5; ly = 0.5; rays = 0.18; }
                else if (t >= T.command && t < T.whiteFold) { lx = sunAt.x * 0.5 + 0.5; ly = sunAt.y * 0.5 + 0.5; rays = 0.18 + 1.1 * ease(span(t, T.sunrise - 0.2, T.sunrise + 0.4)) * (0.6 + 0.4 * Math.exp(-Math.max(0, t - T.sunrise) * 1.2)); }
                else if (t >= T.whiteFold && t < T.ascend) { lx = 0.55; ly = 0.6; rays = 0.25; }
                else if (t >= T.ascend && t < T.folded) { lx = 0.5; ly = 0.5; rays = 0.3; }
                else if (t >= T.outro) { lx = 0.5; ly = lerp(0.14, 0.5, span(t, T.outro, T.unlock)); rays = 0.2 + 1.2 * span(t, T.outro, T.unlock); }
                else if (t >= T.folded) { lx = 0.5; ly = 0.22; rays = 0.1 + 0.35 * Math.exp(-Math.max(0, t - T.name) * 1.3) * (t > T.name ? 1 : 0); }
                grade.uniforms.uLight.value.set(clamp(lx, -0.5, 1.5), clamp(ly, -0.5, 1.5));
                grade.uniforms.uRays.value = rays + punch * 0.5;
                grade.uniforms.uTime.value = t;
                grade.uniforms.uCA.value = 0.0012 + hyperK * 0.004 + punch * 0.003;
                // glitches: the SEVERED tear, and a short burst on every cut through the finale
                let gl = 0;
                if (t >= T.sever && t < T.ascend) gl = 0.55 + 0.45 * Math.abs(Math.sin(t * 23));
                else if (t >= T.whiteFold - 0.1) for (const hh of HITS) { if (hh > t) break; if (hh >= T.whiteFold - 0.1 && t - hh < 0.12) gl = Math.max(gl, (t >= T.ascend && t < T.ring ? 0.5 : 1) * (1 - (t - hh) / 0.12)); }
                if (t >= T.ring && t < T.folded) gl = Math.max(gl, 0.35 + 0.35 * Math.sin(t * 17));
                grade.uniforms.uGlitch.value = gl;
                grade.uniforms.uSeed.value = Math.floor(t * 24) / 24;
                if (ascNow && t >= T.ascend) gl = Math.max(gl, 0.7 * (1 - (t - ascNow.a) / 0.06));
                grade.uniforms.uHue.value = ascNow && t >= T.ascend && t < T.folded ? ascNow.hue + (t - ascNow.a) * 0.35 : 0;
                grade.uniforms.uInvert.value = ascNow && t >= T.ascend && t < T.ring && ascNow.inv ? 1 : 0;
                grade.uniforms.uPoster.value = t >= T.sever && t < T.ascend ? 0.75 * (0.6 + 0.4 * Math.sin(t * 9)) : t >= T.ring && t < T.folded ? 0.85 : 0;
                // the white-out that carries us from the rainbow ring into the folded city
                grade.uniforms.uWhite.value = Math.max(t > T.unlock - 0.35 ? 0.95 * span(t, T.unlock - 0.35, T.unlock) : 0, t < T.folded ? 0.95 * ease(span(t, T.folded - 0.45, T.folded - 0.05)) : 0.95 * (1 - ease(span(t, T.folded, T.folded + 0.55))),
                    ascNow && ascNow.flash && t >= T.ascend && t < T.ring ? 0.8 * (1 - span(t, ascNow.a, ascNow.a + 0.12)) : 0,
                    t > T.enter - 0.2 && t < T.enter + 0.2 ? 0.85 * (t < T.enter ? span(t, T.enter - 0.2, T.enter) : 1 - span(t, T.enter, T.enter + 0.2)) : 0,
                    t > T.emerge - 0.08 && t < T.emerge + 0.35 ? 0.9 * (t < T.emerge ? span(t, T.emerge - 0.08, T.emerge) : 1 - span(t, T.emerge, T.emerge + 0.35)) : 0,
                    t > T.accel - 0.3 && t < T.accel + 0.25 ? 0.9 * (t < T.accel ? Math.pow(span(t, T.accel - 0.3, T.accel), 3) : 1 - span(t, T.accel, T.accel + 0.25)) : 0);   // the sunrise flares into the jump
            }
            composer.render(dt);
        } else renderer.render(scene, camera);
        last = t;
    }

    function dispose() {
        try { composer && composer.dispose && composer.dispose(); } catch (e) {}
        disposables.forEach((d) => { try { d.dispose(); } catch (e) {} });
        try { renderer.dispose(); renderer.forceContextLoss(); } catch (e) {}
    }
    // put every picture on the GPU once (called while the PIN is typed), so no shot hitches on first view
    function warm() {
        const all = [pWhite, pFold, pIntro, pOrbit, cmd, worm, ...ascPlates].filter(Boolean);
        all.forEach((p) => { p.userData.v = p.visible; p.visible = true; });
        try { renderer.compile(scene, camera); if (composer) composer.render(0.016); else renderer.render(scene, camera); } catch (e) {}
        all.forEach((p) => { p.visible = p.userData.v; });
    }
    function setScale(k) { scale = Math.max(0.35, Math.min(Q.dpr, k)); renderer.setPixelRatio(scale); if (composer) composer.setPixelRatio(scale); resize(); }
    return { frame, resize, dispose, renderer, warm, setScale, getScale: () => scale };
}

/* ───────────────────────────── the player ───────────────────────────── */
let active = null;
// 26.7.8: build the whole film (renderer, shaders, every picture on the GPU) while the PIN is being
// typed, a little at a time in idle moments — so pressing Enter starts it instantly, with no stutter.
let prepared = null, preparing = null;
export function prepare() {
    if (prepared || preparing) return preparing || Promise.resolve();
    if (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches) return Promise.resolve();
    const idle = () => new Promise((r) => ('requestIdleCallback' in window ? requestIdleCallback(() => r(), { timeout: 400 }) : setTimeout(r, 30)));
    preparing = (async () => {
        try {
            const Q = pickQuality(); if (!Q) return;
            const imgs = await preload();
            await idle();
            const cv = document.createElement('canvas');
            const film = createFilm(cv, Q, imgs);
            await idle(); film.warm();
            for (const t of [0.6, 1.8, 5.0, 7.2, 9.4, 11.5, 13.4, 12.9, 15.5, 19.0, 22.5, 24.0, 24.8, 25.6, 26.4, 27.2, 28.7, 30.5, 32.5]) { await idle(); if (active) break; film.frame(t, 1 / 60); }
            prepared = { Q, cv, film };
        } catch (e) { console.warn('[cosmic] prepare failed', e); }
        finally { preparing = null; }
    })();
    return preparing;
}
export function play(opts = {}) {
    if (active) return active;          // never two at once
    active = run(opts).finally(() => { active = null; });
    return active;
}

async function run(opts) {
    const name = String(opts.name || '').slice(0, 40) || 'Operator';
    const role = String(opts.role || 'OWNER').toUpperCase();
    const hold = !!opts.hold;           // keep the final frame (the page navigates away itself)
    const reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    const el = buildOverlay(name.toUpperCase(), role);
    const $ = (s) => el.querySelector(s);
    const wel = $('.wel'), flash = $('.flash'), title = $('.title'), capEl = $('.cap'), ringEl = $('.ring');
    const drive = makeDrive(capEl, ringEl);
    const deck = makeDeck(el, T); fetchStats().then((d) => deck.setData(d)).catch(() => {});   // the command deck's live screens
    const prevFocus = document.activeElement;
    try { prevFocus && prevFocus.blur && prevFocus.blur(); } catch (e) {}

    // sound
    const score = new Score({ volume: +(store('zv_cine_vol') ?? 60) / 100, muted: store('zv_cine_mute') === '1', timeline: T, reduced: reduce, track: opts.track || window.ZV_CINE_TRACK || TRACK });
    const muteB = $('[data-mute]'), vol = $('[data-vol]'), hint = $('[data-hint]');
    vol.value = Math.round(score.volume * 100);
    const paintMute = () => { muteB.innerHTML = score.muted ? ICON.mute : ICON.snd; muteB.setAttribute('aria-label', score.muted ? 'Unmute' : 'Mute'); };
    paintMute();
    muteB.onclick = (e) => { e.stopPropagation(); score.resume(); score.setMuted(!score.muted); store('zv_cine_mute', score.muted ? '1' : '0'); paintMute(); hint.classList.remove('on'); };
    vol.oninput = (e) => { e.stopPropagation(); score.resume(); score.setVolume(vol.value / 100); store('zv_cine_vol', vol.value); if (score.muted && vol.value > 0) { score.setMuted(false); store('zv_cine_mute', '0'); paintMute(); } };
    el.addEventListener('pointerdown', () => { score.resume(); hint.classList.remove('on'); });   // browsers may hold audio until a tap

    let entered = false;
    $('[data-full]').onclick = async (e) => {
        e.stopPropagation();
        try { if (document.fullscreenElement) await document.exitFullscreen(); else { await el.requestFullscreen({ navigationUI: 'hide' }); entered = true; } } catch (err) {}
    };

    let skipped = false, done = false, raf = 0, film = null, resolveEnd, glitchFrame = () => {};
    const cleanup = [];
    const ended = new Promise((r) => { resolveEnd = r; });
    const skip = () => { if (done) return; skipped = true; finish(); };
    $('[data-skip]').onclick = (e) => { e.stopPropagation(); skip(); };
    // keys: Esc or S skips; nothing else is passed through to the page underneath
    const onKey = (e) => { e.stopPropagation(); if (e.key === 'Escape' || e.key === ' ' || e.code === 'Space' || e.key === 's' || e.key === 'S') { e.preventDefault(); skip(); } else if (e.key === 'Enter') e.preventDefault(); };
    document.addEventListener('keydown', onKey, true);

    // 26.7.12: PIN → film is a glitch-cut — the screen tears apart into flashes of real pictures (an iris
    // scan, the vault lock opening, circuits lighting up), then cuts to black as the film begins
    el.classList.add('boot', 'on');
    try { window.VSFX && VSFX.glitch && VSFX.glitch(T.fade); } catch (e) {}
    bootGlitch(el, T.fade).then(() => { el.classList.remove('boot'); el.querySelectorAll('canvas').forEach((c) => { c.style.visibility = ''; }); });
    try { opts.onStart && opts.onStart(); } catch (e) {}

    if (preparing) await Promise.race([preparing, new Promise((r) => setTimeout(r, 1500))]);
    const pre = reduce ? null : prepared; prepared = null;
    const Q = reduce ? null : pre ? pre.Q : pickQuality();
    const imgsP = preload();
    const start = performance.now() + T.fade * 1000;           // the film clock starts once we're black
    const clock = () => (performance.now() - start) / 1000;
    setTimeout(() => { try { opts.onBlack && opts.onBlack(); } catch (e) {} }, T.fade * 1000);

    // audio starts with the film clock
    const audioOK = await score.start(T.fade).catch(() => false);
    if (!audioOK && !score.muted) setTimeout(() => { if (!done) hint.classList.add('on'); }, 1200);

    const cues = [];
    const cue = (at, fn) => cues.push(setTimeout(() => { if (!done) fn(); }, Math.max(0, start - performance.now() + at * 1000)));
    cue(0.7, () => title.classList.add('on'));                  // over the sunrise
    cue(T.accel - 0.35, () => title.classList.remove('on'));
    cue(T.command - 0.25, () => { flash.style.opacity = '0.45'; });   // a softer flash, so the detail isn't washed out
    cue(T.command + 0.05, () => { flash.style.opacity = '0'; el.classList.add('wide'); });
    cue(T.command + 1.2, () => { try { opts.onMid && opts.onMid(); } catch (e) {} });   // a calm, still shot: a good moment for the page behind to get ready
    cue(T.handover, () => finish());

    let fallback = !Q;
    if (Q) {
        try {
            const imgs = pre ? null : (await Promise.race([imgsP, new Promise((r) => setTimeout(() => r(null), 6000))]) || await imgsP);
            const cv = pre ? pre.cv : document.createElement('canvas'); el.insertBefore(cv, el.firstChild);
            if (el.classList.contains('boot')) cv.style.visibility = 'hidden';   // let the glitch tear over the PIN screen first
            const gcv = document.createElement('canvas'); gcv.className = 'gl'; cv.after(gcv);
            glitchFrame = makeGlitch(gcv);
            film = pre ? pre.film : createFilm(cv, Q, imgs);
            if (pre) film.resize();
            const onResize = () => film && film.resize();
            addEventListener('resize', onResize); cleanup.push(() => removeEventListener('resize', onResize));
            // adaptive quality: if the first second is slow, drop the resolution
            let frames = 0, acc = 0, winStart = performance.now(), prev = performance.now();
            const loop = () => {
                if (done && !hold) return;
                raf = requestAnimationFrame(loop);
                const now = performance.now(), dt = Math.min(0.05, (now - prev) / 1000); prev = now;
                // adaptive quality: every second, if frames are slower than ~45 fps, render fewer pixels
                frames++; acc += now - (loop.p || now); loop.p = now;
                if (now - winStart > 1000) { const avg = acc / Math.max(1, frames); if (avg > 22 && frames > 5) film.setScale(film.getScale() * 0.82); frames = 0; acc = 0; winStart = now; }
                const ft = Math.max(0, clock()); film.frame(ft, dt); window.__zvCineT = ft;
                glitchFrame(ft);
                if (ft > T.folded - 0.5) applyTitle(el, ft);
                drive(ft); deck.frame(ft);
            };
            el.classList.add('driven');
            raf = requestAnimationFrame(loop);
        } catch (e) {
            console.warn('[cosmic] WebGL film failed, using the still version', e);
            fallback = true;
        }
    }
    if (fallback) stills(el, reduce, imgsP, start);

    function finish() {
        if (done) return; done = true;
        cues.forEach(clearTimeout);
        document.removeEventListener('keydown', onKey, true);
        score.fadeOut(skipped ? 0.35 : 0.9);
        // the PIN page moves to /vault: dip to black first, so the page change is seamless (black → black → dashboard)
        if (hold) { $('.black').style.opacity = '1'; setTimeout(() => resolveEnd({ skipped }), skipped ? 450 : 900); return; }
        el.classList.add('bye');
        try { window.dispatchEvent(new Event('vault-cine-exit')); } catch (e) {}   // the dashboard eases in underneath
        setTimeout(() => {
            cancelAnimationFrame(raf);
            cleanup.forEach((f) => { try { f(); } catch (e) {} });
            try { film && film.dispose(); } catch (e) {}
            score.close();
            try { if (entered && document.fullscreenElement) document.exitFullscreen(); } catch (e) {}
            el.remove();
            resolveEnd({ skipped });
        }, 1150);
    }
    if (reduce) cue(3.2, () => finish());
    return ended;
}

// The epic opening: the title assembles letter by letter out of light from the middle outwards, an
// anamorphic flare draws across it, and on the musical swell a shockwave and a shine roll through
// as the sun rises over the planet — then your name and role settle in. Driven by the film clock.
export function applyTitle(el, t) {
    const w = el.querySelector('.wel'); if (!w) return;
    w.style.opacity = 1 - ease(span(t, T.outro, T.outro + 0.6));   // the outro: the title lifts away as we dive
    w.style.transform = `translateX(-50%) translateY(${-40 * ease(span(t, T.outro, T.outro + 0.8))}px)`;
    const k1 = ease(span(t, T.welcome, T.welcome + 1.0)), hit = Math.max(0, t - T.name);
    w.classList.toggle('k1', k1 > 0.01);
    const k = w.querySelector('.k'), tt = w.querySelector('.t'), rule = w.querySelector('.rule'), n = w.querySelector('.n'), r = w.querySelector('.r');
    k.style.opacity = k1; k.style.transform = `translateY(${(1 - k1) * 10}px)`;
    tt.style.opacity = t >= T.welcome ? 1 : 0; tt.style.transform = `scale(${1 + 0.03 * (1 - ease(span(t, T.welcome, T.end)))})`;
    const L = tt.querySelectorAll('i'), mid = (L.length - 1) / 2;
    L.forEach((c, i) => {
        const d = Math.abs(i - mid) / mid, st = T.welcome + 0.08 + d * 0.5, q = ease(span(t, st, st + 0.6));
        c.style.opacity = q; c.style.transform = `translateY(${(1 - q) * 12}px) scale(${1 + (1 - q) * 0.45})`;
    });
    const glow = Math.exp(-hit * 1.4) * (t >= T.name ? 1 : 0);
    tt.style.textShadow = `0 0 2px rgba(255,255,255,.7), 0 0 ${24 + glow * 40}px rgba(120,170,255,${0.55 + glow * 0.4}), 0 2px 10px rgba(0,0,0,.6)`;
    const fl = tt.querySelector('.fl'), fk = ease(span(t, T.welcome + 0.3, T.welcome + 1.2));
    fl.style.width = `${(fk * 70 + glow * 50)}vw`; fl.style.opacity = Math.min(1, fk * 0.45 + glow); fl.style.height = `${2 + glow * 2}px`;
    const sh = tt.querySelector('.sh'), sk = span(t, T.name + 0.05, T.name + 1.15);
    sh.style.left = `${-5 + sk * 100}%`; sh.style.opacity = Math.sin(Math.PI * sk);
    const rg = tt.querySelector('.rg'), rk = span(t, T.name, T.name + 1.3);
    rg.style.opacity = rk > 0 && rk < 1 ? (1 - rk) * 0.9 : 0; rg.style.transform = `scale(${0.15 + ease(rk) * 3})`;
    rule.style.width = `calc(min(420px,60vw) * ${ease(span(t, T.welcome + 0.6, T.name + 0.2))})`;
    const k2 = ease(span(t, T.name + 0.15, T.name + 1.2));
    n.style.opacity = k2; n.style.transform = `translateY(${(1 - k2) * 8}px)`;
    r.style.opacity = ease(span(t, T.name + 0.6, T.name + 1.6));
}

function bootGlitch(el, dur) {
    return new Promise((done) => {
        const cv = document.createElement('canvas'); cv.className = 'boot'; el.appendChild(cv);
        const W = cv.width = Math.round(innerWidth / 1.5), H = cv.height = Math.round(innerHeight / 1.5), g = cv.getContext('2d');
        const pics = ['boot-iris.jpg', 'boot-door.jpg', 'boot-circuit.jpg', 'intro.jpg', 'nebula.jpg'].map((f) => { const i = new Image(); i.src = ART + f; return i; });
        const PAL = ['#ff2d55', '#30d5ff', '#b48cff', '#ffffff', '#7dffb3', '#ffd60a'];
        const words = ['ACCESS GRANTED', 'ZELPOPHAI VAULT', 'DECRYPTING', 'IDENTITY VERIFIED', 'ZP-01 // UPLINK'];
        const t0 = performance.now(); let pic = 0, nextSwap = 0, word = 0;
        const cover = (img, sx, sy, sw, sh, dx, dy, dw, dh) => { try { g.drawImage(img, sx, sy, sw, sh, dx, dy, dw, dh); } catch (e) {} };
        (function frame() {
            const t = (performance.now() - t0) / 1000, k = Math.min(1, t / dur);
            g.clearRect(0, 0, W, H);
            if (t > nextSwap) { pic = (pic + 1 + Math.floor(Math.random() * 3)) % pics.length; word = Math.floor(Math.random() * words.length); nextSwap = t + 0.06 + Math.random() * 0.08; }
            const img = pics[pic], ok = img.complete && img.naturalWidth;
            // the screen tears into horizontal slices; more and more of them show the pictures
            const rows = 18 + Math.floor(Math.random() * 10), rh = H / rows;
            for (let r = 0; r < rows; r++) {
                if (Math.random() > 0.25 + k * 0.9) continue;
                const y = r * rh, h = rh * (0.6 + Math.random() * 0.9), dx = (Math.random() - 0.5) * W * 0.25 * (1 - k * 0.5);
                if (ok && Math.random() < 0.85) {
                    const iw = img.naturalWidth, ih = img.naturalHeight, sc = Math.max(W / iw, H / ih), sw = W / sc, sh = H / sc, sx = (iw - sw) / 2, sy = (ih - sh) / 2;
                    cover(img, sx, sy + (y / H) * sh, sw, (h / H) * sh, dx, y, W, h);
                    if (Math.random() < 0.35) { g.globalCompositeOperation = 'lighter'; g.globalAlpha = 0.35; g.fillStyle = PAL[(Math.random() * 3) | 0]; g.fillRect(dx + (Math.random() - 0.5) * 30, y, W, h); g.globalAlpha = 1; g.globalCompositeOperation = 'source-over'; }
                } else { g.fillStyle = Math.random() < 0.5 ? '#000' : PAL[(Math.random() * PAL.length) | 0]; g.globalAlpha = 0.85; g.fillRect(dx, y, W * (0.2 + Math.random() * 0.8), Math.max(2, h * 0.3)); g.globalAlpha = 1; }
            }
            // pixel blocks and an RGB-split word
            for (let i = 0; i < 40; i++) { g.fillStyle = PAL[(Math.random() * PAL.length) | 0]; g.globalAlpha = 0.6; g.fillRect(Math.random() * W, Math.random() * H, 4 + Math.random() * 60, 2 + Math.random() * 6); }
            g.globalAlpha = 1;
            if (t > 0.12 && t < dur - 0.25) {
                g.font = `600 ${Math.round(H * 0.06)}px Inter, sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle';
                const tx = W / 2 + (Math.random() - 0.5) * 12, ty = H / 2;
                g.fillStyle = 'rgba(255,40,90,.85)'; g.fillText(words[word], tx - 5, ty); g.fillStyle = 'rgba(40,220,255,.85)'; g.fillText(words[word], tx + 5, ty);
                g.fillStyle = '#fff'; g.fillText(words[word], tx, ty);
            }
            if (Math.abs(t - dur * 0.45) < 0.04) { g.fillStyle = 'rgba(255,255,255,.85)'; g.fillRect(0, 0, W, H); }
            g.fillStyle = '#000'; g.globalAlpha = Math.pow(Math.max(0, (k - 0.72) / 0.28), 1.5); g.fillRect(0, 0, W, H); g.globalAlpha = 1;   // into black
            if (k < 1) requestAnimationFrame(frame); else { cv.remove(); done(); }
        })();
    });
}

// Captions (in the style of the original's chapter cards) and the rainbow ring, driven by the film clock
const CAPS = [[T.emerge + 0.25, T.open - 0.2, 'ZELPOPHAI STATION', 'ORBITAL VAULT · SECTOR ZP-01'], [T.command + 0.5, T.whiteFold - 0.25, 'ZELPOPHAI COMMAND', 'ALL SYSTEMS ONLINE'],
    [T.whiteFold + 0.4, T.sever - 0.05, 'ZELPOPHAI CORE', 'WHERE EVERY CONVERSATION LIVES'], [T.sever, T.ascend - 0.02, 'DECRYPTING', 'BREAKING THE ZELPOPHAI SEAL'],
    [T.ascend + 0.05, T.ring - 0.05, 'ASCENDING TO ZELPOPHAI', 'THROUGH THE LIGHT · INTO THE VAULT']];
function makeDrive(capEl, ringEl) {
    let cur = -1, outEl = null; const b = capEl.querySelector('b'), sm = capEl.querySelector('small');
    return function (t) {
        let idx = -1, o = 0;
        CAPS.forEach((c, i) => { if (t >= c[0] && t < c[1]) { idx = i; o = Math.min(span(t, c[0], c[0] + 0.3), 1 - span(t, c[1] - 0.25, c[1])); } });
        if (idx !== cur) { cur = idx; if (idx >= 0) { b.textContent = CAPS[idx][2]; sm.textContent = CAPS[idx][3]; } }
        capEl.style.opacity = idx >= 0 ? o : 0;
        // the outro end card: white fades to deep blue, the Zelpophai emblem settles in, rings of light ripple out
        if (!outEl) outEl = capEl.parentNode.querySelector('.outro');
        if (outEl) {
            const ok = span(t, T.unlock, T.unlock + 0.5);
            outEl.style.opacity = t >= T.unlock ? ease(ok) : 0;
            if (t >= T.unlock) {
                const img = outEl.querySelector('img'), e2 = ease(span(t, T.unlock, T.unlock + 0.9));
                img.style.transform = `scale(${1.6 - 0.6 * e2})`; img.style.opacity = e2;
                outEl.querySelector('.ot').style.opacity = ease(span(t, T.unlock + 0.35, T.unlock + 0.9));
                outEl.querySelector('.os').style.opacity = ease(span(t, T.unlock + 0.6, T.unlock + 1.1));
                outEl.querySelectorAll('.or').forEach((r, i) => { const rk2 = ((t - T.unlock - i * 0.45) % 1.2) / 1.2; r.style.opacity = t - T.unlock > i * 0.45 ? (1 - rk2) * 0.8 : 0; r.style.transform = `scale(${0.4 + rk2 * 2.4})`; });
            }
        }
        const rk = span(t, T.ring, T.folded);
        ringEl.style.opacity = t >= T.ring && t < T.folded ? Math.sin(Math.PI * Math.min(1, rk * 1.3)) : 0;
        ringEl.style.transform = `scale(${0.15 + ease(rk) * 3}) rotate(${t * 90}deg)`;
    };
}

// Coloured pixel-block bars over the glitches (the tearing itself happens in the GPU grade pass;
// this layer never reads the WebGL picture back, which used to stall the GPU and cause stutter).
function makeGlitch(gcv) {
    const g = gcv.getContext('2d');
    let dirty = false, W = 0, H = 0;
    const size = () => { W = gcv.width = Math.max(320, Math.round(innerWidth / 3)); H = gcv.height = Math.max(180, Math.round(innerHeight / 3)); };
    size(); addEventListener('resize', size);
    const PAL = ['#ff2d55', '#ff9f0a', '#ffd60a', '#a3e635', '#30d158', '#64d2ff', '#0a84ff', '#bf5af2', '#f0abfc', '#ffffff'];
    return function (t) {
        let k = 0;
        if (t >= T.sever && t < T.ascend) k = 0.8;
        else if (t >= T.ring && t < T.folded) k = 0.6;
        else if (t >= T.whiteFold - 0.1) for (const h of HITS) { if (h > t) break; if (h >= T.whiteFold - 0.1 && t - h < 0.09) k = Math.max(k, 0.7 * (1 - (t - h) / 0.09)); }
        if (!k) { if (dirty) { g.clearRect(0, 0, W, H); dirty = false; } return; }
        dirty = true; g.clearRect(0, 0, W, H);
        const n = Math.round(70 * k), cy = H * (0.35 + Math.random() * 0.3);
        for (let i = 0; i < n; i++) {
            g.globalAlpha = 0.45 + Math.random() * 0.55; g.fillStyle = PAL[(Math.random() * PAL.length) | 0];
            const y = cy + (Math.random() + Math.random() - 1) * H * 0.35;
            g.fillRect(Math.round(Math.random() * W / 3) * 3, Math.round(y / 2) * 2, 3 + Math.pow(Math.random(), 2) * W * 0.3, [1, 2, 3, 5][(Math.random() * 4) | 0]);
        }
        g.globalAlpha = 1;
    };
}

// No WebGL (or it failed), or reduced motion: the same story told with the still frames.
function stills(el, reduce, imgsP, start) {
    const at = (s) => Math.max(0, start - performance.now() + s * 1000);
    const layer = (f, z) => { const d = document.createElement('div'); d.className = 'fb'; d.style.backgroundImage = `url(${ART}${f})`; d.style.zIndex = z; el.insertBefore(d, el.firstChild); return d; };
    const wel = el.querySelector('.wel');
    if (reduce) {
        const c = layer('folded.jpg', 1); c.style.transition = 'opacity .6s'; requestAnimationFrame(() => { c.style.opacity = '1'; });
        wel.classList.add('k1', 'k2'); el.classList.add('wide');
        wel.querySelectorAll('.t i').forEach((i) => { i.style.opacity = 1; });
        return;
    }
    const seq = [['nebula.jpg', T.reveal, T.emerge], ['station.webp', T.emerge, T.enter], ['command.jpg', T.command, T.whiteFold], ['white.jpg', T.whiteFold, T.ascend], ['prism.jpg', T.ascend, T.folded], ['folded.jpg', T.folded, 99]];
    seq.forEach(([f, a, b], k) => {
        const d = layer(f, k); if (f === 'station.webp') { d.style.backgroundSize = 'contain'; d.style.backgroundRepeat = 'no-repeat'; }
        setTimeout(() => { d.style.opacity = '1'; d.style.transform = 'scale(1.12)'; }, at(a));
        if (b < 99) setTimeout(() => { d.style.opacity = '0'; }, at(b));
    });
    setTimeout(() => { wel.classList.add('k1'); wel.querySelectorAll('.t i').forEach((i) => { i.style.opacity = 1; }); }, at(T.welcome));
    setTimeout(() => wel.classList.add('k2'), at(T.name));
}
