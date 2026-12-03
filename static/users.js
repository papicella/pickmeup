(function () {
  var listEl = document.getElementById('users'), countEl = document.getElementById('userCount'),
      search = document.getElementById('userSearch');
  var all = [];
  var toast = h('div', 'toast'); toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 3000); }
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  function render() {
    var q = search.value.trim().toLowerCase(), digits = q.replace(/\D/g, '');
    var shown = all.filter(function (u) {
      if (!q) return true;
      return u.username.toLowerCase().indexOf(q) >= 0 || u.name.toLowerCase().indexOf(q) >= 0 ||
             (digits && u.mobile.replace(/\D/g, '').indexOf(digits) >= 0);
    });
    countEl.textContent = q ? shown.length + ' of ' + all.length + ' customers' : all.length + (all.length === 1 ? ' customer' : ' customers');
    listEl.textContent = '';
    if (!shown.length) { listEl.appendChild(h('div', 'card empty-msg', q ? 'No customers match your search.' : 'No customers yet.')); return; }
    shown.forEach(function (u) {
      var c = h('article', 'member' + (u.is_admin ? ' is-admin' : ''));
      var top = h('div', 'user-top');
      top.appendChild(h('div', 'user-name', u.name));
      if (u.is_admin) top.appendChild(h('span', 'role-pill', 'Admin'));
      c.appendChild(top);
      c.appendChild(h('div', 'user-handle', '@' + u.username));
      var row = h('div', 'user-meta');
      if (u.mobile) {
        var a = h('a', 'user-mobile', u.mobile); a.href = 'tel:' + u.mobile.replace(/[^+\d]/g, '');
        row.appendChild(a);
      } else { row.appendChild(h('span', 'muted', 'No mobile number')); }
      row.appendChild(h('span', 'muted', 'Joined ' + u.joined));
      c.appendChild(row);
      c.appendChild(deleteRow(u));
      listEl.appendChild(c);
    });
  }
  function deleteRow(u) {
    var wrap = h('div', 'del-row');
    if (u.delete_block) { wrap.appendChild(h('span', 'del-blocked', '\u26d4 ' + u.delete_block)); return wrap; }
    var cb = h('input'); cb.type = 'checkbox'; cb.className = 'sw-input'; cb.setAttribute('aria-label', 'Delete ' + u.username);
    var lab = h('label', 'switch del-switch');
    lab.appendChild(h('span', null, 'Delete customer')); lab.appendChild(cb); lab.appendChild(h('span', 'sw-track'));
    cb.addEventListener('change', function () {
      if (!cb.checked) return;
      var msg = (u.is_admin ? '\u26a0 THIS ACCOUNT IS AN ADMIN.\n\n' : '') +
        'Delete ' + u.name + ' (@' + u.username + ')?\n\n' +
        'This permanently removes their account and saved favourites, and they will no longer be able to sign in.\n' +
        (u.orders_total ? 'Their ' + u.orders_total + ' past order' + (u.orders_total === 1 ? ' is' : 's are') + ' kept for your records and analytics.\n' : '') +
        '\nThis cannot be undone.';
      if (!window.confirm(msg)) { cb.checked = false; return; }
      cb.disabled = true;
      fetch('/admin/api/users/' + u.id, { method: 'DELETE', credentials: 'same-origin' })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (res.ok) { flash('Deleted @' + u.username); } else { flash(res.d.error || 'Could not delete'); }
          load();
        })
        .catch(function () { cb.disabled = false; cb.checked = false; flash('Network error \u2013 please try again'); });
    });
    wrap.appendChild(lab);
    return wrap;
  }
  function load() {
    fetch('/admin/api/users', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { all = d.users; render(); })
      .catch(function () { countEl.textContent = 'Could not load customers – will retry'; });
  }
  search.addEventListener('input', render);
  document.getElementById('refreshUsers').addEventListener('click', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(load, 60000);
  load();
})();
