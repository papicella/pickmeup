(function () {
  var REFRESH_MS = 20000;
  var list = document.getElementById('orders'), updated = document.getElementById('updated');
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function ago(iso) {
    var m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    if (m < 1) return 'just now'; if (m < 60) return m + ' min ago';
    var hr = Math.floor(m / 60); return hr + (hr === 1 ? ' hr ' : ' hrs ') + (m % 60) + ' min ago';
  }
  function card(o) {
    var c = h('article', 'order ' + (o.done ? 'is-done' : 'is-pending'));
    var top = h('div', 'order-top');
    top.appendChild(h('div', 'order-who', 'Order #' + o.id));
    var pill = h('div', 'status-pill ' + (o.done ? 'ok' : 'wait'), o.done ? '✓ Ready' : 'Pending');
    top.appendChild(pill);
    c.appendChild(top);
    c.appendChild(h('div', 'order-meta', 'Placed ' + o.placed_at + (o.done ? '' : ' (' + ago(o.placed_utc) + ')')));
    var ul = h('ul', 'order-items');
    o.items.forEach(function (it) {
      var li = h('li');
      li.appendChild(h('strong', null, it.qty + ' × ' + it.name));
      if (it.options.length) li.appendChild(h('div', 'opts', it.options.join(' · ')));
      ul.appendChild(li);
    });
    c.appendChild(ul);
    c.appendChild(h('div', 'order-state', o.done
      ? 'Your order is ready – completed at ' + o.completed_at + '.'
      : 'We’ve got your order and are making it now.'));
    return c;
  }
  function load() {
    fetch('/api/my-orders', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) {
        updated.textContent = 'Updated ' + d.now + ' · refreshes automatically';
        list.textContent = '';
        if (!d.orders.length) { list.appendChild(h('div', 'card empty-msg', 'You haven’t placed any orders yet.')); return; }
        var group = null;
        d.orders.forEach(function (o) {
          var g = o.today ? 'Today' : 'Earlier';
          if (g !== group) { group = g; list.appendChild(h('h2', 'group-head', g)); }
          list.appendChild(card(o));
        });
      })
      .catch(function () { updated.textContent = 'Could not refresh – will retry'; });
  }
  document.getElementById('refreshNow').addEventListener('click', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(load, REFRESH_MS);
  load();
})();
