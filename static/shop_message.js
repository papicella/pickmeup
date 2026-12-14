(function () {
  /* Admin: the short note customers see on their Home page. */
  var box = document.getElementById('shopMsg'), count = document.getElementById('shopMsgCount'),
      save = document.getElementById('shopMsgSave'), clear = document.getElementById('shopMsgClear'), status = document.getElementById('shopMsgStatus');
  if (!box) return;
  function tally() { count.textContent = box.value.length + '/' + box.maxLength; }
  function send(text) {
    save.disabled = clear.disabled = true; status.textContent = 'Saving\u2026';
    return fetch('/admin/api/shop-message', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text }) })
      .then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (d) { box.value = d.message; tally(); status.textContent = d.message ? 'Saved. Customers see it on their Home page.' : 'Cleared. Customers no longer see a message.'; })
      .catch(function () { status.textContent = 'Could not save \u2013 please try again.'; })
      .then(function () { save.disabled = clear.disabled = false; });
  }
  box.addEventListener('input', tally);
  save.addEventListener('click', function () { send(box.value); });
  clear.addEventListener('click', function () { box.value = ''; send(''); });
  fetch('/admin/api/shop-message', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); })
    .then(function (d) { box.value = d.message; tally(); }).catch(function () {});
})();
