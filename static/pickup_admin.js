(function () {
  /* Admin: switch pickup times on or off. Off by default; customers are always set to "as soon as possible" either way. */
  var tog = document.getElementById('pickupToggle'); if (!tog) return;
  var label = document.getElementById('pickupLabel'), status = document.getElementById('pickupStatus');
  var capBox = document.getElementById('capBox'), capIn = document.getElementById('capInput'), capBtn = document.getElementById('capSave'),
      capStatus = document.getElementById('capStatus');
  function show(on) { tog.checked = !!on; label.textContent = on ? 'Pickup times are on' : 'Pickup times are off'; if (capBox) capBox.hidden = !on; }   // the number only exists while it is on
  function post(body) {
    return fetch('/admin/api/pickup', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  if (capBtn) capBtn.addEventListener('click', function () {
    var v = capIn.value.trim();
    if (!/^\d+$/.test(v)) { capStatus.textContent = 'Type a whole number, for example 30.'; return; }
    capStatus.textContent = 'Saving\u2026'; capBtn.disabled = true;
    post({ cap: parseInt(v, 10) }).then(function (res) {
      capBtn.disabled = false;
      if (!res.ok) { capStatus.textContent = res.d.error || 'Could not save.'; return; }
      capIn.value = res.d.cap;
      capStatus.textContent = 'Saved. A pickup time now holds up to ' + res.d.cap + ' orders.';
    }).catch(function () { capBtn.disabled = false; capStatus.textContent = 'Could not save \u2013 please try again.'; });
  });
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
