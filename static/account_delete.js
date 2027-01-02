(function () {
  /* Customer deletes their own account: open the confirm box, ask for the password, then the server does the rest. */
  var open = document.getElementById('delOpen'), form = document.getElementById('delForm'), msg = document.getElementById('delMsg'),
      cancel = document.getElementById('delCancel'), go = document.getElementById('delGo');
  if (!open || !form) return;
  function show(on) { form.hidden = !on; open.hidden = on; msg.textContent = ''; if (on) form.elements.password.focus(); else form.reset(); }
  open.addEventListener('click', function () { show(true); });
  cancel.addEventListener('click', function () { show(false); });
  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (!window.confirm('Delete your account for good? This cannot be undone.')) return;
    go.disabled = true; msg.textContent = '';
    fetch('/api/account/delete', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: form.elements.password.value }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (res.ok) { window.location = res.d.redirect || '/login'; return; }
        go.disabled = false; msg.textContent = res.d.error || 'Could not delete your account. Please try again.';
      })
      .catch(function () { go.disabled = false; msg.textContent = 'No connection. Check your internet and try again.'; });
  });
})();
