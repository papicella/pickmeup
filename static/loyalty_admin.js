(function () {
  /* Admin: switch the loyalty card on or off and choose how many drinks earn a free one. */
  var box = document.getElementById('loyaltyAdmin'); if (!box) return;
  var tog = document.getElementById('loyToggle'), sel = document.getElementById('loyTarget'),
      label = document.getElementById('loyLabel'), status = document.getElementById('loyStatus');
  function show(d) {
    tog.checked = !!d.enabled; sel.value = String(d.target);
    label.textContent = d.enabled ? 'Loyalty card is on' : 'Loyalty card is off';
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
