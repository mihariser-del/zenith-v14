/* Cosmic Ascension — the command deck HUD (26.7.10).
 * Holographic screens on the bridge glass, driven by the film clock: a status bar, a target lock on
 * the planet with a sweeping scan, the station's orbit, a VAULT STATUS panel with the Vault's real
 * numbers counting up, a LIVE FEED typing out what's really happening right now, and a radar with a
 * blip for each person online. Data comes from the Vault itself (the PIN has already been accepted);
 * if it can't be fetched, the panels just show dashes.
 */
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const span = (t, a, b) => clamp((t - a) / (b - a), 0, 1);
const ease = (k) => (k <= 0 ? 0 : k >= 1 ? 1 : k * k * (3 - 2 * k));

const CSS = `
#ca .deck{position:absolute;inset:0;z-index:4;pointer-events:none;opacity:0;color:#bfe9ff;font-family:'JetBrains Mono',Consolas,'SFMono-Regular',monospace;--c:#7fdcff}
#ca .deck .holo{background:linear-gradient(180deg,rgba(60,170,255,.13),rgba(40,120,255,.06));border:1px solid rgba(127,220,255,.45);box-shadow:0 0 24px rgba(80,180,255,.25),inset 0 0 22px rgba(80,180,255,.12);backdrop-filter:blur(2px);position:absolute;overflow:hidden}
#ca .deck .holo:after{content:'';position:absolute;inset:0;background:repeating-linear-gradient(0deg,rgba(160,230,255,.07) 0 1px,transparent 1px 3px);pointer-events:none}
#ca .deck .hd{font:700 10px/1 inherit;letter-spacing:.32em;color:#e9f8ff;padding:9px 12px 7px;border-bottom:1px solid rgba(127,220,255,.3);display:flex;justify-content:space-between;text-shadow:0 0 8px rgba(127,220,255,.9)}
#ca .deck .hd i{font-style:normal;color:#7dffb3}
#ca .dk-top{position:absolute;left:50%;top:calc(9vh + 14px);transform:translateX(-50%);font:600 10px/1 inherit;letter-spacing:.28em;color:#cfefff;white-space:nowrap;padding:8px 16px;border:1px solid rgba(127,220,255,.35);background:rgba(10,40,80,.25);text-shadow:0 0 8px rgba(127,220,255,.8)}
#ca .dk-top b{color:#7dffb3;font-weight:700}
#ca .dk-l{left:3.5vw;top:22vh;width:min(25vw,330px);transform:perspective(900px) rotateY(16deg);transform-origin:left center}
#ca .dk-r{right:3.5vw;top:22vh;width:min(25vw,330px);transform:perspective(900px) rotateY(-16deg);transform-origin:right center}
#ca .dk-row{display:flex;align-items:baseline;justify-content:space-between;padding:8px 12px 0;font:500 10px/1.2 inherit;letter-spacing:.14em;color:#9fd8f5}
#ca .dk-row b{font:700 clamp(15px,1.5vw,21px)/1 inherit;color:#fff;letter-spacing:.04em;text-shadow:0 0 12px rgba(127,220,255,.9)}
#ca .dk-bar{height:3px;margin:6px 12px 2px;background:rgba(127,220,255,.15)}
#ca .dk-bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#4fc3ff,#b48cff);box-shadow:0 0 8px #4fc3ff}
#ca .dk-radar{position:relative;margin:12px auto 12px;width:118px;height:118px;border-radius:50%;border:1px solid rgba(127,220,255,.5);background:radial-gradient(circle,rgba(127,220,255,.12) 0 1px,transparent 1px) 0 0/14px 14px,radial-gradient(circle,transparent 32%,rgba(127,220,255,.25) 33%,transparent 34%,transparent 65%,rgba(127,220,255,.25) 66%,transparent 67%)}
#ca .dk-radar .sw{position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 0deg,rgba(127,255,190,.55),rgba(127,255,190,0) 24%,transparent)}
#ca .dk-radar .bl{position:absolute;width:6px;height:6px;margin:-3px;border-radius:50%;background:#7dffb3;box-shadow:0 0 10px #7dffb3}
#ca .dk-feed{padding:6px 12px 12px;font:500 10.5px/1.55 inherit;color:#cdeeff;min-height:150px}
#ca .dk-feed div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#ca .dk-feed span{color:#7dffb3}
#ca .dk-ret{position:absolute;left:50%;top:41%;width:36vmin;height:36vmin;margin:-18vmin 0 0 -18vmin}
#ca .dk-ret svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
#ca .dk-tag{position:absolute;left:calc(50% + 15vmin);top:calc(41% + 12vmin);font:600 10px/1.6 inherit;letter-spacing:.2em;color:#e9f8ff;white-space:nowrap;text-shadow:0 0 8px rgba(127,220,255,.9)}
#ca .dk-tag:before{content:'';position:absolute;left:-6vmin;top:2px;width:5.5vmin;height:1px;background:rgba(127,220,255,.8);transform:rotate(-32deg);transform-origin:right}
#ca .dk-tag .lk{color:#ffcf6b}
#ca .dk-scan{position:absolute;left:33%;right:33%;height:2px;top:30%;background:linear-gradient(90deg,transparent,#9ff0ff,transparent);box-shadow:0 0 14px #5fd8ff;opacity:0}
@media (max-width:760px){#ca .dk-l,#ca .dk-r{display:none}#ca .dk-top{font-size:8px;letter-spacing:.14em}}
`;

