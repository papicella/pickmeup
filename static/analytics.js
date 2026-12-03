(function () {
  var NS = 'http://www.w3.org/2000/svg';
  var yearSel = document.getElementById('year'), monthSel = document.getElementById('month');
  var last = null;

  function el(tag, attrs, text) {
    var n = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function niceMax(v) { if (v <= 4) return 4; var p = Math.pow(10, Math.floor(Math.log10(v))); var m = [1, 2, 5, 10]; for (var i = 0; i < m.length; i++) if (v <= m[i] * p) return m[i] * p; return 10 * p; }

  function bars(host, series, tipEl) {
    host.textContent = '';
    var w = Math.max(280, host.clientWidth), h = host.classList.contains('short') ? 180 : 260;
    var m = { l: 34, r: 8, t: 18, b: 28 }, iw = w - m.l - m.r, ih = h - m.t - m.b;
    var max = niceMax(Math.max.apply(null, series.map(function (s) { return s.count; }).concat([0])));
    var svg = el('svg', { viewBox: '0 0 ' + w + ' ' + h, width: w, height: h, role: 'img', 'aria-label': 'Bar chart of orders' });
    for (var t = 0; t <= 4; t++) {
      var v = max * t / 4, y = m.t + ih - ih * t / 4;
      svg.appendChild(el('line', { x1: m.l, x2: w - m.r, y1: y, y2: y, class: 'grid' }));
      svg.appendChild(el('text', { x: m.l - 6, y: y + 4, class: 'axis', 'text-anchor': 'end' }, String(Math.round(v * 10) / 10)));
    }
    var n = series.length, slot = iw / n, bw = Math.max(3, Math.min(48, slot * 0.7));
    var every = slot >= 26 ? 1 : slot >= 14 ? 2 : slot >= 9 ? 3 : 5;
    series.forEach(function (s, i) {
      var x = m.l + slot * i + (slot - bw) / 2, bh = s.count ? Math.max(3, ih * s.count / max) : 0, y = m.t + ih - bh;
      var g = el('g', { class: 'bar' + (s.current ? ' now' : ''), tabindex: 0 });
      g.appendChild(el('rect', { x: m.l + slot * i, y: m.t, width: slot, height: ih, class: 'hit' }));
      if (bh) g.appendChild(el('rect', { x: x, y: y, width: bw, height: bh, rx: 3, class: 'fill' }));
      g.appendChild(el('title', {}, s.tip + ': ' + s.count + (s.count === 1 ? ' order' : ' orders')));
      if (s.count && bw >= 16) svg.appendChild(el('text', { x: x + bw / 2, y: y - 4, class: 'val', 'text-anchor': 'middle' }, String(s.count)));
      var show = function () {
        svg.querySelectorAll('.bar.sel').forEach(function (b) { b.classList.remove('sel'); });
        g.classList.add('sel');
        if (tipEl) tipEl.textContent = s.tip + ': ' + s.count + (s.count === 1 ? ' order' : ' orders');
      };
      g.addEventListener('click', show); g.addEventListener('mouseenter', show); g.addEventListener('focus', show);
      svg.appendChild(g);
      if (i % every === 0) svg.appendChild(el('text', { x: x + bw / 2, y: h - 8, class: 'axis', 'text-anchor': 'middle' }, s.label));
    });
    host.appendChild(svg);
  }

  function tile(label, value, sub) {
    var d = document.createElement('div'); d.className = 'tile';
    var a = document.createElement('div'); a.className = 'tile-num'; a.textContent = value;
    var b = document.createElement('div'); b.className = 'tile-lbl'; b.textContent = label;
    d.appendChild(a); d.appendChild(b);
    if (sub) { var c = document.createElement('div'); c.className = 'tile-sub'; c.textContent = sub; d.appendChild(c); }
    return d;
  }

  function render(d) {
    last = d;
    // dropdowns (rebuilt each time so a new year appears automatically)
    yearSel.textContent = '';
    d.years.forEach(function (y) { var o = new Option(y, y); o.selected = y === d.year; yearSel.appendChild(o); });
    monthSel.textContent = '';
    monthSel.appendChild(Object.assign(new Option('All months', 0), { selected: d.month === 0 }));
    d.month_names.forEach(function (n, i) { monthSel.appendChild(Object.assign(new Option(n, i + 1), { selected: d.month === i + 1 })); });

    var t = d.totals, tiles = document.getElementById('tiles'); tiles.textContent = '';
    var scope = d.month === 0 ? String(d.year) : d.month_names[d.month - 1] + ' ' + d.year;
    tiles.appendChild(tile('Orders', t.orders, scope));
    tiles.appendChild(tile('Drinks', t.drinks, scope));
    tiles.appendChild(tile('Average per day', t.avg_per_day, 'orders'));
    tiles.appendChild(tile('Busiest ' + (d.month === 0 ? 'month' : 'day'), t.busiest ? t.busiest_count : '–', t.busiest ? t.busiest.replace(' ' + d.year, '') : 'no orders yet'));

    document.getElementById('chartTitle').textContent = d.title;
    document.getElementById('tip').textContent = 'Tap a bar to see the exact number.';
    bars(document.getElementById('chart'), d.series, document.getElementById('tip'));
    bars(document.getElementById('yearChart'), d.by_year, null);
    document.getElementById('updated').textContent = 'Updated ' + d.updated + ' · completed orders only · times are Melbourne time';
  }

  function load() {
    fetch('/admin/api/analytics?year=' + (yearSel.value || '') + '&month=' + (monthSel.value || 0), { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(render)
      .catch(function () { document.getElementById('updated').textContent = 'Could not load analytics – will retry'; });
  }
  yearSel.addEventListener('change', load); monthSel.addEventListener('change', load);
  var rt; window.addEventListener('resize', function () { clearTimeout(rt); rt = setTimeout(function () { if (last) render(last); }, 200); });
  setInterval(load, 60000);
  load();
})();
