// Vault PIN sounds (26.7.7): a short sci-fi chirp for each digit (rising in pitch as the PIN fills),
// a soft blip for delete, a bright confirm when the PIN is accepted and a low buzz when it isn't.
// Quiet, made in the browser, and muted together with the Vault film (same setting).
(function () {
    'use strict';
    var ctx = null, out = null;
    function muted() { try { return localStorage.getItem('zv_cine_mute') === '1'; } catch (e) { return false; } }
    function vol() { try { var v = +(localStorage.getItem('zv_cine_vol') || 60); return isNaN(v) ? 0.6 : v / 100; } catch (e) { return 0.6; } }
    function ac() {
        if (muted()) return null;
        try {
            if (!ctx) {
                var AC = window.AudioContext || window.webkitAudioContext; if (!AC) return null;
                ctx = new AC();
                var comp = ctx.createDynamicsCompressor(); comp.threshold.value = -12; comp.ratio.value = 8; comp.connect(ctx.destination);
                out = ctx.createGain(); out.connect(comp);
                var verb = ctx.createConvolver(), len = ctx.sampleRate * 1.2, b = ctx.createBuffer(2, len, ctx.sampleRate);
                for (var c = 0; c < 2; c++) { var d = b.getChannelData(c); for (var i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3); }
                verb.buffer = b; var wet = ctx.createGain(); wet.gain.value = 0.25; out.connect(verb); verb.connect(wet); wet.connect(comp);
            }
            if (ctx.state === 'suspended') ctx.resume();
            out.gain.value = Math.max(0.0001, vol() * vol() * 1.4);
            return ctx;
        } catch (e) { return null; }
    }
    function tone(a, t, f1, f2, dur, type, peak) {
        var o = a.createOscillator(), g = a.createGain(); o.type = type || 'sine';
        o.frequency.setValueAtTime(f1, t); if (f2) o.frequency.exponentialRampToValueAtTime(f2, t + dur);
        g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + 0.006); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        o.connect(g); g.connect(out); o.start(t); o.stop(t + dur + 0.05);
    }
    function tick(a, t, freq, peak) {   // a tiny filtered-noise click for the "mechanical" edge
        var n = a.createBufferSource(), buf = a.createBuffer(1, a.sampleRate * 0.03, a.sampleRate), d = buf.getChannelData(0);
        for (var i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / d.length);
        var bp = a.createBiquadFilter(); bp.type = 'bandpass'; bp.frequency.value = freq; bp.Q.value = 3;
        var g = a.createGain(); g.gain.value = peak; n.buffer = buf; n.connect(bp); bp.connect(g); g.connect(out); n.start(t);
    }
    var NOTES = [659.3, 784, 987.8, 1318.5, 1568, 1975.5];   // E5 G5 B5 E6 G6 B6
    window.VSFX = {
        key: function (i) {
            var a = ac(); if (!a) return; var t = a.currentTime + 0.005, f = NOTES[Math.min(NOTES.length - 1, Math.max(0, i | 0))];
            tick(a, t, 4200, 0.18);
            tone(a, t, f * 0.5, f, 0.09, 'square', 0.035);          // a quick upward chirp
            tone(a, t + 0.012, f, null, 0.22, 'sine', 0.09);          // and a glassy ping
            tone(a, t + 0.012, f * 2.005, null, 0.12, 'sine', 0.025);
        },
        del: function () {
            var a = ac(); if (!a) return; var t = a.currentTime + 0.005;
            tick(a, t, 2200, 0.12); tone(a, t, 880, 440, 0.1, 'triangle', 0.05);
        },
        ok: function () {
            var a = ac(); if (!a) return; var t = a.currentTime + 0.01;
            [987.8, 1318.5, 1975.5].forEach(function (f, k) { tone(a, t + k * 0.07, f, null, 0.6, 'sine', 0.07); });
            tone(a, t, 220, 880, 0.35, 'sawtooth', 0.015);
        },
        glitch: function (dur) {   // the PIN-to-film glitch cut: stuttering digital noise and blips
            var a = ac(); if (!a) return; var t = a.currentTime + 0.01; dur = dur || 1.2;
            var n = Math.round((dur - 0.3) / 0.075);
            for (var i = 0; i < n; i++) {
                var at = t + i * 0.075 + Math.random() * 0.03;
                if (Math.random() < 0.7) tick(a, at, 800 + Math.random() * 6000, 0.25 + Math.random() * 0.25);
                if (Math.random() < 0.5) tone(a, at, 200 + Math.random() * 1800, 80 + Math.random() * 400, 0.05, 'square', 0.03);
            }
            tone(a, t + dur - 0.35, 1400, 60, 0.3, 'sawtooth', 0.04);
        },
        bad: function () {
            var a = ac(); if (!a) return; var t = a.currentTime + 0.01;
            tone(a, t, 180, 120, 0.22, 'square', 0.05); tone(a, t + 0.12, 150, 95, 0.26, 'square', 0.045);
        },
    };
})();
