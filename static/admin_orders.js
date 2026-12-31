(function () {
  var REFRESH_MS = 20000;
  var tab = 'new', busy = 0, page = 1, q = '';   // page only matters on the Completed tab (1 = newest)
  var list = document.getElementById('orders'), updated = document.getElementById('updated');
  var pagers = [].slice.call(document.querySelectorAll('.pager'));   // one above the list, one below - always the same
  var toast = document.createElement('div'); toast.className = 'toast'; toast.hidden = true; document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 2000); }

  // After "Mark as done": a few seconds to undo a mis-tap
  var ubar = document.createElement('div'); ubar.className = 'undo-bar'; ubar.hidden = true; document.body.appendChild(ubar);
  var ut;
  function undoBar(id) {
    ubar.textContent = '';
    var msg = document.createElement('span'); msg.textContent = 'Order #' + id + ' marked done';
    var b = document.createElement('button'); b.type = 'button'; b.textContent = 'Undo';
    b.addEventListener('click', function () {
      b.disabled = true; busy++;
      fetch('/admin/api/orders/' + id + '/status', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: 'new' }) })
        .then(function (r) { if (!r.ok) throw new Error(); ubar.hidden = true; flash('Order #' + id + ' moved back to Pending'); })
        .catch(function () { b.disabled = false; flash('Could not undo \u2013 try again'); })
        .then(function () { busy--; load(); });
    });
    ubar.appendChild(msg); ubar.appendChild(b); ubar.hidden = false;
    clearTimeout(ut); ut = setTimeout(function () { ubar.hidden = true; }, 8000);
  }

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  // How long a pending order has been waiting: calm under 5 minutes, amber from 5, red from 10
  function waitMins(iso) { return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000)); }
  function paintAge(el) {
    // data-utc is the order's start-by time: when it was placed, or 10 minutes before a booked pickup time
    var m = waitMins(el.getAttribute('data-utc')), pick = el.getAttribute('data-for');
    var future = !!pick && new Date(el.getAttribute('data-utc')).getTime() > Date.now();
    el.textContent = future ? 'For ' + pick : (m < 1 ? 'Just now' : 'Waiting ' + (m < 60 ? m + ' min' : Math.floor(m / 60) + ' hr ' + (m % 60) + ' min')) + (pick ? ' \u00b7 for ' + pick : '');
    el.className = 'order-age ' + (m >= 10 ? 'late' : (m >= 5 ? 'slow' : 'fresh'));
  }
  setInterval(function () { document.querySelectorAll('.order-age[data-utc]').forEach(paintAge); }, 15000);   // keeps counting between refreshes


  // A booked order says so loudly: blue "don't make yet" until its start-by time, then gold "start now".
  function paintBanner(el) {
    var later = new Date(el.getAttribute('data-utc')).getTime() > Date.now(), pick = el.getAttribute('data-for'), start = el.getAttribute('data-start');
    el.className = 'booked-banner ' + (later ? 'later' : 'now'); el.textContent = '';
    el.appendChild(h('strong', null, later ? '\u23F0 BOOKED FOR ' + pick : 'START NOW \u00b7 booked for ' + pick));
    el.appendChild(h('span', null, later ? 'Don\u2019t make it yet. Start at ' + start + '.' : 'Make it so it is ready by ' + pick + '.'));
    var card = el.parentNode; if (card) card.classList.toggle('is-booked-later', later);
  }
  function bookedBanner(o) {
    var b = h('div', 'booked-banner'); b.setAttribute('data-utc', o.start_utc); b.setAttribute('data-for', o.pickup_at); b.setAttribute('data-start', o.start_at || '');
    return b;
  }
  setInterval(function () { document.querySelectorAll('.booked-banner[data-utc]').forEach(paintBanner); }, 15000);


  // A dividing line: orders to make now above it, booked orders that aren't due yet below it. The server already lists orders by
  // start-by time, so the line just sits above the first order that isn't due; it moves down (those orders "move up") as each one comes due.
  function placeDivider(box, cardSel) {
    var first = null;
    [].slice.call(box.querySelectorAll(cardSel)).some(function (c) {
      if (Number(c.getAttribute('data-start')) > Date.now()) { first = c; return true; } return false;
    });
    var div = box.querySelector('.later-divider');
    if (!first) { if (div) div.parentNode.removeChild(div); return; }
    if (!div) {
      div = h('div', 'later-divider');
      div.appendChild(h('strong', null, '\u23F0 BOOKED FOR LATER'));
      div.appendChild(h('span', null, 'Don\u2019t make these yet. Each one moves up above this line when it\u2019s time to start.'));
    }
    if (div.nextElementSibling !== first) box.insertBefore(div, first);
  }
  setInterval(function () { if (tab === 'new') placeDivider(list, '.order'); }, 15000);

  function renderPager(d) {
    var hide = tab !== 'done' || d.pages <= 1;
    var first = (d.page - 1) * d.per_page + 1, last = Math.min(d.page * d.per_page, d.total);
    pagers.forEach(function (p) {
      p.hidden = hide;
      if (hide) return;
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

  var searchRow = document.getElementById('searchRow'), searchIn = document.getElementById('doneSearch'), searchInfo = document.getElementById('searchInfo');
  var searchTimer = null;
  searchIn.addEventListener('input', function () {      // wait for a pause in typing, then search from page 1
    clearTimeout(searchTimer);
    searchTimer = setTimeout(function () { q = searchIn.value.replace(/\s+/g, ' ').trim(); page = 1; load(); }, 400);
  });

  function render(data) {
    searchRow.hidden = tab !== 'done';
    searchInfo.textContent = (tab === 'done' && data.q && data.total) ? data.total + (data.total === 1 ? ' order' : ' orders') + ' for \u201c' + data.q + '\u201d, newest first' : '';
    document.getElementById('cntNew').textContent = data.counts.pending;
    document.getElementById('cntDone').textContent = data.counts.done_today;
    if (data.today) {
      document.getElementById('tdOrders').textContent = data.today.orders;
      document.getElementById('tdDrinks').textContent = data.today.drinks;
      document.getElementById('tdNew').textContent = data.today.new_customers;
    }
    page = data.page;      // the server keeps this inside the real range
    renderPager(data);
    updated.textContent = 'Updated ' + data.now + ' · refreshes automatically';
    list.textContent = '';
    if (!data.orders.length) {
      var em = h('div', 'card empty-msg');
      if (window.PregoIcons) em.appendChild(h('div', 'empty-ico')), em.firstChild.appendChild(window.PregoIcons.make(''));
      em.appendChild(h('div', null, tab === 'new' ? 'All caught up – no pending orders.' : (data.q ? 'No completed orders match \u201c' + data.q + '\u201d.' : 'No completed orders yet.')));
      list.appendChild(em);
      return;
    }
    if (tab === 'new') {      // what to make, added up across every pending order
      var tot = {}, names = [];
      data.orders.forEach(function (o) { o.items.forEach(function (it) { if (!(it.name in tot)) { tot[it.name] = 0; names.push(it.name); } tot[it.name] += it.qty; }); });
      var tb = h('div', 'totals-bar'); tb.appendChild(h('strong', null, 'To make: '));
      tb.appendChild(document.createTextNode(names.map(function (n) { return tot[n] + ' \u00d7 ' + n; }).join(', ')));
      list.appendChild(tb);
    }
    var group = null;
    data.orders.forEach(function (o) {
      var g = o.today ? 'Today' : 'Earlier';
      if (g !== group) { group = g; list.appendChild(h('h2', 'group-head', g)); }
      list.appendChild(orderCard(o));
    });
    if (tab === 'new') placeDivider(list, '.order');
  }

  function orderCard(o) {
    var done = tab === 'done';
    var card = h('article', 'order ' + (done ? 'is-done' : 'is-pending'));
    if (!done && o.pickup_at) { card.setAttribute('data-start', Date.parse(o.start_utc)); var bb = bookedBanner(o); card.appendChild(bb); paintBanner(bb); }
    else if (done && o.pickup_at) card.appendChild(h('div', 'muted', 'Was booked for ' + o.pickup_at));
    var top = h('div', 'order-top');
    top.appendChild(h('div', 'order-who', o.customer));
    var right = h('div', 'order-right');
    if (!done) { var age = h('span'); age.setAttribute('data-utc', o.start_utc || o.placed_utc); if (o.pickup_at) age.setAttribute('data-for', o.pickup_at); paintAge(age); right.appendChild(age); }
    right.appendChild(h('div', 'order-no', '#' + o.id));
    top.appendChild(right);
    card.appendChild(top);
    var meta = h('div', 'order-meta');
    if (/\d/.test(o.mobile)) { var tel = h('a', null, o.mobile); tel.href = 'tel:' + o.mobile.replace(/[^+\d]/g, ''); meta.appendChild(tel); }
    else { meta.appendChild(h('strong', null, o.mobile)); }
    meta.appendChild(h('span', null, ' · Placed ' + o.placed_at));
    card.appendChild(meta);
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
    card.appendChild(ul);
    if (o.free_drink) card.appendChild(h('div', 'free-badge', '\ud83c\udf81 FREE DRINK: ' + o.items.filter(function (i) { return i.free; }).map(function (i) { return i.name; }).join(', ') + ' (1 cup, no charge)'));
    if (o.total) card.appendChild(h('div', 'order-total', 'Total ' + o.total + ' \u00b7 pay at pick up'));
    if (o.comments) { var nt = h('div', 'order-note'); nt.appendChild(h('strong', null, '\u26A0 Note: ')); nt.appendChild(document.createTextNode(o.comments)); card.appendChild(nt); }

    function setStatus(target, control) {
      control.disabled = true; busy++;
      var was = control.textContent; if (control.classList.contains('btn-done-big')) control.textContent = 'Saving\u2026';
      fetch('/admin/api/orders/' + o.id + '/status', {
        method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: target })
      }).then(function (r) {
        if (!r.ok) throw new Error();
        card.classList.toggle('is-done', target === 'done'); card.classList.toggle('is-pending', target !== 'done');
        if (target === 'done') undoBar(o.id); else flash('Order #' + o.id + ' moved back to Pending');
        setTimeout(function () { busy--; load(); }, 700);
      }).catch(function () { busy--; control.disabled = false; control.textContent = was; if (control.type === 'checkbox') control.checked = !control.checked; flash('Could not update \u2013 try again'); });
    }
    if (!done) {      // pending: one big, easy-to-hit button
      var big = h('button', 'btn btn-done-big', '\u2713 Mark as done'); big.type = 'button';
      big.addEventListener('click', function () {
        if (card.classList.contains('is-booked-later') && !window.confirm('Order #' + o.id + ' is booked for ' + o.pickup_at + ' and isn\u2019t due to start yet.\n\nMark it done now?')) return;
        setStatus('done', big);
      });
      card.appendChild(big);
      return card;
    }
    var row = h('div', 'done-row');       // completed: say when, and offer a clear way back to Pending
    row.appendChild(h('span', 'done-label', 'Done at ' + o.completed_at + (o.completed_by ? ' by ' + o.completed_by : '')));
    if (o.today) {      // only today's orders can go back to Pending
      var back = h('button', 'btn btn-small btn-ghost', '\u21A9 Move back to pending'); back.type = 'button';
      back.addEventListener('click', function () { setStatus('new', back); });
      row.appendChild(back);
    }
    card.appendChild(row);
    return card;
  }

  function load() {
    if (busy) return;
    fetch('/admin/api/orders?status=' + tab + (tab === 'done' ? '&page=' + page + '&q=' + encodeURIComponent(q) : ''), { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(render)
      .catch(function () { updated.textContent = 'Could not refresh – will retry'; });
  }

  document.getElementById('tabs').addEventListener('click', function (e) {
    var b = e.target.closest('.crumb'); if (!b) return;
    tab = b.getAttribute('data-tab'); page = 1; q = ''; searchIn.value = ''; searchRow.hidden = tab !== 'done';
    document.querySelectorAll('.crumb').forEach(function (x) { x.classList.toggle('current', x === b); });
    load();
  });
  document.getElementById('refreshNow').addEventListener('click', load);
  document.addEventListener('prego:new-orders', function () { if (tab === 'new') load(); else load(); });
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(function () { if (!document.hidden) load(); }, REFRESH_MS);   // nothing while hidden / locked (push covers that)
  load();
})();
