(function () {
  /* Settings > Look: tap a theme to save it for the whole shop. The page recolours straight away. */
  var opts = [].slice.call(document.querySelectorAll('.th-opt'));
  if (!opts.length) return;
  var status = document.getElementById('themeStatus'), css = document.getElementById('themeCss'), meta = document.getElementById('themeColorMeta');
  function mark(name) {
    opts.forEach(function (b) { var on = b.getAttribute('data-theme') === name; b.classList.toggle('is-on', on); b.setAttribute('aria-checked', on ? 'true' : 'false'); });
  }
  opts.forEach(function (b) {
    b.addEventListener('click', function () {
      if (b.classList.contains('is-on')) return;
      status.textContent = 'Saving…';
      fetch('/admin/api/theme', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
                                  body: JSON.stringify({ theme: b.getAttribute('data-theme') }) })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (!res.ok) { status.textContent = res.d.error || 'Could not save. Please try again.'; return; }
          css.setAttribute('href', css.getAttribute('href').replace(/[^\/]+\.css(\?.*)?$/, res.d.theme + '.css'));
          if (meta) meta.setAttribute('content', res.d.color);
          mark(res.d.theme);
          status.textContent = 'Saved. Your ordering app now uses the ' + res.d.label + ' look.';
        })
        .catch(function () { status.textContent = 'No connection. Check your internet and try again.'; });
    });
  });
})();
