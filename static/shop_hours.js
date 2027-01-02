(function () {
  /* Settings > Shop Hours (admins only): weekdays, Saturday and Sunday each open (with times) or closed. */
  var card = document.getElementById('hoursCard');
  if (!card) return;
  var on = document.getElementById('hoursOn'), onLabel = document.getElementById('hoursOnLabel'), rows = document.getElementById('hoursRows');
  var save = document.getElementById('hoursSave'), status = document.getElementById('hoursStatus'), text = document.getElementById('hoursText');
  function sync() {
    onLabel.textContent = on.checked ? 'Only take orders during these hours' : 'Taking orders at any time';
    rows.hidden = !on.checked;
    [].forEach.call(rows.querySelectorAll('.hours-row'), function (r) {
      var open = r.querySelector('.hours-check').checked;
      r.querySelector('.hours-times').hidden = !open;
      r.querySelector('.hours-closed').hidden = open;
    });
  }
  card.addEventListener('change', sync);
  save.addEventListener('click', function () {
    var body = { on: on.checked };
    [].forEach.call(rows.querySelectorAll('.hours-row'), function (r) {
      body[r.getAttribute('data-key')] = r.querySelector('.hours-check').checked
        ? { open: r.querySelector('.hours-open-t').value, close: r.querySelector('.hours-close-t').value } : null;
    });
    status.textContent = 'Saving…'; save.disabled = true;
    fetch('/admin/api/hours', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        save.disabled = false;
        if (!res.ok) { status.textContent = res.d.error || 'Could not save. Please try again.'; return; }
        text.innerHTML = '';
        if (res.d.text) { text.appendChild(document.createTextNode('Customers see: ')); var s = document.createElement('strong'); s.textContent = res.d.text; text.appendChild(s); }
        else { text.textContent = 'No set hours. Customers can order at any time (unless you pause ordering).'; }
        status.textContent = 'Saved. It applies straight away.';
      })
      .catch(function () { save.disabled = false; status.textContent = 'No connection. Check your internet and try again.'; });
  });
  sync();
})();
