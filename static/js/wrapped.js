/* Your year with Zelpophai — Wrapped (26.7.22, rebuilt).
   A story-style year in review: a guessing game, your rank, a calendar of every day you showed up,
   a 24-hour clock of when you chat, your year in one word, AI-picked themes and awards, the song of
   your year on a spinning record, a wish for next year, and a summary card to save or share.
   Tap right / → for next, left / ← for back, hold to pause, M for sound, Esc to close.
   window.ZPWrapped.open(year) · window.ZPWrapped.invite(user) */
(function () {
  'use strict';
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (n) => Number(n || 0).toLocaleString();
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const DUR = 7000;
  const PERSONA_EMOJI = { 'The Night Owl': '🦉', 'The Early Bird': '🐦', 'The Afternoon Explorer': '🧭', 'The Evening Thinker': '🌙', 'The Daytime Doer': '☀️', 'The Newcomer': '🌱' };
  // two colours per card: [glow A, glow B, base]
  const PAL = [
    ['#7c3aed', '#ec4899', '#12061f'], ['#06b6d4', '#6366f1', '#04121c'], ['#f59e0b', '#ef4444', '#1c0b05'], ['#22c55e', '#06b6d4', '#03140d'],
    ['#8b5cf6', '#3b82f6', '#0a0a24'], ['#f43f5e', '#f59e0b', '#1d0710'], ['#14b8a6', '#a855f7', '#061318'], ['#eab308', '#22c55e', '#121204'],
    ['#ec4899', '#8b5cf6', '#1a0618'], ['#3b82f6', '#22d3ee', '#050d1f'], ['#f97316', '#db2777', '#1f0a05'], ['#a855f7', '#f43f5e', '#16061c'],
    ['#6366f1', '#14b8a6', '#070a1c'], ['#0ea5e9', '#a855f7', '#060a1c'],
  ];
  let root = null, D = null, slides = [], idx = 0, t0 = 0, paused = false, held = false, elapsed = 0, raf = 0, lastFocus = null, sfx = null;

  const GRAIN = "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.55'/%3E%3C/svg%3E\")";
  const css = `
  #zw{position:fixed;inset:0;z-index:2147480000;display:grid;place-items:center;font-family:Inter,system-ui,-apple-system,'Segoe UI',sans-serif;color:#fff;opacity:0;transition:opacity .4s;background:#05040c}
  #zw.on{opacity:1}
  #zw .amb{position:absolute;inset:-10%;filter:blur(90px) saturate(1.3);opacity:.55;transition:background 1.2s;background:radial-gradient(40% 50% at 25% 35%,var(--ga,#7c3aed),transparent 70%),radial-gradient(45% 55% at 78% 70%,var(--gb,#ec4899),transparent 70%)}
  #zw .st{position:relative;width:min(450px,100vw);height:min(820px,100dvh);border-radius:28px;overflow:hidden;box-shadow:0 50px 140px rgba(0,0,0,.7),0 0 0 1px rgba(255,255,255,.08);user-select:none;-webkit-user-select:none;touch-action:manipulation;transform-style:preserve-3d;transition:transform .25s ease-out}
  @media (max-width:520px){#zw .st{width:100vw;height:100dvh;border-radius:0}}
  #zw .bars{position:absolute;top:12px;left:12px;right:12px;display:flex;gap:4px;z-index:8}
  #zw .bars i{flex:1;height:3px;border-radius:3px;background:rgba(255,255,255,.25);overflow:hidden}
  #zw .bars i b{display:block;height:100%;width:0;background:#fff;border-radius:3px}
  #zw .top{position:absolute;top:24px;left:16px;right:10px;display:flex;align-items:center;gap:9px;z-index:9;font-size:13px;font-weight:650}
  #zw .top .lg{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;background:linear-gradient(135deg,#60a5fa,#8b5cf6 60%,#d946ef);font-weight:900;font-size:14px;box-shadow:0 0 18px rgba(139,92,246,.6)}
  #zw .top .sp{flex:1}
  #zw .top button{background:rgba(255,255,255,.13);border:0;color:#fff;width:34px;height:34px;border-radius:50%;cursor:pointer;display:grid;place-items:center;font-size:15px;backdrop-filter:blur(6px)}
  #zw .top button:hover{background:rgba(255,255,255,.26)}
  #zw .sl{position:absolute;inset:0;isolation:isolate;padding:86px 26px 46px;display:flex;flex-direction:column;justify-content:center;opacity:0;visibility:hidden;transition:opacity .5s,visibility 0s .5s;background:var(--c)}
  #zw .sl.on{opacity:1;visibility:visible;transition:opacity .5s}
  #zw .in{display:flex;flex-direction:column;width:100%;flex:none}
  #zw .mesh{position:absolute;inset:-20%;z-index:-2;background:radial-gradient(35% 40% at 20% 20%,var(--a),transparent 70%),radial-gradient(40% 45% at 85% 80%,var(--b),transparent 70%),radial-gradient(30% 35% at 70% 25%,color-mix(in srgb,var(--a) 50%,var(--b)),transparent 70%);filter:blur(30px);opacity:.85;animation:zwMesh 16s ease-in-out infinite alternate}
  @keyframes zwMesh{0%{transform:translate(0,0) rotate(0) scale(1)}50%{transform:translate(6%,-4%) rotate(8deg) scale(1.08)}100%{transform:translate(-5%,5%) rotate(-6deg) scale(1.02)}}
  #zw .grain{position:absolute;inset:0;z-index:-1;background-image:${GRAIN};mix-blend-mode:overlay;opacity:.35;pointer-events:none}
  #zw .k{font-size:12px;font-weight:800;letter-spacing:.26em;text-transform:uppercase;opacity:.85;display:flex;align-items:center;gap:8px}
  #zw .k::before{content:'';width:18px;height:2px;background:currentColor;border-radius:2px}
  #zw h2{font-size:clamp(28px,8.4vw,38px);line-height:1.06;font-weight:850;margin:12px 0 0;letter-spacing:-.025em}
  #zw h2 .hl{background:linear-gradient(90deg,#fde047,#fb923c);-webkit-background-clip:text;background-clip:text;color:transparent}
  #zw .big{font-size:clamp(70px,24vw,118px);font-weight:900;line-height:.9;letter-spacing:-.05em;margin:12px 0 6px;font-variant-numeric:tabular-nums;background:linear-gradient(180deg,#fff 30%,rgba(255,255,255,.55));-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 6px 30px rgba(0,0,0,.35))}
  #zw p{font-size:16.5px;line-height:1.48;opacity:.92;margin:14px 0 0}
  #zw p b{font-weight:800}
  #zw .pill{display:inline-flex;align-items:center;gap:8px;margin-top:18px;padding:10px 16px;border-radius:999px;background:rgba(255,255,255,.14);font-weight:750;font-size:14px;border:1px solid rgba(255,255,255,.2);backdrop-filter:blur(8px);align-self:flex-start}
  #zw .an{opacity:0;transform:translateY(22px)}
  #zw .sl.on .an{animation:zwIn .8s cubic-bezier(.16,1,.3,1) forwards}
  #zw .sl.on .d1{animation-delay:.3s}#zw .sl.on .d2{animation-delay:.75s}#zw .sl.on .d3{animation-delay:1.25s}#zw .sl.on .d4{animation-delay:1.8s}#zw .sl.on .d5{animation-delay:2.4s}
  @keyframes zwIn{to{opacity:1;transform:none}}
  #zw .pop{opacity:0;transform:scale(.6)}#zw .sl.on .pop{animation:zwPopIn .7s cubic-bezier(.34,1.56,.64,1) forwards}
  @keyframes zwPopIn{to{opacity:1;transform:none}}
  /* intro */
  #zw .yr{font-size:clamp(96px,31vw,150px);font-weight:900;letter-spacing:-.06em;line-height:.85;position:relative;display:flex}
  #zw .yr span{display:inline-block;background:linear-gradient(180deg,#fff,rgba(255,255,255,.35));-webkit-background-clip:text;background-clip:text;color:transparent;opacity:0;transform:translateY(60%) rotateX(-80deg)}
  #zw .sl.on .yr span{animation:zwDigit .9s cubic-bezier(.16,1,.3,1) forwards}
  @keyframes zwDigit{to{opacity:1;transform:none}}
  #zw .orb{position:absolute;right:-90px;top:120px;width:300px;height:300px;z-index:-1;opacity:.6}
  #zw .orb circle{fill:none;stroke:rgba(255,255,255,.35);stroke-width:1}
  #zw .orb .r1{animation:zwSpin 22s linear infinite;transform-origin:150px 150px}#zw .orb .r2{animation:zwSpin 14s linear infinite reverse;transform-origin:150px 150px}
  @keyframes zwSpin{to{transform:rotate(360deg)}}
  /* guess game */
  #zw .opts{display:flex;flex-direction:column;gap:10px;margin-top:24px}
  #zw .opts button{position:relative;z-index:9;padding:17px 18px;border-radius:16px;border:1.5px solid rgba(255,255,255,.3);background:rgba(255,255,255,.1);color:#fff;font-size:22px;font-weight:850;text-align:left;cursor:pointer;backdrop-filter:blur(8px);transition:transform .2s,background .3s,border-color .3s;font-variant-numeric:tabular-nums}
  #zw .opts button:hover{transform:translateX(4px);background:rgba(255,255,255,.18)}
  #zw .opts.done button{pointer-events:none}
  #zw .opts button.right{background:#22c55e;border-color:#22c55e;transform:scale(1.03)}
  #zw .opts button.wrong{background:rgba(239,68,68,.35);border-color:#ef4444;opacity:.75}
  #zw .opts button.dim{opacity:.35}
  #zw .verdict{font-size:18px;font-weight:800;margin-top:16px;min-height:26px}
  /* rank ring */
  #zw .ring{position:relative;width:min(250px,62vw);aspect-ratio:1;margin:26px auto 6px}
  #zw .ring svg{width:100%;height:100%;transform:rotate(-90deg)}
  #zw .ring circle{fill:none;stroke-width:14;stroke-linecap:round}
  #zw .ring .bgc{stroke:rgba(255,255,255,.14)}
  #zw .ring .fg{stroke:url(#zwg);stroke-dasharray:691;stroke-dashoffset:691;transition:stroke-dashoffset 2s cubic-bezier(.16,1,.3,1) .6s}
  #zw .ring .mid{position:absolute;inset:0;display:grid;place-items:center;text-align:center}
  #zw .ring .mid b{display:block;font-size:clamp(46px,15vw,64px);font-weight:900;letter-spacing:-.04em;line-height:1}
  #zw .ring .mid span{font-size:13px;font-weight:700;opacity:.8;letter-spacing:.1em;text-transform:uppercase}
  /* calendar heatmap */
  #zw .cal{display:grid;grid-auto-flow:column;grid-template-rows:repeat(7,1fr);gap:2px;margin-top:22px;width:100%;aspect-ratio:53/7.6}
  #zw .cal i{border-radius:2px;background:rgba(255,255,255,.1);opacity:0;transform:scale(.3)}
  #zw .sl.on .cal i{animation:zwPopIn .4s ease-out forwards}
  #zw .cal i.l1{background:rgba(255,255,255,.35)}#zw .cal i.l2{background:rgba(253,224,71,.65)}#zw .cal i.l3{background:#fde047}#zw .cal i.l4{background:#fb923c;box-shadow:0 0 6px #fb923c}
  #zw .calm{display:flex;justify-content:space-between;font-size:10px;opacity:.6;margin-top:6px}
  #zw .duo{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:22px}
  #zw .duo div{padding:16px;border-radius:18px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.14);backdrop-filter:blur(8px)}
  #zw .duo b{display:block;font-size:34px;font-weight:900;letter-spacing:-.03em;line-height:1.05}
  #zw .duo span{font-size:12.5px;opacity:.82;font-weight:600}
  /* clock */
  #zw .clock{position:relative;width:min(270px,68vw);aspect-ratio:1;margin:20px auto 0}
  #zw .clock svg{width:100%;height:100%;overflow:visible}
  #zw .clock .bar{transform-origin:150px 150px;transform:scale(0);transition:transform 1s cubic-bezier(.16,1,.3,1)}
  #zw .sl.on .clock .bar{transform:scale(1)}
  #zw .clock text{fill:rgba(255,255,255,.7);font-size:13px;font-weight:700;text-anchor:middle;dominant-baseline:middle}
  #zw .clock .em{position:absolute;inset:0;display:grid;place-items:center;font-size:58px}
  #zw .persona{font-size:clamp(32px,9.5vw,42px);font-weight:900;letter-spacing:-.03em;margin-top:14px;text-align:center}
  /* word */
  #zw .word{font-size:clamp(54px,17vw,92px);font-weight:900;letter-spacing:-.04em;line-height:1;margin:18px 0 8px;display:flex;flex-wrap:wrap}
  #zw .word span{display:inline-block;opacity:0;transform:translateY(-120%) rotate(-12deg);background:linear-gradient(180deg,#fff,#fde68a);-webkit-background-clip:text;background-clip:text;color:transparent}
  #zw .sl.on .word span{animation:zwDrop .7s cubic-bezier(.34,1.56,.64,1) forwards}
  @keyframes zwDrop{to{opacity:1;transform:none}}
  #zw .quote{margin-top:20px;padding:18px 20px;border-radius:18px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);font-size:17px;line-height:1.45;backdrop-filter:blur(8px)}
  #zw .quote.it{font-style:italic}
  /* themes + awards */
  #zw .tiles{display:grid;gap:10px;margin-top:20px}
  #zw .tile{display:flex;gap:14px;align-items:center;padding:14px 16px;border-radius:18px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.16);backdrop-filter:blur(8px)}
  #zw .tile .e{font-size:30px;width:50px;height:50px;flex:none;display:grid;place-items:center;border-radius:14px;background:rgba(255,255,255,.12)}
  #zw .tile b{display:block;font-size:17px;font-weight:800}
  #zw .tile span{display:block;font-size:13.5px;opacity:.82;margin-top:2px}
  #zw .tile{opacity:0;transform:translateX(40px)}
  #zw .sl.on .tile{animation:zwIn .7s cubic-bezier(.16,1,.3,1) forwards}
  #zw .award{perspective:900px}
  #zw .award .tile{transform:rotateY(80deg);transform-origin:left;opacity:0}
  #zw .sl.on .award .tile{animation:zwFlip .9s cubic-bezier(.16,1,.3,1) forwards}
  @keyframes zwFlip{to{opacity:1;transform:none}}
  #zw .award .tile .e{background:linear-gradient(135deg,#fde047,#f59e0b);box-shadow:0 0 20px rgba(253,224,71,.45)}
  /* lists */
  #zw ol{margin:16px 0 0;padding:0;list-style:none;counter-reset:z}
  #zw ol li{counter-increment:z;display:flex;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid rgba(255,255,255,.14);font-size:15.5px;font-weight:650}
  #zw ol li::before{content:counter(z);width:28px;height:28px;flex:none;border-radius:50%;background:rgba(255,255,255,.16);display:grid;place-items:center;font-size:13px;font-weight:850}
  #zw ol li:first-child::before{background:#fde047;color:#1c1917}
  #zw ol li em{margin-left:auto;font-style:normal;opacity:.7;font-size:12.5px;white-space:nowrap}
  #zw ol li b{font-weight:650;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  /* pictures */
  #zw .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:20px}
  #zw .grid div{aspect-ratio:1;border-radius:12px;overflow:hidden;background:rgba(255,255,255,.08);opacity:0;transform:scale(.7) rotate(-4deg)}
  #zw .sl.on .grid div{animation:zwPopIn .6s cubic-bezier(.34,1.56,.64,1) forwards}
  #zw .grid img{width:100%;height:100%;object-fit:cover;animation:zwKen 9s ease-in-out infinite alternate}
  @keyframes zwKen{to{transform:scale(1.15) translate(3%,-3%)}}
  /* vinyl */
  #zw .vinyl{position:relative;width:min(240px,60vw);aspect-ratio:1;margin:18px auto 8px;border-radius:50%;background:repeating-radial-gradient(circle at 50% 50%,#111 0 2px,#1d1d1d 2px 4px);box-shadow:0 20px 60px rgba(0,0,0,.5),inset 0 0 0 1px rgba(255,255,255,.06)}
  #zw .sl.on .vinyl{animation:zwSpin 3.2s linear infinite}
  #zw .vinyl::after{content:'';position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 40deg,transparent 0 20%,rgba(255,255,255,.14) 25%,transparent 32% 70%,rgba(255,255,255,.1) 75%,transparent 82%)}
  #zw .vinyl .lab{position:absolute;inset:32%;border-radius:50%;background:linear-gradient(135deg,var(--a),var(--b));display:grid;place-items:center;font-weight:900;font-size:22px}
  #zw .vinyl .lab::after{content:'';width:10px;height:10px;border-radius:50%;background:#05040c;position:absolute}
  #zw .eq{display:flex;gap:4px;justify-content:center;height:30px;align-items:flex-end;margin-top:14px}
  #zw .eq i{width:5px;border-radius:3px;background:#fff;height:20%}
  #zw .sl.on .eq i{animation:zwEq .9s ease-in-out infinite alternate}
  @keyframes zwEq{to{height:100%}}
  #zw .song{font-size:clamp(26px,7.6vw,34px);font-weight:900;text-align:center;letter-spacing:-.02em;margin-top:10px}
  /* stars (next year) */
  #zw .stars{position:absolute;inset:0;z-index:-1}
  #zw .stars i{position:absolute;width:2px;height:2px;border-radius:50%;background:#fff;animation:zwTw 3s ease-in-out infinite alternate}
  @keyframes zwTw{from{opacity:.15}to{opacity:1}}
  /* summary */
  #zw .card{padding:22px;border-radius:24px;background:linear-gradient(160deg,rgba(255,255,255,.16),rgba(255,255,255,.05));border:1px solid rgba(255,255,255,.22);backdrop-filter:blur(14px);box-shadow:0 20px 60px rgba(0,0,0,.35)}
  #zw .card .who{font-size:12px;opacity:.75;font-weight:800;letter-spacing:.16em;text-transform:uppercase}
  #zw .card .pn{font-size:25px;font-weight:900;margin-top:8px;display:flex;align-items:center;gap:10px}
  #zw .card .wd{font-size:14px;opacity:.85;margin-top:4px}
  #zw .card .duo{margin-top:14px}#zw .card .duo b{font-size:26px}
  #zw .card .th{display:flex;gap:6px;flex-wrap:wrap;margin-top:12px}
  #zw .card .th span{padding:6px 10px;border-radius:999px;background:rgba(255,255,255,.14);font-size:12.5px;font-weight:700}
  #zw .acts{display:flex;gap:10px;margin-top:16px;flex-wrap:wrap;position:relative;z-index:9}
  #zw .acts button{flex:1;min-width:110px;padding:14px;border-radius:15px;border:0;font-weight:850;font-size:14.5px;cursor:pointer;background:rgba(255,255,255,.15);color:#fff;transition:transform .15s}
  #zw .acts button.pri{background:#fff;color:#1e1b4b}
  #zw .acts button:hover{transform:translateY(-2px)}
  #zw .tapl,#zw .tapr{position:absolute;top:70px;bottom:0;z-index:7}
  #zw .tapl{left:0;width:30%}#zw .tapr{right:0;width:70%}
  #zw .st.end .tapr,#zw .st.end .tapl,#zw .st.game .tapr,#zw .st.game .tapl{display:none}
  #zw .tip{position:absolute;bottom:16px;left:0;right:0;text-align:center;font-size:12px;opacity:.55;z-index:6;letter-spacing:.04em}
  #zw .load{position:absolute;inset:0;display:grid;place-items:center;text-align:center;background:radial-gradient(60% 50% at 50% 40%,#3b0764,#05040c)}
  #zw .load .yrs{font-size:72px;font-weight:900;letter-spacing:-.04em;font-variant-numeric:tabular-nums}
  #zw .load p{font-size:15px;opacity:.75;margin-top:6px}
  #zw .conf{position:absolute;inset:0;pointer-events:none;z-index:6}
  #zw .help{position:absolute;bottom:18px;left:50%;transform:translateX(-50%);font-size:12px;opacity:.45;white-space:nowrap}
  @media (max-width:520px),(max-height:960px){#zw .help{display:none}}
  @media (prefers-reduced-motion:reduce){#zw .mesh,#zw .grid img,#zw .sl.on .vinyl,#zw .orb *{animation:none!important}#zw .an,#zw .pop,#zw .tile,#zw .yr span,#zw .word span,#zw .cal i,#zw .grid div{opacity:1!important;transform:none!important;animation:none!important}}
  .zw-invite{position:fixed;right:18px;bottom:18px;z-index:9000;width:min(340px,calc(100vw - 36px));padding:18px 18px 15px;border-radius:20px;color:#fff;font-family:Inter,system-ui,sans-serif;overflow:hidden;
    background:linear-gradient(135deg,#4f46e5,#9333ea 55%,#db2777);box-shadow:0 18px 50px rgba(79,70,229,.45);animation:zwPop .6s cubic-bezier(.2,.9,.3,1.3)}
  .zw-invite::before{content:'2026';content:attr(data-y);position:absolute;right:-8px;top:-18px;font-size:86px;font-weight:900;opacity:.13;letter-spacing:-.05em}
  .zw-invite b{display:block;font-size:16.5px;position:relative}.zw-invite span{display:block;font-size:13px;opacity:.92;margin-top:4px;position:relative}
  .zw-invite div{display:flex;gap:8px;margin-top:13px;position:relative}
  .zw-invite button{border:0;border-radius:11px;padding:10px 14px;font-weight:850;cursor:pointer;font-size:13px}
  .zw-invite .go{background:#fff;color:#4c1d95;flex:1}.zw-invite .no{background:rgba(255,255,255,.18);color:#fff}
  @keyframes zwPop{from{opacity:0;transform:translateY(24px) scale(.94)}}`;

  const hourLabel = (h) => h == null ? '' : (h % 12 || 12) + (h < 12 ? 'am' : 'pm');
  const niceDate = (iso, long) => { if (!iso) return ''; const d = new Date(iso + 'T12:00:00'); return d.toLocaleDateString([], long ? { weekday: 'long', day: 'numeric', month: 'long' } : { day: 'numeric', month: 'long' }); };
  const letters = (w, d0) => [...String(w)].map((c, i) => `<span style="animation-delay:${(d0 || 0.4) + i * 0.08}s">${esc(c)}</span>`).join('');

  // ── sound: a soft synth pad under the story, a whoosh per card, a chime on reveals (off with M or 🔊) ──
  function makeSound() {
    let ctx = null, out = null, pad = null, on = true;
    try { on = localStorage.getItem('zw_sound') !== '0'; } catch (e) {}
    function init() {
      if (ctx || !on) return;
      try {
        const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
        ctx = new AC(); out = ctx.createGain(); out.gain.value = 0.0001; out.connect(ctx.destination);
        out.gain.exponentialRampToValueAtTime(0.5, ctx.currentTime + 2);
        const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 900; lp.connect(out);
        pad = []; const chords = [[220, 277.2, 329.6], [196, 246.9, 293.7], [174.6, 220, 261.6], [196, 246.9, 329.6]];
        chords[0].forEach((f, i) => {
          [-4, 4].forEach((det) => {
            const o = ctx.createOscillator(), g = ctx.createGain(); o.type = 'sawtooth'; o.frequency.value = f; o.detune.value = det;
            g.gain.value = 0.018; o.connect(g); g.connect(lp); o.start(); pad.push({ o, i });
          });
        });
        let step = 0;
        pad.timer = setInterval(() => { step = (step + 1) % chords.length; pad.forEach((p) => p.o.frequency.setTargetAtTime(chords[step][p.i], ctx.currentTime, 0.6)); }, 4000);
      } catch (e) { ctx = null; }
    }
    function tone(f, t, dur, peak, type) {
      if (!ctx || !on) return;
      const o = ctx.createOscillator(), g = ctx.createGain(); o.type = type || 'sine'; o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, ctx.currentTime + t); g.gain.exponentialRampToValueAtTime(peak, ctx.currentTime + t + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + dur);
      o.connect(g); g.connect(out); o.start(ctx.currentTime + t); o.stop(ctx.currentTime + t + dur + 0.05);
    }
    function whoosh() {
      if (!ctx || !on) return;
      const n = ctx.createBufferSource(), b = ctx.createBuffer(1, ctx.sampleRate * 0.5, ctx.sampleRate), d = b.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.sin(Math.PI * i / d.length);
      const bp = ctx.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = 1.2; bp.frequency.setValueAtTime(400, ctx.currentTime); bp.frequency.exponentialRampToValueAtTime(3000, ctx.currentTime + 0.45);
      const g = ctx.createGain(); g.gain.value = 0.12; n.buffer = b; n.connect(bp); bp.connect(g); g.connect(out); n.start();
    }
    return {
      get on() { return on; },
      start() { init(); if (ctx && ctx.state === 'suspended') ctx.resume(); },
      whoosh, chime() { [880, 1108.7, 1318.5].forEach((f, i) => tone(f, i * 0.09, 0.9, 0.05)); },
      good() { [659.3, 830.6, 987.8, 1318.5].forEach((f, i) => tone(f, i * 0.08, 0.6, 0.06)); },
      bad() { tone(220, 0, 0.35, 0.05, 'triangle'); tone(185, 0.12, 0.4, 0.05, 'triangle'); },
      toggle() {
        on = !on; try { localStorage.setItem('zw_sound', on ? '1' : '0'); } catch (e) {}
        if (on) { init(); if (ctx) { ctx.resume(); out.gain.setTargetAtTime(0.5, ctx.currentTime, 0.3); } } else if (ctx) out.gain.setTargetAtTime(0.0001, ctx.currentTime, 0.15);
        return on;
      },
      stop() { if (!ctx) return; try { out.gain.setTargetAtTime(0.0001, ctx.currentTime, 0.2); clearInterval(pad && pad.timer); const c = ctx; setTimeout(() => c.close(), 700); } catch (e) {} ctx = null; },
    };
  }

  // ── the cards ──
  function build() {
    const S = [], Y = D.year, first = (D.name || '').split(/\s+/)[0] || 'you', st = D.story || {};
    const add = (html, o) => S.push(Object.assign({ html }, o || {}));

    add(`<svg class="orb" viewBox="0 0 300 300"><circle class="r1" cx="150" cy="150" r="140" stroke-dasharray="4 10"/><circle class="r2" cx="150" cy="150" r="100"/><circle cx="150" cy="150" r="60" stroke-dasharray="2 6"/></svg>
      <div class="k an">Zelpophai Wrapped</div>
      <div class="yr">${[...String(Y)].map((c, i) => `<span style="animation-delay:${0.25 + i * 0.12}s">${c}</span>`).join('')}</div>
      <h2 class="an d2">Hey ${esc(first)} — ready to look back at your year?</h2>
      <p class="an d3">${D.messages ? 'Everything you asked, made and learned with Zelpophai, in a few quick cards.' : 'Your story is only just beginning — here\'s where it starts.'}</p>
      <div class="pill an d4">Tap to begin →</div>`);

    if (D.messages) {
      // guessing game
      const real = D.messages, opts = [real];
      const fakes = [Math.round(real * (0.35 + Math.random() * 0.2)), Math.round(real * (1.8 + Math.random() * 0.9)), Math.round(real * 0.6), Math.round(real * 1.45)];
      for (const f of fakes) { const v = Math.max(1, f); if (opts.length < 3 && !opts.some((o) => Math.abs(o - v) < Math.max(3, real * 0.15))) opts.push(v); }
      while (opts.length < 3) opts.push(real + opts.length * 7 + 3);
      opts.sort(() => Math.random() - 0.5);
      add(`<div class="k an">Quick game</div><h2 class="an d1">How many messages do you think you sent this year?</h2>
        <div class="opts an d2">${opts.map((o) => `<button type="button" data-guess="${o}">${fmt(o)}</button>`).join('')}</div>
        <div class="verdict" aria-live="polite"></div>
        <p class="an d3" style="font-size:14px;opacity:.7">Pick one to find out.</p>`, { game: true });

      add(`<div class="k an">Messages</div><h2 class="an d1">You sent</h2><div class="big an d1" data-count="${D.messages}">0</div>
        <h2 class="an d2" style="margin-top:0">messages</h2>
        <div class="duo an d3"><div><b>${fmt(D.words)}</b><span>words typed</span></div><div><b>${D.pages >= 1 ? fmt(Math.round(D.pages)) : '<1'}</b><span>pages of a book</span></div>
        ${D.questions ? `<div><b>${fmt(D.questions)}</b><span>questions asked</span></div>` : `<div><b>${fmt(D.longest)}</b><span>words in your longest message</span></div>`}<div><b>${fmt(D.chats)}</b><span>chats started</span></div></div>`, { chime: true });

      if (D.top_pct && D.top_pct <= 50) {
        const frac = Math.max(0.04, 1 - D.top_pct / 100);
        add(`<div class="k an">Your rank</div><h2 class="an d1">You're one of Zelpophai's <span class="hl">biggest chatters</span></h2>
          <div class="ring an d1"><svg viewBox="0 0 240 240"><defs><linearGradient id="zwg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fde047"/><stop offset="1" stop-color="#f472b6"/></linearGradient></defs>
          <circle class="bgc" cx="120" cy="120" r="110"/><circle class="fg" cx="120" cy="120" r="110" data-frac="${frac}"/></svg>
          <div class="mid"><div><span>Top</span><b>${D.top_pct}%</b><span>of everyone</span></div></div></div>
          <p class="an d3" style="text-align:center">You sent more messages than ${100 - D.top_pct}% of people on Zelpophai this year.</p>`, { chime: true });
      }

      const mx = Math.max(1, ...D.daily), jan1 = new Date(Y, 0, 1).getDay(), lead = (jan1 + 6) % 7;   // Monday-first weeks
      const cells = Array(lead).fill('<i style="visibility:hidden"></i>').concat(D.daily.map((n, i) => {
        const lv = !n ? '' : n / mx > 0.75 ? 'l4' : n / mx > 0.45 ? 'l3' : n / mx > 0.2 ? 'l2' : 'l1';
        return `<i class="${lv}" style="animation-delay:${0.6 + (i / 7 | 0) * 0.025}s"></i>`;
      }));
      const hiM = D.months.indexOf(Math.max(...D.months));
      add(`<div class="k an">Showing up</div><h2 class="an d1">You chatted on <span class="hl">${fmt(D.active_days)}</span> days</h2>
        <div class="cal">${cells.join('')}</div><div class="calm">${MONTHS.map((m) => `<span>${m[0]}</span>`).join('')}</div>
        <div class="duo an d4"><div><b>${fmt(D.streak)}</b><span>day best streak 🔥</span></div><div><b>${new Date(2000, hiM, 1).toLocaleDateString([], { month: 'short' })}</b><span>your biggest month</span></div></div>`);

      const hx = Math.max(1, ...D.hours), bars = D.hours.map((n, h) => {
        const a = (h / 24) * 2 * Math.PI - Math.PI / 2, len = 18 + (n / hx) * 78, r0 = 56;
        const x1 = 150 + Math.cos(a) * r0, y1 = 150 + Math.sin(a) * r0, x2 = 150 + Math.cos(a) * (r0 + len), y2 = 150 + Math.sin(a) * (r0 + len);
        return `<line class="bar" x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${h === D.peak_hour ? '#fde047' : 'rgba(255,255,255,' + (0.25 + 0.65 * n / hx).toFixed(2) + ')'}" stroke-width="7" stroke-linecap="round" style="transition-delay:${0.5 + h * 0.04}s"/>`;
      }).join('');
      const lab = [[0, '12am'], [6, '6am'], [12, '12pm'], [18, '6pm']].map(([h, t]) => { const a = (h / 24) * 2 * Math.PI - Math.PI / 2; return `<text x="${(150 + Math.cos(a) * 150).toFixed(1)}" y="${(150 + Math.sin(a) * 150).toFixed(1)}">${t}</text>`; }).join('');
      add(`<div class="k an">Your rhythm</div><h2 class="an d1">Peak curiosity: <span class="hl">${hourLabel(D.peak_hour)}</span></h2>
        <div class="clock an d1"><svg viewBox="0 0 300 300">${bars}${lab}</svg><div class="em pop d3">${PERSONA_EMOJI[D.persona.name] || '✨'}</div></div>
        <div class="persona an d3">${esc(D.persona.name)}</div><p class="an d4" style="text-align:center;margin-top:6px">${esc(D.persona.line)}${D.night_messages ? ` ${fmt(D.night_messages)} messages after midnight.` : ''}</p>`, { chime: true });

      if (st.word) {
        add(`<div class="k an">Your year in one word</div><div class="word">${letters(st.word, 0.5)}</div>
          ${st.headline ? `<div class="quote an d4">${esc(st.headline)}</div>` : ''}`, { chime: true });
      }
      if ((st.themes || []).length) {
        add(`<div class="k an">What was on your mind</div><h2 class="an d1">Your big themes</h2>
          <div class="tiles">${st.themes.map((t, i) => `<div class="tile" style="animation-delay:${0.7 + i * 0.35}s"><div class="e">${esc(t.emoji || '✨')}</div><div><b>${esc(t.name)}</b>${t.line ? `<span>${esc(t.line)}</span>` : ''}</div></div>`).join('')}</div>`);
      } else if (D.topics.length) {
        add(`<div class="k an">What was on your mind</div><h2 class="an d1">Your top topics</h2>
          <div class="tiles">${D.topics.slice(0, 4).map((t, i) => `<div class="tile" style="animation-delay:${0.7 + i * 0.3}s"><div class="e">${['✨', '💡', '🚀', '🎯'][i]}</div><div><b>${esc(t)}</b></div></div>`).join('')}</div>`);
      }
      if (D.top_chats.length) {
        add(`<div class="k an">Deep dives</div><h2 class="an d1">The chats you kept coming back to</h2>
          <ol class="an d2">${D.top_chats.map((c) => `<li><b>${esc(c.title)}</b><em>${fmt(c.messages)} msgs</em></li>`).join('')}</ol>
          ${D.longest > 40 ? `<p class="an d3">Your longest message was <b>${fmt(D.longest)} words</b>. Now that's a question!</p>` : ''}`);
      }
      if (D.first) {
        add(`<div class="k an">Where it began</div><h2 class="an d1">${esc(niceDate(D.first.date))}</h2>
          <p class="an d1" style="margin-top:6px">Your first message of ${Y}:</p>
          <div class="quote it an d2">“${esc(D.first.text || D.first.title)}${(D.first.text || '').length >= 140 ? '…' : ''}”</div>
          ${D.busiest_day ? `<p class="an d3">Your busiest day was <b>${esc(niceDate(D.busiest_day.date, true))}</b> — <b>${fmt(D.busiest_day.messages)}</b> messages in one day.</p>` : ''}
          ${D.favourite_day ? `<div class="pill an d4">📅 Favourite day: ${esc(D.favourite_day)}</div>` : ''}`);
      }
    }
    if (D.pictures || D.videos || D.cards || D.memories) {
      const sts = [[D.pictures, 'pictures made'], [D.videos, 'videos made'], [D.cards, 'study cards'], [D.memories, 'memories saved']].filter((x) => x[0]).slice(0, 4);
      const n = Math.max(3, Math.floor(Math.min(sts.length > 2 ? 6 : 9, D.picture_urls.length) / 3) * 3);
      add(`<div class="k an">You made things</div><h2 class="an d1">${D.pictures ? `<span class="hl">${fmt(D.pictures)}</span> picture${D.pictures === 1 ? '' : 's'} brought to life` : 'Look what you made'}</h2>
        ${D.picture_urls.length ? `<div class="grid">${D.picture_urls.slice(0, n).map((u, i) => `<div style="animation-delay:${0.6 + i * 0.12}s"><img src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.style.visibility='hidden'"></div>`).join('')}</div>` : ''}
        <div class="duo an d4">${sts.map((x) => `<div><b>${fmt(x[0])}</b><span>${x[1]}</span></div>`).join('')}</div>`);
    }
    if ((st.awards || []).length) {
      add(`<div class="k an">The Zelpophai Awards ${Y}</div><h2 class="an d1">And the award goes to… <span class="hl">you</span></h2>
        <div class="tiles award">${st.awards.map((a, i) => `<div class="tile" style="animation-delay:${0.9 + i * 0.6}s"><div class="e">${esc(a.emoji || '🏆')}</div><div><b>${esc(a.title)}</b>${a.why ? `<span>${esc(a.why)}</span>` : ''}</div></div>`).join('')}</div>`, { chime: true });
    }
    if (D.features.length) {
      add(`<div class="k an">Your toolkit</div><h2 class="an d1">Your favourite powers</h2>
        <ol class="an d2">${D.features.map((f) => `<li><b>${esc(f.name)}</b><em>${fmt(f.uses)}×</em></li>`).join('')}</ol>`);
    }
    if (st.song) {
      add(`<div class="k an">The soundtrack</div><h2 class="an d1">If your year were a song, it'd be called…</h2>
        <div class="an d2"><div class="vinyl"><div class="lab">Z</div></div></div><div class="eq an d3">${Array.from({ length: 14 }, (_, i) => `<i style="animation-delay:${(i * 0.13) % 0.9}s"></i>`).join('')}</div>
        <div class="song an d3">“${esc(st.song)}”</div><p class="an d4" style="text-align:center;margin-top:4px;font-size:14px">by ${esc(D.name)} · ${Y}</p>`);
    }
    if (st.next) {
      const stars = Array.from({ length: 60 }, () => `<i style="left:${(Math.random() * 100).toFixed(1)}%;top:${(Math.random() * 100).toFixed(1)}%;animation-delay:${(Math.random() * 3).toFixed(2)}s;transform:scale(${(0.6 + Math.random() * 1.4).toFixed(2)})"></i>`).join('');
      add(`<div class="stars">${stars}</div><div class="k an">Looking ahead</div><h2 class="an d1">For ${Y + 1}, we see…</h2>
        <div class="quote an d2" style="font-size:19px;font-weight:650">✨ ${esc(st.next)}</div>
        <p class="an d3">Thanks for a brilliant ${Y}, ${esc(first)}. Here's to an even better one.</p>`);
    }
    const pe = PERSONA_EMOJI[D.persona.name] || '✨';
    add(`<div class="card an"><div class="who">${esc(D.name)} · ${Y} Wrapped</div><div class="pn"><span>${pe}</span>${esc(D.persona.name)}</div>
        ${st.word ? `<div class="wd">Year in one word: <b>${esc(st.word)}</b></div>` : ''}
        <div class="duo"><div><b>${fmt(D.messages)}</b><span>messages</span></div><div><b>${fmt(D.active_days)}</b><span>days active</span></div>
        <div><b>${fmt(D.streak)}</b><span>day best streak</span></div><div><b>${D.top_pct && D.top_pct <= 50 ? 'Top ' + D.top_pct + '%' : fmt(D.pictures)}</b><span>${D.top_pct && D.top_pct <= 50 ? 'of chatters' : 'pictures made'}</span></div></div>
        ${(st.themes || []).length ? `<div class="th">${st.themes.slice(0, 3).map((t) => `<span>${esc(t.emoji)} ${esc(t.name)}</span>`).join('')}</div>` : ''}</div>
      <div class="acts an d1"><button class="pri" data-zw="save">⬇ Save picture</button><button data-zw="share">↗ Share</button></div>
      <div class="acts an d2" style="margin-top:10px"><button data-zw="replay">↺ Watch again</button><button data-zw="close">Done</button></div>`, { last: true });
    return S;
  }

  function countUp(el) {
    const to = +el.dataset.count || 0, t1 = performance.now(), dur = reduce ? 1 : 1600;
    (function f(now) { const k = Math.min(1, (now - t1) / dur), e = 1 - Math.pow(1 - k, 4); el.textContent = fmt(Math.round(to * e)); if (k < 1 && root) requestAnimationFrame(f); })(t1);
  }
  function confetti(burst) {
    if (reduce || !root) return;
    const cv = root.querySelector('.conf'), stg = root.querySelector('.st'), r = stg.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = r.width * dpr; cv.height = r.height * dpr; const c = cv.getContext('2d'); c.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cols = ['#fde047', '#f472b6', '#60a5fa', '#a78bfa', '#34d399', '#fb923c', '#fff'];
    const P = Array.from({ length: burst || 170 }, () => ({ x: r.width * (0.2 + Math.random() * 0.6), y: r.height * 0.42, vx: (Math.random() - .5) * 11, vy: -Math.random() * 13 - 3, s: 5 + Math.random() * 6, a: Math.random() * 6, va: (Math.random() - .5) * .35, c: cols[Math.random() * cols.length | 0], round: Math.random() < 0.3 }));
    const t1 = performance.now();
    (function f(now) {
      if (!root) return; c.clearRect(0, 0, r.width, r.height);
      P.forEach((p) => { p.vy += .3; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.a += p.va; c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.fillStyle = p.c; if (p.round) { c.beginPath(); c.arc(0, 0, p.s / 2.6, 0, 6.28); c.fill(); } else c.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); c.restore(); });
      if (now - t1 < 3500) requestAnimationFrame(f); else c.clearRect(0, 0, r.width, r.height);
    })(t1);
  }

  // shrink a card's content to fit when the screen is short or there's a lot on it
  function fit(el) {
    const inn = el && el.querySelector('.in'); if (!inn) return;
    inn.style.zoom = 1;
    const cs = getComputedStyle(el), avail = el.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
    const h = inn.scrollHeight;
    if (h > avail && avail > 0) inn.style.zoom = Math.max(0.5, (avail - 4) / h).toFixed(3);
  }
  function show(i) {
    const prevIdx = idx;
    idx = Math.max(0, Math.min(slides.length - 1, i));
    const els = root.querySelectorAll('.sl');
    els.forEach((s, k) => {
      const on = k === idx; s.classList.toggle('on', on);
      if (on) s.querySelectorAll('.an,.pop,.tile,.yr span,.word span,.cal i,.grid div').forEach((a) => { a.style.animationName = 'none'; void a.offsetWidth; a.style.animationName = ''; });
    });
    const S = slides[idx], stg = root.querySelector('.st');
    stg.classList.toggle('end', !!S.last); stg.classList.toggle('game', !!S.game && !S.answered);
    const P = PAL[idx % PAL.length]; root.style.setProperty('--ga', P[0]); root.style.setProperty('--gb', P[1]);
    const el = els[idx];
    fit(el);
    const cnt = el.querySelector('[data-count]'); if (cnt) { cnt.textContent = '0'; setTimeout(() => cnt.isConnected && countUp(cnt), reduce ? 0 : 450); }
    const fg = el.querySelector('.ring .fg'); if (fg) { fg.style.strokeDashoffset = 691; requestAnimationFrame(() => requestAnimationFrame(() => { fg.style.strokeDashoffset = 691 * (1 - (+fg.dataset.frac || 0)); })); }
    root.querySelectorAll('.bars i b').forEach((b, k) => { b.style.width = k < idx ? '100%' : '0'; });
    if (sfx && idx !== prevIdx) { sfx.whoosh(); if (S.chime) setTimeout(() => sfx.chime(), 700); }
    if (S.last) { confetti(); if (sfx) setTimeout(() => sfx.good(), 200); }
    elapsed = 0; t0 = performance.now();
  }
  function tick(now) {
    if (!root) return;
    raf = requestAnimationFrame(tick);
    const S = slides[idx];
    if (paused || held || S.last || (S.game && !S.answered)) { t0 = now - elapsed; return; }
    elapsed = now - t0;
    const b = root.querySelectorAll('.bars i b')[idx]; if (b) b.style.width = Math.min(100, elapsed / DUR * 100) + '%';
    if (elapsed >= DUR) show(idx + 1);
  }
  const next = () => { const S = slides[idx]; if (S.game && !S.answered) return; show(idx + 1); };
  const prev = () => show(idx - 1);

  function guess(btn) {
    const S = slides[idx]; if (!S.game || S.answered) return;
    S.answered = true; root.querySelector('.st').classList.remove('game');
    const box = btn.closest('.opts'); box.classList.add('done');
    const right = +btn.dataset.guess === D.messages, v = box.parentNode.querySelector('.verdict');
    box.querySelectorAll('button').forEach((b) => { if (+b.dataset.guess === D.messages) b.classList.add('right'); else if (b === btn) b.classList.add('wrong'); else b.classList.add('dim'); });
    v.textContent = right ? 'Spot on! You know yourself well 🎯' : `Not quite — it was ${fmt(D.messages)}! 👀`;
    if (sfx) right ? sfx.good() : sfx.bad();
    if (right) confetti(90);
    elapsed = DUR - 2600; t0 = performance.now() - elapsed;   // linger a moment, then move on
  }

  function onKey(e) {
    if (!root) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); e.stopPropagation(); prev(); }
    else if (e.key === 'm' || e.key === 'M') { e.preventDefault(); e.stopPropagation(); toggleSound(); }
    else if (/^[1-3]$/.test(e.key) && slides[idx].game) { const b = root.querySelectorAll('.sl.on .opts button')[+e.key - 1]; if (b) guess(b); }
    else e.stopPropagation();
  }
  function toggleSound() { if (!sfx) return; const on = sfx.toggle(); const b = root && root.querySelector('[data-zw="snd"]'); if (b) { b.textContent = on ? '🔊' : '🔇'; b.setAttribute('aria-label', on ? 'Sound on' : 'Sound off'); } }

  // ── the summary picture (1080×1350) ──
  function picture() {
    const W = 1080, H = 1350, cv = document.createElement('canvas'); cv.width = W; cv.height = H; const c = cv.getContext('2d');
    const st = D.story || {}, F = 'Inter, system-ui, -apple-system, "Segoe UI", sans-serif';
    c.fillStyle = '#0b0618'; c.fillRect(0, 0, W, H);
    const blob = (x, y, r, col) => { const g = c.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, col); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.fillRect(0, 0, W, H); };
    blob(160, 200, 700, 'rgba(124,58,237,.85)'); blob(980, 1180, 760, 'rgba(236,72,153,.7)'); blob(900, 300, 420, 'rgba(59,130,246,.45)');
    c.globalAlpha = .07; c.fillStyle = '#fff'; c.font = `900 520px ${F}`; c.fillText(String(D.year).slice(2), 380, 1240); c.globalAlpha = 1;
    const rr = (x, y, w, h, r) => { c.beginPath(); if (c.roundRect) c.roundRect(x, y, w, h, r); else c.rect(x, y, w, h); };
    const lg = c.createLinearGradient(80, 80, 164, 164); lg.addColorStop(0, '#60a5fa'); lg.addColorStop(1, '#d946ef'); c.fillStyle = lg; rr(80, 80, 84, 84, 24); c.fill();
    c.fillStyle = '#fff'; c.textAlign = 'center'; c.font = `900 52px ${F}`; c.fillText('Z', 122, 140); c.textAlign = 'left';
    c.font = `750 34px ${F}`; c.fillText('Zelpophai Wrapped', 188, 136);
    c.font = `800 34px ${F}`; c.globalAlpha = .75; c.fillText(String(D.year), W - 160, 136); c.globalAlpha = 1;
    const fit = (t, size, weight, maxW) => { let s = size; c.font = `${weight} ${s}px ${F}`; while (c.measureText(t).width > maxW && s > 20) { s -= 2; c.font = `${weight} ${s}px ${F}`; } };
    fit(D.name || '', 92, 900, W - 160); c.fillText(D.name || '', 80, 300);
    fit((PERSONA_EMOJI[D.persona.name] || '✨') + ' ' + D.persona.name, 58, 850, W - 160); c.fillStyle = '#fde047'; c.fillText((PERSONA_EMOJI[D.persona.name] || '✨') + ' ' + D.persona.name, 80, 385); c.fillStyle = '#fff';
    if (st.word) { c.font = `600 34px ${F}`; c.globalAlpha = .85; c.fillText('My year in one word:', 80, 455); c.globalAlpha = 1; fit(st.word, 64, 900, W - 160); c.fillText(st.word, 80, 525); }
    const top = st.word ? 575 : 470;
    const box = (x, y, big, small) => { c.fillStyle = 'rgba(255,255,255,.13)'; rr(x, y, 445, 172, 32); c.fill(); c.strokeStyle = 'rgba(255,255,255,.2)'; c.lineWidth = 2; c.stroke(); c.fillStyle = '#fff'; fit(big, 76, 900, 380); c.fillText(big, x + 32, y + 92); c.font = `600 30px ${F}`; c.globalAlpha = .82; c.fillText(small, x + 32, y + 142); c.globalAlpha = 1; };
    box(80, top, fmt(D.messages), 'messages sent'); box(555, top, fmt(D.active_days), 'days active');
    box(80, top + 192, fmt(D.streak) + ' 🔥', 'day best streak');
    box(555, top + 192, D.top_pct && D.top_pct <= 50 ? 'Top ' + D.top_pct + '%' : fmt(D.pictures), D.top_pct && D.top_pct <= 50 ? 'of all chatters' : 'pictures made');
    let y = top + 430;
    const th = (st.themes || []).slice(0, 3);
    if (th.length) {
      c.font = `700 30px ${F}`; c.globalAlpha = .8; c.fillText('MY BIG THEMES', 80, y); c.globalAlpha = 1; y += 26;
      let x = 80; th.forEach((t) => { const lbl = `${t.emoji} ${t.name}`; c.font = `750 32px ${F}`; const w = Math.min(c.measureText(lbl).width + 44, W - 160); if (x + w > W - 80) { x = 80; y += 76; } c.fillStyle = 'rgba(255,255,255,.16)'; rr(x, y, w, 62, 31); c.fill(); c.fillStyle = '#fff'; c.fillText(lbl, x + 22, y + 42); x += w + 14; });
      y += 128;
    }
    if (st.song && y < H - 150) { c.font = `600 30px ${F}`; c.globalAlpha = .85; c.fillText('🎵 Song of my year', 80, y); c.globalAlpha = 1; fit('“' + st.song + '”', 44, 850, W - 160); c.fillText('“' + st.song + '”', 80, y + 52); }
    c.font = `650 30px ${F}`; c.globalAlpha = .7; c.fillText('zelpophai.com', 80, H - 64); c.globalAlpha = 1;
    return new Promise((res) => cv.toBlob(res, 'image/png'));
  }
  async function save() {
    const b = await picture(); if (!b) return;
    const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `zelpophai-wrapped-${D.year}.png`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
    toast('Saved your Wrapped picture');
  }
  async function share() {
    const st = D.story || {};
    const text = `My ${D.year} with Zelpophai: ${fmt(D.messages)} messages over ${fmt(D.active_days)} days${st.word ? ` — my year in one word: ${st.word}` : ''}. I'm ${D.persona.name}! ${PERSONA_EMOJI[D.persona.name] || '✨'}`;
    try {
      const b = await picture(), f = b && new File([b], `zelpophai-wrapped-${D.year}.png`, { type: 'image/png' });
      if (f && navigator.canShare && navigator.canShare({ files: [f] })) return await navigator.share({ files: [f], text, title: 'My Zelpophai Wrapped' });
      if (navigator.share) return await navigator.share({ text, url: location.origin, title: 'My Zelpophai Wrapped' });
    } catch (e) { if (e && e.name === 'AbortError') return; }
    try { await navigator.clipboard.writeText(text + ' ' + location.origin); toast('Copied — paste it anywhere to share'); } catch (e) { save(); }
  }
  const toast = (m) => { if (typeof showToast === 'function') showToast(m, 'success'); };

  function close() {
    if (!root) return;
    cancelAnimationFrame(raf);
    document.removeEventListener('keydown', onKey, true);
    if (sfx) { sfx.stop(); sfx = null; }
    const r = root; root = null; r.classList.remove('on'); setTimeout(() => r.remove(), 400);
    document.documentElement.style.overflow = '';
    if (lastFocus && lastFocus.focus) try { lastFocus.focus({ preventScroll: true }); } catch (e) {}
  }

  async function open(year) {
    if (root) return;
    if (!document.getElementById('zw-css')) { const s = document.createElement('style'); s.id = 'zw-css'; s.textContent = css; document.head.appendChild(s); }
    lastFocus = document.activeElement;
    sfx = makeSound(); sfx.start();   // opened by a tap, so the browser lets it play
    root = document.createElement('div'); root.id = 'zw'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'Your year with Zelpophai');
    const Y = year || (new Date().getMonth() === 0 ? new Date().getFullYear() - 1 : new Date().getFullYear());
    root.innerHTML = `<div class="amb"></div><div class="st"><div class="load"><div><div class="yrs">${Y - 1}</div><p>Rewinding your year…</p></div></div></div>`;
    document.body.appendChild(root); document.documentElement.style.overflow = 'hidden';
    requestAnimationFrame(() => root && root.classList.add('on'));
    document.addEventListener('keydown', onKey, true);
    let ys = Y - 1; const ld = setInterval(() => { const e = root && root.querySelector('.yrs'); if (!e) return clearInterval(ld); ys = ys === Y ? Y - 1 : Y; e.textContent = ys; }, 380);
    const minWait = new Promise((r) => setTimeout(r, reduce ? 0 : 1100));
    try {
      const tz = new Date().getTimezoneOffset();
      const r = await fetch(`/api/wrapped?tz=${tz}${year ? '&year=' + (year | 0) : ''}`, { credentials: 'same-origin' });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || 'Your year in review isn\'t available right now.');
      D = d; await minWait;
    } catch (e) {
      clearInterval(ld);
      if (root) { root.querySelector('.load').innerHTML = `<div style="padding:30px;text-align:center"><b>${esc(e.message)}</b><div class="acts" style="justify-content:center"><button data-zw="close" class="pri" style="flex:none">Close</button></div></div>`; root.querySelector('[data-zw="close"]').onclick = close; }
      return;
    }
    clearInterval(ld);
    if (!root) return;
    slides = build();
    const stg = root.querySelector('.st');
    stg.innerHTML = `<div class="bars">${slides.map(() => '<i><b></b></i>').join('')}</div>
      <div class="top"><span class="lg">Z</span><span>Wrapped ${D.year}</span><span class="sp"></span><button type="button" data-zw="snd" aria-label="${sfx.on ? 'Sound on' : 'Sound off'}" title="Sound (M)">${sfx.on ? '🔊' : '🔇'}</button><button type="button" data-zw="close" aria-label="Close" title="Close (Esc)">✕</button></div>
      ${slides.map((S, i) => { const P = PAL[i % PAL.length]; return `<section class="sl" style="--a:${P[0]};--b:${P[1]};--c:${P[2]}"><div class="mesh"></div><div class="grain"></div><div class="in">${S.html}</div></section>`; }).join('')}
      <div class="tapl"></div><div class="tapr"></div><canvas class="conf"></canvas>`;
    root.insertAdjacentHTML('beforeend', '<div class="help">← → to move · hold to pause · M for sound · Esc to close</div>');
    let downT = 0;
    stg.addEventListener('pointerdown', (e) => { if (e.target.closest('button')) return; downT = performance.now(); held = true; });
    stg.addEventListener('pointerup', (e) => {
      held = false; if (e.target.closest('button')) return;
      if (performance.now() - downT > 350) return;                 // a long press only pauses
      if (e.target.closest('.tapl')) prev(); else if (e.target.closest('.tapr')) next();
    });
    stg.addEventListener('pointercancel', () => { held = false; });
    stg.addEventListener('pointerleave', () => { held = false; });
    stg.addEventListener('click', (e) => {
      const g = e.target.closest('[data-guess]'); if (g) return guess(g);
      const b = e.target.closest('[data-zw]'); if (!b) return;
      const a = b.dataset.zw;
      if (a === 'close') close(); else if (a === 'replay') { slides.forEach((S) => { if (S.game) S.answered = false; }); root.querySelectorAll('.opts').forEach((o) => { o.classList.remove('done'); o.querySelectorAll('button').forEach((x) => x.className = ''); o.parentNode.querySelector('.verdict').textContent = ''; }); show(0); }
      else if (a === 'save') save(); else if (a === 'share') share(); else if (a === 'snd') toggleSound();
    });
    // a gentle 3D tilt that follows the pointer (computers only)
    if (!reduce && window.matchMedia('(pointer: fine)').matches && innerWidth > 640) {
      root.addEventListener('pointermove', (e) => { const r = stg.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5; stg.style.transform = `rotateY(${(x * 5).toFixed(2)}deg) rotateX(${(-y * 5).toFixed(2)}deg)`; });
      root.addEventListener('pointerleave', () => { stg.style.transform = ''; });
    }
    document.addEventListener('visibilitychange', () => { paused = document.hidden; });
    window.addEventListener('resize', () => { if (root) fit(root.querySelectorAll('.sl')[idx]); });
    idx = -1; show(0); raf = requestAnimationFrame(tick);
    try { localStorage.setItem('zp_wrapped_seen_' + D.year, '1'); } catch (e) {}
  }

  // at the end of the year (28 Nov → 15 Jan), a one-time card offers your Wrapped
  function invite(user) {
    if (!user || (user.username || '').startsWith('guest_')) return;
    const n = new Date(), m = n.getMonth() + 1, d = n.getDate();
    const year = m === 1 ? n.getFullYear() - 1 : n.getFullYear();
    if (!((m === 11 && d >= 28) || m === 12 || (m === 1 && d <= 15))) return;
    try { if (localStorage.getItem('zp_wrapped_seen_' + year) || localStorage.getItem('zp_wrapped_skip_' + year)) return; } catch (e) { return; }
    setTimeout(() => {
      if (document.querySelector('.zw-invite, #zw, .zu-box')) return;
      if (!document.getElementById('zw-css')) { const s = document.createElement('style'); s.id = 'zw-css'; s.textContent = css; document.head.appendChild(s); }
      const c = document.createElement('div'); c.className = 'zw-invite'; c.setAttribute('role', 'status'); c.dataset.y = year;
      c.innerHTML = `<b>✨ Your ${year} Wrapped is ready</b><span>Guess your stats, meet your chat personality and see your year in one word.</span><div><button class="go">See my year</button><button class="no">Later</button></div>`;
      c.querySelector('.go').onclick = () => { c.remove(); open(year); };
      c.querySelector('.no').onclick = () => { c.remove(); try { localStorage.setItem('zp_wrapped_skip_' + year, '1'); } catch (e) {} };
      document.body.appendChild(c);
    }, 6000);
  }

  window.ZPWrapped = { open, invite };
})();
