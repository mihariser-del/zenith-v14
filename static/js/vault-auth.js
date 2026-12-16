// Standalone Vault access page. Keyboard-only PIN entry (no on-screen keypad):
// type digits, Backspace to delete, Enter to submit. On success the 15-minute
// vault token is stored for this tab and the user is sent to /vault.
const VA = {
    _pin: [],
    _first: '',
    _mode: 'enter',
    _busy: false,
    _user: null,

    async init() {
        const cap = $('va-capture');
        document.addEventListener('keydown', (e) => this._onKey(e));
        document.addEventListener('click', () => this._refocus());
        if (cap) {
            cap.addEventListener('input', () => { cap.value = ''; });
        }
        const pw = $('va-pw');
        if (pw) pw.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); this._submitPassword(); } });

        let me;
        try { me = (await api('/api/auth/me')).user; } catch (e) { window.location.href = '/'; return; }
        this._user = me;
        const isOwner = me.role === 'owner';
        if (!isOwner && !me.is_admin) { window.location.href = '/app'; return; }

        $('va-avatar').textContent = ((me.username || 'Z')[0] || 'Z').toUpperCase();
        $('va-name').textContent = me.username;
        if (window.VAFX) VAFX.greet(me.username);
        const roleEl = $('va-role');
        roleEl.textContent = isOwner ? 'OWNER' : 'ADMIN';
        roleEl.classList.remove('role-owner', 'role-admin');
        roleEl.classList.add(isOwner ? 'role-owner' : 'role-admin');

        // A still-valid token on this tab means there's nothing to do here.
        let tok = '';
        try { tok = sessionStorage.getItem('zenith_vault_token') || ''; } catch (e) {}
        if (tok) {
            try { await api('/api/auth/admin/pin-unlock', { method: 'POST' }); await VA.enterVault(); return; }
            catch (e) { try { sessionStorage.removeItem('zenith_vault_token'); } catch (e2) {} }
        }

        if (window.VaultCutscene) VaultCutscene.preload();   // warm the 3D film while you type
        let enabled = false;
        try { enabled = !!(await api('/api/auth/admin/pin-state')).enabled; } catch (e) {}
        this._setMode(enabled ? 'enter' : 'setup');
        if (/[?&]expired=1/.test(location.search) && $('va-err')) $('va-err').textContent = 'That Vault link has run out. Type your PIN to get a new session token.';
        this._refocus();
        setTimeout(() => this._refocus(), 250);
    },

    _refocus() {
        if (this._mode === 'setup-confirm') return;
        const cap = $('va-capture');
        if (cap) { try { cap.focus({ preventScroll: true }); } catch (e) { cap.focus(); } }
    },

    _setMode(mode) {
        this._mode = mode;
        this._pin = [];
        this._first = '';
        $('va-err').textContent = '';
        $('va-pin-block').style.display = 'block';
        $('va-pw-block').style.display = 'none';
        $('va-sub').textContent = mode === 'enter'
            ? 'Enter your PIN to continue'
            : 'First time here — create a 4-digit PIN';
        this._render();
    },

    _render() {
        const wrap = $('va-dots');
        if (!wrap) return;
        wrap.innerHTML = '<div class="vault-pin-dot"></div>'.repeat(4);
        this._pin.forEach((_, i) => { if (wrap.children[i]) wrap.children[i].classList.add('filled'); });
        if (this._pin.length < 4 && wrap.children[this._pin.length]) wrap.children[this._pin.length].classList.add('next');
    },

    _onKey(e) {
        if (this._done) return;                     // unlocked: the cinematic owns the keys now
        if (this._mode === 'setup-confirm') return; // the password field owns the keys
        if (/^[0-9]$/.test(e.key)) { e.preventDefault(); this._push(e.key); }
        else if (e.key === 'Backspace' || e.key === 'Delete') { e.preventDefault(); this._del(); }
        else if (e.key === 'Enter') { e.preventDefault(); this._submit(); }
    },

    _push(k) {
        if (this._busy || this._pin.length >= 4) return;
        $('va-err').textContent = '';
        this._pin.push(k);
        this._render();
        if (window.VSFX) VSFX.key(this._pin.length - 1);      // a sci-fi chirp per digit, rising as the PIN fills
        if (window.VAFX) VAFX.burst();
        if (this._pin.length === 4) setTimeout(() => this._submit(), 130);
    },

    _del() {
        if (this._busy) return;
        if (this._pin.length && window.VSFX) VSFX.del();
        this._pin.pop();
        this._render();
    },

    async _submit() {
        if (this._done || this._busy || this._pin.length < 4) return;
        const pin = this._pin.join('');

        if (this._mode === 'enter') {
            this._busy = true;
            try {
                const r = await api('/api/auth/admin/pin-verify', { method: 'POST', body: JSON.stringify({ pin }) });
                this._setToken(r.token);
                this._unlocked();
            } catch (e) {
                $('va-err').textContent = e.message || 'Wrong PIN — try again';
                const d = $('va-dots'); if (d) { d.classList.remove('bad'); void d.offsetWidth; d.classList.add('bad'); }
                if (window.VAFX) VAFX.burst('239,68,68');
                if (window.VSFX) VSFX.bad();
                await new Promise(res => setTimeout(res, 450));
                if (d) d.classList.remove('bad');
                this._pin = [];
                this._render();
            } finally {
                this._busy = false;
            }
            return;
        }

        if (this._mode === 'setup') {
            if (!this._first) {
                this._first = pin;
                this._pin = [];
                this._render();
                $('va-sub').textContent = 'Confirm your 4-digit PIN';
                return;
            }
            if (pin === this._first) {
                this._mode = 'setup-confirm';
                $('va-pin-block').style.display = 'none';
                $('va-pw-block').style.display = 'block';
                setTimeout(() => { const p = $('va-pw'); if (p) p.focus(); }, 50);
            } else {
                $('va-err').textContent = 'PINs did not match — start over';
                this._first = '';
                this._pin = [];
                this._render();
                $('va-sub').textContent = 'Create your 4-digit PIN';
            }
        }
    },

    async _submitPassword() {
        if (this._done || this._busy) return;      // one request at a time
        const pwEl = $('va-pw');
        const pw = pwEl ? pwEl.value : '';
        if (!pw) { $('va-err').textContent = 'Enter your account password'; return; }
        this._busy = true;
        try {
            const r = await api('/api/auth/admin/pin-set', { method: 'POST', body: JSON.stringify({ pin: this._first, password: pw }) });
            this._setToken(r.token);
            this._unlocked();
        } catch (e) {
            $('va-err').textContent = e.message || 'Could not enable PIN';
            this._busy = false;
        }
    },

    // 26.8.1: no fixed Vault address. After the PIN we ask the server for a one-off session token and open /v/<token>.
    async enterVault() {
        if (this._entering) return; this._entering = true;
        const ov = document.createElement('div');
        ov.id = 'va-sess';
        ov.innerHTML = `<style>
          #va-sess{position:fixed;inset:0;z-index:99999;display:grid;place-items:center;background:rgba(5,6,14,.9);backdrop-filter:blur(8px);color:#e8ecff;font-family:inherit;animation:vsIn .25s ease}
          @keyframes vsIn{from{opacity:0}}
          #va-sess .b{width:min(420px,88vw);text-align:center}
          #va-sess .ring{width:64px;height:64px;margin:0 auto 18px;border-radius:50%;border:3px solid rgba(139,92,246,.25);border-top-color:#8b5cf6;animation:vsSpin .8s linear infinite}
          #va-sess.ok .ring{animation:none;border-color:#22c55e;display:grid;place-items:center}
          #va-sess.ok .ring::after{content:'';width:20px;height:11px;border-left:3px solid #22c55e;border-bottom:3px solid #22c55e;transform:rotate(-45deg) translate(2px,-3px)}
          @keyframes vsSpin{to{transform:rotate(360deg)}}
          #va-sess b{display:block;font-size:19px;letter-spacing:.01em}
          #va-sess .tok{margin-top:12px;font:600 13px/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#a5b4fc;letter-spacing:.06em;min-height:18px;word-break:break-all;opacity:.85}
          #va-sess .bar{margin:16px auto 0;height:3px;width:220px;border-radius:3px;background:rgba(255,255,255,.1);overflow:hidden}
          #va-sess .bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#8b5cf6,#22d3ee);transition:width .9s cubic-bezier(.2,.8,.2,1)}
          #va-sess .err{color:#fca5a5;margin-top:12px;font-size:14px}</style>
          <div class="b" role="status" aria-live="polite"><div class="ring"></div><b id="va-sess-t">Creating your session token…</b><div class="tok" id="va-sess-k"></div><div class="bar"><i id="va-sess-bar"></i></div><div class="err" id="va-sess-e"></div></div>`;
        document.body.appendChild(ov);
        requestAnimationFrame(() => { const b = document.getElementById('va-sess-bar'); if (b) b.style.width = '70%'; });
        // a scramble of characters while we wait, so it looks like the token being made
        const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789-_';
        const k = document.getElementById('va-sess-k');
        const scr = setInterval(() => { let t = ''; for (let i = 0; i < 32; i++) t += chars[Math.floor(Math.random() * chars.length)]; k.textContent = t; }, 60);
        const t0 = Date.now();
        try {
            let tok = ''; try { tok = sessionStorage.getItem('zenith_vault_token') || ''; } catch (e) {}
            const r = await fetch('/api/vault/session', { method: 'POST', credentials: 'same-origin', headers: { 'X-Vault-Token': tok } });
            const d = await r.json().catch(() => ({}));
            if (!r.ok || !d.path) throw new Error(d.detail || 'Could not create a session token');
            await new Promise((res) => setTimeout(res, Math.max(0, 1100 - (Date.now() - t0))));
            clearInterval(scr);
            const real = d.path.split('/').pop();
            k.textContent = real.slice(0, 6) + '•'.repeat(18) + real.slice(-4);     // never shown in full
            ov.classList.add('ok');
            document.getElementById('va-sess-t').textContent = 'Session token ready — opening the Vault';
            document.getElementById('va-sess-bar').style.width = '100%';
            const to = (new URLSearchParams(location.search).get('to') || '').replace(/[^a-z0-9_/-]/gi, '');
            setTimeout(() => window.location.replace(d.path + (to ? '#/' + to : '')), 450);
        } catch (e) {
            clearInterval(scr); k.textContent = '';
            document.getElementById('va-sess-t').textContent = 'Couldn\'t open the Vault';
            document.getElementById('va-sess-e').textContent = (e.message || '') + ' — reload this page to try again.';
            this._entering = false;
        }
    },

    // right PIN: the dots flash green, a burst of light, and the card fades through to the Vault
    _unlocked() {
        if (this._done) return;
        this._done = true;
        const d = $('va-dots'); if (d) d.classList.add('ok');
        $('va-sub').textContent = 'Unlocked — opening the Vault…';
        if (window.VAFX) VAFX.burst('34,197,94');   // 26.7.18: no zoom/warp — a quick green confirm, then straight in
        if (window.VSFX) VSFX.ok();
        // 26.7: Cosmic Ascension. It only ever starts here, after the server accepted the PIN and
        // handed back a token (stored above). It keeps its last frame (hold) while we move on to
        // /vault, which shows the same frame and fades into the dashboard once the token checks out.
        const u = this._user || {};
        let went = false;
        const go = () => { if (went) return; went = true; try { sessionStorage.setItem('zv_arrive', JSON.stringify({ n: u.username || '', r: u.role === 'owner' ? 'OWNER' : 'ADMIN' })); } catch (e) {} VA.enterVault(); };
        if (window.VaultCutscene) {
            // let the stars rush outwards and the card fly away for a moment, then dissolve into the film
            setTimeout(() => VaultCutscene.play({ name: u.username, role: u.role === 'owner' ? 'OWNER' : 'ADMIN', hold: true }).then(go, go), 180);
            setTimeout(go, 40000);          // never get stuck if something goes badly wrong
        } else setTimeout(go, 350);
    },

    _setToken(tok) {
        try {
            if (tok) sessionStorage.setItem('zenith_vault_token', tok);
            else sessionStorage.removeItem('zenith_vault_token');
        } catch (e) {}
    },
};

document.addEventListener('DOMContentLoaded', () => VA.init());
