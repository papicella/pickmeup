(function () {
  /* Counter screen: the orders waiting, big enough to read from a metre or two away. One big Ready button per order. */
  var REFRESH_MS = 10000;
  var grid = document.getElementById('ctGrid'), totals = document.getElementById('ctTotals');
  var seen = null, busy = 0, fresh = {};        // seen: order ids already on screen (null until the first load, so nothing flashes at start-up)
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }

  // ---- clock, ordering status, full screen ----
  var clock = document.getElementById('ctClock');
  function tick() { clock.textContent = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); }
  tick(); setInterval(tick, 20000);
  var st = document.getElementById('ctStatus');
  function paintStatus() {
    if (!window.Prego) return;
    var off = Prego.paused || Prego.closed;
    st.hidden = !off; st.textContent = Prego.paused ? 'Ordering paused' : (Prego.closed ? 'Closed' : '');
  }
  document.addEventListener('prego:ordering', paintStatus); paintStatus();
  var fs = document.getElementById('ctFull'), root = document.documentElement;
  if (root.requestFullscreen) {
    fs.hidden = false;
    fs.addEventListener('click', function () { if (document.fullscreenElement) document.exitFullscreen(); else root.requestFullscreen().catch(function () {}); });
    document.addEventListener('fullscreenchange', function () { fs.textContent = document.fullscreenElement ? 'Leave full screen' : 'Full screen'; });
  }

  // ---- how long each order has waited: gold under 5 minutes, orange from 5, red from 10 ----
  function mins(iso) { return Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000)); }
  function paintAge(el) {
    // data-utc is the order's start-by time: when it was placed, or 10 minutes before a booked pickup time
    var m = mins(el.getAttribute('data-utc')), pick = el.getAttribute('data-for');
    var future = !!pick && new Date(el.getAttribute('data-utc')).getTime() > Date.now();
    el.textContent = future ? 'For ' + pick : (m < 1 ? 'Just now' : (m < 60 ? m + ' min' : Math.floor(m / 60) + ' hr ' + (m % 60) + ' min')) + (pick ? ' \u00b7 for ' + pick : '');
    var level = m >= 10 ? 'late' : (m >= 5 ? 'slow' : 'fresh');
    el.className = 'ct-age ' + level;
    if (el.parentNode && el.parentNode.parentNode) el.parentNode.parentNode.setAttribute('data-level', level);
  }
  setInterval(function () { document.querySelectorAll('.ct-age[data-utc]').forEach(paintAge); }, 15000);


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
  setInterval(function () { placeDivider(grid, '.ct-card'); }, 15000);

  // ---- undo bar after tapping Ready ----
  var ubar = h('div', 'undo-bar'); ubar.hidden = true; document.body.appendChild(ubar);
  var ut;
  function undoBar(id) {
    ubar.textContent = '';
    ubar.appendChild(h('span', null, 'Order #' + id + ' marked ready'));
    var b = h('button', null, 'Undo'); b.type = 'button';
    b.addEventListener('click', function () {
      b.disabled = true; busy++;
      post(id, 'new').then(function () { ubar.hidden = true; }).catch(function () { b.disabled = false; })
        .then(function () { busy--; load(); });
    });
    ubar.appendChild(b); ubar.hidden = false;
    clearTimeout(ut); ut = setTimeout(function () { ubar.hidden = true; }, 8000);
  }
  function post(id, status) {
    return fetch('/admin/api/orders/' + id + '/status', { method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: status }) })
      .then(function (r) { if (!r.ok) throw new Error(); });
  }

  function card(o, isNew) {
    var c = h('article', 'ct-card' + (isNew ? ' ct-new' : ''));
    if (o.pickup_at) { c.setAttribute('data-start', Date.parse(o.start_utc)); var bb = bookedBanner(o); c.appendChild(bb); paintBanner(bb); }
    var top = h('div', 'ct-top');
    top.appendChild(h('div', 'ct-no', '#' + o.id));
    top.appendChild(h('div', 'ct-who', (o.customer || '').split(' ')[0]));     // first name only: customers can see this screen
    var age = h('span'); age.setAttribute('data-utc', o.start_utc || o.placed_utc); if (o.pickup_at) age.setAttribute('data-for', o.pickup_at); top.appendChild(age);
    c.appendChild(top); paintAge(age);
    var ul = h('ul', 'ct-items');
    o.items.forEach(function (it) {
      var li = h('li', 'ct-item');
      if (window.PregoIcons) li.appendChild(window.PregoIcons.make(it.name, true, it.food, it.section));
      var txt = h('div', 'ct-txt');
      txt.appendChild(h('div', 'ct-name', it.qty + ' × ' + it.name));
      if (it.options && it.options.length) txt.appendChild(h('div', 'ct-opts', it.options.join(' · ')));
      li.appendChild(txt); ul.appendChild(li);
    });
    c.appendChild(ul);
    if (o.free_drink) c.appendChild(h('div', 'free-badge', '\ud83c\udf81 FREE DRINK: ' + o.items.filter(function (i) { return i.free; }).map(function (i) { return i.name; }).join(', ') + ' (1 cup, no charge)'));
    if (o.comments) { var nt = h('div', 'ct-note'); nt.appendChild(h('strong', null, '⚠ ')); nt.appendChild(document.createTextNode(o.comments)); c.appendChild(nt); }
    var b = h('button', 'ct-ready', '✓ Ready'); b.type = 'button';
    b.addEventListener('click', function () {
      if (c.classList.contains('is-booked-later') && !window.confirm('Order #' + o.id + ' is booked for ' + o.pickup_at + ' and isn\u2019t due to start yet.\n\nMark it ready now?')) return;
      b.disabled = true; b.textContent = 'Saving…'; busy++;
      post(o.id, 'done').then(function () { c.classList.add('ct-gone'); undoBar(o.id); })
        .catch(function () { b.disabled = false; b.textContent = '✓ Ready'; })
        .then(function () { setTimeout(function () { busy--; load(); }, 600); });
    });
    c.appendChild(b);
    return c;
  }

  function render(d) {
    document.getElementById('ctCount').textContent = d.orders.length;
    document.getElementById('ctCountLbl').textContent = d.orders.length === 1 ? 'order waiting' : 'orders waiting';
    document.getElementById('ctDone').textContent = d.counts ? d.counts.done_today : 0;
    document.getElementById('ctUpdated').textContent = 'Updated ' + d.now;
    grid.textContent = '';
    if (!d.orders.length) {
      totals.hidden = true;
      var em = h('div', 'ct-empty');
      if (window.PregoIcons) em.appendChild(window.PregoIcons.make(''));
      em.appendChild(h('div', 'ct-empty-t', 'All caught up'));
      em.appendChild(h('div', null, 'No orders waiting'));
      grid.appendChild(em);
    } else {
      var tot = {}, names = [], later = 0;       // what to make now, added up across the orders that are due (booked orders not yet due are counted separately)
      d.orders.forEach(function (o) {
        if (o.pickup_at && o.start_utc && new Date(o.start_utc).getTime() > Date.now()) { later++; return; }
        o.items.forEach(function (it) { if (!(it.name in tot)) { tot[it.name] = 0; names.push(it.name); } tot[it.name] += it.qty; });
      });
      totals.textContent = ''; totals.appendChild(h('strong', null, 'To make: '));
      totals.appendChild(document.createTextNode((names.length ? names.map(function (n) { return tot[n] + ' × ' + n; }).join(', ') : 'nothing yet')
        + (later ? ' \u00b7 ' + later + ' booked for later' : '')));
      totals.hidden = false;
      d.orders.forEach(function (o) {
        var isNew = seen !== null && !seen[o.id];
        if (isNew) fresh[o.id] = Date.now();
        grid.appendChild(card(o, isNew || (fresh[o.id] && Date.now() - fresh[o.id] < 8000)));
      });
    }
    placeDivider(grid, '.ct-card');
    seen = {}; d.orders.forEach(function (o) { seen[o.id] = 1; });
  }

  function load() {
    if (busy) return;
    fetch('/admin/api/orders?status=new', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
      .then(render)
      .catch(function () { document.getElementById('ctUpdated').textContent = 'Could not refresh – will retry'; });
  }
  document.addEventListener('prego:new-orders', load);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  setInterval(function () { if (!document.hidden) load(); }, REFRESH_MS);
  load();
})();
