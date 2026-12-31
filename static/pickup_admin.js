(function () {
  /* Admin: switch pickup times on or off. Off by default; customers are always set to "as soon as possible" either way. */
  var tog = document.getElementById('pickupToggle'); if (!tog) return;
  var label = document.getElementById('pickupLabel'), status = document.getElementById('pickupStatus');
  function show(on) { tog.checked = !!on; label.textContent = on ? 'Pickup times are on' : 'Pickup times are off'; }
  tog.addEventListener('change', function () {
    var want = tog.checked; status.textContent = 'Saving\u2026';
    fetch('/admin/api/pickup', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled: want }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) { show(!want); status.textContent = res.d.error || 'Could not save.'; return; }
        show(res.d.enabled);
        status.textContent = res.d.enabled ? 'On. Customers can now book a time, and still start on \u201cAs soon as possible\u201d.' : 'Off. Customers can only order as soon as possible. Orders already booked stay on your list.';
      })
      .catch(function () { show(!want); status.textContent = 'Could not save \u2013 please try again.'; });
  });
})();
