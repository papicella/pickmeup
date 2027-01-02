(function () {
  /* Home page: "your order is being made / ready" card, and "Your last order - Order again" for people without a usual. */
  var statusEl = document.getElementById('homeStatus'), lastEl = document.getElementById('lastOrder');
  if (!statusEl || !lastEl) return;
  var hasUsual = lastEl.hasAttribute('data-has-usual'), timer = null;
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  var toast = h('div', 'toast'); toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 3000); }
  function drinks(items) {       // a row per drink: small icon + "2 x Latte"
    var box = h('div', 'hs-items');
    items.forEach(function (it) {
      var row = h('div', 'hs-item');
      if (window.PregoIcons) row.appendChild(window.PregoIcons.make(it.name, true, it.food, it.section));
      var txt = h('div', 'hs-txt');
      txt.appendChild(h('span', null, (it.qty > 1 ? it.qty + ' \u00d7 ' : '') + it.name));
      if (it.options && it.options.length) txt.appendChild(h('div', 'hs-opts', it.options.join(' \u00b7 ')));   // size, milk, extras
      row.appendChild(txt);
      box.appendChild(row);
    });
    return box;
  }

  function openOrder(c, id) {      // the whole card is a link to that order in My Orders (buttons inside keep their own job)
    c.classList.add('hs-link'); c.tabIndex = 0; c.setAttribute('role', 'link'); c.setAttribute('aria-label', 'Open order #' + id);
    function go() { window.location.href = '/orders#order-' + id; }
    c.addEventListener('click', function (e) { if (!e.target.closest('button, a')) go(); });
    c.addEventListener('keydown', function (e) { if ((e.key === 'Enter' || e.key === ' ') && e.target === c) { e.preventDefault(); go(); } });
  }
  var pulsed = {};      // pulse a Ready card only the first time it appears, not on every refresh
  function paintStatus(d) {
    statusEl.textContent = '';
    d.ready.forEach(function (o) {
      var c = h('div', 'hs-card hs-ready' + (pulsed[o.id] ? '' : ' hs-pulse')); pulsed[o.id] = 1;
      c.appendChild(h('div', 'hs-bignum', '#' + o.id));
      c.appendChild(h('strong', null, '\u2713 Your order is ready to collect'));
      c.appendChild(drinks(o.items)); if (o.total) c.appendChild(h('div', 'order-total', 'Total ' + o.total));
      c.appendChild(h('div', 'muted', 'Ready at ' + o.completed_at + '. Please collect it from the counter.'));
      var b = h('button', 'btn btn-small', 'Got it'); b.type = 'button';
      b.addEventListener('click', function () {
        b.disabled = true;
        fetch('/api/my-updates/seen', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ids: [o.id] }) })
          .then(load).catch(function () { b.disabled = false; });
      });
      c.appendChild(b); openOrder(c, o.id); statusEl.appendChild(c);
    });
    d.pending.forEach(function (o) {
      var c = h('div', 'hs-card hs-making');
      c.appendChild(h('strong', null, 'Order #' + o.id + (o.pickup_at ? ' is booked' : ' is being made')));
      c.appendChild(drinks(o.items)); if (o.total) c.appendChild(h('div', 'order-total', 'Total ' + o.total));
      if (o.pickup_at) c.appendChild(h('div', 'muted', 'Booked for ' + o.pickup_at + '. We\u2019ll start it just before.')); else
      c.appendChild(h('div', 'muted', (o.ahead === 0 ? 'You\u2019re next up!' : 'There ' + (o.ahead === 1 ? 'is 1 order' : 'are ' + o.ahead + ' orders') + ' ahead of yours.')
        + (d.estimate_min ? ' Usually ready in about ' + d.estimate_min + (d.estimate_min === 1 ? ' minute.' : ' minutes.') : '')));
      openOrder(c, o.id); statusEl.appendChild(c);
    });
  }

  function paintLast(d) {
    lastEl.textContent = '';
    // someone with a usual already has a one-tap button, and nobody needs "again" while an order is on its way
    if (hasUsual || !d.last || !d.last.can_reorder || d.pending.length) return;
    var c = h('div', 'hs-card hs-last');
    c.appendChild(h('div', 'hs-head', 'Your last order \u2013 ' + d.last.when));
    c.appendChild(drinks(d.last.items)); if (d.last.total) c.appendChild(h('div', 'order-total', 'Total ' + d.last.total));
    var b = h('button', 'btn needs-ordering', 'Order again'); b.type = 'button';
    b.addEventListener('click', function () {
      if (Prego.blocked) { Prego.say(Prego.message); return; }
      b.disabled = true; b.textContent = 'Sending\u2026';
      fetch('/api/orders/' + d.last.id + '/reorder', { method: 'POST', credentials: 'same-origin' })
        .then(function (r) { return r.json().then(function (x) { return { ok: r.ok, d: x }; }); })
        .then(function (res) {
          b.disabled = false; b.textContent = 'Order again';
          if (Prego.handle(res)) return;
          if (!res.ok) { flash(res.d.error || 'Could not place order'); return; }
          flash('Order #' + res.d.order_id + ' sent!');
          document.dispatchEvent(new CustomEvent('prego:order-placed'));
        })
        .catch(function () { b.disabled = false; b.textContent = 'Order again'; flash('No connection. Check your internet and try again.'); });
    });
    var ch = h('button', 'btn btn-ghost needs-ordering', 'Change and order'); ch.type = 'button';
    ch.addEventListener('click', function () { if (Prego.blocked) { Prego.say(Prego.message); return; } window.PregoChangeOrder(d.last.id, ch); });
    c.appendChild(b); c.appendChild(ch); openOrder(c, d.last.id); lastEl.appendChild(c);
  }

  function load() {
    return fetch('/api/home-status', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(function (d) {
        paintStatus(d); paintLast(d);
        clearTimeout(timer);
        if (d.pending.length || d.ready.length) timer = setTimeout(function () { if (!document.hidden) load(); else schedule(); }, 20000);   // only keep checking while something is on its way
      }).catch(function () {});
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(load, 20000); }
  document.addEventListener('prego:order-placed', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  load();
})();
