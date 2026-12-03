(function () {
  var listEl = document.getElementById('users'), countEl = document.getElementById('userCount'),
      search = document.getElementById('userSearch');
  var all = [];
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  function render() {
    var q = search.value.trim().toLowerCase(), digits = q.replace(/\D/g, '');
    var shown = all.filter(function (u) {
      if (!q) return true;
      return u.username.toLowerCase().indexOf(q) >= 0 || u.name.toLowerCase().indexOf(q) >= 0 ||
             (digits && u.mobile.replace(/\D/g, '').indexOf(digits) >= 0);
    });
    countEl.textContent = q ? shown.length + ' of ' + all.length + ' users' : all.length + (all.length === 1 ? ' user' : ' users');
    listEl.textContent = '';
    if (!shown.length) { listEl.appendChild(h('div', 'card empty-msg', q ? 'No users match your search.' : 'No users yet.')); return; }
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
      listEl.appendChild(c);
    });
  }
  function load() {
    fetch('/admin/api/users', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { all = d.users; render(); })
      .catch(function () { countEl.textContent = 'Could not load users – will retry'; });
  }
  search.addEventListener('input', render);
  document.getElementById('refreshUsers').addEventListener('click', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(load, 60000);
  load();
})();
