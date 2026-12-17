(function () {
  /* A slim "no connection" bar. Mobile signal in a cafe comes and goes, and a toast that vanishes is easy to miss.
     It shows when the phone reports offline, or when one of the page's own requests fails to reach the server,
     and clears itself as soon as a request gets through again. */
  var bar = document.createElement('div');
  bar.className = 'offline-bar'; bar.setAttribute('role', 'status'); bar.hidden = true;
  bar.textContent = 'No connection – orders can’t be sent until you’re back online.';
  document.body.insertBefore(bar, document.body.firstChild);
  var leaving = false;
  window.addEventListener('pagehide', function () { leaving = true; });
  window.addEventListener('beforeunload', function () { leaving = true; });
  function set(off) { bar.hidden = !off; }
  window.addEventListener('offline', function () { set(true); });
  window.addEventListener('online', function () { set(false); });
  if (navigator.onLine === false) set(true);
  if (!window.fetch) return;
  var orig = window.fetch;
  window.fetch = function () {
    return orig.apply(this, arguments).then(function (r) { if (!bar.hidden && navigator.onLine !== false) set(false); return r; },
      function (e) { if (!leaving && !document.hidden) set(true); throw e; });
  };
})();
