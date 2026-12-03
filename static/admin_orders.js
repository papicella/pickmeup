(function () {
  var REFRESH_MS = 60000;
  var tab = 'new', busy = 0;
  var list = document.getElementById('orders'), updated = document.getElementById('updated');
  var toast = document.createElement('div'); toast.className = 'toast'; toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 2000); }

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function ago(iso) {
    var m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    if (m < 1) return 'just now'; if (m < 60) return m + ' min ago';
    var hr = Math.floor(m / 60); return hr + (hr === 1 ? ' hr ' : ' hrs ') + (m % 60) + ' min ago';
  }

  function render(data) {
    document.getElementById('cntNew').textContent = data.counts.pending;
    document.getElementById('cntDone').textContent = data.counts.done;
    updated.textContent = 'Updated ' + data.now + ' · refreshes every minute';
    list.textContent = '';
    if (!data.orders.length) {
      list.appendChild(h('div', 'card empty-msg', tab === 'new' ? 'All caught up – no pending orders.' : 'No completed orders yet.'));
      return;
    }
    data.orders.forEach(function (o) { list.appendChild(orderCard(o)); });
  }

  function orderCard(o) {
    var done = tab === 'done';
    var card = h('article', 'order ' + (done ? 'is-done' : 'is-pending'));
    var top = h('div', 'order-top');
    top.appendChild(h('div', 'order-who', o.customer));
    top.appendChild(h('div', 'order-no', '#' + o.id));
    card.appendChild(top);
    var meta = h('div', 'order-meta');
    if (/\d/.test(o.mobile)) { var tel = h('a', null, o.mobile); tel.href = 'tel:' + o.mobile.replace(/[^+\d]/g, ''); meta.appendChild(tel); }
    else { meta.appendChild(h('strong', null, o.mobile)); }
    meta.appendChild(h('span', null, ' · Placed ' + o.placed_at + (done ? '' : ' (' + ago(o.placed_utc) + ')')));
    card.appendChild(meta);
    var ul = h('ul', 'order-items');
    o.items.forEach(function (it) {
      var li = h('li');
      li.appendChild(h('strong', null, it.qty + ' × ' + it.name));
      if (it.options.length) li.appendChild(h('div', 'opts', it.options.join(' · ')));
      ul.appendChild(li);
    });
    card.appendChild(ul);
    if (o.comments) { var nt = h('div', 'order-note'); nt.appendChild(h('strong', null, 'Note: ')); nt.appendChild(document.createTextNode(o.comments)); card.appendChild(nt); }

    var sw = h('label', 'done-switch');
    var cb = h('input'); cb.type = 'checkbox'; cb.className = 'sw-input'; cb.checked = done;
    sw.appendChild(h('span', 'done-label', done ? 'Done at ' + o.completed_at + (o.completed_by ? ' by ' + o.completed_by : '') : 'Mark as done'));
    sw.appendChild(cb); sw.appendChild(h('span', 'sw-track'));
    cb.addEventListener('change', function () {
      var target = cb.checked ? 'done' : 'new';
      cb.disabled = true; busy++;
      fetch('/admin/api/orders/' + o.id + '/status', {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: target })
      }).then(function (r) {
        if (!r.ok) throw new Error();
        card.classList.toggle('is-done', target === 'done'); card.classList.toggle('is-pending', target !== 'done');
        flash(target === 'done' ? 'Order #' + o.id + ' completed' : 'Order #' + o.id + ' moved back to Pending');
        setTimeout(function () { busy--; load(); }, 700);
      }).catch(function () { busy--; cb.disabled = false; cb.checked = !cb.checked; flash('Could not update – try again'); });
    });
    card.appendChild(sw);
    return card;
  }

  function load() {
    if (busy) return;
    fetch('/admin/api/orders?status=' + tab, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(render)
      .catch(function () { updated.textContent = 'Could not refresh – will retry'; });
  }

  document.getElementById('tabs').addEventListener('click', function (e) {
    var b = e.target.closest('.crumb'); if (!b) return;
    tab = b.getAttribute('data-tab');
    document.querySelectorAll('.crumb').forEach(function (x) { x.classList.toggle('current', x === b); });
    load();
  });
  document.getElementById('refreshNow').addEventListener('click', load);
  document.addEventListener('prego:new-orders', function () { if (tab === 'new') load(); else load(); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(load, REFRESH_MS);
  load();
})();
