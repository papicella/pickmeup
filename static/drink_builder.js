/* Shared drink builder: one expandable card per product with every option
   (size, milk, amount, sugar, flavour, extras, quantity). Used by Place Order and Favourites. */
(function () {
  function h(tag, attrs, kids) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'class') n.className = attrs[k];
      else if (k === 'text') n.textContent = attrs[k];
      else if (k.indexOf('on') === 0) n.addEventListener(k.slice(2), attrs[k]);
      else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  // Money is only ever shown when the server says prices are on (menu.prices_on); with them off none of this runs.
  function fmt(c) { return '$' + (c / 100).toFixed(2); }
  function addOn(a) { return a && a.add_on_cents > 0 ? ' (+' + fmt(a.add_on_cents) + ')' : ''; }
  function describe(l) {
    var o = [l.sizeName];
    if (l.milkName) o.push(l.milkName);
    if (l.amountName && l.amountName !== 'Standard') o.push(l.amountName);
    if (l.sugarName && !l.sugarIsDefault) o.push(l.sugarName);
    if (l.flavourName && !l.flavourIsDefault) o.push(l.flavourName);
    l.extras.forEach(function (e) { o.push(e.name); });
    return o.join(' · ');
  }

  // ---------- one product card ----------
  function card(p, menu, onAdd) {
    var st = {
      size: (p.sizes.filter(function (s) { return s.is_default; })[0] || p.sizes[0]),
      milk: p.milk_mode === 'required' ? (menu.milk_types.filter(function (m) { return m.is_default; })[0] || menu.milk_types[0]) : null,
      amount: menu.milk_amounts.filter(function (a) { return a.is_default; })[0] || null,
      sugar: (menu.sugars || []).filter(function (a) { return a.is_default; })[0] || null,
      flavour: (menu.flavours || []).filter(function (a) { return a.is_default; })[0] || null,
      extras: {}, qty: 1
    };
    var money = !!menu.prices_on;
    var body = h('div', { class: 'opt-body', hidden: '' });
    if (p.photo) body.appendChild(bigPic(p, 'drink'));
    var root = h('div', { class: 'prod' });
    var from = null;
    if (money) {          // "from $4.00" on the card, or just the price when every size costs the same
      var ps = p.sizes.map(function (s) { return s.price_cents; }).filter(function (c) { return c != null; });
      if (ps.length) {
        var lo = Math.min.apply(null, ps), hi = Math.max.apply(null, ps);
        from = h('span', { class: 'prod-from', text: (lo !== hi ? 'from ' : '') + fmt(lo) });
      }
    }
    var head = h('button', { class: 'prod-head', type: 'button', 'aria-expanded': 'false' }, [
      pic(p, 'drink', function () { return window.PregoIcons ? window.PregoIcons.make(p.name) : null; }),
      h('span', { class: 'prod-name', text: p.name }), p.sold_out ? null : from,
      p.sold_out ? h('span', { class: 'sold-tag', text: 'Sold out today' }) : h('span', { class: 'chev', text: '▾' })]);
    if (p.sold_out) { head.disabled = true; head.classList.add('is-sold'); root.classList.add('is-sold'); }
    head.addEventListener('click', function () {
      var open = body.hasAttribute('hidden');
      document.querySelectorAll('.opt-body').forEach(function (b) { b.setAttribute('hidden', ''); });
      document.querySelectorAll('.prod-head').forEach(function (b) { b.setAttribute('aria-expanded', 'false'); });
      if (open) { body.removeAttribute('hidden'); head.setAttribute('aria-expanded', 'true'); }
    });

    // size buttons (hidden when a product has just one size)
    if (p.sizes.length > 1) {
      var seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'Size' });
      p.sizes.forEach(function (s) {
        var b = h('button', { type: 'button', class: 'seg-btn', 'aria-pressed': String(s === st.size) },
          [h('span', { class: 'seg-name', text: s.name }),
           money && s.price_cents != null ? h('span', { class: 'seg-price', text: fmt(s.price_cents) }) : null]);
        b.addEventListener('click', function () {
          st.size = s; refresh();
          seg.querySelectorAll('.seg-btn').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); });
          b.setAttribute('aria-pressed', 'true');
        });
        seg.appendChild(b);
      });
      body.appendChild(h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Size' }), seg]));
    }

    // milk type + amount
    if (p.milk_mode !== 'none') {
      var sel = h('select', { 'aria-label': 'Milk' });
      if (p.milk_mode === 'optional') sel.appendChild(h('option', { value: '', text: 'No milk' }));
      menu.milk_types.forEach(function (m) {
        var o = h('option', { value: m.id, text: m.name + (money ? addOn(m) : '') });
        if (st.milk && st.milk.id === m.id) o.selected = true;
        sel.appendChild(o);
      });
      var amtWrap = null;
      sel.addEventListener('change', function () {
        st.milk = menu.milk_types.filter(function (m) { return String(m.id) === sel.value; })[0] || null;
        if (amtWrap) amtWrap.hidden = !st.milk;
        refresh();
      });
      body.appendChild(h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Milk' }), sel]));
      if (p.allow_milk_amount) {
        var asel = h('select', { 'aria-label': 'Milk amount' });
        menu.milk_amounts.forEach(function (a) {
          var o = h('option', { value: a.id, text: a.name });
          if (st.amount && st.amount.id === a.id) o.selected = true;
          asel.appendChild(o);
        });
        asel.addEventListener('change', function () {
          st.amount = menu.milk_amounts.filter(function (a) { return String(a.id) === asel.value; })[0];
        });
        amtWrap = h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Amount of milk' }), asel]);
        amtWrap.hidden = !st.milk;
        body.appendChild(amtWrap);
      }
    }

    // sugar (default: no sugar)
    if (p.allow_sugar && menu.sugars && menu.sugars.length) {
      var ssel = h('select', { 'aria-label': 'Sugar' });
      menu.sugars.forEach(function (a) {
        var o = h('option', { value: a.id, text: a.name });
        if (st.sugar && st.sugar.id === a.id) o.selected = true;
        ssel.appendChild(o);
      });
      ssel.addEventListener('change', function () {
        st.sugar = menu.sugars.filter(function (a) { return String(a.id) === ssel.value; })[0];
      });
      body.appendChild(h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Sugar' }), ssel]));
    }

    // flavour (default: none)
    if (p.allow_flavour && menu.flavours && menu.flavours.length) {
      var fsel = h('select', { 'aria-label': 'Flavour' });
      menu.flavours.forEach(function (a) {
        var o = h('option', { value: a.id, text: a.name + (money && !a.is_default ? addOn(a) : '') });
        if (st.flavour && st.flavour.id === a.id) o.selected = true;
        fsel.appendChild(o);
      });
      fsel.addEventListener('change', function () {
        st.flavour = menu.flavours.filter(function (a) { return String(a.id) === fsel.value; })[0];
        refresh();
      });
      body.appendChild(h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Flavour' }), fsel]));
    }

    // extras as toggle switches
    p.extras.forEach(function (e) {
      var cb = h('input', { type: 'checkbox', class: 'sw-input' });
      cb.addEventListener('change', function () { if (cb.checked) st.extras[e.id] = e; else delete st.extras[e.id]; refresh(); });
      body.appendChild(h('label', { class: 'switch' }, [
        h('span', { text: e.name + (money && e.add_on_cents > 0 ? ' +' + fmt(e.add_on_cents) : '') }), cb, h('span', { class: 'sw-track' })]));
    });

    // quantity + add
    var qtyN = h('span', { class: 'qty-n', text: '1' });
    function setQty(n) { st.qty = Math.max(1, Math.min(20, n)); qtyN.textContent = st.qty; refresh(); }
    var qty = h('div', { class: 'qty' }, [
      h('button', { type: 'button', class: 'qty-b', text: '−', 'aria-label': 'Fewer', onclick: function () { setQty(st.qty - 1); } }),
      qtyN,
      h('button', { type: 'button', class: 'qty-b', text: '+', 'aria-label': 'More', onclick: function () { setQty(st.qty + 1); } })]);
    var add = h('button', { type: 'button', class: 'btn', text: 'Add to order' });
    // what this drink costs with the choices made so far (size + milk + flavour + extras, times the quantity), or null
    function linePrice() {
      if (!money || st.size.price_cents == null) return null;
      var c = st.size.price_cents;
      if (st.milk) { if (st.milk.add_on_cents == null) return null; c += st.milk.add_on_cents; }
      if (p.allow_flavour && st.flavour && !st.flavour.is_default) { if (st.flavour.add_on_cents == null) return null; c += st.flavour.add_on_cents; }
      var ks = Object.keys(st.extras);
      for (var i = 0; i < ks.length; i++) { var a = st.extras[ks[i]].add_on_cents; if (a == null) return null; c += a; }
      return c * st.qty;
    }
    function refresh() {
      if (!money) return;
      var c = linePrice();
      add.textContent = 'Add to order' + (c == null ? '' : ' \u00b7 ' + fmt(c));
    }
    add.addEventListener('click', function () {
      var line = {
        photo: p.photo ? '/item-photo/drink/' + p.id + '?v=' + p.photo : null,
        productId: p.id, name: p.name, sizeId: st.size.id, sizeName: st.size.name,
        milkId: st.milk ? st.milk.id : null, milkName: st.milk ? st.milk.name : null,
        amountId: (st.milk && p.allow_milk_amount && st.amount) ? st.amount.id : null,
        amountName: (st.milk && p.allow_milk_amount && st.amount) ? st.amount.name : null,
        sugarId: (p.allow_sugar && st.sugar) ? st.sugar.id : null,
        sugarName: (p.allow_sugar && st.sugar) ? st.sugar.name : null,
        sugarIsDefault: !!(st.sugar && st.sugar.is_default),
        flavourId: (p.allow_flavour && st.flavour) ? st.flavour.id : null,
        flavourName: (p.allow_flavour && st.flavour) ? st.flavour.name : null,
        flavourIsDefault: !!(st.flavour && st.flavour.is_default),
        extras: Object.keys(st.extras).map(function (k) { return { id: st.extras[k].id, name: st.extras[k].name }; }),
        qty: st.qty, cents: money ? linePrice() : null
      };
      onAdd(line);
      body.setAttribute('hidden', ''); head.setAttribute('aria-expanded', 'false');
      setQty(1);
    });
    body.appendChild(h('div', { class: 'add-row' }, [qty, add]));
    refresh();

    root.appendChild(head); root.appendChild(body);
    return root;
  }


  // ---- search: filter the drink cards by name as the customer types ----
  var ALIASES = { chi: 'chai', chay: 'chai', expresso: 'espresso', espreso: 'espresso', capuccino: 'cappuccino',
                  cappucino: 'cappuccino', capucino: 'cappuccino', machiato: 'macchiato', macciato: 'macchiato',
                  flatwhite: 'flat white', moca: 'mocha', matcha: 'matcha', ice: 'iced', coffe: 'coffee', cofee: 'coffee' };
  function attachSearch(input, listEl) {
    var empty = h('div', { class: 'card empty-msg', text: 'No drinks match your search.' });
    empty.hidden = true; listEl.parentNode.insertBefore(empty, listEl.nextSibling);
    function apply() {
      var tokens = input.value.toLowerCase().split(/\s+/).filter(Boolean).map(function (t) { return ALIASES[t] || t; });
      var cards = [].slice.call(listEl.querySelectorAll('.prod')), shown = [];
      cards.forEach(function (c) {
        var name = c.querySelector('.prod-name').textContent.toLowerCase();
        var ok = tokens.every(function (t) { return t.split(' ').every(function (w) { return name.indexOf(w) >= 0; }); });
        if (ok && listEl._extraFilter) ok = listEl._extraFilter(name);     // e.g. the Hot / Iced pills
        c.hidden = !ok; if (ok) shown.push(c);
      });
      empty.hidden = shown.length > 0;
      // exactly one match: open its options straight away
      if (tokens.length && shown.length === 1) {
        var head = shown[0].querySelector('.prod-head');
        if (head.getAttribute('aria-expanded') !== 'true') head.click();
      }
    }
    input.addEventListener('input', apply);
    input.addEventListener('search', apply);   // the little "x" some browsers show
    apply();
    return apply;
  }

  function toPayload(l) {
    return { product_id: l.productId, size_id: l.sizeId, milk_type_id: l.milkId, milk_amount_id: l.amountId,
             sugar_id: l.sugarId, flavour_id: l.flavourId, extra_ids: l.extras.map(function (e) { return e.id; }), quantity: l.qty };
  }
  // ---- food: shared by Place Order and the New favourite sheet ----
  // A food cart line is { food: true, foodId, name, qty, unit, cents }. unit/cents exist only while prices show.
  function payload(l) { return l.food ? { food_id: l.foodId, quantity: l.qty } : toPayload(l); }
  function addFoodLine(list, line) {                      // the same food adds to the line it already has
    var have = null;
    list.forEach(function (l) { if (l.food && l.foodId === line.foodId) have = l; });
    if (have) { have.qty = Math.min(20, have.qty + line.qty); line = have; } else list.push(line);
    if (typeof line.unit === 'number') line.cents = line.unit * line.qty; else delete line.cents;
  }
  // A food item looks and behaves like a drink: a row with the icon, name and price that opens to show the
  // description, the quantity buttons and the Add button.
  // The picture on a menu row: the owner's photo when the item has one (Plus shops), otherwise the built-in icon. If a photo ever
  // fails to load, the icon takes its place, so a row never looks broken.
  function pic(item, kind, icon) {
    if (!item.photo) return icon();
    var im = h('img', { class: 'prod-photo', alt: '', width: '44', height: '44', loading: 'lazy', src: '/item-photo/' + kind + '/' + item.id + '?v=' + item.photo });
    im.addEventListener('error', function () { var ic = icon(); if (ic && im.parentNode) im.parentNode.replaceChild(ic, im); });
    return im;
  }
  // The big picture at the top of an opened row, so the row can stay slim on a phone. It is the same file as the small one (already
  // loaded), and it simply disappears if it fails to load.
  function bigPic(item, kind) {
    var im = h('img', { class: 'prod-photo-big', alt: '', width: '220', height: '220', loading: 'lazy', src: '/item-photo/' + kind + '/' + item.id + '?v=' + item.photo });
    im.addEventListener('error', function () { if (im.parentNode) im.parentNode.removeChild(im); });
    return im;
  }
  function foodCard(f, pricesOn, onAdd, addText, hint) {
    var money = pricesOn && f.price_cents != null, n = 1;
    var body = h('div', { class: 'opt-body', hidden: '' }), root = h('div', { class: 'prod' });
    if (f.photo) body.appendChild(bigPic(f, 'food'));
    var head = h('button', { class: 'prod-head', type: 'button', 'aria-expanded': 'false' }, [
      pic(f, 'food', function () { return window.PregoIcons ? window.PregoIcons.make(f.name, false, true, hint) : null; }),
      h('span', { class: 'prod-name', text: f.name }),
      money && !f.sold_out ? h('span', { class: 'prod-from', text: fmt(f.price_cents) }) : null,
      f.sold_out ? h('span', { class: 'sold-tag', text: 'Sold out today' }) : h('span', { class: 'chev', text: '\u25be' })]);
    if (f.sold_out) { head.disabled = true; head.classList.add('is-sold'); root.classList.add('is-sold'); }
    head.addEventListener('click', function () {
      var closed = body.hasAttribute('hidden');
      document.querySelectorAll('.opt-body').forEach(function (x) { x.setAttribute('hidden', ''); });
      document.querySelectorAll('.prod-head').forEach(function (x) { x.setAttribute('aria-expanded', 'false'); });
      if (closed) { body.removeAttribute('hidden'); head.setAttribute('aria-expanded', 'true'); }
    });
    if (f.description) body.appendChild(h('div', { class: 'muted food-desc', text: f.description }));
    var qtyN = h('span', { class: 'qty-n', text: '1' });
    var add = h('button', { type: 'button', class: 'btn', text: '' });
    function refresh() { add.textContent = (addText || 'Add to order') + (money ? ' \u00b7 ' + fmt(f.price_cents * n) : ''); }
    function setQty(v) { n = Math.max(1, Math.min(20, v)); qtyN.textContent = n; refresh(); }
    var qty = h('div', { class: 'qty' }, [
      h('button', { type: 'button', class: 'qty-b', text: '\u2212', 'aria-label': 'Fewer', onclick: function () { setQty(n - 1); } }),
      qtyN,
      h('button', { type: 'button', class: 'qty-b', text: '+', 'aria-label': 'More', onclick: function () { setQty(n + 1); } })]);
    add.addEventListener('click', function () {
      onAdd({ food: true, foodId: f.id, photo: f.photo ? '/item-photo/food/' + f.id + '?v=' + f.photo : null, name: f.name, section: hint || '', qty: n, unit: money ? f.price_cents : null });
      body.setAttribute('hidden', ''); head.setAttribute('aria-expanded', 'false'); setQty(1);
    });
    body.appendChild(h('div', { class: 'add-row' }, [qty, add]));
    refresh();
    root.appendChild(head); root.appendChild(body);
    return root;
  }
  // Turns the greyed-out Food pill on (only when there is food) and switches between the drinks and the food list.
  // The owner's own sections (o.extra: [{name, items}]) get a pill each, added after Food: greyed out while a section is
  // empty, switched on once it has items. o: { foods, extra, pricesOn, tabC, tabF, list, drinkEls: [elements hidden on a
  // food list], onAdd(line), addText, onSwitch(foodOn) }
  function foodSwitch(o) {
    var panes = [{ tab: o.tabF, list: o.list, items: o.foods, key: 'food' }];
    (o.extra || []).forEach(function (sec) {
      var last = panes[panes.length - 1];
      var li = h('li', { class: 'soon', 'aria-disabled': 'true', text: sec.name });
      last.tab.parentNode.insertBefore(li, last.tab.nextSibling);
      var list = h('div', { class: 'menu-list', hidden: '' });
      last.list.parentNode.insertBefore(list, last.list.nextSibling);
      panes.push({ tab: li, list: list, items: sec.items || [], name: sec.name, key: 's' + sec.id });
    });
    if (o.order && o.order.length) {                      // the owner's order of the pills (Menu & Prices): move each tab into place
      var tabs = { coffee: o.tabC };
      panes.forEach(function (p) { tabs[p.key] = p.tab; });
      var bar = o.tabC.parentNode;
      o.order.forEach(function (k) { if (tabs[k]) bar.appendChild(tabs[k]); });
    }
    var live = panes.filter(function (p) { return p.items.length; });
    if (!live.length) return;                             // nothing to show anywhere: every extra pill stays greyed out
    live.forEach(function (p) { p.items.forEach(function (f) { p.list.appendChild(foodCard(f, o.pricesOn, o.onAdd, o.addText, p.name)); }); });
    function show(which) {                                // 'coffee' or one of the live panes
      var foodOn = which !== 'coffee';
      o.tabC.classList.toggle('current', !foodOn); o.tabC.setAttribute('aria-pressed', String(!foodOn));
      live.forEach(function (p) {
        var on = p === which;
        p.tab.classList.toggle('current', on); p.tab.setAttribute('aria-pressed', String(on)); p.list.hidden = !on;
      });
      o.drinkEls.forEach(function (e) { e.hidden = foodOn; });
      if (o.onSwitch) o.onSwitch(foodOn);
    }
    [['coffee', o.tabC]].concat(live.map(function (p) { return [p, p.tab]; })).forEach(function (t) {
      var el = t[1];
      el.classList.remove('soon'); el.classList.add('tab');
      el.removeAttribute('aria-disabled'); el.setAttribute('role', 'button'); el.tabIndex = 0;
      el.addEventListener('click', function () { show(t[0]); });
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); show(t[0]); } });
    });
    var first = (o.order || ['coffee']).filter(function (k) { return k === 'coffee' || live.some(function (p) { return p.key === k; }); })[0];
    show(first && first !== 'coffee' ? live.filter(function (p) { return p.key === first; })[0] : 'coffee');   // open on the first pill in the owner's order
  }
  window.PregoBuilder = { h: h, fmt: fmt, describe: describe, card: card, toPayload: toPayload, attachSearch: attachSearch,
                          payload: payload, addFoodLine: addFoodLine, foodSwitch: foodSwitch };
})();
