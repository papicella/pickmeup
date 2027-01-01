(function () {
  /* Home page status line ("Open now - 2 orders being made - usually ready in about 6 min").
     It is drawn by the server. This only refreshes it when someone comes back to the app or the page is restored,
     with no timer, so leaving the page open never keeps the service awake. */
  var el = document.getElementById('shopPulse'), txt = document.getElementById('shopPulseText');
  if (!el || !txt) return;
  var busy = false, last = Date.now();
  function load() {
    if (busy) return; busy = true;
    fetch('/api/shop-status', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { el.setAttribute('data-state', d.state); if (txt.textContent !== d.text) txt.textContent = d.text; last = Date.now(); busy = false; })
      .catch(function () { busy = false; });
  }
  document.addEventListener('visibilitychange', function () { if (!document.hidden && Date.now() - last > 15000) load(); });
  window.addEventListener('pageshow', function (e) { if (e.persisted) load(); });
})();
