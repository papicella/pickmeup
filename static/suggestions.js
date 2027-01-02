(function () {
  var form = document.getElementById('sugForm'), input = document.getElementById('sugText'),
      count = document.getElementById('sugCount'), send = document.getElementById('sugSend'),
      listEl = document.getElementById('sugList'), head = document.getElementById('sugHead');
  var max = +input.getAttribute('maxlength') || 50;
  var toast = h('div', 'toast'); toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 3000); }
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }

  input.addEventListener('input', function () { count.textContent = input.value.length + ' / ' + max; });

  function render(data) {
    head.textContent = data.admin ? 'All suggestions' : 'Your suggestions';
    listEl.textContent = '';
    if (!data.suggestions.length) {
      listEl.appendChild(h('div', 'card empty-msg', data.admin ? 'No suggestions yet.' : 'You have not left a suggestion yet.'));
      return;
    }
    data.suggestions.forEach(function (s) {
      var c = h('article', 'fav sug sug-' + s.status);
      c.appendChild(h('div', 'fav-name', s.text));
      c.appendChild(h('div', 'muted', (s.author ? s.author + ' \u00b7 ' : '') + s.when));
      if (data.admin) {
        var seg = h('div', 'sug-seg'), btns = {};
        [['implemented', 'Implemented'], ['rejected', 'Rejected']].forEach(function (o) {
          var b = h('button', 'btn btn-small sug-' + o[0], o[1]); b.type = 'button';
          b.setAttribute('aria-pressed', s.status === o[0]);
          b.addEventListener('click', function () {
            var next = c.classList.contains('sug-' + o[0]) ? 'pending' : o[0];   // tap the chosen one again to undo
            seg.querySelectorAll('button').forEach(function (x) { x.disabled = true; });
            api('POST', '/admin/api/suggestions/' + s.id + '/status', { status: next }).then(function (res) {
              if (!res.ok) { flash(res.d.error || 'Could not update'); }
              else { c.className = 'fav sug sug-' + res.d.status; for (var k in btns) btns[k].setAttribute('aria-pressed', res.d.status === k); }
              seg.querySelectorAll('button').forEach(function (x) { x.disabled = false; });
            }).catch(function () { flash('No connection. Check your internet and try again.'); seg.querySelectorAll('button').forEach(function (x) { x.disabled = false; }); });
          });
          btns[o[0]] = b; seg.appendChild(b);
        });
        c.appendChild(seg);
      } else {
        c.appendChild(h('span', 'usual-tag sug-tag-' + s.status,
          s.status === 'implemented' ? 'Implemented \u2713' : s.status === 'rejected' ? 'Not added' : 'Waiting for review'));
      }
      listEl.appendChild(c);
    });
  }
  function load() {
    return api('GET', '/api/suggestions').then(function (res) { if (res.ok) render(res.d); else listEl.textContent = res.d.error || 'Could not load suggestions.'; })
      .catch(function () { listEl.textContent = 'Could not load suggestions.'; });
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var text = input.value.trim();
    if (!text) { flash('Please type your suggestion.'); return; }
    send.disabled = true;
    api('POST', '/api/suggestions', { text: text }).then(function (res) {
      send.disabled = false;
      if (res.ok) { input.value = ''; count.textContent = '0 / ' + max; flash('Thanks for your suggestion!'); load(); }
      else flash(res.d.error || 'Could not send');
    }).catch(function () { send.disabled = false; flash('No connection. Check your internet and try again.'); });
  });
  load();
})();
