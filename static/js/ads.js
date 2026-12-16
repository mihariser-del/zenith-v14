/* Ads for Guest and Free users (26.8). Pro, Ultimate, Friends and staff never get any of this.
   - A "Sponsored" card under a reply, picked on the server to match what you asked (your chat never goes to advertisers).
     If nothing fits: a shop link, or a Google AdSense unit — never on sensitive topics, never more than one every few replies.
   - "Watch a short ad for +10 messages" when you hit your limit (only the Owner's own campaigns; 3 times a day).
   window.ZPAds.afterReply(wrapEl, chatId, messageId) · ZPAds.watch() · ZPAds.rewardReady */
(function () {
  'use strict';
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  let cfg = null, loading = null, adsenseLoaded = false;
  const done = new Set();
  const css = `
  .zad{margin:10px 0 4px;max-width:640px;border:1px solid rgba(140,150,200,.22);border-radius:14px;background:rgba(127,135,180,.07);overflow:hidden;font-size:14px;position:relative;animation:zadIn .4s ease}
  @keyframes zadIn{from{opacity:0;transform:translateY(6px)}}
  .zad a.zad-main{display:flex;gap:12px;align-items:center;padding:12px 14px;color:inherit;text-decoration:none}
  .zad a.zad-main:hover{background:rgba(127,135,180,.08)}
  .zad img{width:64px;height:64px;border-radius:10px;object-fit:cover;flex:none;background:rgba(0,0,0,.2)}
  .zad .zad-txt{flex:1;min-width:0}
  .zad .zad-top{display:flex;gap:8px;align-items:center;font-size:11.5px;opacity:.75;margin-bottom:2px}
  .zad .zad-tag{font-weight:800;letter-spacing:.04em;text-transform:uppercase;font-size:10.5px;padding:2px 7px;border-radius:6px;background:rgba(250,204,21,.16);color:#facc15}
  .zad b{display:block;font-size:15px;line-height:1.3}
  .zad .zad-body{opacity:.85;margin-top:2px;line-height:1.4;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  .zad .zad-cta{flex:none;padding:8px 14px;border-radius:999px;background:var(--accent-solid,#3b82f6);color:#fff;font-weight:700;font-size:13px;white-space:nowrap}
  .zad .zad-why{position:absolute;top:6px;right:8px;border:0;background:none;color:inherit;opacity:.5;cursor:pointer;font-size:12px;padding:2px 6px}
  .zad .zad-why:hover{opacity:.9}
  body.light-theme .zad .zad-tag{color:#92400e;background:rgba(250,204,21,.3)}
  .zad.adsense{padding:8px 10px 10px}.zad.adsense .zad-top{padding:2px 4px 6px}
  @media(max-width:600px){.zad .zad-cta{display:none}.zad img{width:52px;height:52px}}
  .zad-rw{position:fixed;inset:0;z-index:1000000;background:rgba(4,4,12,.86);backdrop-filter:blur(6px);display:grid;place-items:center;font-family:inherit;color:#fff}
  .zad-rw .box{width:min(520px,92vw);border-radius:20px;background:#11131f;border:1px solid rgba(255,255,255,.14);overflow:hidden;box-shadow:0 30px 90px rgba(0,0,0,.6)}
  .zad-rw .hd{display:flex;align-items:center;gap:10px;padding:12px 16px;font-size:13px;opacity:.85}
  .zad-rw .hd .zad-tag{font-weight:800;font-size:10.5px;padding:2px 7px;border-radius:6px;background:rgba(250,204,21,.16);color:#facc15}
  .zad-rw .hd .sp{flex:1}
  .zad-rw .ring{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font-weight:800;font-size:13px;background:conic-gradient(#8b5cf6 var(--p,0%),rgba(255,255,255,.12) 0)}
  .zad-rw .ring span{width:28px;height:28px;border-radius:50%;background:#11131f;display:grid;place-items:center}
  .zad-rw .art{aspect-ratio:16/9;background:#0a0b14 center/cover no-repeat;display:grid;place-items:end start;padding:16px}
  .zad-rw .art.noimg{background:linear-gradient(135deg,#312e81,#7c3aed 60%,#db2777);place-items:center;text-align:center;font-size:26px;font-weight:900;padding:30px}
  .zad-rw .bd{padding:14px 18px 18px}
  .zad-rw .bd b{font-size:19px;display:block}
  .zad-rw .bd p{opacity:.85;margin:6px 0 14px;line-height:1.45}
  .zad-rw .row{display:flex;gap:10px}
  .zad-rw .row a,.zad-rw .row button{flex:1;text-align:center;padding:11px;border-radius:12px;font-weight:800;font-size:14px;cursor:pointer;border:0;text-decoration:none}
  .zad-rw .row a{background:rgba(255,255,255,.12);color:#fff}
  .zad-rw .row button{background:#8b5cf6;color:#fff}.zad-rw .row button:disabled{opacity:.45;cursor:default}`;

  function style() { if (!document.getElementById('zad-css')) { const s = document.createElement('style'); s.id = 'zad-css'; s.textContent = css; document.head.appendChild(s); } }
  async function config() {
    if (cfg) return cfg;
    if (!loading) loading = fetch('/api/ads/config', { credentials: 'same-origin' }).then((r) => r.ok ? r.json() : {}).catch(() => ({})).then((d) => { cfg = d || {}; ZPAds.rewardReady = !!cfg.reward; return cfg; });
    return loading;
  }
  function loadAdsense(client) {
    if (adsenseLoaded || !/^ca-pub-\d+$/.test(client || '')) return;
    adsenseLoaded = true;
    window.adsbygoogle = window.adsbygoogle || [];
    window.adsbygoogle.requestNonPersonalizedAds = 1;   // no profiling — many people here are students
    const s = document.createElement('script'); s.async = true; s.crossOrigin = 'anonymous';
    s.src = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=' + encodeURIComponent(client);
    document.head.appendChild(s);
  }
  const WHY = 'Sponsored. Picked because it matches the topic of your question — Zelpophai never shares your chats with advertisers. Pro and Ultimate have no ads.';

  function card(ad) {
    const el = document.createElement('div'); el.className = 'zad'; el.setAttribute('role', 'complementary'); el.setAttribute('aria-label', 'Sponsored');
    if (ad.kind === 'adsense') {
      el.classList.add('adsense');
      el.innerHTML = `<div class="zad-top"><span class="zad-tag">Ad</span><span>Ads keep Zelpophai free</span></div>
        <ins class="adsbygoogle" style="display:block" data-ad-client="${esc(ad.client)}" data-ad-slot="${esc(ad.slot)}" data-ad-format="fluid" data-full-width-responsive="true"></ins>`;
      loadAdsense(ad.client);
      setTimeout(() => { try { (window.adsbygoogle = window.adsbygoogle || []).push({}); } catch (e) {} }, 50);
      return el;
    }
    el.innerHTML = `<a class="zad-main" href="${esc(ad.go)}" target="_blank" rel="sponsored noopener">
        ${ad.image ? `<img src="${esc(ad.image)}" alt="" loading="lazy" onerror="this.remove()">` : ''}
        <span class="zad-txt"><span class="zad-top"><span class="zad-tag">Sponsored</span>${ad.advertiser ? `<span>${esc(ad.advertiser)}</span>` : ''}</span>
          <b>${esc(ad.title)}</b>${ad.body ? `<span class="zad-body">${esc(ad.body)}</span>` : ''}</span>
        <span class="zad-cta">${esc(ad.cta || 'Learn more')}</span></a>
      <button type="button" class="zad-why" title="${esc(WHY)}" aria-label="Why am I seeing this ad?">ⓘ</button>`;
    el.querySelector('.zad-why').onclick = (e) => { e.preventDefault(); if (typeof showToast === 'function') showToast(WHY, ''); };
    return el;
  }

  async function afterReply(wrap, chatId, messageId) {
    try {
      if (!wrap || !chatId || !messageId || done.has(messageId)) return;
      done.add(messageId);
      const c = await config(); if (!c.show) return;
      const r = await fetch('/api/ads/slot', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chat_id: chatId, message_id: messageId }) });
      const d = r.ok ? await r.json() : {};
      if (!d.ad || !wrap.isConnected) return;
      style();
      const el = card(d.ad), host = wrap.querySelector('.msg-content, .msg-bubble') ? wrap : wrap;
      const actions = host.querySelector('.msg-actions');
      if (actions) actions.after(el); else host.appendChild(el);
    } catch (e) {}
  }

  // ── watch a short ad, get more messages ──
  async function watch() {
    style();
    let d;
    try {
      const r = await fetch('/api/ads/reward/start', { method: 'POST', credentials: 'same-origin' });
      d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.detail || 'No ads right now.');
    } catch (e) { if (typeof showToast === 'function') showToast(e.message, 'error'); return; }
    const ad = d.ad, secs = d.seconds || 15;
    const box = document.createElement('div'); box.className = 'zad-rw'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Sponsored');
    box.innerHTML = `<div class="box"><div class="hd"><span class="zad-tag">Sponsored</span><span>${esc(ad.advertiser || '')}</span><span class="sp"></span><div class="ring"><span>${secs}</span></div></div>
      <div class="art ${ad.image ? '' : 'noimg'}" style="${ad.image ? `background-image:url('${esc(ad.image)}')` : ''}">${ad.image ? '' : esc(ad.title)}</div>
      <div class="bd"><b>${esc(ad.title)}</b>${ad.body ? `<p>${esc(ad.body)}</p>` : '<p></p>'}
        <div class="row"><a href="${esc(ad.go)}" target="_blank" rel="sponsored noopener">${esc(ad.cta || 'Learn more')}</a><button type="button" disabled>Get +${cfg && cfg.reward_messages || 10} messages in ${secs}s</button></div></div></div>`;
    document.body.appendChild(box);
    const btn = box.querySelector('button'), ring = box.querySelector('.ring'), num = ring.querySelector('span');
    const t0 = Date.now();
    const tick = setInterval(() => {
      const left = Math.max(0, secs - Math.floor((Date.now() - t0) / 1000));
      num.textContent = left; ring.style.setProperty('--p', Math.min(100, (Date.now() - t0) / (secs * 10)) + '%');
      if (left > 0) { btn.textContent = `Get +${cfg && cfg.reward_messages || 10} messages in ${left}s`; return; }
      clearInterval(tick); btn.disabled = false; btn.textContent = `Get my +${cfg && cfg.reward_messages || 10} messages`;
    }, 250);
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        const r = await fetch('/api/ads/reward/claim', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: d.token }) });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.detail || 'Couldn\'t add your messages.');
        box.remove();
        if (typeof showToast === 'function') showToast(`+${j.messages} messages added — carry on!`, 'success');
        document.dispatchEvent(new CustomEvent('zp:limits-changed'));
      } catch (e) { btn.disabled = false; if (typeof showToast === 'function') showToast(e.message, 'error'); }
    };
  }

  window.ZPAds = { afterReply, watch, config, rewardReady: false };
  config();
})();
