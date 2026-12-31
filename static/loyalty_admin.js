(function () {
  /* Admin: switch the loyalty card on or off and choose how many drinks earn a free one. */
  var box = document.getElementById('loyaltyAdmin'); if (!box) return;
  var tog = document.getElementById('loyToggle'), sel = document.getElementById('loyTarget'),
      label = document.getElementById('loyLabel'), status = document.getElementById('loyStatus');
  function show(d) {
    tog.checked = !!d.enabled; sel.value = String(d.target);
    label.textContent = d.enabled ? 'Loyalty card is on' : 'Loyalty card is off';
    preview(d.enabled, d.target);
  }
  function preview(on, n) {
    /* What customers see: the card with n-1 stamps and the gift, shown only while the card is on. */
    var box2 = document.getElementById('loyPreview'); if (!box2) return;
    box2.hidden = !on; if (!on) return;
    document.getElementById('loyPrevN').textContent = n; document.getElementById('loyPrevN2').textContent = n;
    var dots = document.getElementById('loyPrevDots'); dots.textContent = '';
    for (var i = 0; i < n - 1; i++) { var s = document.createElement('span'); s.className = 'loy-dot'; s.style.animationDelay = (i * 0.22).toFixed(2) + 's'; dots.appendChild(s); }
    var g = document.createElement('span'); g.className = 'loy-gift'; g.style.animationDelay = ((n - 1) * 0.22).toFixed(2) + 's'; g.textContent = '\ud83c\udf81'; dots.appendChild(g);
    dots.setAttribute('aria-label', 'Order ' + n + ' coffees and your next drink is free');
  }
  function save() {
    status.textContent = 'Saving\u2026';
    return fetch('/admin/api/loyalty', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: tog.checked, target: parseInt(sel.value, 10) }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) { status.textContent = res.d.error || 'Could not save.'; return load(); }
        show(res.d);
        status.textContent = res.d.enabled ? 'On. Customers see their card on the Home page.' : 'Off. Customers no longer see the card.';
      })
      .catch(function () { status.textContent = 'Could not save \u2013 please try again.'; });
  }
  function load() {
    return fetch('/admin/api/loyalty', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); })
      .then(show).catch(function () {});
  }
  tog.addEventListener('change', save);
  sel.addEventListener('change', function () { if (tog.checked) save(); else status.textContent = 'Turn the card on to use this number.'; });
  load();
})();
