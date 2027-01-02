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

  // ---- busiest hours: the same bar chart, trimmed to the hours the shop actually trades ----
  function hourRange(list) {
    var f = -1, l = -1;
    list.forEach(function (s, i) { if (s.count) { if (f < 0) f = i; l = i; } });
    if (f < 0) return [6, 17];
    var lo = Math.max(0, f - 1), hi = Math.min(23, l + 1);
    while (hi - lo < 7) { if (lo > 0) lo--; else if (hi < 23) hi++; else break; }
    return [lo, hi];
  }
  function hourShort(h) { return (h % 12 || 12) + (h < 12 ? 'a' : 'p'); }
  function hours(d) {
    var r = hourRange(d.by_hour), series = d.by_hour.slice(r[0], r[1] + 1);
    bars(document.getElementById('hourChart'), series, { unit: 'hour', noAvg: true, tipEl: document.getElementById('hourTip') });
    document.getElementById('hourTitle').textContent = d.mine ? 'When you order' : 'Busiest hours';
    var peak = d.by_hour.filter(function (s) { return s.current; })[0], sub = document.getElementById('hourSub');
    sub.textContent = !peak ? 'Orders by the hour they were placed.'
      : (d.mine ? 'You order most between ' + peak.tip + ' (' + plural(peak.count) + ').' : 'Your rush is ' + peak.tip + ' (' + plural(peak.count) + ').');
  }

  // ---- busiest days and hours: a grid, darker = busier (staff only; the server sends it to nobody else) ----
  function heat(d) {
    var card = document.getElementById('heatCard'); card.hidden = !d.heat;
    if (!d.heat) return;
    var host = document.getElementById('heat'), tip = document.getElementById('heatTip'), hd = d.heat;
    host.textContent = '';
    if (!hd.max) { host.style.gridTemplateColumns = 'none'; host.appendChild(html('div', 'muted', 'No completed orders in this period yet.')); return; }
    var r = hourRange(d.by_hour), lo = r[0], hi = r[1], n = hi - lo + 1;
    host.style.gridTemplateColumns = '34px repeat(' + n + ', minmax(16px, 1fr))';
    var best = { v: 0, di: 0, c: 0 };
    hd.rows.forEach(function (row, di) { row.forEach(function (v, c) { if (v > best.v) best = { v: v, di: di, c: c }; }); });
    host.setAttribute('role', 'img');
    host.setAttribute('aria-label', 'Grid of orders by day and hour. Busiest: ' + hd.days[best.di] + ' ' + d.by_hour[best.c].tip + ', ' + plural(best.v));
    host.appendChild(html('div', 'heat-h'));
    for (var c = lo; c <= hi; c++) host.appendChild(html('div', 'heat-h', (c - lo) % 2 === 0 ? hourShort(c) : ''));
    hd.rows.forEach(function (row, di) {
      host.appendChild(html('div', 'heat-d', hd.days[di]));
      for (var c2 = lo; c2 <= hi; c2++) {
        var v = row[c2], cell = html('div', 'heat-cell' + (v ? '' : ' zero'));
        if (v) cell.style.opacity = String(Math.round((0.22 + 0.78 * v / hd.max) * 100) / 100);
        (function (v, di, c3) {
          var say = function () { tip.textContent = hd.days[di] + ' ' + d.by_hour[c3].tip + ': ' + (v ? plural(v) : 'no orders'); };
          cell.addEventListener('mouseenter', say); cell.addEventListener('click', say);
        })(v, di, c2);
        host.appendChild(cell);
      }
    });
  }

  // ---- donut chart with a legend. Colours come from the shop's theme; the legend carries every number, never colour alone ----
  var DONUT_VARS = ['--coffee', '--accent', '--espresso', '--mocha', '--ok-1'];
  function donut(host, data, o) {
    host.textContent = '';
    if (!data || !data.total) { host.appendChild(html('div', 'muted', o.empty)); return; }
    var cs = getComputedStyle(document.documentElement);
    function col(i, name) {
      return name === 'Other' ? (cs.getPropertyValue('--muted-2').trim() || '#888') : (cs.getPropertyValue(DONUT_VARS[i % DONUT_VARS.length]).trim() || '#7b4f31');
    }
    var R = 52, C = 2 * Math.PI * R;
    var svg = el('svg', { viewBox: '0 0 150 150', width: 150, height: 150, class: 'donut-svg', role: 'img',
      'aria-label': o.label + ': ' + data.slices.map(function (s) { return s.name + ' ' + s.pct + '%'; }).join(', ') });
    var g = el('g', { transform: 'rotate(-90 75 75)' }), acc = 0;
    data.slices.forEach(function (s, i) {
      var len = C * s.count / data.total, gap = data.slices.length > 1 ? Math.min(2, len / 3) : 0;
      var c = el('circle', { cx: 75, cy: 75, r: R, fill: 'none', stroke: col(i, s.name), 'stroke-width': 22,
        'stroke-dasharray': (len - gap).toFixed(2) + ' ' + (C - len + gap).toFixed(2), 'stroke-dashoffset': (-acc).toFixed(2), class: 'donut-slice' });
      c.style.animationDelay = (i * 80) + 'ms';
      acc += len; g.appendChild(c);
    });
    svg.appendChild(g);
    svg.appendChild(el('text', { x: 75, y: 78, class: 'donut-num', 'text-anchor': 'middle' }, String(data.total)));
    svg.appendChild(el('text', { x: 75, y: 96, class: 'donut-lbl', 'text-anchor': 'middle' }, o.unit));
    var wrap = html('div', 'donut-body'); wrap.appendChild(svg);
    var ul = html('ul', 'donut-legend');
    data.slices.forEach(function (s, i) {
      var li = html('li'), sw = html('i', 'sw'); sw.style.background = col(i, s.name);
      li.appendChild(sw); li.appendChild(html('span', 'dl-name', s.name)); li.appendChild(html('span', 'dl-num', s.count + ' \u00b7 ' + s.pct + '%'));
      ul.appendChild(li);
    });
    wrap.appendChild(ul); host.appendChild(wrap);
  }
  function splits(d) {
    var who = d.mine ? 'Your ' : '';
    document.getElementById('milkTitle').textContent = who + (d.mine ? 'milk choices' : 'Milk choices');
    document.getElementById('sizeTitle').textContent = who + (d.mine ? 'drink sizes' : 'Drink sizes');
    document.getElementById('tempTitle').textContent = who + (d.mine ? 'hot or iced' : 'Hot or iced');
    donut(document.getElementById('milkDonut'), d.milk, { unit: 'cups', label: 'Milk choices', empty: 'No drinks with milk in this period yet.' });
    donut(document.getElementById('sizeDonut'), d.sizes, { unit: 'cups', label: 'Drink sizes', empty: 'No drinks in this period yet.' });
    document.getElementById('tempCard').hidden = !d.temp;
    if (d.temp) donut(document.getElementById('tempDonut'), d.temp, { unit: 'cups', label: 'Hot or iced', empty: '' });
    document.getElementById('custCard').hidden = !d.customers;
    if (d.customers) {
      var n = d.customers.new, r = d.customers.returning, tot = n + r;
      donut(document.getElementById('custDonut'), { total: tot, slices: tot ? [
        { name: 'Returning', count: r, pct: Math.round(r * 100 / tot) }, { name: 'New', count: n, pct: Math.round(n * 100 / tot) }] : [] },
        { unit: 'customers', label: 'New and returning customers', empty: 'No customers in this period yet.' });
    }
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
    var pk = d.by_hour.filter(function (s) { return s.current; })[0];
    tiles.appendChild(tile(d.mine ? 'You order most at' : 'Busiest hour', pk ? pk.label : '\u2013', pk ? plural(pk.count) : 'no orders yet'));
    var w = d.wait;
    tiles.appendChild(tile('Average wait', w ? w.avg + ' min' : '\u2013', w ? 'placed to ready \u00b7 median ' + w.median + ' min' : 'no ready times yet'));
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
    hours(d); heat(d); splits(d);
    bars(document.getElementById('yearChart'), d.by_year, { unit: 'year', noAvg: true });
    document.getElementById('updated').textContent = 'Updated ' + d.updated + ' · completed orders only · times are in the shop\'s local time · wait = order placed to staff tapping Ready' + (d.wait && d.wait.skipped ? ' (' + d.wait.skipped + ' left out: ready after more than 2 hours)' : '');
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
