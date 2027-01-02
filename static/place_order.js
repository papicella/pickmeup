(function () {
  var KEY = 'pregoCart';
  var menuEl = document.getElementById('menu');
  var cart = [];
  try { cart = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) { cart = []; }

  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(cart)); } catch (e) {} }
  var B = window.PregoBuilder, h = B.h, describe = B.describe, fmt = B.fmt;
  var onFood = false;          // the Food pill is showing, so the 'recent drinks' row stays hidden
  var pricesOn = false;        // set from the menu: with prices off, no money is shown anywhere on this page

  // ---------- the animated tick shown with "Order sent!" (plain SVG; the animation is in style.css) ----------
  function sentTick() {
    var ns = 'http://www.w3.org/2000/svg', s = document.createElementNS(ns, 'svg');
    s.setAttribute('viewBox', '0 0 72 72'); s.setAttribute('class', 'sent-tick'); s.setAttribute('aria-hidden', 'true');
    var c = document.createElementNS(ns, 'circle'); c.setAttribute('cx', '36'); c.setAttribute('cy', '36'); c.setAttribute('r', '28');
    var p = document.createElementNS(ns, 'path'); p.setAttribute('d', 'M23 37l9 9 17-19');
    s.appendChild(c); s.appendChild(p); return s;
  }

  // ---------- toast ----------
  var toast = h('div', { class: 'toast', hidden: '' });
  document.body.appendChild(toast);
  var toastT;
  function flash(msg) { toast.textContent = msg; toast.hidden = false; clearTimeout(toastT); toastT = setTimeout(function () { toast.hidden = true; }, 1800); }

  // ---------- cart ----------
  var bar = document.getElementById('cartBar'), count = document.getElementById('cartCount'),
      sheet = document.getElementById('cartSheet'), sBody = document.getElementById('sheetBody'),
      sTitle = document.getElementById('sheetTitle'), sSubmit = document.getElementById('sheetSubmit'),
      sClose = document.getElementById('sheetClose');
  function total() { return cart.reduce(function (n, l) { return n + l.qty; }, 0); }
  // the cart's price, or null if prices are off or any line has none (so a total is never too low)
  function cartCents() {
    if (!pricesOn || !cart.length) return null;
    var sum = 0;
    for (var i = 0; i < cart.length; i++) { if (typeof cart[i].cents !== 'number') return null; sum += cart[i].cents; }
    return sum;
  }
  var lastCount = null;     // the cart bar gives a small bump when something is added (not when the page first loads)
  function renderCart() {
    var n = total();
    bar.hidden = n === 0;
    if (lastCount !== null && n > lastCount) { bar.classList.remove('bump'); void bar.offsetWidth; bar.classList.add('bump'); }
    lastCount = n;
    count.textContent = '';
    var cc = cartCents();
    count.appendChild(h('strong', { text: n + (n === 1 ? ' item' : ' items') + ' in your order' + (cc == null ? '' : ' \u00b7 ' + fmt(cc)) }));
    if (n) {      // what is in it, so nobody has to open the review sheet to check
      var names = cart.slice(0, 2).map(function (l) { return (l.qty > 1 ? l.qty + ' \u00d7 ' : '') + l.name; }).join(', ');
      if (cart.length > 2) names += ' + ' + (cart.length - 2) + ' more';
      count.appendChild(h('span', { class: 'cart-names', text: names }));
    }
    document.body.classList.toggle('has-cart', n > 0);
  }
  var NOTE_KEY = 'pregoNote', NOTE_MAX = 300;
  var note = h('textarea', { id: 'orderNote', rows: '3', maxlength: String(NOTE_MAX),
    placeholder: 'e.g. extra napkins, name for the cup, allergies\u2026', 'aria-label': 'Additional comments' });
  var noteCount = h('div', { class: 'note-count muted', text: '0/' + NOTE_MAX });
  try { note.value = sessionStorage.getItem(NOTE_KEY) || ''; } catch (e) {}
  function syncNote() { noteCount.textContent = note.value.length + '/' + NOTE_MAX; try { sessionStorage.setItem(NOTE_KEY, note.value); } catch (e) {} }
  note.addEventListener('input', syncNote);
  function noteBox() {
    return h('div', { class: 'note-box' }, [h('label', { for: 'orderNote', class: 'lbl', text: 'Additional comments (optional)' }), note, noteCount]);
  }
  var waitMin = null;      // the shop's usual wait in minutes, or null when there is not enough history
  // Pickup time: only offered when the shop has switched it on. "As soon as possible" is ALWAYS the starting choice: it is the
  // default for every order, and it resets after each one.
  var pickCfg = null, pickT0 = 0, pickChoice = '';      // pickChoice '' = as soon as possible; otherwise 'HH:MM' (today)
  function clockText(m) { var hr = Math.floor(m / 60), mi = m % 60; return (hr % 12 || 12) + ':' + (mi < 10 ? '0' : '') + mi + ' ' + (hr < 12 ? 'am' : 'pm'); }
  function hhmm(m) { return (m < 600 ? '0' : '') + Math.floor(m / 60) + ':' + (m % 60 < 10 ? '0' : '') + (m % 60); }
  function pickSlots() {
    if (!pickCfg || !pickCfg.on) return [];
    var now = pickCfg.now_min + (Date.now() - pickT0) / 60000, st = pickCfg.step, out = [];
    var first = Math.max(Math.ceil((now + pickCfg.min_ahead) / st) * st, pickCfg.open_min);
    var last = Math.min(pickCfg.close_min, Math.floor(now + pickCfg.max_ahead));
    for (var m = first; m <= last; m += st) out.push(m);
    return out;
  }
  // A slot is full when the shop's cap of booked orders is reached (pickCfg.full lists the start minute of each full slot).
  function isFull(m) { var st = (pickCfg && pickCfg.step) || 5; return !!(pickCfg && pickCfg.full) && pickCfg.full.indexOf(Math.floor(m / st) * st) >= 0; }
  function refreshPickup() {       // the order was refused because someone just took the last place: reload which times are full
    fetch('/api/menu', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); })
      .then(function (menu) { pickCfg = menu.pickup || null; pickT0 = Date.now(); renderSheet(); }).catch(function () {});
  }
  function pickupBox() {
    var slots = pickSlots();
    if (!slots.length) { pickChoice = ''; return null; }
    if (pickChoice && slots.map(hhmm).indexOf(pickChoice) < 0) pickChoice = '';      // that time has gone: back to as soon as possible
    var allFull = slots.every(isFull);
    if (pickChoice && isFull(parseInt(pickChoice.slice(0, 2), 10) * 60 + parseInt(pickChoice.slice(3), 10))) pickChoice = '';   // it filled up: back to as soon as possible
    var asap = h('input', { type: 'radio', name: 'pickWhen', id: 'pickAsap' }), at = h('input', { type: 'radio', name: 'pickWhen', id: 'pickAt' });
    var sel = h('select', { id: 'pickSel', 'aria-label': 'Pickup time' });
    slots.forEach(function (m) {
      var f = isFull(m), o = { value: hhmm(m), text: clockText(m) + (f ? ' (full)' : '') };
      if (f) o.disabled = '';
      sel.appendChild(h('option', o));
    });
    if (allFull) sel.hidden = true;
    asap.checked = !pickChoice; at.checked = !!pickChoice; sel.hidden = !pickChoice || allFull; if (pickChoice) sel.value = pickChoice;
    if (allFull) at.disabled = true;
    asap.addEventListener('change', function () { pickChoice = ''; renderSheet(); });
    at.addEventListener('change', function () { pickChoice = sel.value; renderSheet(); });
    sel.addEventListener('change', function () { pickChoice = sel.value; renderSheet(); });
    return h('div', { class: 'pickup-box', role: 'group', 'aria-label': 'When do you want it?' }, [
      h('div', { class: 'lbl', text: 'When do you want it?' }),
      h('label', { class: 'pickup-opt', for: 'pickAsap' }, [asap, h('span', { text: 'As soon as possible' })]),
      h('label', { class: 'pickup-opt', for: 'pickAt' }, [at, h('span', { text: allFull ? 'At a time today (all full, please choose as soon as possible)' : 'At a time today' })]),
      sel]);
  }
  function waitText() { return waitMin ? 'Usually ready in about ' + waitMin + (waitMin === 1 ? ' minute.' : ' minutes.') : ''; }
  var loyalty = null, useFree = false;     // loyalty card status (null = off) and whether the box is ticked
  function loadLoyalty() {
    return fetch('/api/loyalty', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); })
      .then(function (d) { loyalty = d.enabled && d.available ? d : null; if (!loyalty) useFree = false; }).catch(function () { loyalty = null; });
  }
  function freeBox() {
    var cb = h('input', { type: 'checkbox', id: 'useFree' }); cb.checked = useFree;
    cb.addEventListener('change', function () { useFree = cb.checked; });
    return h('label', { class: 'free-box', for: 'useFree' }, [cb, h('span', null, [
      h('strong', { text: '\ud83c\udf81 Use my free drink' }),
      h('span', { class: 'muted', text: ' The first drink in this order is on us.' })])]);
  }
  function renderSheet() {
    sBody.textContent = '';
    cart.forEach(function (l, i) {
      var fewer = h('button', { type: 'button', class: 'qty-btn', 'aria-label': 'One fewer', text: '\u2212', onclick: function () { setLineQty(i, l.qty - 1); } });
      var more = h('button', { type: 'button', class: 'qty-btn', 'aria-label': 'One more', text: '+', onclick: function () { setLineQty(i, l.qty + 1); } });
      fewer.disabled = l.qty <= 1; more.disabled = l.qty >= 20;
      sBody.appendChild(h('div', { class: 'line' }, [
        h('div', { class: 'line-txt oi-row' }, [
          window.PregoIcons ? window.PregoIcons.make(l.name, true, l.food, l.section) : null,
          h('div', { class: 'oi-txt' }, [h('strong', { text: l.qty + ' × ' + l.name }), h('div', { class: 'muted', text: l.food ? '' : describe(l) })]),
          pricesOn && typeof l.cents === 'number' ? h('div', { class: 'oi-price', text: fmt(l.cents) }) : null]),
        h('div', { class: 'line-act' }, [
          h('div', { class: 'qty-step', role: 'group', 'aria-label': 'How many ' + l.name }, [fewer, h('span', { class: 'qty-num', text: String(l.qty) }), more]),
          h('button', { type: 'button', class: 'btn btn-small btn-ghost', text: 'Remove',
            onclick: function () { cart.splice(i, 1); save(); renderCart(); if (!cart.length) closeSheet(); else renderSheet(); } })])]));
    });
    var tc = cartCents();
    if (tc != null) sBody.appendChild(h('div', { class: 'order-total', text: 'Total ' + fmt(tc) + ' \u00b7 pay at pick up' }));
    var pb = pickupBox(); if (pb) sBody.appendChild(pb);
    if (pickChoice) sBody.appendChild(h('p', { class: 'muted wait-note', text: 'We\u2019ll have it ready for ' + clockText(parseInt(pickChoice.slice(0, 2), 10) * 60 + parseInt(pickChoice.slice(3), 10)) + '.' }));
    else if (waitMin) sBody.appendChild(h('p', { class: 'muted wait-note', text: waitText() }));
    if (loyalty && cart.some(function (l) { return !l.food; })) sBody.appendChild(freeBox());
    sBody.appendChild(noteBox()); syncNote();
    sBody.appendChild(h('button', { type: 'button', class: 'btn btn-ghost fav-save', text: '\u2605 Save this order as a favourite', onclick: saveAsFavorite }));
  }
  function setLineQty(i, n) {          // 1 to 20 a line (the server's limit); the price follows the count
    var l = cart[i]; if (!l || n < 1 || n > 20) return;
    if (typeof l.cents === 'number' && l.qty > 0) l.cents = Math.round(l.cents / l.qty) * n;
    l.qty = n; save(); renderCart(); renderSheet();
  }
  function saveAsFavorite() {
    var name = window.prompt('Name this favourite (for example: My usual)');
    if (!name || !name.trim()) return;
    fetch('/api/favorites', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name, items: cart.map(B.payload) }) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        flash(res.ok ? 'Saved \u201c' + res.d.name + '\u201d to Favourites' : (res.d.error || 'Could not save favourite'));
        // no usual yet? offer it now, because a usual puts a one-tap button on the Home page
        if (res.ok && !res.d.has_usual && window.confirm('Make \u201c' + res.d.name + '\u201d your usual?\n\nIt will show as a one-tap \u201cOrder my usual\u201d button on your Home page.')) {
          fetch('/api/favorites/' + res.d.id + '/usual', { method: 'POST', credentials: 'same-origin' })
            .then(function (r) { if (r.ok) flash('\u201c' + res.d.name + '\u201d is now your usual \u2013 find it on your Home page'); });
        }
      })
      .catch(function () { flash('No connection. Check your internet and try again.'); });
  }
  var pauseNote = document.getElementById('pauseNote'), sending = false;
  function syncPause() {      // while ordering is paused: say why, keep the cart, and hold the Submit button
    var b = window.Prego && Prego.blocked;
    pauseNote.hidden = !b; if (b) pauseNote.textContent = Prego.message + ' Your order is saved \u2013 you can send it when we\u2019re back.';
    if (!sending && !sSubmit.hidden) sSubmit.disabled = !!b;
  }
  document.addEventListener('prego:ordering', syncPause);
  function openSheet() {
    toast.hidden = true; sTitle.textContent = 'Your order'; sSubmit.hidden = false; sSubmit.disabled = false;
    sClose.textContent = 'Keep ordering'; renderSheet(); sheet.hidden = false; syncPause();
    loadLoyalty().then(function () { if (!sheet.hidden && !sSubmit.hidden) renderSheet(); });
  }
  function closeSheet() { sheet.hidden = true; document.dispatchEvent(new CustomEvent('prego:order-sheet-closed')); }
  document.getElementById('cartOpen').addEventListener('click', openSheet);
  sClose.addEventListener('click', closeSheet);
  sheet.addEventListener('click', function (e) { if (e.target === sheet) closeSheet(); });

  sSubmit.addEventListener('click', function () {
    if (Prego.blocked) { syncPause(); Prego.say(Prego.message); return; }
    sending = true; sSubmit.disabled = true; sSubmit.textContent = 'Sending…';
    fetch('/api/orders', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ comments: note.value, items: cart.map(B.payload), free_drink: !!(loyalty && useFree), pickup: pickChoice || null })
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        sSubmit.textContent = 'Submit order'; sending = false;
        if (Prego.handle(res)) { sSubmit.disabled = true; syncPause(); return; }    // paused: cart and note are kept
        if (!res.ok) { sSubmit.disabled = false; flash(res.d.error || 'Could not send order'); if (pickChoice && /full/i.test(res.d.error || '')) refreshPickup(); return; }
        cart = []; save(); renderCart(); note.value = ''; syncNote();
        document.dispatchEvent(new CustomEvent('prego:order-placed'));
        sTitle.textContent = 'Order sent!';
        sBody.textContent = '';
        sBody.appendChild(sentTick());
        sBody.appendChild(h('p', { text: 'Thanks! Order #' + res.d.order_id + ' has been sent to the cafe.' }));
        sBody.appendChild(h('p', { class: 'muted', text: res.d.summary }));
        if (res.d.pickup) sBody.appendChild(h('p', { class: 'wait-note', text: 'Booked for ' + res.d.pickup + '. We\u2019ll start it just before.' }));
        else if (waitMin) sBody.appendChild(h('p', { class: 'muted wait-note', text: waitText() }));
        if (res.d.total) sBody.appendChild(h('p', { class: 'order-total', text: 'Total ' + res.d.total + ' \u00b7 pay at pick up' }));
        if (res.d.comments) sBody.appendChild(h('p', { class: 'muted', text: 'Your note: ' + res.d.comments }));
        if (res.d.free_drink) sBody.appendChild(h('p', { class: 'free-tag', text: '\ud83c\udf81 Your free drink is included. Nothing to pay for it.' }));
        useFree = false; loyalty = null; pickChoice = '';        // the next order starts on as soon as possible again
        sSubmit.hidden = true; sClose.textContent = 'Done';
      })
      .catch(function () { sending = false; sSubmit.disabled = false; sSubmit.textContent = 'Submit order'; flash('No connection. Check your internet and try again.'); });
  });

  // ---------- "Your recent drinks": one tap to jump to a drink you have ordered before ----------
  function recentDrinks() {
    var holder = document.getElementById('recentDrinks');
    if (!holder) return;
    fetch('/api/my-orders?page=1', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.orders) return;
        var names = [];
        d.orders.forEach(function (o) { o.items.forEach(function (it) { if (names.indexOf(it.name) < 0) names.push(it.name); }); });
        var cards = [].slice.call(menuEl.querySelectorAll('.prod'));
        function find(n) { return cards.filter(function (c) { var s = c.querySelector('.prod-name'); return s && s.textContent === n; })[0]; }
        names = names.filter(find).slice(0, 3);      // only drinks still on the menu
        if (!names.length) return;
        holder.textContent = '';
        holder.appendChild(h('div', { class: 'lbl', text: 'Your recent drinks' }));
        var row = h('div', { class: 'recent-row' });
        names.forEach(function (n) {
          var b = h('button', { type: 'button', class: 'recent-btn' }, [window.PregoIcons ? window.PregoIcons.make(n, true) : null, h('span', { text: n })]);
          b.addEventListener('click', function () {
            var c = find(n); if (!c) return;
            var head = c.querySelector('.prod-head');
            if (head.getAttribute('aria-expanded') !== 'true') head.click();
            c.scrollIntoView({ behavior: 'smooth', block: 'start' });
          });
          row.appendChild(b);
        });
        holder.appendChild(row); holder.hidden = onFood;
      }).catch(function () {});
  }

  // ---------- Food pill: greyed out until the shop has food, then it switches between drinks and food ----------
  function foodTab(food, sections, order) {
    var search = document.getElementById('drinkSearch'), recent = document.getElementById('recentDrinks');
    B.foodSwitch({
      foods: food, extra: sections, order: order, pricesOn: pricesOn, tabC: document.getElementById('tabCoffee'), tabF: document.getElementById('tabFood'),
      list: document.getElementById('foodList'), drinkEls: [menuEl, search],
      onAdd: function (line) { B.addFoodLine(cart, line); save(); renderCart(); flash('Added ' + line.qty + ' \u00d7 ' + line.name); },
      onSwitch: function (foodOn) { onFood = foodOn; if (recent) recent.hidden = foodOn || !recent.childNodes.length;
        var kp = document.getElementById('kindPills'); if (kp) kp.hidden = foodOn; }
    });
  }

  // ---------- All / Hot / Iced pills: a shorter list for someone who knows they want a cold drink ----------
  function kindPills(products, applySearch) {
    var isIced = function (n) { return /\biced\b/i.test(n); };
    var iced = products.filter(function (p) { return isIced(p.name); }).length;
    if (!iced || iced === products.length) return;           // nothing to split, so no pills
    var kind = 'all', wrap = h('div', { class: 'kind-pills', id: 'kindPills', role: 'group', 'aria-label': 'Show drinks' });
    var btns = [['all', 'All'], ['hot', 'Hot'], ['iced', 'Iced']].map(function (k) {
      var b = h('button', { type: 'button', class: 'kind-pill' + (k[0] === 'all' ? ' on' : ''), text: k[1] });
      b.setAttribute('aria-pressed', k[0] === 'all' ? 'true' : 'false');
      b.addEventListener('click', function () {
        kind = k[0];
        btns.forEach(function (x, i) { var on = ['all', 'hot', 'iced'][i] === kind; x.classList.toggle('on', on); x.setAttribute('aria-pressed', on ? 'true' : 'false'); });
        applySearch();
      });
      wrap.appendChild(b); return b;
    });
    menuEl._extraFilter = function (name) { return kind === 'all' || (kind === 'iced') === isIced(name); };
    var anchor = document.getElementById('recentDrinks'); anchor.parentNode.insertBefore(wrap, anchor);
  }

  // ---------- load menu ----------
  fetch('/api/menu', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (menu) {
    menuEl.textContent = '';
    pricesOn = !!menu.prices_on;
    waitMin = menu.estimate_min || null;
    pickCfg = menu.pickup || null; pickT0 = Date.now();
    cart.forEach(function (l) { if (!pricesOn) delete l.cents; });      // prices were switched off: forget old amounts
    var cat = menu.categories[0];
    if (!cat) { menuEl.textContent = 'No products yet.'; return; }
    cat.products.forEach(function (p) {
      menuEl.appendChild(B.card(p, menu, function (line) {
        cart.push(line); save(); renderCart(); flash('Added ' + line.qty + ' × ' + line.name);
      }));
    });
    var applySearch = B.attachSearch(document.getElementById('drinkSearch'), menuEl);
    kindPills(cat.products, applySearch);
    foodTab(menu.food || [], menu.sections || [], menu.pill_order);
    renderCart();
    recentDrinks();
    if (/[?&]review=1/.test(location.search) && cart.length) { openSheet(); history.replaceState(null, '', location.pathname); }   // from "Change and order"
  }).catch(function () { menuEl.textContent = 'Could not load the menu. Please refresh.'; });
})();
