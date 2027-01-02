(function () {
  /* Loyalty card: "Use it on my usual" places the usual with the free drink ticked. */
  var fb = document.getElementById('freeUsual');
  if (!fb) return;
  var label = fb.textContent;
  fb.addEventListener('click', function () {
    if (Prego.blocked) { Prego.say(Prego.message); return; }
    fb.disabled = true; fb.textContent = 'Sending\u2026';
    fetch('/api/favorites/' + fb.getAttribute('data-id') + '/order', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ free_drink: true }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        fb.disabled = false; fb.textContent = label;
        if (Prego.handle(res)) return;
        if (!res.ok) { window.alert(res.d.error || 'Could not place order'); return; }
        window.location.reload();      // the card now shows the new count; the order is in View Orders
      })
      .catch(function () { fb.disabled = false; fb.textContent = label; window.alert('No connection. Check your internet and try again.'); });
  });
})();
(function () {
  /* One-tap "Order my usual" button on the welcome page (only shown when the customer has set a usual favourite). */
  var ub = document.getElementById('orderUsual');
  if (ub) {
    var toast = document.createElement('div'); toast.className = 'toast'; toast.hidden = true; document.body.appendChild(toast);
    var tt, flash = function (m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 3000); };
    var label = ub.innerHTML;
    ub.addEventListener('click', function () {
      if (Prego.blocked) { Prego.say(Prego.message); return; }
      ub.disabled = true; ub.textContent = 'Sending\u2026';
      fetch('/api/favorites/' + ub.getAttribute('data-id') + '/order', { method: 'POST', credentials: 'same-origin' })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          ub.disabled = false; ub.innerHTML = label;
          if (Prego.handle(res)) return;
          flash(res.ok ? 'Order #' + res.d.order_id + ' sent! See it in View Orders.' : (res.d.error || 'Could not place order'));
          if (res.ok) document.dispatchEvent(new CustomEvent('prego:order-placed'));
        })
        .catch(function () { ub.disabled = false; ub.innerHTML = label; flash('No connection. Check your internet and try again.'); });
    });
  }
})();
(function () {
  /* "Save to your phone" tip on the welcome page: shows the right steps for the visitor's phone,
     and goes away once the app is saved/opened from the Home Screen or the visitor dismisses it. */
  var card = document.getElementById('a2hs'); if (!card) return;
  var KEY = 'pregoA2hsDone';
  function dismissed() { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
  var installed = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  if (installed || dismissed()) return;

  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  var iosBox = document.getElementById('a2hsIos'), andBox = document.getElementById('a2hsAndroid');
  if (ios) iosBox.hidden = false; else if (android) andBox.hidden = false; else { iosBox.hidden = false; andBox.hidden = false; }
  card.hidden = false;
  var body = document.getElementById('a2hsBody'), showBtn = document.getElementById('a2hsShow');
  showBtn.addEventListener('click', function () {      // the steps stay folded away until someone asks for them
    body.hidden = !body.hidden; showBtn.textContent = body.hidden ? 'Show me how' : 'Hide steps';
    showBtn.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
  });

  function hide() { card.hidden = true; }
  document.getElementById('a2hsDone').addEventListener('click', function () {
    try { localStorage.setItem(KEY, '1'); } catch (e) {}
    hide();
  });

  // Android Chrome can offer a real "Add to Home screen" button when it decides the app is installable
  var deferred = null, btn = document.getElementById('a2hsInstall');
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; btn.hidden = false; });
  btn.addEventListener('click', function () {
    if (!deferred) return;
    deferred.prompt();
    deferred.userChoice.then(function (c) { if (c && c.outcome === 'accepted') hide(); deferred = null; btn.hidden = true; });
  });
  window.addEventListener('appinstalled', hide);
})();