export function fetchStats() {
    let tok = ''; try { tok = sessionStorage.getItem('zenith_vault_token') || ''; } catch (e) {}
    const get = (u) => fetch(u, { credentials: 'same-origin', headers: { 'X-Vault-Token': tok } }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
    return Promise.all([get('/api/vault/overview?range=24h'), get('/api/vault/live')]).then(([ov, lv]) => {
        const k = (ov && ov.kpis) || {}, v = (x) => (x && typeof x === 'object' ? x.v : x);
        return {
            members: v(k.users_total), online: v(k.online), messages: v(k.messages), fresh: v(k.new_users), chats: v(k.chats),
            onlineList: (lv && lv.online) || [],
            feed: ((lv && lv.feed) || []).slice(0, 6).map((e) => ({ t: e.t, text: e.text, type: e.type })),
        };
    });
}

export function makeDeck(el, T) {
    if (!document.getElementById('ca-deck-css')) { const s = document.createElement('style'); s.id = 'ca-deck-css'; s.textContent = CSS; document.head.appendChild(s); }
    const d = document.createElement('div'); d.className = 'deck'; d.setAttribute('aria-hidden', 'true');
    const ticks = Array.from({ length: 36 }, (_, i) => { const a = i * 10 * Math.PI / 180, r1 = 48, r2 = i % 3 ? 46 : 43; return `<line x1="${50 + Math.cos(a) * r1}" y1="${50 + Math.sin(a) * r1}" x2="${50 + Math.cos(a) * r2}" y2="${50 + Math.sin(a) * r2}"/>`; }).join('');
    d.innerHTML = `
      <div class="dk-top">SHIELDS <b>100%</b> · LIFE SUPPORT <b>NOMINAL</b> · UPLINK <b>SECURE</b> · <span class="clk">--:--:--</span> UTC</div>
      <div class="dk-scan"></div>
      <div class="dk-ret"><svg viewBox="0 0 100 100" fill="none" stroke="#7fdcff" stroke-width=".35">
        <g class="r1"><circle cx="50" cy="50" r="48" stroke-dasharray="2 2.2" opacity=".8"/>${ticks}</g>
        <g class="r2"><circle cx="50" cy="50" r="38" stroke-dasharray="14 6 2 6" stroke-width=".6"/></g>
        <path class="ch" d="M50 2v10M50 88v10M2 50h10M88 50h10" stroke-width=".7"/>
        <g class="lock" stroke="#ffcf6b" stroke-width=".9"><path d="M30 26h-4v4M70 26h4v4M30 74h-4v-4M70 74h4v-4"/></g>
        <ellipse class="orb" cx="50" cy="56" rx="62" ry="18" stroke="#b48cff" stroke-width=".4" stroke-dasharray="1 1.6" opacity=".9"/>
        <circle class="sat" r="1.4" fill="#fff" stroke="none"/>
      </svg></div>
      <div class="dk-tag">TARGET · ZELPOPHAI PRIME<br>ORBIT 402 KM · 7.66 KM/S<br><span class="lk">SCANNING…</span></div>
      <div class="holo dk-l"><div class="hd">VAULT STATUS<i>● LIVE</i></div>
        <div class="dk-row">MEMBERS<b data-k="members">—</b></div><div class="dk-bar"><i data-b="members"></i></div>
        <div class="dk-row">ONLINE NOW<b data-k="online">—</b></div><div class="dk-bar"><i data-b="online"></i></div>
        <div class="dk-row">MESSAGES · 24H<b data-k="messages">—</b></div><div class="dk-bar"><i data-b="messages"></i></div>
        <div class="dk-row">NEW MEMBERS · 24H<b data-k="fresh">—</b></div><div class="dk-bar"><i data-b="fresh"></i></div>
        <div class="dk-radar"><div class="sw"></div></div></div>
      <div class="holo dk-r"><div class="hd">LIVE FEED<i>● REC</i></div><div class="dk-feed"></div></div>`;
    el.appendChild(d);
    const q = (s) => d.querySelector(s), qa = (s) => d.querySelectorAll(s);
    const top = q('.dk-top'), ret = q('.dk-ret'), tag = q('.dk-tag'), L = q('.dk-l'), R = q('.dk-r'), scan = q('.dk-scan');
    const r1 = q('.r1'), r2 = q('.r2'), lock = q('.lock'), sat = q('.sat'), lk = q('.lk'), clk = q('.clk'), sw = q('.sw'), radar = q('.dk-radar'), feedEl = q('.dk-feed');
    let data = null, feedLines = [], blips = [];
    function setData(s) {
        data = s || {};
        feedLines = (data.feed && data.feed.length ? data.feed : [{ text: 'All quiet — no activity in the last 24 hours' }])
            .slice(0, 6).map((e) => { const tm = e.t ? new Date(e.t) : null; return (tm ? tm.toISOString().slice(11, 16) + ' ' : '') + e.text; });
        const n = Math.min(12, Math.max(1, (data.onlineList || []).length || +data.online || 1));
        radar.querySelectorAll('.bl').forEach((b) => b.remove());
        blips = Array.from({ length: n }, (_, i) => { const a = (i * 137.5 + 20) * Math.PI / 180, r = 14 + ((i * 29) % 40), b = document.createElement('div'); b.className = 'bl'; b.style.left = (50 + Math.cos(a) * r) + '%'; b.style.top = (50 + Math.sin(a) * r) + '%'; radar.appendChild(b); return { b, a: (a * 180 / Math.PI + 360) % 360 }; });
    }
    setData(null);
    const KEYS = ['members', 'online', 'messages', 'fresh'];
    const fmt = (v) => (v == null || isNaN(v) ? '—' : Math.round(v).toLocaleString());
    return {
        setData,
        frame(t) {
            const a = T.command, b = T.whiteFold;
            const on = t > a && t < b + 0.1;
            const out = 1 - span(t, b - 0.45, b - 0.05);
            d.style.opacity = on ? out : 0;
            if (!on) return;
            const flick = (k0) => { const k = span(t, k0, k0 + 0.35); return k < 1 ? (k > 0 ? (Math.random() < 0.5 ? k : k * 0.3) : 0) : 1; };   // holograms flicker on
            top.style.opacity = flick(a + 0.45);
            clk.textContent = new Date().toISOString().slice(11, 19);
            const rk = flick(a + 0.9); ret.style.opacity = rk; tag.style.opacity = flick(a + 1.3);
            ret.style.transform = `scale(${1.25 - 0.25 * ease(span(t, a + 0.9, a + 1.6))})`;
            r1.setAttribute('transform', `rotate(${t * 14} 50 50)`); r2.setAttribute('transform', `rotate(${-t * 32} 50 50)`);
            const sa = t * 0.9; sat.setAttribute('cx', 50 + Math.cos(sa) * 62); sat.setAttribute('cy', 56 + Math.sin(sa) * 18);
            const locked = t > T.sunrise;
            lock.style.opacity = locked ? 1 : 0.25 + 0.25 * Math.sin(t * 9);
            lock.setAttribute('transform', `translate(50 50) scale(${locked ? 1 : 1.35 - 0.35 * ((t * 1.6) % 1)}) translate(-50 -50)`);
            lk.textContent = locked ? 'TARGET LOCKED · ORBIT STABLE' : 'SCANNING' + '.'.repeat(1 + Math.floor(t * 3) % 3);
            const sk = (t - a - 1.0) % 2.2; scan.style.opacity = sk > 0 && sk < 1.4 ? 0.9 : 0; scan.style.top = (24 + 34 * clamp(sk / 1.4, 0, 1)) + '%';
            L.style.opacity = flick(a + 1.6); R.style.opacity = flick(a + 2.2);
            KEYS.forEach((key, i) => {
                const k = ease(span(t, a + 1.8 + i * 0.25, a + 3.2 + i * 0.25)), v = data && data[key];
                const n = d.querySelector(`[data-k="${key}"]`), bar = d.querySelector(`[data-b="${key}"]`);
                n.textContent = v == null ? (k > 0 ? '…' : '—') : fmt(v * k);
                const max = key === 'members' ? Math.max(1, v || 1) : Math.max(1, (data && data.members) || 1);
                bar.style.width = (v == null ? 0 : clamp((v / max) * 100 * k, 3, 100)) + '%';
            });
            sw.style.transform = `rotate(${(t * 140) % 360}deg)`;
            const swa = (t * 140) % 360;
            blips.forEach(({ b, a: ba }) => { const dd = (swa - ba + 360) % 360; b.style.opacity = Math.max(0.15, 1 - dd / 220); });
            const typed = Math.max(0, (t - a - 2.4) * 46);    // characters typed so far
            let left = typed;
            const nTyped = Math.floor(typed); if (nTyped === feedEl._n) return; feedEl._n = nTyped;   // only touch the page when a new letter appears
            feedEl.innerHTML = feedLines.map((line) => { const show = line.slice(0, Math.max(0, Math.floor(left))); left -= line.length; if (!show) return ''; const tm = /^\d\d:\d\d /.test(line); return `<div>${tm ? `<span>${esc(show.slice(0, 6))}</span>${esc(show.slice(6))}` : esc(show)}</div>`; }).join('');
        },
    };
}
