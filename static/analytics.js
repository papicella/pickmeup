(function () {
  var NS = 'http://www.w3.org/2000/svg';
  var yearSel = document.getElementById('year'), monthSel = document.getElementById('month');
  var last = null, uid = 0;

  function el(tag, attrs, text) {
    var n = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }
  function html(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function niceMax(v) { if (v <= 4) return 4; var p = Math.pow(10, Math.floor(Math.log10(v))); var m = [1, 2, 5, 10]; for (var i = 0; i < m.length; i++) if (v <= m[i] * p) return m[i] * p; return 10 * p; }
  function plural(n) { return n + (n === 1 ? ' order' : ' orders'); }

  /* opts: { unit: 'month'|'day', trend: bool, tipEl, legendEl } */
  function bars(host, series, opts) {
    opts = opts || {};
    host.textContent = '';
    host.style.position = 'relative';
    var id = 'c' + (++uid);
    var w = Math.max(280, host.clientWidth), h = host.classList.contains('short') ? 190 : 270;
    var m = { l: 34, r: 10, t: 22, b: 28 }, iw = w - m.l - m.r, ih = h - m.t - m.b;
    var real = series.filter(function (s) { return !s.future; });
    var total = real.reduce(function (a, s) { return a + s.count; }, 0);
    var max = niceMax(Math.max.apply(null, series.map(function (s) { return s.count; }).concat([0])));
    var n = series.length, slot = iw / n, bw = Math.max(4, Math.min(46, slot * 0.68));
    var every = slot >= 26 ? 1 : slot >= 14 ? 2 : slot >= 9 ? 3 : 5;
    function cx(i) { return m.l + slot * i + slot / 2; }
    function yv(v) { return m.t + ih - ih * v / max; }

    var svg = el('svg', { viewBox: '0 0 ' + w + ' ' + h, width: w, height: h, role: 'img', 'aria-label': 'Bar chart of orders' });
    var defs = el('defs');
    var cs = getComputedStyle(document.documentElement);        // bar colours come from the shop's theme file
    function tv(name, fallback) { return cs.getPropertyValue(name).trim() || fallback; }
    [['b', tv('--chart-b1', '#a67a56'), tv('--chart-b2', '#7b4f31')], ['n', tv('--chart-n1', '#f4c75f'), tv('--chart-n2', '#dc9a2c')],
     ['h', tv('--chart-h1', '#5a3d2b'), tv('--chart-h2', '#3b2a20')]].forEach(function (g) {
      var lg = el('linearGradient', { id: id + g[0], x1: 0, y1: 0, x2: 0, y2: 1 });
      lg.appendChild(el('stop', { offset: '0%', 'stop-color': g[1] })); lg.appendChild(el('stop', { offset: '100%', 'stop-color': g[2] }));
      defs.appendChild(lg);
    });
    var clip = el('clipPath', { id: id + 'clip' });
    clip.appendChild(el('rect', { x: 0, y: 0, width: w, height: m.t + ih }));
    defs.appendChild(clip); svg.appendChild(defs);

    for (var t = 0; t <= 4; t++) {
      var y = m.t + ih - ih * t / 4;
      svg.appendChild(el('line', { x1: m.l, x2: w - m.r, y1: y, y2: y, class: t === 0 ? 'grid base' : 'grid' }));
      svg.appendChild(el('text', { x: m.l - 7, y: y + 4, class: 'axis', 'text-anchor': 'end' }, String(Math.round(max * t / 4 * 10) / 10)));
    }

    var bubble = html('div', 'bubble'); bubble.hidden = true; host.appendChild(bubble);
    function showBubble(s, i, topY) {
      bubble.textContent = '';
      bubble.appendChild(html('div', 'b-date', s.tip));
      bubble.appendChild(html('div', 'b-num', s.future ? 'Not yet' : plural(s.count)));
      bubble.hidden = false;
      var bx = Math.max(bubble.offsetWidth / 2 + 2, Math.min(w - bubble.offsetWidth / 2 - 2, cx(i)));
      bubble.style.left = bx + 'px';
      bubble.style.top = Math.max(0, topY - bubble.offsetHeight - 8) + 'px';
    }

    var barsG = el('g', { 'clip-path': 'url(#' + id + 'clip)' });
    series.forEach(function (s, i) {
      var g = el('g', { class: 'bar' + (s.current ? ' now' : '') + (s.future ? ' future' : ''), tabindex: 0 });
      g.appendChild(el('rect', { x: m.l + slot * i, y: m.t, width: slot, height: ih, class: 'hit' }));
      var topY = yv(s.count);
      if (s.future) {
        g.appendChild(el('rect', { x: cx(i) - bw / 2, y: m.t + ih - 3, width: bw, height: 3, rx: 1.5, class: 'ghost' }));
      } else if (s.count) {
        var bh = Math.max(4, ih * s.count / max), by = m.t + ih - bh;
        topY = by;
        var r = el('rect', { x: cx(i) - bw / 2, y: by, width: bw, height: bh + 6, rx: Math.min(6, bw / 2), fill: 'url(#' + id + (s.current ? 'n' : 'b') + ')', class: 'fill' });
        r.style.animationDelay = Math.min(i * 18, 400) + 'ms';
        r.dataset.hover = 'url(#' + id + 'h)'; r.dataset.base = 'url(#' + id + (s.current ? 'n' : 'b') + ')';
        g.appendChild(r);
      } else {
        g.appendChild(el('rect', { x: cx(i) - bw / 2, y: m.t + ih - 3, width: bw, height: 3, rx: 1.5, class: 'zero' }));
      }
      var show = function () {
        svg.querySelectorAll('.bar.sel').forEach(function (b) { b.classList.remove('sel'); });
        g.classList.add('sel'); showBubble(s, i, topY);
        if (opts.tipEl) opts.tipEl.textContent = s.tip + ': ' + (s.future ? 'not yet' : plural(s.count));
      };
      g.addEventListener('mouseenter', show); g.addEventListener('click', show); g.addEventListener('focus', show);
      barsG.appendChild(g);
    });
    svg.appendChild(barsG);

    // value labels on bars wide enough to hold them
    series.forEach(function (s, i) {
      if (!s.future && s.count && bw >= 17) svg.appendChild(el('text', { x: cx(i), y: yv(s.count) - 5, class: 'val', 'text-anchor': 'middle' }, String(s.count)));
      if (i % every === 0) svg.appendChild(el('text', { x: cx(i), y: h - 8, class: 'axis' + (s.future ? ' dim' : ''), 'text-anchor': 'middle' }, s.label));
    });

    // average line
    if (!opts.noAvg && total > 0 && real.length > 1) {
      var avg = total / real.length, ay = yv(avg);
      svg.appendChild(el('line', { x1: m.l, x2: w - m.r, y1: ay, y2: ay, class: 'avgline' }));
      var tag = 'avg ' + (Math.round(avg * 10) / 10);
      svg.appendChild(el('text', { x: w - m.r - 2, y: ay - 4, class: 'avgtxt', 'text-anchor': 'end' }, tag));
    }

    // 7-day moving average trend (daily chart only)
    if (opts.trend && real.length >= 7) {
      var pts = real.map(function (s, i) {
        var a = Math.max(0, i - 6), sum = 0; for (var k = a; k <= i; k++) sum += real[k].count;
        return [cx(i), yv(sum / (i - a + 1))];
      });
      var d = pts.map(function (p, i) { return (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' ');
      svg.appendChild(el('path', { d: d, class: 'trend' }));
    }

    if (total === 0) {
      svg.appendChild(el('text', { x: w / 2, y: m.t + ih / 2, class: 'empty', 'text-anchor': 'middle' }, 'No completed orders in this period yet'));
    }
    host.appendChild(svg);
    svg.addEventListener('mouseleave', function () { bubble.hidden = true; svg.querySelectorAll('.bar.sel').forEach(function (b) { b.classList.remove('sel'); }); });
    document.addEventListener('click', function (e) { if (!host.contains(e.target)) bubble.hidden = true; });

    if (opts.legendEl) {
      var lg = opts.legendEl; lg.textContent = '';
      function item(cls, text) { var s = html('span', 'lg'); s.appendChild(html('i', cls)); s.appendChild(document.createTextNode(text)); lg.appendChild(s); }
      item('sw bar', 'Orders');
      item('sw now', opts.unit === 'day' ? 'Today' : 'This month');
      item('sw avg', 'Average');
      if (opts.trend) item('sw trend', '7-day trend');
    }
  }

  // One "most popular" list: drinks (counted in cups) or food (counted in items).
  function popular(o) {
    var host = document.getElementById(o.host); host.textContent = '';
    document.getElementById(o.titleEl).textContent = o.title;
    if (!o.list.length) { host.appendChild(html('div', 'muted', o.empty)); return; }
    var top = o.list[0].count;
    o.list.forEach(function (p, i) {
      var row = html('div', 'pop-row' + (i === 0 ? ' first' : ''));
      row.appendChild(html('div', 'pop-rank', String(i + 1)));
      var mid = html('div', 'pop-mid');
      var head = html('div', 'pop-head');
      head.appendChild(html('span', 'pop-name', p.name));
      head.appendChild(html('span', 'pop-count', p.count + (p.count === 1 ? o.one : o.many) + ' \u00b7 ' + p.pct + '%'));
      var track = html('div', 'pop-track'), fill = html('div', 'pop-fill');
      fill.style.width = Math.max(3, Math.round(p.count / top * 100)) + '%';
      fill.style.animationDelay = (i * 50) + 'ms';
      track.appendChild(fill); mid.appendChild(head); mid.appendChild(track); row.appendChild(mid);
      host.appendChild(row);
    });
    host.appendChild(html('div', 'muted pop-foot', 'Top ' + o.list.length + ' of ' + o.kinds + ' ' + o.kindWord + ' \u00b7 ' + o.total + o.many + ' in total'));
  }

  function tile(label, value, sub, subCls) {
    var d = html('div', 'tile');
    d.appendChild(html('div', 'tile-num', value)); d.appendChild(html('div', 'tile-lbl', label));
    if (sub) d.appendChild(html('div', 'tile-sub' + (subCls ? ' ' + subCls : ''), sub));
    return d;
  }
  function delta(t) {
    if (!t.prev && !t.orders) return [null, ''];
    if (!t.prev) return ['New – none ' + t.prev_label, 'up'];
    var pct = Math.round((t.orders - t.prev) / t.prev * 100);
    if (pct === 0) return ['▬ No change vs ' + t.prev_label + ' (' + t.prev + ')', 'flat'];
    return [(pct > 0 ? '▲ ' : '▼ ') + Math.abs(pct) + '% vs ' + t.prev_label + ' (' + t.prev + ')', pct > 0 ? 'up' : 'down'];
  }

  function render(d) {
    last = d;
    yearSel.textContent = '';
    d.years.forEach(function (y) { var o = new Option(y, y); o.selected = y === d.year; yearSel.appendChild(o); });
    monthSel.textContent = '';
    monthSel.appendChild(Object.assign(new Option('All months', 0), { selected: d.month === 0 }));
    d.month_names.forEach(function (n, i) { monthSel.appendChild(Object.assign(new Option(n, i + 1), { selected: d.month === i + 1 })); });

    var t = d.totals, tiles = document.getElementById('tiles'); tiles.textContent = '';
    var scope = d.month === 0 ? String(d.year) : d.month_names[d.month - 1] + ' ' + d.year;
    var dl = delta(t);
    tiles.appendChild(tile(d.mine ? 'Your orders' : 'Orders', t.orders, scope));
    tiles.appendChild(tile(d.mine ? 'Your drinks' : 'Drinks', t.drinks, scope));
    tiles.appendChild(tile('Average per day', t.avg_per_day, 'orders'));
    tiles.appendChild(tile('Busiest ' + (d.month === 0 ? 'month' : 'day'), t.busiest ? t.busiest_count : '–', t.busiest ? t.busiest.replace(' ' + d.year, '') : 'no orders yet'));
    if (dl[0]) { var tr = html('div', 'trend-row ' + dl[1], dl[0]); tiles.appendChild(tr); }

    document.getElementById('scopeNote').textContent = d.mine ? 'Showing your own completed orders.' : 'Showing every customer\u2019s completed orders.';
    document.getElementById('yearTitle').textContent = d.mine ? 'Your orders per year' : 'Orders per year';
    document.getElementById('dailyTitle').textContent = d.daily.title;
    document.getElementById('monthlyTitle').textContent = d.monthly.title;
    bars(document.getElementById('dailyChart'), d.daily.series, { unit: 'day', trend: true, tipEl: document.getElementById('dailyTip'), legendEl: document.getElementById('dailyLegend') });
    bars(document.getElementById('monthlyChart'), d.monthly.series, { unit: 'month', tipEl: document.getElementById('monthlyTip'), legendEl: document.getElementById('monthlyLegend') });
    popular({ host: 'popular', titleEl: 'popTitle', title: (d.mine ? 'Your most popular drinks' : 'Most popular drinks') + ' \u2013 ' + scope,
              list: d.popular, kinds: d.popular_kinds, total: d.popular_total, kindWord: 'drinks', one: ' cup', many: ' cups',
              empty: 'No completed orders in this period yet.' });
    popular({ host: 'popularFood', titleEl: 'popFoodTitle', title: (d.mine ? 'Your most popular food' : 'Most popular food') + ' \u2013 ' + scope,
              list: d.popular_food, kinds: d.popular_food_kinds, total: d.popular_food_total, kindWord: 'food items', one: ' item', many: ' items',
              empty: 'No food orders' });
    bars(document.getElementById('yearChart'), d.by_year, { unit: 'year', noAvg: true });
    document.getElementById('updated').textContent = 'Updated ' + d.updated + ' · completed orders only · times are Melbourne time';
  }

  function load() {
    fetch('/api/analytics?year=' + (yearSel.value || '') + '&month=' + (monthSel.value || 0), { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(); return r.json(); }).then(render)
      .catch(function () { document.getElementById('updated').textContent = 'Could not load analytics – will retry'; });
  }
  yearSel.addEventListener('change', load); monthSel.addEventListener('change', load);
  var rt; window.addEventListener('resize', function () { clearTimeout(rt); rt = setTimeout(function () { if (last) render(last); }, 200); });
  // no checking while the page is hidden or the phone is locked; it refreshes as soon as the page is shown again
  setInterval(function () { if (!document.hidden) load(); }, 60000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
  load();
})();
