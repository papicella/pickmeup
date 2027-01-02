// Menu & Prices tab. The server decides everything (Plus plan, "every price set" rule); this page only shows it.
(function () {
  var KINDS = [['milks', 'Milk', 'milk'], ['flavours', 'Flavours', 'flavour'], ['extras', 'Extras', 'extra']];
  var snap = null, dirty = false, tab = 'coffee', secOpen = false;
  var $ = function (id) { return document.getElementById(id); };
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  var toast = h('div', 'toast'); toast.hidden = true; toast.setAttribute('role', 'status'); document.body.appendChild(toast);
  var toastTimer;
  // The message shows at the top of the page AND as a pop-up where the finger is, so a save is never missed.
  function say(msg, bad) {
    var s = $('pxStatus'); s.textContent = msg || ''; s.className = 'muted' + (bad ? ' px-bad' : '');
    clearTimeout(toastTimer);
    if (!msg) { toast.hidden = true; return; }
    toast.textContent = (bad ? '' : '\u2713 ') + msg; toast.classList.toggle('toast-bad', !!bad); toast.hidden = false;
    toastTimer = setTimeout(function () { toast.hidden = true; }, bad ? 6000 : 3500);
  }

  function toCents(text) {                       // "4.50" -> 450, "" -> null, anything else -> NaN
    var t = String(text).trim().replace(/^\$/, '');
    if (t === '') return null;
    if (!/^\d{1,4}(\.\d{1,2})?$/.test(t)) return NaN;
    var p = t.split('.');
    return parseInt(p[0], 10) * 100 + (p[1] ? parseInt((p[1] + '0').slice(0, 2), 10) : 0);
  }
  function toDollars(c) { return c == null ? '' : (Math.floor(c / 100) + '.' + ('0' + (c % 100)).slice(-2)); }

  function priceBox(cents, label) {
    var i = h('input', 'px-price'); i.type = 'text'; i.inputMode = 'decimal'; i.autocomplete = 'off';
    i.placeholder = '0.00'; i.value = toDollars(cents); i.setAttribute('aria-label', label); i.disabled = !snap.plus;
    i.addEventListener('input', function () { dirty = true; $('pxSave').disabled = !snap.plus; });
    return i;
  }

  function renderSwitch() {
    var sw = $('pxSwitch'), note = $('pxSwitchNote');
    sw.checked = snap.enabled;
    $('pxSwitchLabel').textContent = snap.enabled ? 'Prices are ON' : 'Prices are OFF';
    sw.disabled = !snap.plus || (!snap.enabled && snap.missing.length > 0);
    $('pxPlus').hidden = snap.plus;
    $('pxSwitchCard').classList.toggle('px-locked', !snap.plus);
    if (!snap.plus) note.textContent = 'Available on Plus. Contact us to upgrade.';
    else if (snap.enabled) note.textContent = 'Customers can see prices on the order page. Staff see them too.';
    else if (snap.missing.length) note.textContent = 'Set every price below first (' + snap.missing.length + ' still to set), then turn this on.';
    else note.textContent = 'Every price is set. Turn this on to show prices to customers.';
    var gaps = $('pxGaps'); gaps.hidden = !snap.plus || !snap.missing.length;
    $('pxGapsSummary').textContent = snap.missing.length + ' still to set';
    var ul = $('pxGapsList'); ul.textContent = '';
    snap.missing.forEach(function (m) { ul.appendChild(h('li', null, m)); });
  }

  var SINGLE = 'single-size';       // a drink that comes in one size only: its box says "Price", not the size's name
  function groupOf(d, s) { return d.sizes.length === 1 ? SINGLE : s.name; }
  function renderDrinks() {
    var q = $('pxQuick'); q.textContent = '';
    var names = [];
    snap.drinks.forEach(function (d) { d.sizes.forEach(function (s) { var g = groupOf(d, s); if (names.indexOf(g) < 0) names.push(g); }); });
    if (snap.plus && names.length > 1) {
      q.appendChild(h('div', 'muted', 'Quick fill: put one price in every empty box of a size (you can still change each one).'));
      names.forEach(function (n) {
        var w = h('span', 'px-q'), i = h('input', 'px-price'); i.type = 'text'; i.inputMode = 'decimal'; i.placeholder = '0.00';
        var nice = n === SINGLE ? 'single-size drinks' : n;
        i.setAttribute('aria-label', 'Price for every empty ' + nice);
        var b = h('button', 'btn btn-small btn-ghost', 'Fill empty'); b.type = 'button'; b.setAttribute('aria-label', 'Fill every empty ' + nice + ' price');
        b.addEventListener('click', function () {
          var c = toCents(i.value);
          if (c === null || isNaN(c)) { say('Type a price like 4.50 first.', true); return; }
          document.querySelectorAll('#pxDrinkRows input[data-size-name="' + n + '"]').forEach(function (x) { if (x.value.trim() === '') x.value = toDollars(c); });
          dirty = true; $('pxSave').disabled = false; say('Filled. Check the prices, then tap Save prices.');
        });
        w.appendChild(h('span', 'px-qname', n === SINGLE ? 'Single size' : n)); w.appendChild(i); w.appendChild(b); q.appendChild(w);
      });
    }
    var rows = $('pxDrinkRows'); rows.textContent = '';
    snap.drinks.forEach(function (d, di) {
      var r = h('div', 'px-row px-drink');
      var head = h('div', 'px-drinkhead');
      head.appendChild(thumb('drink', d, function () { return window.PregoIcons ? window.PregoIcons.make(d.name, true) : null; }));
      head.appendChild(h('div', 'px-name', d.name));
      var mv = h('span', 'px-move');          // the up and down arrows sit at the start of the name row, before the picture and name, so the buttons below have more room
      mv.appendChild(tool('\u25B2', 'Move ' + d.name + ' up', di === 0, function () { drinkAct(d.id, { move: 'up' }); }));
      mv.appendChild(tool('\u25BC', 'Move ' + d.name + ' down', di === snap.drinks.length - 1, function () { drinkAct(d.id, { move: 'down' }); }));
      mv.appendChild(soldTool('drink', d));     // Sold out sits beside the arrows too
      head.insertBefore(mv, head.firstChild);
      r.appendChild(head);
      var tools = h('div', 'px-tools');
      photoTools(tools, 'drink', d);
      tools.appendChild(tool('Edit', 'Edit ' + d.name, false, function () { openEdit(d, r); }));
      tools.appendChild(tool('Rename', 'Rename ' + d.name, false, function () {
        var n = window.prompt('New name for ' + d.name, d.name); if (n != null && n.trim()) drinkAct(d.id, { name: n });
      }));
      tools.appendChild(tool('Remove', 'Remove ' + d.name, false, function () {
        if (window.confirm('Remove ' + d.name + ' from the order page? Past orders keep it, and you can bring it back later from Removed drinks.')) drinkAct(d.id, { active: false });
      }));
      r.appendChild(tools);
      var cells = h('div', 'px-cells');
      d.sizes.forEach(function (s) {
        var c = h('label', 'px-cell'); c.appendChild(h('span', 'px-size', d.sizes.length === 1 ? 'Price' : s.name));
        var i = priceBox(s.price_cents, d.name + (d.sizes.length === 1 ? '' : ' ' + s.name) + ' price in dollars');
        i.dataset.product = d.id; i.dataset.size = s.size_id; i.dataset.sizeName = groupOf(d, s); i.dataset.role = 'size';
        c.appendChild(i); cells.appendChild(c);
      });
      r.appendChild(cells); rows.appendChild(r);
    });
    renderAddDrink(rows);
    if (snap.removed_drinks && snap.removed_drinks.length) {
      var det = h('details', 'px-removed'); det.appendChild(h('summary', null, 'Removed drinks (' + snap.removed_drinks.length + ')'));
      snap.removed_drinks.forEach(function (it) {
        var rr = h('div', 'px-row'); rr.appendChild(h('div', 'px-name', it.name));
        rr.appendChild(tool('Bring back', 'Bring back ' + it.name, false, function () { drinkAct(it.id, { active: true }); }));
        det.appendChild(rr);
      });
      rows.appendChild(det);
    }
  }

  // The drink form is used twice: "Add a drink" (d = null) and "Edit" on an existing drink (d = that drink).
  // It shows sizes, milk, flavours/sugar, extras and (Plus) a price box for each size that is new.
  function drinkForm(d) {
    var f = h('div', 'px-form');
    var ni = null;
    if (!d) {
      ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 40; ni.placeholder = 'Drink name, e.g. Mocha'; ni.setAttribute('aria-label', 'New drink name');
      f.appendChild(ni);
    }
    var had = {}; if (d) d.sizes.forEach(function (x) { had[x.size_id] = true; });
    var sz = h('div', 'px-checks'); sz.appendChild(h('span', 'px-label', 'Sizes'));
    var sizeBoxes = [];
    (snap.size_choices || []).forEach(function (c) {
      var l = h('label', 'px-check'), cb = h('input'); cb.type = 'checkbox'; cb.value = c.id;
      cb.checked = d ? !!had[c.id] : (c.code === 'S' || c.code === 'M' || c.code === 'L');
      l.appendChild(cb); l.appendChild(document.createTextNode(' ' + (c.code === 'R' ? 'One size' : c.name)));
      cb.addEventListener('change', function () {
        if (cb.checked) sizeBoxes.forEach(function (o) { if (o.cb !== cb && ((o.code === 'R') !== (c.code === 'R'))) o.cb.checked = false; });
        drawPrices();
      });
      sizeBoxes.push({ cb: cb, code: c.code, name: c.name, id: c.id }); sz.appendChild(l);
    });
    f.appendChild(sz);
    var milk = h('select', 'search-box'); milk.setAttribute('aria-label', 'Milk');
    [['required', 'Comes with milk'], ['optional', 'Milk is optional'], ['none', 'No milk']].forEach(function (o) { var op = h('option', null, o[1]); op.value = o[0]; milk.appendChild(op); });
    milk.value = d ? d.milk : 'required';
    f.appendChild(milk);
    var opts = h('div', 'px-checks'), fl = checkbox('Flavours', d ? d.flavour : true), su = checkbox('Sugar', d ? d.sugar : true);
    opts.appendChild(fl.l); opts.appendChild(su.l); f.appendChild(opts);
    var ex = h('div', 'px-checks'), exBoxes = [];
    if ((snap.extra_choices || []).length) ex.appendChild(h('span', 'px-label', 'Extras offered'));
    (snap.extra_choices || []).forEach(function (e) {
      var c = checkbox(e.name, d ? d.extra_ids.indexOf(e.id) >= 0 : false); c.cb.value = e.id; exBoxes.push(c.cb); ex.appendChild(c.l);
    });
    f.appendChild(ex);
    var pr = h('div', 'px-cells px-newprices'); f.appendChild(pr);
    var priceBoxes = {};
    function drawPrices() {                                  // a price box only for a size the drink does not have yet
      pr.textContent = ''; priceBoxes = {};
      if (!snap.plus) return;
      sizeBoxes.filter(function (o) { return o.cb.checked && !had[o.id]; }).forEach(function (o) {
        var c = h('label', 'px-cell'); c.appendChild(h('span', 'px-size', (o.code === 'R' ? 'Price' : o.name) + (d ? ' (new)' : '')));
        var i = h('input', 'px-price'); i.type = 'text'; i.inputMode = 'decimal'; i.placeholder = snap.enabled ? 'price' : '0.00';
        i.setAttribute('aria-label', (d ? d.name : 'New drink') + ' ' + o.name + ' price in dollars'); c.appendChild(i); pr.appendChild(c); priceBoxes[o.cb.value] = i;
      });
    }
    drawPrices();
    if (!snap.plus) f.appendChild(h('p', 'muted px-hint', 'Prices for new sizes are available on Plus.'));
    function read() {                                        // the form as the server wants it, or null (after saying why)
      var body = { milk: milk.value, flavour: fl.cb.checked, sugar: su.cb.checked,
                   sizes: sizeBoxes.filter(function (o) { return o.cb.checked; }).map(function (o) { return +o.cb.value; }),
                   extra_ids: exBoxes.filter(function (c) { return c.checked; }).map(function (c) { return +c.value; }) };
      if (ni) body.name = ni.value;
      if (snap.plus) {
        body.prices = {};
        for (var id in priceBoxes) {
          var c = toCents(priceBoxes[id].value);
          if (isNaN(c)) { say('Type the prices like 4.50.', true); return null; }
          if (c !== null) body.prices[id] = c;
        }
        if (!Object.keys(body.prices).length) delete body.prices;
      }
      return body;
    }
    function takenOff() {                                    // names of sizes that were on the drink and are now unticked
      return sizeBoxes.filter(function (o) { return had[o.id] && !o.cb.checked; }).map(function (o) { return o.code === 'R' ? 'One size' : o.name; });
    }
    return { el: f, read: read, takenOff: takenOff };
  }

  function renderAddDrink(rows) {
    var box = h('details', 'px-newdrink'); box.appendChild(h('summary', null, '+ Add a drink'));
    var form = drinkForm(null);
    var add = h('button', 'btn btn-small', 'Add drink'); add.type = 'button';
    add.addEventListener('click', function () {
      if (guardDirty()) return;
      var body = form.read(); if (!body) return;
      api('POST', '/admin/api/drinks', body).then(function (res) { done(res, 'Drink added.'); });
    });
    form.el.appendChild(add); box.appendChild(form.el); rows.appendChild(box);
  }

  // "Edit" on a drink: the same form, filled in, in the drink's own row.
  function openEdit(d, row) {
    var old = row.querySelector('.px-editbox'); if (old) { old.remove(); return; }
    var wrap = h('div', 'px-editbox'); wrap.appendChild(h('strong', null, 'Edit ' + d.name));
    var form = drinkForm(d);
    var save = h('button', 'btn btn-small', 'Save changes'); save.type = 'button';
    var cancel = h('button', 'btn btn-small btn-ghost', 'Cancel'); cancel.type = 'button';
    cancel.addEventListener('click', function () { wrap.remove(); });
    save.addEventListener('click', function () {
      if (guardDirty()) return;
      var body = form.read(); if (!body) return;
      var gone = form.takenOff();
      if (gone.length && !window.confirm('Take ' + gone.join(' and ') + ' off ' + d.name + '? Customers will no longer be able to order ' + (gone.length > 1 ? 'those sizes' : 'that size') + ', and its price is deleted.')) return;
      api('POST', '/admin/api/drinks/' + d.id, { edit: body }).then(function (res) { done(res, 'Saved.'); });
    });
    var btns = h('div', 'px-tools'); btns.appendChild(save); btns.appendChild(cancel);
    form.el.appendChild(btns); wrap.appendChild(form.el); row.appendChild(wrap);
  }
  function checkbox(text, on) {
    var l = h('label', 'px-check'), cb = h('input'); cb.type = 'checkbox'; cb.checked = on;
    l.appendChild(cb); l.appendChild(document.createTextNode(' ' + text)); return { l: l, cb: cb };
  }
  function drinkAct(id, body) {
    if (guardDirty()) return;
    api('POST', '/admin/api/drinks/' + id, body).then(function (res) { done(res, 'Saved.'); });
  }

  function renderLists() {
    var box = $('pxLists'); box.textContent = '';
    KINDS.forEach(function (k) {
      var kind = k[0], title = k[1], label = k[2], items = snap[kind];
      var card = h('div', 'card px-card'); card.appendChild(h('h2', null, title));
      var active = items.filter(function (x) { return x.active; }), removed = items.filter(function (x) { return !x.active; });
      active.forEach(function (it, idx) {
        var r = h('div', 'px-row px-item');
        r.appendChild(h('div', 'px-name', it.name));
        if (it.is_default && kind === 'flavours') r.appendChild(h('span', 'muted px-nopr', 'free'));
        else { var i = priceBox(it.add_on_cents, it.name + ' extra price in dollars'); i.dataset.kind = kind; i.dataset.id = it.id; i.dataset.role = 'opt'; r.appendChild(i); }
        var tools = h('div', 'px-tools');
        tools.appendChild(tool('▲', 'Move up', idx === 0, function () { act(kind, it.id, { move: 'up' }); }));
        tools.appendChild(tool('▼', 'Move down', idx === active.length - 1, function () { act(kind, it.id, { move: 'down' }); }));
        tools.appendChild(tool('Rename', 'Rename ' + it.name, false, function () {
          var n = window.prompt('New name for ' + it.name, it.name); if (n != null && n.trim()) act(kind, it.id, { name: n });
        }));
        if (!(it.is_default && kind === 'flavours')) tools.appendChild(tool('Remove', 'Remove ' + it.name, false, function () {
          if (window.confirm('Remove ' + it.name + ' from the order page? Past orders keep it.')) act(kind, it.id, { active: false });
        }));
        r.appendChild(tools); card.appendChild(r);
      });
      var add = h('div', 'px-add');
      var ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 40; ni.placeholder = 'New ' + label + ' name'; ni.setAttribute('aria-label', 'New ' + label + ' name');
      var pi = h('input', 'px-price'); pi.type = 'text'; pi.inputMode = 'decimal'; pi.placeholder = snap.enabled ? 'price' : '0.00'; pi.disabled = !snap.plus; pi.setAttribute('aria-label', 'New ' + label + ' price in dollars');
      var ab = h('button', 'btn btn-small', 'Add'); ab.type = 'button';
      ab.addEventListener('click', function () {
        if (guardDirty()) return;
        var c = toCents(pi.value);
        if (isNaN(c)) { say('Type the price like 0.80.', true); return; }
        var body = { name: ni.value }; if (c !== null) body.price_cents = c;
        api('POST', '/admin/api/options/' + kind, body).then(function (res) { done(res, 'Added.'); });
      });
      add.appendChild(ni); add.appendChild(pi); add.appendChild(ab); card.appendChild(add);
      if (!snap.plus) card.appendChild(h('p', 'muted px-hint', 'Prices for new items are available on Plus.'));
      if (removed.length) {
        var det = h('details', 'px-removed'); det.appendChild(h('summary', null, 'Removed (' + removed.length + ')'));
        removed.forEach(function (it) {
          var r = h('div', 'px-row'); r.appendChild(h('div', 'px-name', it.name));
          r.appendChild(tool('Bring back', 'Bring back ' + it.name, false, function () { act(kind, it.id, { active: true }); }));
          det.appendChild(r);
        });
        card.appendChild(det);
      }
      box.appendChild(card);
    });
  }
  function tool(text, label, disabled, fn) {
    var b = h('button', 'btn btn-small btn-ghost', text); b.type = 'button'; b.setAttribute('aria-label', label); b.disabled = disabled;
    b.addEventListener('click', fn); return b;
  }
  // ---- Photos on items (Plus only). The owner picks a picture; it is cropped square and shrunk here (about 400 pixels, 40 KB), so it
  // uploads fast and the order page stays quick. An item without a photo keeps its built-in icon. ----
  var PHOTO_SIDE = 400, PHOTO_BYTES = 40 * 1024, photoInput = null;
  function thumb(kind, item, icon) {             // what the row shows: the photo the customers see, or the icon
    if (snap.plus && item.photo) {
      var im = h('img', 'px-photo'); im.alt = ''; im.width = 64; im.height = 64; im.loading = 'lazy';
      im.src = '/item-photo/' + kind + '/' + item.id + '?v=' + item.photo;
      im.addEventListener('error', function () { var ic = icon(); if (ic && im.parentNode) im.parentNode.replaceChild(ic, im); });
      return im;
    }
    return icon() || document.createTextNode('');
  }
  function squareJpeg(file, done) {
    var url = URL.createObjectURL(file), img = new Image();
    img.onload = function () {
      URL.revokeObjectURL(url);
      var w = img.naturalWidth, hh = img.naturalHeight;
      if (!w || !hh) return done(null);
      var side = Math.min(w, hh), sx = Math.round((w - side) / 2), sy = Math.round((hh - side) / 2), out = Math.min(PHOTO_SIDE, side);
      var cv = document.createElement('canvas'); cv.width = out; cv.height = out;
      var cx = cv.getContext('2d'); cx.fillStyle = '#fff'; cx.fillRect(0, 0, out, out); cx.drawImage(img, sx, sy, side, side, 0, 0, out, out);
      var q = 0.8;
      (function tryQ() {
        cv.toBlob(function (b) {
          if (!b) return done(null);
          if (b.size > PHOTO_BYTES && q > 0.4) { q -= 0.1; return tryQ(); }
          done(b);
        }, 'image/jpeg', q);
      })();
    };
    img.onerror = function () { URL.revokeObjectURL(url); done(null); };
    img.src = url;
  }
  function sendPhoto(kind, item, blob) {
    say('Saving the photo\u2026');
    fetch('/admin/api/item-photo/' + kind + '/' + item.id, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'image/jpeg' }, body: blob })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) { done(res, 'Photo saved. Customers see it the next time the order page loads.'); })
      .catch(function () { say('No connection. Check your internet and try again.', true); });
  }
  function pickPhoto(kind, item) {
    if (guardDirty()) return;
    if (!photoInput) {
      photoInput = document.createElement('input'); photoInput.type = 'file'; photoInput.accept = 'image/*'; photoInput.hidden = true;
      document.body.appendChild(photoInput);
    }
    photoInput.onchange = function () {
      var f = photoInput.files && photoInput.files[0]; photoInput.value = '';
      if (!f) return;
      say('Preparing the photo\u2026');
      squareJpeg(f, function (blob) {
        if (!blob) return say('We could not read that photo. Please try a JPEG or PNG picture.', true);
        sendPhoto(kind, item, blob);
      });
    };
    photoInput.click();
  }
  function photoTools(tools, kind, item) {       // the Photo buttons, only on a Plus shop
    if (!snap.plus) return;
    var has = !!item.photo;
    tools.appendChild(tool(has ? 'Change photo' : 'Photo', (has ? 'Change the photo for ' : 'Add a photo for ') + item.name, false, function () { pickPhoto(kind, item); }));
    if (has) tools.appendChild(tool('Remove photo', 'Remove the photo for ' + item.name, false, function () {
      if (guardDirty()) return;
      api('DELETE', '/admin/api/item-photo/' + kind + '/' + item.id).then(function (res) { done(res, 'Photo removed. The icon is back.'); });
    }));
  }
  // "Sold out today": one tap stops customers ordering the item until midnight (Melbourne time), or until you put it back.
  function soldTool(kind, item) {
    var on = !!item.sold_out;
    var b = tool(on ? 'Put back' : 'Sold out', (on ? 'Put back ' : 'Mark sold out today: ') + item.name, false, function () {
      if (guardDirty()) return;
      api('POST', '/admin/api/sold-out', { kind: kind, id: item.id, sold_out: !on })
        .then(function (res) { done(res, on ? item.name + ' is back on.' : item.name + ' is sold out until midnight.'); });
    });
    if (on) b.classList.add('is-on');
    return b;
  }
  function guardDirty() { if (dirty) { say('Save your price changes first (or reload the page to drop them).', true); return true; } return false; }
  function act(kind, id, body) {
    if (guardDirty()) return;
    api('POST', '/admin/api/options/' + kind + '/' + id, body).then(function (res) { done(res, 'Saved.'); });
  }
  function done(res, okMsg) {
    if (!res.ok) { say(res.d.error || 'That did not work.', true); return; }
    snap = res.d; dirty = false; render(); say(okMsg);
  }
  function render() { renderSwitch(); renderDrinks(); renderLists(); renderFood(); secTabs(); renderOrder(); showTab(); $('pxSave').disabled = true; $('pxSave').hidden = !snap.plus; }

  // ---- Food: a name, a price and an optional description. Needs Plus, because the price is required. ----
  function renderFood() { renderItems($('pxFood'), { title: 'Food', items: snap.food, removed: snap.removed_food, sectionId: null }); }
  // One list of items with Edit / Remove / + Add food: used for the built-in Food pill and for each of the owner's sections.
  function renderItems(card, cfg) {
    card.textContent = '';
    card.appendChild(h('h2', null, cfg.title));
    card.appendChild(h('p', 'muted', snap.plus ? 'Add the food you sell: a name and, if you like, a description. You only need a price when you turn prices on. Tap Edit to change one.'
      : 'Add the food you sell: a name and, if you like, a short description. Tap Edit to change one. Prices are available on Plus.'));
    cfg.items.forEach(function (f) {
      var r = h('div', 'px-row px-food');
      var info = h('div', 'px-foodinfo'); info.appendChild(h('div', 'px-name', f.name));
      if (f.sold_out) info.appendChild(h('span', 'sold-tag', 'Sold out today'));
      if (f.description) info.appendChild(h('div', 'muted px-fooddesc', f.description));
      r.appendChild(thumb('food', f, function () { return window.PregoIcons ? window.PregoIcons.make(f.name, true, true, cfg.title) : null; }));
      r.appendChild(info);
      if (snap.plus) r.appendChild(h('div', f.price_cents == null ? 'px-foodprice muted' : 'px-foodprice', f.price_cents == null ? 'No price set' : '$' + toDollars(f.price_cents)));
      var tools = h('div', 'px-tools');
      tools.appendChild(soldTool('food', f));
      photoTools(tools, 'food', f);
      tools.appendChild(tool('Edit', 'Edit ' + f.name, false, function () { openFoodEdit(f, r); }));
      tools.appendChild(tool('Remove', 'Remove ' + f.name, false, function () {
        if (window.confirm('Remove ' + f.name + ' from the menu? You can bring it back later from Removed food.')) foodAct(f.id, { active: false });
      }));
      r.appendChild(tools); card.appendChild(r);
    });
    if (!cfg.items.length) card.appendChild(h('p', 'muted', cfg.sectionId == null ? 'No food yet.' : 'Nothing here yet. The ' + cfg.title + ' button on the order page stays greyed out until you add something.'));
    var box = h('details', 'px-newdrink'); box.appendChild(h('summary', null, '+ Add food'));
    var form = h('div', 'px-form');
    var ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 40; ni.placeholder = 'Name, e.g. Ham & cheese toastie'; ni.setAttribute('aria-label', 'Food name');
    var pi = h('input', 'px-price'); pi.type = 'text'; pi.inputMode = 'decimal'; pi.placeholder = snap.enabled ? 'price' : 'Price (optional)'; pi.setAttribute('aria-label', 'Food price in dollars'); pi.hidden = !snap.plus;
    var di = h('textarea', 'search-box'); di.maxLength = 200; di.rows = 2; di.placeholder = 'Description (optional)'; di.setAttribute('aria-label', 'Food description, optional');
    var add = h('button', 'btn btn-small', 'Add food'); add.type = 'button';
    add.addEventListener('click', function () {
      if (guardDirty()) return;
      var body = { name: ni.value, description: di.value };
      if (cfg.sectionId != null) body.section_id = cfg.sectionId;
      if (snap.plus) {                                  // a price is optional until prices are switched on
        var c = toCents(pi.value);
        if (isNaN(c)) { say('Type the price like 8.50.', true); return; }
        body.price_cents = c;
      }
      api('POST', '/admin/api/food', body).then(function (res) { done(res, 'Food added.'); });
    });
    form.appendChild(ni); form.appendChild(pi); form.appendChild(di); form.appendChild(add);
    if (!snap.plus) form.appendChild(h('p', 'muted px-hint', 'Prices for food are available on Plus.'));
    box.appendChild(form); card.appendChild(box);
    if (cfg.removed.length) {
      var det = h('details', 'px-removed'); det.appendChild(h('summary', null, 'Removed food (' + cfg.removed.length + ')'));
      cfg.removed.forEach(function (f) {
        var rr = h('div', 'px-row'); rr.appendChild(h('div', 'px-name', f.name));
        rr.appendChild(tool('Bring back', 'Bring back ' + f.name, false, function () { foodAct(f.id, { active: true }); }));
        det.appendChild(rr);
      });
      card.appendChild(det);
    }
    if (cfg.sectionId != null) renderSectionAdmin(card, cfg);
  }
  // Rename or remove one of the owner's sections (its items are kept and come back with it).
  function renderSectionAdmin(card, cfg) {
    var box = h('details', 'px-removed'); box.appendChild(h('summary', null, 'Rename, remove or delete this section'));
    var form = h('div', 'px-form');
    var ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 20; ni.value = cfg.title; ni.setAttribute('aria-label', 'Section name');
    var save = h('button', 'btn btn-small', 'Rename'); save.type = 'button';
    save.addEventListener('click', function () {
      if (guardDirty()) return;
      api('POST', '/admin/api/sections/' + cfg.sectionId, { name: ni.value }).then(function (res) { done(res, 'Saved.'); });
    });
    var empty = !cfg.items.length && !cfg.removed.length;      // nothing in it, not even removed items: it can be deleted for good
    var rm = h('button', 'btn btn-small btn-ghost', empty ? 'Delete section' : 'Remove section'); rm.type = 'button';
    rm.addEventListener('click', function () {
      if (guardDirty()) return;
      if (empty) {
        if (!window.confirm('Delete the ' + cfg.title + ' section? It is empty, and this cannot be undone.')) return;
        api('POST', '/admin/api/sections/' + cfg.sectionId + '/delete').then(function (res) { if (res.ok) tab = 'food'; done(res, 'Section deleted.'); });
        return;
      }
      if (!window.confirm('Remove the ' + cfg.title + ' section from the menu? Customers will no longer see it or its items. You can bring it back later from Removed sections.')) return;
      api('POST', '/admin/api/sections/' + cfg.sectionId, { active: false }).then(function (res) { if (res.ok) tab = 'food'; done(res, 'Section removed.'); });
    });
    var row = h('div', 'px-tools'); row.appendChild(save); row.appendChild(rm);
    form.appendChild(ni); form.appendChild(row); box.appendChild(form); card.appendChild(box);
  }
  // "Edit" on a food item: name, price (Plus) and description, in the item's own row.
  function openFoodEdit(f, row) {
    var old = row.querySelector('.px-editbox'); if (old) { old.remove(); return; }
    var wrap = h('div', 'px-editbox'); wrap.appendChild(h('strong', null, 'Edit ' + f.name));
    var form = h('div', 'px-form');
    var ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 40; ni.value = f.name; ni.setAttribute('aria-label', 'Food name');
    var pi = h('input', 'px-price'); pi.type = 'text'; pi.inputMode = 'decimal'; pi.placeholder = snap.enabled ? 'price' : 'Price (optional)'; pi.value = toDollars(f.price_cents);
    pi.setAttribute('aria-label', 'Food price in dollars'); pi.hidden = !snap.plus;
    var di = h('textarea', 'search-box'); di.maxLength = 200; di.rows = 2; di.value = f.description || ''; di.placeholder = 'Description (optional)'; di.setAttribute('aria-label', 'Food description, optional');
    var save = h('button', 'btn btn-small', 'Save changes'); save.type = 'button';
    var cancel = h('button', 'btn btn-small btn-ghost', 'Cancel'); cancel.type = 'button';
    cancel.addEventListener('click', function () { wrap.remove(); });
    save.addEventListener('click', function () {
      if (guardDirty()) return;
      var body = { name: ni.value, description: di.value };
      if (snap.plus) {                                  // a price is optional until prices are switched on
        var c = toCents(pi.value);
        if (isNaN(c)) { say('Type the price like 8.50.', true); return; }
        body.price_cents = c;
      }
      api('POST', '/admin/api/food/' + f.id, { edit: body }).then(function (res) { done(res, 'Saved.'); });
    });
    var btns = h('div', 'px-tools'); btns.appendChild(save); btns.appendChild(cancel);
    form.appendChild(ni); form.appendChild(pi); form.appendChild(di); form.appendChild(btns);
    wrap.appendChild(form); row.appendChild(wrap);
  }
  function foodAct(id, body) { if (guardDirty()) return; api('POST', '/admin/api/food/' + id, body).then(function (res) { done(res, 'Saved.'); }); }

  // The tab row: Espresso & Coffee and Food are in the page; the owner's own sections are added after them.
  function secTabs() {
    var bar = $('pxTabs');
    bar.querySelectorAll('li.px-sec').forEach(function (li) { li.remove(); });
    snap.sections.forEach(function (sec) {
      var li = h('li', 'px-sec'), b = h('button', 'crumb', sec.name); b.type = 'button'; b.dataset.tab = 'sec' + sec.id;
      li.appendChild(b); bar.appendChild(li);
    });
    var byTab = {};                                    // put the tabs in the owner's order (the same order customers see)
    bar.querySelectorAll('li').forEach(function (li) { var c = li.querySelector('.crumb'); if (c && c.dataset.tab) byTab[c.dataset.tab] = li; });
    (snap.pills || []).forEach(function (p) { var li = byTab[p.key.charAt(0) === 's' ? 'sec' + p.key.slice(1) : p.key]; if (li) bar.appendChild(li); });
    // a "+" pill after the others opens a small box under the tabs: type a name and add it
    var plus = h('li', 'px-sec'), pb = h('button', 'crumb px-plus', '+'); pb.type = 'button';
    pb.setAttribute('aria-label', 'Add a section'); pb.setAttribute('aria-expanded', String(secOpen)); pb.classList.toggle('current', secOpen);
    pb.addEventListener('click', function () { secOpen = !secOpen; secTabs(); if (secOpen) { var i = $('pxSecTools').querySelector('input'); if (i) i.focus(); } });
    plus.appendChild(pb); bar.appendChild(plus);
    var box = $('pxSecTools'); box.textContent = ''; box.hidden = !secOpen;
    if (!secOpen) return;
    box.appendChild(h('strong', null, 'New section'));
    box.appendChild(h('p', 'muted', 'For example Cakes, Lunch or Retail. It shows on the order page as its own button, greyed out until you add items to it.'));
    var form = h('div', 'px-form');
    var ni = h('input', 'search-box'); ni.type = 'text'; ni.maxLength = 20; ni.placeholder = 'Section name, e.g. Cakes'; ni.setAttribute('aria-label', 'Section name');
    var add = h('button', 'btn btn-small', 'Add section'); add.type = 'button';
    var cancel = h('button', 'btn btn-small btn-ghost', 'Cancel'); cancel.type = 'button';
    cancel.addEventListener('click', function () { secOpen = false; secTabs(); });
    function submit() {
      if (guardDirty()) return;
      api('POST', '/admin/api/sections', { name: ni.value }).then(function (res) {
        if (res.ok) { tab = 'sec' + res.d.new_section_id; secOpen = false; }      // go straight to the new section so items can be added
        done(res, 'Section added. Now add its items.');
      });
    }
    add.addEventListener('click', submit);
    ni.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
    var row = h('div', 'px-tools'); row.appendChild(add); row.appendChild(cancel);
    form.appendChild(ni); form.appendChild(row); box.appendChild(form);
    if (snap.removed_sections.length) {
      var det = h('div', 'px-removed'); det.appendChild(h('div', 'muted', 'Removed sections (' + snap.removed_sections.length + ')'));
      snap.removed_sections.forEach(function (sec) {
        var rr = h('div', 'px-row'); rr.appendChild(h('div', 'px-name', sec.name));
        rr.appendChild(tool('Bring back', 'Bring back ' + sec.name, false, function () {
          if (guardDirty()) return;
          api('POST', '/admin/api/sections/' + sec.id, { active: true }).then(function (res) { if (res.ok) { tab = 'sec' + sec.id; secOpen = false; } done(res, 'Section brought back.'); });
        }));
        det.appendChild(rr);
      });
      box.appendChild(det);
    }
  }
  // "Change the order of the buttons": move a pill one place left or right. Customers see the same order on Place Order.
  function renderOrder() {
    var box = $('pxOrder'), pills = snap.pills || [];
    var wasOpen = box.open; box.textContent = '';
    box.hidden = pills.length < 2;
    if (box.hidden) return;
    box.appendChild(h('summary', null, 'Change the order of the buttons'));
    box.appendChild(h('p', 'muted', 'This is the order customers see on Place Order. The first button is the one the page opens on.'));
    pills.forEach(function (p, i) {
      var row = h('div', 'px-row'); row.appendChild(h('div', 'px-name', p.name));
      [['left', '\u25c0 Left', i === 0], ['right', 'Right \u25b6', i === pills.length - 1]].forEach(function (d) {
        row.appendChild(tool(d[1], 'Move ' + p.name + ' ' + d[0], d[2], function () {
          if (guardDirty()) return;
          api('POST', '/admin/api/pills/move', { key: p.key, move: d[0] }).then(function (res) { done(res, 'Order saved.'); });
        }));
      });
      box.appendChild(row);
    });
    box.open = wasOpen;
  }
  function showTab() {
    var sec = null;
    if (/^sec\d+$/.test(tab)) sec = snap.sections.filter(function (x) { return 'sec' + x.id === tab; })[0] || null;
    if (/^sec\d+$/.test(tab) && !sec) tab = 'coffee';          // that section is gone
    $('pxCoffee').hidden = tab !== 'coffee'; $('pxFoodTab').hidden = tab !== 'food'; $('pxSecTab').hidden = !sec;
    if (sec) renderItems($('pxSec'), { title: sec.name, items: sec.items, removed: sec.removed_items, sectionId: sec.id });
    document.querySelectorAll('#pxTabs .crumb').forEach(function (b) { b.classList.toggle('current', b.dataset.tab === tab); });
  }
  $('pxTabs').addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('.crumb') : null;
    if (b && b.dataset.tab) { tab = b.dataset.tab; showTab(); }
  });

  $('pxSwitch').addEventListener('change', function () {
    var want = this.checked;
    if (want && guardDirty()) { this.checked = false; return; }
    api('POST', '/admin/api/prices/enabled', { enabled: want }).then(function (res) {
      if (!res.ok) { say(res.d.error || 'That did not work.', true); $('pxSwitch').checked = !want; return; }
      snap = res.d; render(); say(want ? 'Prices are now showing to customers.' : 'Prices are hidden.');
    });
  });

  $('pxSave').addEventListener('click', function () {
    var body = { sizes: [], milks: [], flavours: [], extras: [] }, bad = false;
    document.querySelectorAll('input[data-role]').forEach(function (i) {
      var c = toCents(i.value);
      if (isNaN(c)) { bad = true; i.classList.add('px-invalid'); return; }
      i.classList.remove('px-invalid');
      if (i.dataset.role === 'size') body.sizes.push({ product_id: +i.dataset.product, size_id: +i.dataset.size, price_cents: c });
      else body[i.dataset.kind].push({ id: +i.dataset.id, price_cents: c });
    });
    if (bad) { say('Some prices are not valid. Use dollars like 4.50.', true); return; }
    api('POST', '/admin/api/prices', body).then(function (res) {
      if (!res.ok) { say(res.d.error || 'That did not work.', true); return; }
      var wasOn = snap.enabled; snap = res.d; dirty = false; render();
      var sb = $('pxSave'); sb.textContent = 'Saved \u2713'; setTimeout(function () { sb.textContent = 'Save prices'; }, 2500);
      say(wasOn && !snap.enabled ? 'Saved. A price is empty, so prices were switched off. Fill it in and turn them on again.' : 'Prices saved.');
    });
  });

  api('GET', '/admin/api/prices').then(function (res) {
    if (!res.ok) { say(res.d.error || 'Could not load.', true); return; }
    snap = res.d; render(); say('');
  });
})();
