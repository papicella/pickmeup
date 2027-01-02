(function () {
  /* "Get your shop ready": a short checklist at the top of the admin Orders page for a new shop. It hides itself when every step is
     done, or when the owner taps Hide. One step is a button: Send a test order (it lands on the counter screen like a real one). */
  var box = document.getElementById('setupCard');
  if (!box) return;
  function h(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  function draw(data) {
    box.textContent = '';
    box.hidden = !data.show;
    if (!data.show) return;
    var left = data.steps.filter(function (s) { return !s.done; }).length;
    box.appendChild(h('h2', null, 'Get your shop ready'));
    box.appendChild(h('p', 'muted', left + (left === 1 ? ' step' : ' steps') + ' left. Each one takes under a minute.'));
    data.steps.forEach(function (s) {
      var row = h('div', 'su-row' + (s.done ? ' su-done' : ''));
      row.appendChild(h('span', 'su-tick', s.done ? '\u2713' : ''));
      var txt = h('div', 'su-text'); txt.appendChild(h('strong', null, s.title)); txt.appendChild(h('span', 'muted', s.note)); row.appendChild(txt);
      if (!s.done) {
        if (s.href) { var a = h('a', 'btn btn-small btn-ghost', 'Open'); a.href = s.href; row.appendChild(a); }
        else {
          var b = h('button', 'btn btn-small', 'Send test'); b.type = 'button';
          b.addEventListener('click', function () {
            b.disabled = true; b.textContent = 'Sending\u2026';
            api('POST', '/admin/api/test-order').then(function (res) {
              b.disabled = false; b.textContent = 'Send test';
              say(res.ok ? 'Test order sent. Listen for the alert, then tap Done on it below.' : (res.d.error || 'Could not send it.'));
              var rb = document.getElementById('refreshNow'); if (res.ok && rb) rb.click();
            });
          });
          row.appendChild(b);
        }
      }
      box.appendChild(row);
    });
    var msg = h('p', 'muted su-msg'); msg.id = 'suMsg'; msg.setAttribute('role', 'status'); box.appendChild(msg);
    var hide = h('button', 'btn btn-small btn-ghost', 'Hide this'); hide.type = 'button';
    hide.addEventListener('click', function () { api('POST', '/admin/api/setup', { hide: true }).then(load); });
    box.appendChild(hide);
  }
  function say(t) { var m = document.getElementById('suMsg'); if (m) m.textContent = t; }
  function load() { api('GET', '/admin/api/setup').then(function (res) { if (res.ok) draw(res.d); }); }
  load();
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });   // ticks update when they come back from another page
})();
