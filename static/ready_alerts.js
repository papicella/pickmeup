(function () {
  /* "Your order is ready" notice for signed-in customers, on every page of the app.
     It only keeps checking the server while the customer has an order still being made (and the
     page is on screen), so tabs left open in the background don't generate traffic. */
  var POLL_MS = 15000, timer = null, shown = [], popup = null, flashT = null, TITLE = document.title;
  var CHIMED = 'pregoChimedReady', audio = null, soundOK = false, realSrc = '', silentSrc = '';

  function readChimed() { try { return JSON.parse(localStorage.getItem(CHIMED) || '[]'); } catch (e) { return []; } }
  function saveChimed(list) { try { localStorage.setItem(CHIMED, JSON.stringify(list.slice(-100))); } catch (e) {} }
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  // a short two-note chime, built in the page (no sound file); plays only if the browser allows sound
  function makeWav() {
    var sr = 22050, n = Math.floor(sr * 0.9), buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    function w(o, t) { for (var i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)); }
    w(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, n * 2, true);
    var notes = [[0, 784, .45], [.22, 1175, .65]];
    for (var i = 0; i < n; i++) { var t = i / sr, x = 0;
      notes.forEach(function (nt) { var dt = t - nt[0]; if (dt >= 0 && dt < nt[2]) x += Math.sin(2 * Math.PI * nt[1] * dt) * Math.exp(-4 * dt / nt[2]) * Math.min(1, dt * 200); });
      v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x * .6)) * 32767, true); }
    return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
  }
  function chime() {
    try { if (navigator.vibrate) navigator.vibrate([200, 100, 200]); } catch (e) {}
    try { if (!audio) { realSrc = makeWav(); audio = new Audio(realSrc); } if (audio.src !== realSrc) audio.src = realSrc; audio.muted = false; audio.currentTime = 0; var p = audio.play(); if (p && p.then) p.then(function () { soundOK = true; }, function () { soundOK = false; }); } catch (e) {}
  }
  // the first tap anywhere lets the browser play sounds on this page
  function silentWav() {   // 0.2 s of silence, so the unlock tap makes no noise (an iPad plays the real chime even when "muted")
    var sr = 8000, n = 1600, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    function w(o, t) { for (var i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)); }
    w(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, n * 2, true);
    return URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
  }
  function unlock() {
    if (soundOK) return;
    try { if (!audio) { realSrc = makeWav(); audio = new Audio(realSrc); } if (!silentSrc) silentSrc = silentWav();
      audio.muted = true; audio.src = silentSrc;
      var done = function (ok) { if (audio.src === silentSrc) { audio.pause(); audio.src = realSrc; audio.currentTime = 0; } audio.muted = false; if (ok) soundOK = true; };
      var p = audio.play(); if (p && p.then) p.then(function () { done(true); }, function () { done(false); }); else done(false); } catch (e) {}
  }
  document.addEventListener('click', unlock); document.addEventListener('touchend', unlock);

  function build() {
    popup = h('div', 'ready-popup'); popup.setAttribute('role', 'status'); popup.hidden = true;
    var body = h('div', 'rp-body'); body.appendChild(h('strong', 'rp-title')); body.appendChild(h('div', 'rp-text'));
    var view = h('a', 'btn btn-small rp-view', 'View orders'); view.href = '/orders';
    var ok = h('button', 'btn btn-small rp-ok', 'Got it'); ok.type = 'button';
    ok.addEventListener('click', dismiss);
    popup.appendChild(h('div', 'rp-tick', '✓')); popup.appendChild(body); popup.appendChild(view); popup.appendChild(ok);
    document.body.appendChild(popup);
    if (location.pathname === '/orders') view.hidden = true;   // already looking at them
  }
  function summary(o) { return o.items.map(function (i) { return i.qty + ' × ' + i.name; }).join(', '); }

  function show(orders) {
    if (!popup) build();
    popup.querySelector('.rp-title').textContent = orders.length > 1 ? orders.length + ' of your orders are ready!' : 'Your order is ready!';
    popup.querySelector('.rp-text').textContent = orders.slice(0, 3).map(function (o) { return '#' + o.id + ' – ' + summary(o); }).join('\n')
      + (orders.length > 3 ? '\n…and ' + (orders.length - 3) + ' more' : '');
    popup.hidden = !!document.getElementById('homeStatus');      // Home shows its own green card with a Got it button
    if (!flashT) { var on = false; flashT = setInterval(function () { if (document.hidden) return; on = !on; document.title = on ? '✓ Order ready!' : TITLE; }, 1000); }
  }
  function hide() { if (popup) popup.hidden = true; clearInterval(flashT); flashT = null; document.title = TITLE; }
  function dismiss() {
    var ids = shown.slice(); shown = []; hide();
    if (!ids.length) return;
    fetch('/api/my-updates/seen', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ids: ids }) }).catch(function () {});
  }

  function handle(ready) {
    if (!ready.length) { if (shown.length) { shown = []; hide(); } return; }
    var ids = ready.map(function (o) { return o.id; });
    var chimed = readChimed(), fresh = ids.filter(function (id) { return chimed.indexOf(id) < 0; });
    var changed = ids.some(function (id) { return shown.indexOf(id) < 0; });
    shown = ids; show(ready);
    if (fresh.length) { chime(); saveChimed(chimed.concat(fresh)); }          // chime once per order, not on every page
    if (changed) document.dispatchEvent(new CustomEvent('prego:order-ready'));  // lets View Orders turn the card green now
  }

  function check() {
    clearTimeout(timer);
    if (document.hidden) return;
    fetch('/api/my-updates', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d) return;
        handle(d.ready || []);
        if (d.pending > 0) timer = setTimeout(check, POLL_MS);   // only keep watching while an order is being made
      })
      .catch(function () { timer = setTimeout(check, POLL_MS * 2); });
  }
  document.addEventListener('prego:order-placed', check);                 // just sent an order: start watching
  document.addEventListener('visibilitychange', function () { if (!document.hidden) check(); });
  check();
})();
