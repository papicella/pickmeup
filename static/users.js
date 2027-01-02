(function () {
  var listEl = document.getElementById('users'), countEl = document.getElementById('userCount'),
      search = document.getElementById('userSearch');
  var all = [], temps = {}, open = {}, details = {};   // open: customers whose details are showing; details: loaded details      // temps: temporary passwords being shown to staff (kept until they tap Done)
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
      var nameBtn = h('button', 'user-name-btn'); nameBtn.type = 'button';
      nameBtn.setAttribute('aria-expanded', open[u.id] ? 'true' : 'false');
      nameBtn.appendChild(h('span', 'user-name', u.name));
      nameBtn.appendChild(h('span', 'chev', open[u.id] ? '\u25B4' : '\u25BE'));
      nameBtn.addEventListener('click', function () { open[u.id] = !open[u.id]; if (open[u.id]) loadDetail(u.id); render(); });
      top.appendChild(nameBtn);
      if (u.is_admin) top.appendChild(h('span', 'role-pill', 'Admin'));
      c.appendChild(top);
      c.appendChild(h('div', 'user-handle', '@' + u.username));
      var row = h('div', 'user-meta');
      if (u.mobile) {
        var a = h('a', 'user-mobile', u.mobile); a.href = 'tel:' + u.mobile.replace(/[^+\d]/g, '');
        row.appendChild(a);
      } else { row.appendChild(h('span', 'muted', 'No mobile number')); }
      row.appendChild(h('span', 'muted', 'Joined ' + u.joined));
      row.appendChild(h('span', 'muted', u.last_order ? 'Last order ' + u.last_order : 'No orders yet'));
      c.appendChild(row);
      if (open[u.id]) c.appendChild(detailPanel(u));
      c.appendChild(resetRow(u));
      c.appendChild(deleteRow(u));
      listEl.appendChild(c);
    });
  }
  // ---- tap a name: their usual and what they have ordered lately
  function loadDetail(id) {
    if (details[id] && details[id].loading) return;
    details[id] = { loading: true };
    fetch('/admin/api/users/' + id + '/detail', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { details[id] = d; render(); })
      .catch(function () { details[id] = { error: true }; render(); });
  }
  function itemList(items) {
    var ul = h('ul', 'det-items');
    items.forEach(function (it) {
      var li = h('li'); li.appendChild(h('strong', null, it.qty + ' \u00d7 ' + it.name));
      if (it.options && it.options.length) li.appendChild(h('span', 'det-opts', ' \u2013 ' + it.options.join(' \u00b7 ')));
      ul.appendChild(li);
    });
    return ul;
  }
  function detailPanel(u) {
    var d = details[u.id], box = h('div', 'user-detail');
    if (!d || d.loading) { box.appendChild(h('div', 'muted', 'Loading\u2026')); return box; }
    if (d.error) { box.appendChild(h('div', 'muted', 'Could not load details \u2013 tap the name to try again.')); delete details[u.id]; return box; }
    var us = h('div', 'det-block'); us.appendChild(h('div', 'det-head', '\u2605 Their usual'));
    if (d.usual) {
      us.appendChild(h('div', 'det-usual-name', d.usual.name + (d.usual.available ? '' : ' (no longer on the menu)')));
      if (d.usual.items.length) us.appendChild(itemList(d.usual.items));
    } else { us.appendChild(h('div', 'muted', 'No usual set.')); }
    box.appendChild(us);
    if (d.favourite_drink) box.appendChild(h('div', 'det-fav', 'Orders most: ' + d.favourite_drink.name + ' (' + d.favourite_drink.count + (d.favourite_drink.count === 1 ? ' time)' : ' times)')));
    var hist = h('div', 'det-block');
    hist.appendChild(h('div', 'det-head', 'Order history' + (d.orders_total > d.orders.length ? ' \u2013 latest ' + d.orders.length + ' of ' + d.orders_total : (d.orders_total ? ' \u2013 ' + d.orders_total : ''))));
    if (!d.orders.length) hist.appendChild(h('div', 'muted', 'No orders yet.'));
    d.orders.forEach(function (o) {
      var row = h('div', 'det-order');
      var head = h('div', 'det-order-head');
      head.appendChild(h('span', null, '#' + o.id + ' \u00b7 ' + o.placed));
      head.appendChild(h('span', 'det-state ' + (o.done ? 'is-done' : 'is-pending'), o.done ? 'Done' : 'Pending'));
      row.appendChild(head);
      row.appendChild(itemList(o.items));
      if (o.comments) row.appendChild(h('div', 'det-note', 'Note: ' + o.comments));
      hist.appendChild(row);
    });
    box.appendChild(hist);
    return box;
  }
  function resetRow(u) {
    var wrap = h('div', 'reset-row');
    if (temps[u.id]) {
      var box = h('div', 'temp-box');
      box.appendChild(h('div', 'muted', 'Temporary password for ' + u.name + ' (@' + u.username + '):'));
      box.appendChild(h('div', 'temp-pw', temps[u.id]));
      box.appendChild(h('div', 'temp-note', 'Tell them this now. It will not be shown again. They sign in with it, then choose their own password. Any phone they were signed in on has been signed out.'));
      var done = h('button', 'btn btn-small', 'Done'); done.type = 'button';
      done.addEventListener('click', function () { delete temps[u.id]; render(); });
      box.appendChild(done);
      wrap.appendChild(box); return wrap;
    }
    if (u.reset_block) { wrap.appendChild(h('span', 'muted', u.reset_block)); return wrap; }
    var b = h('button', 'btn btn-small btn-ghost', 'Reset password'); b.type = 'button';
    b.addEventListener('click', function () {
      if (!window.confirm('Reset the password for ' + u.name + ' (@' + u.username + ')?\n\nThey will be signed out everywhere and given a temporary password to use once, then must choose their own.')) return;
      b.disabled = true; b.textContent = 'Resetting\u2026';
      fetch('/admin/api/users/' + u.id + '/reset-password', { method: 'POST', credentials: 'same-origin' })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          if (res.ok) { temps[u.id] = res.d.temp_password; render(); }
          else { b.disabled = false; b.textContent = 'Reset password'; flash(res.d.error || 'Could not reset'); }
        })
        .catch(function () { b.disabled = false; b.textContent = 'Reset password'; flash('No connection. Check your internet and try again.'); });
    });
    wrap.appendChild(b);
    return wrap;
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
        .catch(function () { cb.disabled = false; cb.checked = false; flash('No connection. Check your internet and try again.'); });
    });
    wrap.appendChild(lab);
    return wrap;
  }
  function load() {
    fetch('/admin/api/users', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) { all = d.users; render(); })      // render keeps any temporary password on screen
      .catch(function () { countEl.textContent = 'Could not load customers – will retry'; });
  }
  search.addEventListener('input', render);
  document.getElementById('refreshUsers').addEventListener('click', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(function () { if (!document.hidden) load(); }, 60000);
  load();
})();
