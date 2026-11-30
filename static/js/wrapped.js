/* Your year with Zelpophai (26.7.21) — a story-style year in review, like a "Wrapped".
   Open it from the account menu ("Your 2026"), the /wrapped command, or the card that appears at the end
   of the year. Tap the right side (or →) for the next card, the left side (or ←) to go back, hold to pause,
   Esc to close. The last card can be saved as a picture or shared. window.ZPWrapped.open(year) */
(function () {
  'use strict';
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (n) => Number(n || 0).toLocaleString();
  const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const DUR = 6500;
  let root = null, D = null, slides = [], idx = 0, timer = 0, t0 = 0, paused = false, elapsed = 0, raf = 0, lastFocus = null;

  const css = `
  #zw{position:fixed;inset:0;z-index:2147480000;display:grid;place-items:center;background:rgba(3,4,12,.86);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);font-family:Inter,system-ui,-apple-system,sans-serif;color:#fff;opacity:0;transition:opacity .35s}
  #zw.on{opacity:1}
  #zw .st{position:relative;width:min(440px,100vw);height:min(800px,100dvh);border-radius:26px;overflow:hidden;box-shadow:0 40px 120px rgba(0,0,0,.6);user-select:none;-webkit-user-select:none;touch-action:manipulation}
  @media (max-width:520px){#zw .st{width:100vw;height:100dvh;border-radius:0}}
  #zw .bars{position:absolute;top:12px;left:12px;right:12px;display:flex;gap:4px;z-index:5}
  #zw .bars i{flex:1;height:3px;border-radius:3px;background:rgba(255,255,255,.28);overflow:hidden}
  #zw .bars i b{display:block;height:100%;width:0;background:#fff}
  #zw .top{position:absolute;top:24px;left:16px;right:10px;display:flex;align-items:center;gap:10px;z-index:6;font-size:13px;font-weight:600;opacity:.92}
  #zw .top .lg{width:26px;height:26px;border-radius:8px;display:grid;place-items:center;background:linear-gradient(135deg,#60a5fa,#8b5cf6 60%,#d946ef);font-weight:900;font-size:14px}
  #zw .top .sp{flex:1}
  #zw .top button{background:rgba(255,255,255,.14);border:0;color:#fff;width:34px;height:34px;border-radius:50%;cursor:pointer;display:grid;place-items:center;font-size:18px}
  #zw .top button:hover{background:rgba(255,255,255,.26)}
  #zw .sl{position:absolute;inset:0;isolation:isolate;background:linear-gradient(160deg,color-mix(in srgb,var(--a) 55%,#0b0b1a),color-mix(in srgb,var(--b) 55%,#0b0b1a));padding:84px 28px 40px;display:flex;flex-direction:column;justify-content:center;opacity:0;pointer-events:none;transition:opacity .45s}
  #zw .sl.on{opacity:1;pointer-events:auto}
  #zw .bg{position:absolute;inset:0;z-index:-1;overflow:hidden}
  #zw .bg::before,#zw .bg::after{content:'';position:absolute;width:140%;height:70%;border-radius:50%;filter:blur(60px);opacity:.75;animation:zwBlob 14s ease-in-out infinite alternate}
  #zw .bg::before{left:-30%;top:-15%;background:var(--a)}#zw .bg::after{right:-40%;bottom:-20%;background:var(--b);animation-delay:-7s}
  @keyframes zwBlob{0%{transform:translate(0,0) rotate(0)}100%{transform:translate(12%,10%) rotate(25deg)}}
  #zw .k{font-size:13px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;opacity:.8}
  #zw h2{font-size:clamp(28px,8.4vw,38px);line-height:1.08;font-weight:850;margin:12px 0 0;letter-spacing:-.02em}
  #zw .big{font-size:clamp(64px,22vw,104px);font-weight:900;line-height:.95;letter-spacing:-.04em;margin:10px 0 4px;background:linear-gradient(180deg,#fff,rgba(255,255,255,.72));-webkit-background-clip:text;background-clip:text;color:transparent}
  #zw p{font-size:17px;line-height:1.45;opacity:.9;margin:14px 0 0}
  #zw .pill{display:inline-block;margin-top:18px;padding:9px 16px;border-radius:999px;background:rgba(255,255,255,.16);font-weight:700;font-size:14px}
  #zw .an{opacity:0;transform:translateY(18px)}
  #zw .sl.on .an{animation:zwIn .7s cubic-bezier(.2,.8,.2,1) forwards}
  #zw .sl.on .an.d1{animation-delay:.25s}#zw .sl.on .an.d2{animation-delay:.6s}#zw .sl.on .an.d3{animation-delay:1s}#zw .sl.on .an.d4{animation-delay:1.5s}
  @keyframes zwIn{to{opacity:1;transform:none}}
  #zw .chart{display:flex;align-items:flex-end;gap:5px;height:130px;margin-top:26px}
  #zw .chart div{flex:1;display:flex;flex-direction:column;align-items:center;gap:6px;height:100%;justify-content:flex-end}
  #zw .chart div i{width:100%;border-radius:6px 6px 3px 3px;background:rgba(255,255,255,.85);transform-origin:bottom;transform:scaleY(0);transition:transform .9s cubic-bezier(.2,.8,.2,1)}
  #zw .chart div i.hi{background:#fde047}
  #zw .chart div span{font-size:10px;opacity:.75}
  #zw .sl.on .chart div i{transform:scaleY(1)}
  #zw .hrs{gap:2px;height:110px}#zw .hrs div span{font-size:9px}
  #zw .tags{display:flex;flex-wrap:wrap;gap:10px;margin-top:22px}
  #zw .tags span{padding:10px 16px;border-radius:999px;background:rgba(255,255,255,.15);font-weight:750;font-size:clamp(15px,4.4vw,19px);border:1px solid rgba(255,255,255,.22)}
  #zw .tags span:first-child{background:#fff;color:#1e1b4b;font-size:clamp(19px,5.6vw,24px)}
  #zw ol{margin:20px 0 0;padding:0;list-style:none;counter-reset:z}
  #zw ol li{counter-increment:z;display:flex;gap:12px;align-items:center;padding:11px 0;border-bottom:1px solid rgba(255,255,255,.15);font-size:16px;font-weight:600}
  #zw ol li::before{content:counter(z);width:28px;height:28px;flex:none;border-radius:50%;background:rgba(255,255,255,.18);display:grid;place-items:center;font-size:13px;font-weight:800}
  #zw ol li em{margin-left:auto;font-style:normal;opacity:.7;font-size:13px;white-space:nowrap}
  #zw ol li b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #zw .quote{margin-top:22px;padding:18px 20px;border-radius:18px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.2);font-size:17px;line-height:1.45;font-style:italic}
  #zw .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:20px}
  #zw .grid img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:10px;background:rgba(255,255,255,.1)}
  #zw .stats{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:20px}
  #zw .stats div{padding:14px;border-radius:16px;background:rgba(255,255,255,.12)}
  #zw .stats b{display:block;font-size:26px;font-weight:850}#zw .stats span{font-size:12.5px;opacity:.8}
  #zw .card{margin-top:4px;padding:22px;border-radius:22px;background:rgba(10,8,30,.45);border:1px solid rgba(255,255,255,.2)}
  #zw .card .who{font-size:13px;opacity:.75;font-weight:700;letter-spacing:.14em;text-transform:uppercase}
  #zw .card .pn{font-size:24px;font-weight:850;margin-top:6px}
  #zw .acts{display:flex;gap:10px;margin-top:18px;flex-wrap:wrap}
  #zw .acts button{flex:1;min-width:110px;padding:13px 14px;border-radius:14px;border:0;font-weight:800;font-size:14px;cursor:pointer;background:rgba(255,255,255,.16);color:#fff}
  #zw .acts button.pri{background:#fff;color:#1e1b4b}
  #zw .acts button:hover{filter:brightness(1.08)}
  #zw .tapl,#zw .tapr{position:absolute;top:70px;bottom:0;z-index:4}
  #zw .tapl{left:0;width:30%}#zw .tapr{right:0;width:70%}
  #zw .st.end .tapr,#zw .st.end .tapl{display:none}
  #zw .hint{position:absolute;bottom:14px;left:0;right:0;text-align:center;font-size:12px;opacity:.6;z-index:3}
  #zw .load{position:absolute;inset:0;display:grid;place-items:center;font-weight:700;background:linear-gradient(160deg,#1e1b4b,#4c1d95)}
  #zw .load i{width:44px;height:44px;border-radius:50%;border:3px solid rgba(255,255,255,.25);border-top-color:#fff;animation:zwSpin .9s linear infinite;display:block;margin:0 auto 14px}
  @keyframes zwSpin{to{transform:rotate(360deg)}}
  #zw .conf{position:absolute;inset:0;pointer-events:none;z-index:2}
  @media (prefers-reduced-motion:reduce){#zw .bg::before,#zw .bg::after{animation:none}#zw .an{opacity:1;transform:none}#zw .sl.on .an{animation:none}}
  .zw-invite{position:fixed;right:18px;bottom:18px;z-index:9000;width:min(330px,calc(100vw - 36px));padding:16px 16px 14px;border-radius:18px;color:#fff;font-family:Inter,system-ui,sans-serif;
    background:linear-gradient(135deg,#4f46e5,#9333ea 55%,#db2777);box-shadow:0 18px 50px rgba(79,70,229,.45);animation:zwPop .5s cubic-bezier(.2,.9,.3,1.3)}
  .zw-invite b{display:block;font-size:16px}.zw-invite span{display:block;font-size:13px;opacity:.9;margin-top:4px}
  .zw-invite div{display:flex;gap:8px;margin-top:12px}
  .zw-invite button{border:0;border-radius:10px;padding:9px 14px;font-weight:800;cursor:pointer;font-size:13px}
  .zw-invite .go{background:#fff;color:#4c1d95;flex:1}.zw-invite .no{background:rgba(255,255,255,.18);color:#fff}
  @keyframes zwPop{from{opacity:0;transform:translateY(20px) scale(.95)}}`;

  const BG = [
    ['#4f46e5', '#db2777'], ['#0ea5e9', '#6366f1'], ['#16a34a', '#0891b2'], ['#f59e0b', '#db2777'], ['#7c3aed', '#2563eb'],
    ['#e11d48', '#7c3aed'], ['#0d9488', '#4f46e5'], ['#ea580c', '#be185d'], ['#2563eb', '#9333ea'], ['#4338ca', '#c026d3'],
  ];
  const hourLabel = (h) => h == null ? '' : (h % 12 || 12) + (h < 12 ? ' am' : ' pm');
  const niceDate = (iso, long) => { if (!iso) return ''; const d = new Date(iso + 'T12:00:00'); return d.toLocaleDateString([], long ? { weekday: 'long', day: 'numeric', month: 'long' } : { day: 'numeric', month: 'long' }); };

  function build() {
    const S = [], Y = D.year, first = (D.name || '').split(/\s+/)[0] || 'you';
    S.push(`<div class="k an">${Y} · Wrapped</div><h2 class="an d1">Your year with Zelpophai, ${esc(first)}</h2>
      <p class="an d2">${D.messages ? 'Let\'s look back at everything you asked, made and learned this year.' : 'Your story is only just beginning — here\'s where it starts.'}</p><div class="pill an d3">Tap to start →</div>`);
    if (D.messages) {
      S.push(`<div class="k an">Messages</div><h2 class="an d1">You sent</h2><div class="big an d1" data-count="${D.messages}">0</div>
        <h2 class="an d2" style="margin-top:0">messages</h2><p class="an d3">That's <b>${fmt(D.words)}</b> words — about <b>${D.pages >= 1 ? fmt(Math.round(D.pages)) + ' pages' : 'a page'}</b> of a book${D.chats ? `, across <b>${fmt(D.chats)}</b> chats` : ''}.</p>`);
      const mx = Math.max(1, ...D.months), hi = D.months.indexOf(Math.max(...D.months));
      S.push(`<div class="k an">Showing up</div><h2 class="an d1">You chatted on <span style="color:#fde047">${fmt(D.active_days)}</span> days</h2>
        <p class="an d2">${D.streak > 1 ? `Your longest streak was <b>${D.streak} days in a row</b>.` : 'Every visit counts.'} ${MONTHS[hi] ? `<b>${new Date(2000, hi, 1).toLocaleDateString([], { month: 'long' })}</b> was your biggest month.` : ''}</p>
        <div class="chart an d3">${D.months.map((n, i) => `<div><i class="${i === hi ? 'hi' : ''}" style="height:${Math.max(3, n / mx * 100)}%;transition-delay:${0.9 + i * 0.05}s"></i><span>${MONTHS[i][0]}</span></div>`).join('')}</div>`);
      const hx = Math.max(1, ...D.hours);
      S.push(`<div class="k an">Your rhythm</div><h2 class="an d1">You're most curious around <span style="color:#fde047">${hourLabel(D.peak_hour)}</span></h2>
        <div class="chart hrs an d2">${D.hours.map((n, i) => `<div><i class="${i === D.peak_hour ? 'hi' : ''}" style="height:${Math.max(3, n / hx * 100)}%;transition-delay:${0.7 + i * 0.025}s"></i><span>${i % 6 === 0 ? hourLabel(i).replace(' ', '') : ''}</span></div>`).join('')}</div>
        <p class="an d3">That makes you…</p><h2 class="an d4" style="font-size:clamp(30px,9vw,40px)">${esc(D.persona.name)}</h2><p class="an d4" style="margin-top:6px">${esc(D.persona.line)}</p>`);
      if (D.topics.length || D.top_chats.length) {
        S.push(`<div class="k an">What was on your mind</div><h2 class="an d1">Your top topics</h2>
          ${D.topics.length ? `<div class="tags an d2">${D.topics.map((t) => `<span>${esc(t)}</span>`).join('')}</div>` : ''}
          ${D.top_chats.length ? `<p class="an d3" style="margin-top:24px">Your biggest chats</p><ol class="an d3">${D.top_chats.map((c) => `<li><b>${esc(c.title)}</b><em>${fmt(c.messages)} msgs</em></li>`).join('')}</ol>` : ''}`);
      }
      if (D.first || D.busiest_day) {
        S.push(`<div class="k an">Moments</div>${D.first ? `<h2 class="an d1">It started on ${esc(niceDate(D.first.date))}</h2>
          <div class="quote an d2">“${esc(D.first.text || D.first.title)}${(D.first.text || '').length >= 140 ? '…' : ''}”</div>` : ''}
          ${D.busiest_day ? `<p class="an d3">Your busiest day was <b>${esc(niceDate(D.busiest_day.date, true))}</b> with <b>${fmt(D.busiest_day.messages)}</b> messages.</p>` : ''}
          ${D.favourite_day ? `<div class="pill an d4">Favourite day: ${esc(D.favourite_day)}</div>` : ''}`);
      }
    }
    if (D.pictures || D.videos || D.cards || D.memories) {
      const st = [[D.pictures, 'pictures made'], [D.videos, 'videos made'], [D.cards, 'study cards reviewed'], [D.memories, 'things remembered']].filter((x) => x[0]);
      S.push(`<div class="k an">You made things</div><h2 class="an d1">${D.pictures ? `${fmt(D.pictures)} picture${D.pictures === 1 ? '' : 's'} brought to life` : 'Look what you made'}</h2>
        ${D.picture_urls.length ? `<div class="grid an d2">${D.picture_urls.slice(0, Math.max(3, Math.floor(Math.min(9, D.picture_urls.length) / 3) * 3)).map((u) => `<img src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'">`).join('')}</div>` : ''}
        <div class="stats an d3">${st.map((x) => `<div><b>${fmt(x[0])}</b><span>${x[1]}</span></div>`).join('')}</div>`);
    }
    if (D.features.length) {
      S.push(`<div class="k an">Your toolkit</div><h2 class="an d1">Your favourite powers</h2>
        <ol class="an d2">${D.features.map((f) => `<li><b>${esc(f.name)}</b><em>${fmt(f.uses)} times</em></li>`).join('')}</ol>
        <p class="an d3">Thanks for exploring everything Zelpophai can do.</p>`);
    }
    S.push(`<div class="card an"><div class="who">${esc(D.name)} · ${Y} Wrapped</div><div class="pn">${esc(D.persona.name)}</div>
        <div class="stats" style="margin-top:14px"><div><b>${fmt(D.messages)}</b><span>messages</span></div><div><b>${fmt(D.active_days)}</b><span>days active</span></div>
        <div><b>${fmt(D.streak)}</b><span>day best streak</span></div><div><b>${fmt(D.pictures)}</b><span>pictures made</span></div></div>
        ${D.topics.length ? `<p style="font-size:14px;margin-top:14px">Top topic: <b>${esc(D.topics[0])}</b></p>` : ''}</div>
      <div class="acts an d1"><button class="pri" data-zw="save">Save picture</button><button data-zw="share">Share</button></div>
      <div class="acts an d2" style="margin-top:10px"><button data-zw="replay">Watch again</button><button data-zw="close">Done</button></div>`);
    return S;
  }

  function countUp(el) {
    const to = +el.dataset.count || 0, t1 = performance.now(), dur = reduce ? 1 : 1400;
    (function f(now) { const k = Math.min(1, (now - t1) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = fmt(Math.round(to * e)); if (k < 1 && root) requestAnimationFrame(f); })(t1);
  }

  function confetti() {
    if (reduce || !root) return;
    const cv = root.querySelector('.conf'), st = root.querySelector('.st'), r = st.getBoundingClientRect(), dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = r.width * dpr; cv.height = r.height * dpr; const c = cv.getContext('2d'); c.scale(dpr, dpr);
    const cols = ['#fde047', '#f472b6', '#60a5fa', '#a78bfa', '#34d399', '#fff'];
    const P = Array.from({ length: 140 }, () => ({ x: r.width / 2, y: r.height * 0.45, vx: (Math.random() - .5) * 9, vy: -Math.random() * 11 - 3, s: 4 + Math.random() * 5, a: Math.random() * 6, va: (Math.random() - .5) * .3, c: cols[Math.random() * cols.length | 0] }));
    const t1 = performance.now();
    (function f(now) {
      if (!root) return; c.clearRect(0, 0, r.width, r.height);
      P.forEach((p) => { p.vy += .32; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.a += p.va; c.save(); c.translate(p.x, p.y); c.rotate(p.a); c.fillStyle = p.c; c.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); c.restore(); });
      if (now - t1 < 3200) requestAnimationFrame(f); else c.clearRect(0, 0, r.width, r.height);
    })(t1);
  }

  function show(i) {
    idx = Math.max(0, Math.min(slides.length - 1, i));
    const els = root.querySelectorAll('.sl');
    els.forEach((s, k) => { s.classList.toggle('on', k === idx); if (k === idx) { s.querySelectorAll('.an').forEach((a) => { a.style.animation = 'none'; void a.offsetWidth; a.style.animation = ''; }); } });
    root.querySelector('.st').classList.toggle('end', idx === slides.length - 1);
    const cnt = els[idx].querySelector('[data-count]'); if (cnt) setTimeout(() => cnt && countUp(cnt), reduce ? 0 : 250);
    root.querySelectorAll('.bars i b').forEach((b, k) => { b.style.width = k < idx ? '100%' : '0'; });
    if (idx === slides.length - 1) confetti();
    elapsed = 0; t0 = performance.now();
  }
  function tick(now) {
    if (!root) return;
    raf = requestAnimationFrame(tick);
    if (paused || idx === slides.length - 1) { t0 = now - elapsed; return; }
    elapsed = now - t0;
    const b = root.querySelectorAll('.bars i b')[idx]; if (b) b.style.width = Math.min(100, elapsed / DUR * 100) + '%';
    if (elapsed >= DUR) show(idx + 1);
  }
  const next = () => show(idx + 1), prev = () => show(idx - 1);

  function onKey(e) {
    if (!root) return;
    if (e.key === 'Escape') { e.preventDefault(); close(); }
    else if (e.key === 'ArrowRight' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); next(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); e.stopPropagation(); prev(); }
  }

  // the summary as a picture (1080×1350) you can keep or post
  function picture() {
    const W = 1080, H = 1350, cv = document.createElement('canvas'); cv.width = W; cv.height = H; const c = cv.getContext('2d');
    const g = c.createLinearGradient(0, 0, W, H); g.addColorStop(0, '#312e81'); g.addColorStop(.55, '#7e22ce'); g.addColorStop(1, '#db2777'); c.fillStyle = g; c.fillRect(0, 0, W, H);
    const blob = (x, y, r, col) => { const rg = c.createRadialGradient(x, y, 0, x, y, r); rg.addColorStop(0, col); rg.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = rg; c.fillRect(0, 0, W, H); };
    blob(180, 180, 520, 'rgba(96,165,250,.45)'); blob(950, 1150, 600, 'rgba(253,224,71,.28)');
    const F = 'Inter, system-ui, -apple-system, sans-serif';
    c.fillStyle = '#fff'; c.textBaseline = 'alphabetic';
    const lg = c.createLinearGradient(80, 90, 160, 170); lg.addColorStop(0, '#60a5fa'); lg.addColorStop(1, '#d946ef');
    c.fillStyle = lg; c.beginPath(); c.roundRect ? c.roundRect(80, 90, 84, 84, 24) : c.rect(80, 90, 84, 84); c.fill();
    c.fillStyle = '#fff'; c.font = `900 50px ${F}`; c.textAlign = 'center'; c.fillText('Z', 122, 150); c.textAlign = 'left';
    c.font = `700 34px ${F}`; c.fillText('Zelpophai AI', 190, 145);
    c.font = `800 38px ${F}`; c.globalAlpha = .8; c.fillText(`${D.year} WRAPPED`, 80, 290); c.globalAlpha = 1;
    c.font = `900 84px ${F}`; let nm = D.name || ''; while (c.measureText(nm).width > W - 160 && nm.length > 3) nm = nm.slice(0, -2); c.fillText(nm + (nm !== D.name ? '…' : ''), 80, 385);
    c.font = `800 56px ${F}`; c.fillStyle = '#fde047'; c.fillText(D.persona.name, 80, 470); c.fillStyle = '#fff';
    const box = (x, y, big, small) => { c.fillStyle = 'rgba(255,255,255,.14)'; c.beginPath(); c.roundRect ? c.roundRect(x, y, 440, 220, 36) : c.rect(x, y, 440, 220); c.fill(); c.fillStyle = '#fff'; c.font = `900 92px ${F}`; c.fillText(big, x + 36, y + 120); c.font = `600 34px ${F}`; c.globalAlpha = .85; c.fillText(small, x + 36, y + 178); c.globalAlpha = 1; };
    box(80, 560, fmt(D.messages), 'messages sent'); box(560, 560, fmt(D.active_days), 'days active');
    box(80, 810, fmt(D.streak), 'day best streak'); box(560, 810, fmt(D.pictures), 'pictures made');
    c.font = `600 38px ${F}`;
    if (D.topics.length) { c.globalAlpha = .85; c.fillText('Top topics', 80, 1120); c.globalAlpha = 1; c.font = `800 44px ${F}`; let line = D.topics.slice(0, 3).join(' · '); while (c.measureText(line).width > W - 160) line = line.slice(0, -2); c.fillText(line, 80, 1180); }
    c.font = `600 30px ${F}`; c.globalAlpha = .75; c.fillText('zelpophai.com', 80, 1280); c.globalAlpha = 1;
    return new Promise((res) => cv.toBlob(res, 'image/png'));
  }
  async function save() {
    const b = await picture(); if (!b) return;
    const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = `zelpophai-wrapped-${D.year}.png`; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  async function share() {
    const text = `My ${D.year} with Zelpophai: ${fmt(D.messages)} messages over ${fmt(D.active_days)} days — I'm ${D.persona.name}! ✨`;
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
    cancelAnimationFrame(raf); clearTimeout(timer);
    document.removeEventListener('keydown', onKey, true);
    const r = root; root = null; r.classList.remove('on'); setTimeout(() => r.remove(), 350);
    document.documentElement.style.overflow = '';
    if (lastFocus && lastFocus.focus) try { lastFocus.focus({ preventScroll: true }); } catch (e) {}
  }

  async function open(year) {
    if (root) return;
    if (!document.getElementById('zw-css')) { const s = document.createElement('style'); s.id = 'zw-css'; s.textContent = css; document.head.appendChild(s); }
    lastFocus = document.activeElement;
    root = document.createElement('div'); root.id = 'zw'; root.setAttribute('role', 'dialog'); root.setAttribute('aria-modal', 'true'); root.setAttribute('aria-label', 'Your year with Zelpophai');
    root.innerHTML = `<div class="st"><div class="load"><div><i></i>Gathering your year…</div></div></div>`;
    document.body.appendChild(root); document.documentElement.style.overflow = 'hidden';
    requestAnimationFrame(() => root && root.classList.add('on'));
    root.addEventListener('click', (e) => { if (e.target === root) close(); });
    document.addEventListener('keydown', onKey, true);
    try {
      const tz = new Date().getTimezoneOffset();
      const r = await fetch(`/api/wrapped?tz=${tz}${year ? '&year=' + (year | 0) : ''}`, { credentials: 'same-origin' });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || 'Your year in review isn\'t available right now.');
      D = d;
    } catch (e) {
      if (root) root.querySelector('.load').innerHTML = `<div style="padding:30px;text-align:center"><b>${esc(e.message)}</b><div class="acts" style="justify-content:center"><button data-zw="close" class="pri" style="flex:none">Close</button></div></div>`;
      if (root) root.querySelector('[data-zw="close"]').onclick = close;
      return;
    }
    if (!root) return;
    slides = build();
    const st = root.querySelector('.st');
    st.innerHTML = `<div class="bars">${slides.map(() => '<i><b></b></i>').join('')}</div>
      <div class="top"><span class="lg">Z</span><span>Zelpophai Wrapped</span><span class="sp"></span><button type="button" data-zw="close" aria-label="Close">✕</button></div>
      ${slides.map((h, i) => `<section class="sl${i === slides.length - 1 ? ' last' : ''}" style="--a:${BG[i % BG.length][0]};--b:${BG[i % BG.length][1]}"><div class="bg"></div>${h}</section>`).join('')}
      <div class="tapl"></div><div class="tapr"></div><canvas class="conf"></canvas>`;
    st.style.background = '#0b0b1a';
    let downT = 0;
    st.addEventListener('pointerdown', (e) => { if (e.target.closest('button')) return; downT = performance.now(); paused = true; });
    st.addEventListener('pointerup', (e) => {
      if (e.target.closest('button')) return; paused = false;
      if (performance.now() - downT > 350) return;               // a long press only pauses
      if (e.target.closest('.tapl')) prev(); else if (e.target.closest('.tapr')) next();
    });
    st.addEventListener('pointercancel', () => { paused = false; });
    st.addEventListener('click', (e) => {
      const b = e.target.closest('[data-zw]'); if (!b) return;
      const a = b.dataset.zw;
      if (a === 'close') close(); else if (a === 'replay') show(0); else if (a === 'save') save(); else if (a === 'share') share();
    });
    show(0); raf = requestAnimationFrame(tick);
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
      const c = document.createElement('div'); c.className = 'zw-invite'; c.setAttribute('role', 'status');
      c.innerHTML = `<b>✨ Your ${year} with Zelpophai is ready</b><span>Your messages, topics, streaks and pictures from this year — in a few quick cards.</span><div><button class="go">See my year</button><button class="no">Later</button></div>`;
      c.querySelector('.go').onclick = () => { c.remove(); open(year); };
      c.querySelector('.no').onclick = () => { c.remove(); try { localStorage.setItem('zp_wrapped_skip_' + year, '1'); } catch (e) {} };
      document.body.appendChild(c);
    }, 6000);
  }

  window.ZPWrapped = { open, invite };
})();
