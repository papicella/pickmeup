(function () {
  /* Admin switch: pause / resume customer ordering, with an optional message customers will see. */
  var tgl = document.getElementById('pauseToggle'), label = document.getElementById('pauseLabel'),
      msg = document.getElementById('pauseMsg'), status = document.getElementById('pauseStatus');
  function show(st) {
    tgl.checked = st.paused; label.textContent = st.paused ? 'Ordering is PAUSED' : 'Ordering is open';
    if (document.activeElement !== msg) msg.value = st.paused ? st.message : msg.value;
    status.textContent = st.paused ? 'Customers are being told: \u201c' + st.message + '\u201d' : '';
  }
  function send() {
    tgl.disabled = true; status.textContent = 'Saving\u2026';
    return fetch('/admin/api/ordering', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paused: tgl.checked, message: msg.value }) })
      .then(function (r) { if (!r.ok) throw 0; return r.json(); })
      .then(function (st) { tgl.disabled = false; show(st); Prego.set(st); })
      .catch(function () { tgl.disabled = false; tgl.checked = !tgl.checked; status.textContent = 'Could not save \u2013 please try again.'; });
  }
  tgl.addEventListener('change', function () {
    if (tgl.checked && !window.confirm('Pause ordering? Customers will not be able to send new orders until you turn this off.')) { tgl.checked = false; return; }
    send();
  });
  msg.addEventListener('change', function () { if (tgl.checked) send(); });   // edit the message while paused
  fetch('/api/ordering-status', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (st) {
    show(st); if (st.paused) msg.value = st.message === 'We\u2019re not taking orders right now. Please check back soon.' ? '' : st.message;
  }).catch(function () {});
})();
