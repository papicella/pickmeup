(function () {
  var KEY = 'pregoCart';
  var menuEl = document.getElementById('menu');
  var cart = [];
  try { cart = JSON.parse(sessionStorage.getItem(KEY) || '[]'); } catch (e) { cart = []; }

  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(cart)); } catch (e) {} }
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
  function card(p, menu) {
    var st = {
      size: (p.sizes.filter(function (s) { return s.is_default; })[0] || p.sizes[0]),
      milk: p.milk_mode === 'required' ? (menu.milk_types.filter(function (m) { return m.is_default; })[0] || menu.milk_types[0]) : null,
      amount: menu.milk_amounts.filter(function (a) { return a.is_default; })[0] || null,
      sugar: (menu.sugars || []).filter(function (a) { return a.is_default; })[0] || null,
      flavour: (menu.flavours || []).filter(function (a) { return a.is_default; })[0] || null,
      extras: {}, qty: 1
    };
    var body = h('div', { class: 'opt-body', hidden: '' });
    var root = h('div', { class: 'prod' });
    var head = h('button', { class: 'prod-head', type: 'button', 'aria-expanded': 'false' }, [
      h('span', { class: 'prod-name', text: p.name }), h('span', { class: 'chev', text: '▾' })]);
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
        var b = h('button', { type: 'button', class: 'seg-btn', text: s.name, 'aria-pressed': String(s === st.size) });
        b.addEventListener('click', function () {
          st.size = s;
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
        var o = h('option', { value: m.id, text: m.name });
        if (st.milk && st.milk.id === m.id) o.selected = true;
        sel.appendChild(o);
      });
      var amtWrap = null;
      sel.addEventListener('change', function () {
        st.milk = menu.milk_types.filter(function (m) { return String(m.id) === sel.value; })[0] || null;
        if (amtWrap) amtWrap.hidden = !st.milk;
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
        var o = h('option', { value: a.id, text: a.name });
        if (st.flavour && st.flavour.id === a.id) o.selected = true;
        fsel.appendChild(o);
      });
      fsel.addEventListener('change', function () {
        st.flavour = menu.flavours.filter(function (a) { return String(a.id) === fsel.value; })[0];
      });
      body.appendChild(h('div', { class: 'field' }, [h('div', { class: 'lbl', text: 'Flavour' }), fsel]));
    }

    // extras as toggle switches
    p.extras.forEach(function (e) {
      var cb = h('input', { type: 'checkbox', class: 'sw-input' });
      cb.addEventListener('change', function () { if (cb.checked) st.extras[e.id] = e; else delete st.extras[e.id]; });
      body.appendChild(h('label', { class: 'switch' }, [
        h('span', { text: e.name }), cb, h('span', { class: 'sw-track' })]));
    });

    // quantity + add
    var qtyN = h('span', { class: 'qty-n', text: '1' });
    function setQty(n) { st.qty = Math.max(1, Math.min(20, n)); qtyN.textContent = st.qty; }
    var qty = h('div', { class: 'qty' }, [
      h('button', { type: 'button', class: 'qty-b', text: '−', 'aria-label': 'Fewer', onclick: function () { setQty(st.qty - 1); } }),
      qtyN,
      h('button', { type: 'button', class: 'qty-b', text: '+', 'aria-label': 'More', onclick: function () { setQty(st.qty + 1); } })]);
    var add = h('button', { type: 'button', class: 'btn', text: 'Add to order' });
    add.addEventListener('click', function () {
      cart.push({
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
        qty: st.qty
      });
      save(); renderCart();
      body.setAttribute('hidden', ''); head.setAttribute('aria-expanded', 'false');
      flash('Added ' + st.qty + ' × ' + p.name);
      setQty(1);
    });
    body.appendChild(h('div', { class: 'add-row' }, [qty, add]));

    root.appendChild(head); root.appendChild(body);
    return root;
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
  function renderCart() {
    var n = total();
    bar.hidden = n === 0;
    count.textContent = n + (n === 1 ? ' item' : ' items') + ' in your order';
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
  function renderSheet() {
    sBody.textContent = '';
    cart.forEach(function (l, i) {
      sBody.appendChild(h('div', { class: 'line' }, [
        h('div', { class: 'line-txt' }, [
          h('strong', { text: l.qty + ' × ' + l.name }), h('div', { class: 'muted', text: describe(l) })]),
        h('button', { type: 'button', class: 'btn btn-small btn-ghost', text: 'Remove',
          onclick: function () { cart.splice(i, 1); save(); renderCart(); if (!cart.length) closeSheet(); else renderSheet(); } })]));
    });
    sBody.appendChild(noteBox()); syncNote();
  }
  function openSheet() {
    toast.hidden = true; sTitle.textContent = 'Your order'; sSubmit.hidden = false; sSubmit.disabled = false;
    sClose.textContent = 'Keep ordering'; renderSheet(); sheet.hidden = false;
  }
  function closeSheet() { sheet.hidden = true; }
  document.getElementById('cartOpen').addEventListener('click', openSheet);
  sClose.addEventListener('click', closeSheet);
  sheet.addEventListener('click', function (e) { if (e.target === sheet) closeSheet(); });

  sSubmit.addEventListener('click', function () {
    sSubmit.disabled = true; sSubmit.textContent = 'Sending…';
    fetch('/api/orders', {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ comments: note.value, items: cart.map(function (l) { return {
        product_id: l.productId, size_id: l.sizeId, milk_type_id: l.milkId,
        milk_amount_id: l.amountId, sugar_id: l.sugarId, flavour_id: l.flavourId, extra_ids: l.extras.map(function (e) { return e.id; }), quantity: l.qty }; }) })
    }).then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        sSubmit.textContent = 'Submit order';
        if (!res.ok) { sSubmit.disabled = false; flash(res.d.error || 'Could not send order'); return; }
        cart = []; save(); renderCart(); note.value = ''; syncNote();
        sTitle.textContent = 'Order sent!';
        sBody.textContent = '';
        sBody.appendChild(h('p', { text: 'Thanks! Order #' + res.d.order_id + ' has been sent to the cafe.' }));
        sBody.appendChild(h('p', { class: 'muted', text: res.d.summary }));
        if (res.d.comments) sBody.appendChild(h('p', { class: 'muted', text: 'Your note: ' + res.d.comments }));
        sSubmit.hidden = true; sClose.textContent = 'Done';
      })
      .catch(function () { sSubmit.disabled = false; sSubmit.textContent = 'Submit order'; flash('Network error – please try again'); });
  });

  // ---------- load menu ----------
  fetch('/api/menu', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (menu) {
    menuEl.textContent = '';
    var cat = menu.categories[0];
    if (!cat) { menuEl.textContent = 'No products yet.'; return; }
    cat.products.forEach(function (p) { menuEl.appendChild(card(p, menu)); });
    renderCart();
  }).catch(function () { menuEl.textContent = 'Could not load the menu. Please refresh.'; });
})();
