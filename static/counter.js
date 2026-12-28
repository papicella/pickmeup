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
    var m = mins(el.getAttribute('data-utc'));
    el.textContent = m < 1 ? 'Just now' : (m < 60 ? m + ' min' : Math.floor(m / 60) + ' hr ' + (m % 60) + ' min');
    var level = m >= 10 ? 'late' : (m >= 5 ? 'slow' : 'fresh');
    el.className = 'ct-age ' + level;
    if (el.parentNode && el.parentNode.parentNode) el.parentNode.parentNode.setAttribute('data-level', level);
  }
  setInterval(function () { document.querySelectorAll('.ct-age[data-utc]').forEach(paintAge); }, 15000);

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
    var top = h('div', 'ct-top');
    top.appendChild(h('div', 'ct-no', '#' + o.id));
    top.appendChild(h('div', 'ct-who', (o.customer || '').split(' ')[0]));     // first name only: customers can see this screen
    var age = h('span'); age.setAttribute('data-utc', o.placed_utc); top.appendChild(age);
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
      var tot = {}, names = [];       // what to make, added up across every waiting order
      d.orders.forEach(function (o) { o.items.forEach(function (it) { if (!(it.name in tot)) { tot[it.name] = 0; names.push(it.name); } tot[it.name] += it.qty; }); });
      totals.textContent = ''; totals.appendChild(h('strong', null, 'To make: '));
      totals.appendChild(document.createTextNode(names.map(function (n) { return tot[n] + ' × ' + n; }).join(', ')));
      totals.hidden = false;
      d.orders.forEach(function (o) {
        var isNew = seen !== null && !seen[o.id];
        if (isNew) fresh[o.id] = Date.now();
        grid.appendChild(card(o, isNew || (fresh[o.id] && Date.now() - fresh[o.id] < 8000)));
      });
    }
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
