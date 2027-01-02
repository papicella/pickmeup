(function () {
  var REFRESH_MS = 20000;
  var list = document.getElementById('orders'), updated = document.getElementById('updated');
  var pagers = [].slice.call(document.querySelectorAll('.pager'));   // one above the list, one below - always the same
  var jumped = 0, page = 1;   // 1 = newest twenty
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function ago(iso) {
    var m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    if (m < 1) return 'just now'; if (m < 60) return m + ' min ago';
    var hr = Math.floor(m / 60); return hr + (hr === 1 ? ' hr ' : ' hrs ') + (m % 60) + ' min ago';
  }
  var toast = h('div', 'toast'); toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 2500); }
  // Received -> Making -> Ready. An order is "making" from the moment it is received until staff mark it ready.
  // The ready step pops once, only when this page sees an order turn ready (not on every 20 second refresh).
  var wasDone = {};
  function tracker(o) {
    var just = o.done && wasDone[o.id] === false;
    wasDone[o.id] = !!o.done;
    var t = h('div', 'track'); t.setAttribute('role', 'img');
    t.setAttribute('aria-label', 'Order status: ' + (o.done ? 'ready' : 'received, being made'));
    function step(label, cls, mark) { var s = h('div', 'step ' + cls); s.appendChild(h('span', 'dot', mark)); s.appendChild(h('span', null, label)); return s; }
    t.appendChild(step('Received', 'done', '\u2713'));
    t.appendChild(h('div', 'bar fill'));
    t.appendChild(step('Making', o.done ? 'done' : 'now', o.done ? '\u2713' : ''));
    t.appendChild(h('div', o.done ? 'bar fill' : 'bar'));
    t.appendChild(step('Ready', o.done ? 'done' + (just ? ' just' : '') : '', o.done ? '\u2713' : ''));
    return t;
  }
  var estimate = null;      // the shop's usual wait in minutes (from the server), or null
  function card(o) {
    var c = h('article', 'order cust ' + (o.done ? 'is-done' : 'is-pending')); c.id = 'order-' + o.id;
    var top = h('div', 'order-top');
    top.appendChild(h('div', 'order-who', 'Order #' + o.id));
    var pill = h('div', 'status-pill ' + (o.done ? 'ok' : 'wait'), o.done ? '✓ Ready' : 'Pending');
    top.appendChild(pill);
    c.appendChild(top);
    c.appendChild(h('div', 'order-meta', 'Placed ' + o.placed_at + (o.done ? '' : ' (' + ago(o.placed_utc) + ')')));
    c.appendChild(tracker(o));
    var ul = h('ul', 'order-items');
    o.items.forEach(function (it) {
      var li = h('li', 'oi-row');
      if (window.PregoIcons) li.appendChild(window.PregoIcons.make(it.name, true, it.food, it.section));
      var txt = h('div', 'oi-txt');
      txt.appendChild(h('strong', null, it.qty + ' × ' + it.name));
      if (it.options.length) txt.appendChild(h('div', 'opts', it.options.join(' · ')));
      li.appendChild(txt);
      if (it.price) li.appendChild(h('div', 'oi-price', it.price));     // only present when the shop shows prices
      ul.appendChild(li);
    });
    c.appendChild(ul);
    if (o.free_drink) c.appendChild(h('div', 'free-badge', '\ud83c\udf81 Free drink used'));
    if (o.total) c.appendChild(h('div', 'order-total', 'Total ' + o.total + ' \u00b7 pay at pick up'));
    if (o.comments) { var nt = h('div', 'order-note'); nt.appendChild(h('strong', null, 'Your note: ')); nt.appendChild(document.createTextNode(o.comments)); c.appendChild(nt); }
    c.appendChild(h('div', 'order-state', o.done
      ? 'Your order is ready – completed at ' + o.completed_at + '.'
      : o.pickup_at ? 'Booked for ' + o.pickup_at + '. We’ll start it just before.'
      : 'We’ve got your order and are making it now.' + (o.ahead == null ? '' : o.ahead === 0 ? ' You’re next up!'
        : ' There ' + (o.ahead === 1 ? 'is 1 order' : 'are ' + o.ahead + ' orders') + ' ahead of yours.')
        + (estimate ? ' Usually ready in about ' + estimate + (estimate === 1 ? ' minute.' : ' minutes.') : '')));
    if (o.done) {
      var rb = h('button', 'btn reorder needs-ordering', 'Re-order');
      rb.type = 'button';
      rb.addEventListener('click', function () {
        if (Prego.blocked) { Prego.say(Prego.message); return; }
        if (!window.confirm('Send this order again?')) return;
        rb.disabled = true; rb.textContent = 'Sending\u2026';
        fetch('/api/orders/' + o.id + '/reorder', { method: 'POST', credentials: 'same-origin' })
          .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
          .then(function (res) {
            if (Prego.handle(res)) { rb.disabled = false; rb.textContent = 'Re-order'; return; }
            if (!res.ok) { rb.disabled = false; rb.textContent = 'Re-order'; flash(res.d.error || 'Could not re-order'); return; }
            flash('Order #' + res.d.order_id + ' sent!'); page = 1; load();
            document.dispatchEvent(new CustomEvent('prego:order-placed'));
          })
          .catch(function () { rb.disabled = false; rb.textContent = 'Re-order'; flash('No connection. Check your internet and try again.'); });
      });
      c.appendChild(rb);
      var cb = h('button', 'btn btn-ghost reorder-change needs-ordering', 'Change and order');
      cb.type = 'button';
      cb.addEventListener('click', function () { if (Prego.blocked) { Prego.say(Prego.message); return; } window.PregoChangeOrder(o.id, cb); });
      c.appendChild(cb);
    }
    return c;
  }
  function renderPagers(d) {
    var first = (d.page - 1) * d.per_page + 1, last = Math.min(d.page * d.per_page, d.total);
    pagers.forEach(function (p) {
      p.hidden = d.pages <= 1;
      if (p.hidden) return;
      var info = p.querySelector('.pager-info'); info.textContent = '';
      info.appendChild(h('strong', null, 'Page ' + d.page + ' of ' + d.pages));
      info.appendChild(h('div', 'muted', 'Orders ' + first + '\u2013' + last + ' of ' + d.total));
      p.querySelector('.pg-prev').disabled = d.page <= 1; p.querySelector('.pg-next').disabled = d.page >= d.pages;
    });
  }
  function go(p) { page = p; load(); window.scrollTo({ top: 0, behavior: 'smooth' }); }
  pagers.forEach(function (p) {
    p.querySelector('.pg-prev').addEventListener('click', function () { go(page - 1); });
    p.querySelector('.pg-next').addEventListener('click', function () { go(page + 1); });
  });
  function load() {
    fetch('/api/my-orders?page=' + page, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) {
        page = d.page;      // the server keeps this inside the real range
        estimate = d.estimate_min || null;
        updated.textContent = 'Updated ' + d.now + ' · refreshes automatically';
        list.textContent = '';
        renderPagers(d);
        if (!d.orders.length) {
          var em = h('div', 'card empty-msg');
          if (window.PregoIcons) { var ic = h('div', 'empty-ico'); ic.appendChild(window.PregoIcons.make('')); em.appendChild(ic); }
          em.appendChild(h('div', null, 'You haven’t placed any orders yet.'));
          var go = h('a', 'btn', 'Start an order'); go.href = '/place-order'; em.appendChild(go);
          list.appendChild(em); return;
        }
        var group = null;
        d.orders.forEach(function (o) {
          var g = o.today ? 'Today' : 'Earlier';
          if (g !== group) { group = g; list.appendChild(h('h2', 'group-head', g)); }
          list.appendChild(card(o));
        });
        if (/^#order-\d+$/.test(location.hash)) {      // arrived from the Home page: show that order
          var t = document.getElementById(location.hash.slice(1));
          if (t && !jumped) { jumped = Date.now(); t.scrollIntoView({ block: 'center' }); }
          if (t && jumped && Date.now() - jumped < 2500) t.classList.add('order-flash');   // survives a quick re-render
        }
      })
      .catch(function () { updated.textContent = 'Could not refresh – will retry'; });
  }
  document.getElementById('refreshNow').addEventListener('click', load);
  document.addEventListener('prego:order-ready', load);     // an order just turned Complete: update the list right away
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(function () { if (!document.hidden) load(); }, REFRESH_MS);
  load();
})();
