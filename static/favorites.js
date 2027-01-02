(function () {
  var B = window.PregoBuilder, h = B.h;
  var listEl = document.getElementById('favs'), countEl = document.getElementById('favCount'),
      sheet = document.getElementById('favSheet'), nameIn = document.getElementById('favName'),
      draftEl = document.getElementById('favDraft'), menuEl = document.getElementById('favMenu'),
      saveBtn = document.getElementById('favSave'), newBtn = document.getElementById('newFav');
  var draft = [], menuLoaded = false, max = 10, applySearch = null, showDrinks = function () {}, editId = null;
  var titleEl = document.getElementById('favTitle');

  var toast = h('div', { class: 'toast', hidden: '' }); document.body.appendChild(toast);
  var tt; function flash(m) { toast.textContent = m; toast.hidden = false; clearTimeout(tt); tt = setTimeout(function () { toast.hidden = true; }, 2600); }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }

  // Small line icons for the buttons. They are drawn in the button's own text colour, so every theme (light or dark) suits them.
  var ICONS = {
    bag: 'M6 8h12l-1 12H7z M9 8V6a3 3 0 0 1 6 0v2',
    star: 'M12 3.5l2.6 5.4 5.9.8-4.3 4.2 1 5.9L12 17l-5.2 2.8 1-5.9L3.5 9.7l5.9-.8z',
    pencil: 'M4 20l1-4L16.5 4.5l3 3L8 19z M14 7l3 3',
    trash: 'M5 7h14 M9 7V5h6v2 M7 7l1 13h8l1-13 M10 11v6 M14 11v6',
    plus: 'M12 5v14 M5 12h14',
    x: 'M6 6l12 12 M18 6L6 18',
    check: 'M5 12.5l4.5 4.5L19 7'
  };
  // The small picture at the start of a line: the owner's photo when the item has one (Plus shops), otherwise the built-in icon.
  function rowPic(it) {
    var ic = function () { return window.PregoIcons ? window.PregoIcons.make(it.name, true, it.food, it.section) : null; };
    if (!it.photo) return ic();
    var im = h('img', { class: 'prod-photo sm', alt: '', width: '34', height: '34', loading: 'lazy', src: it.photo });
    im.addEventListener('error', function () { var e = ic(); if (e && im.parentNode) im.parentNode.replaceChild(e, im); });
    return im;
  }
  function icon(name, filled) {
    var s = h('span', { class: 'bi', 'aria-hidden': 'true' });
    s.innerHTML = '<svg viewBox="0 0 24 24" fill="' + (filled ? 'currentColor' : 'none') + '" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="' + ICONS[name] + '"/></svg>';
    return s;
  }
  function label(btn, name, text, filled) { btn.textContent = ''; btn.appendChild(icon(name, filled)); btn.appendChild(document.createTextNode(text)); }
  label(newBtn, 'plus', 'New favourite'); label(document.getElementById('favCancel'), 'x', 'Cancel'); label(saveBtn, 'check', 'Save favourite');

  // ---------- list ----------
  function render(data) {
    max = data.max;
    countEl.textContent = data.favorites.length + ' of ' + max + ' saved';
    newBtn.disabled = data.favorites.length >= max;
    listEl.textContent = '';
    if (!data.favorites.length) {
      var em = h('div', { class: 'card empty-msg' });
      if (window.PregoIcons) em.appendChild(h('div', { class: 'empty-ico' }, [window.PregoIcons.make('')]));
      em.appendChild(h('div', { text: 'No favourites yet. Tap “New favourite” to save your usual order.' }));
      listEl.appendChild(em);
      return;
    }
    if (!data.favorites.some(function (x) { return x.usual; })) {
      listEl.appendChild(h('div', { class: 'usual-hint', text: 'Tip: tap \u201cSet as my usual\u201d on the drink you order most. It then appears as a one-tap button on your Home page.' }));
    }
    data.favorites.forEach(function (f) {
      var c = h('article', { class: 'fav' + (f.available ? '' : ' fav-bad') + (f.usual ? ' fav-usual' : '') });
      c.appendChild(h('div', { class: 'fav-name', text: (f.usual ? '\u2605 ' : '') + f.name }, f.usual ? [h('span', { class: 'usual-tag', text: 'My usual' })] : []));
      if (f.available) {
        var ul = h('ul', { class: 'order-items' });
        f.items.forEach(function (it) {
          var li = h('li', { class: 'oi-row' });
          li.appendChild(rowPic(it));
          var txt = h('div', { class: 'oi-txt' }, [h('strong', { text: it.qty + ' × ' + it.name })]);
          if (it.options.length) txt.appendChild(h('div', { class: 'opts', text: it.options.join(' · ') }));
          li.appendChild(txt);
          if (it.price) li.appendChild(h('div', { class: 'oi-price', text: it.price }));      // only present when the shop shows prices
          ul.appendChild(li);
        });
        c.appendChild(ul);
        if (f.total) c.appendChild(h('div', { class: 'order-total', text: 'Total ' + f.total + ' \u00b7 pay at pick up' }));
      } else {
        c.appendChild(h('p', { class: 'fav-warn', text: 'An item in this favourite is no longer on the menu. Tap Edit to take it out or swap it for something else.' }));
      }
      var row = h('div', { class: 'fav-actions' });
      if (f.available) {
        var go = h('button', { type: 'button', class: 'btn needs-ordering' }); label(go, 'bag', 'Order now');
        go.addEventListener('click', function () {
          if (Prego.blocked) { Prego.say(Prego.message); return; }
          if (!window.confirm('Order “' + f.name + '” now?' + (f.total ? '\n\nTotal ' + f.total + ' (pay at pick up)' : ''))) return;
          go.disabled = true; label(go, 'bag', 'Sending…');
          api('POST', '/api/favorites/' + f.id + '/order').then(function (res) {
            go.disabled = false; label(go, 'bag', 'Order now');
            if (Prego.handle(res)) return;
            flash(res.ok ? 'Order #' + res.d.order_id + ' sent! See it in View Orders.' : (res.d.error || 'Could not place order'));
            if (res.ok) document.dispatchEvent(new CustomEvent('prego:order-placed'));
          }).catch(function () { go.disabled = false; label(go, 'bag', 'Order now'); flash('No connection. Check your internet and try again.'); });
        });
        row.appendChild(go);
      }
      if (f.usual) {
        c.appendChild(h('div', { class: 'usual-note' }, [h('strong', { text: '\u2605 This is your usual.' }), document.createTextNode(' It shows as a one-tap \u201cOrder my usual\u201d button on your Home page.')]));
      }
      var ub = h('button', { type: 'button', class: 'btn usual-btn' + (f.usual ? ' btn-ghost' : ' btn-usual') }); label(ub, 'star', f.usual ? 'Remove as my usual' : 'Set as my usual', !!f.usual);
      ub.addEventListener('click', function () {
        ub.disabled = true;
        api('POST', '/api/favorites/' + f.id + '/usual').then(function (res) {
          if (res.ok) { flash(res.d.usual ? '\u201c' + res.d.name + '\u201d is now your usual \u2013 find it on your Home page' : 'Usual cleared'); load(); }
          else { ub.disabled = false; flash(res.d.error || 'Could not update'); }
        }).catch(function () { ub.disabled = false; flash('No connection. Check your internet and try again.'); });
      });
      c.appendChild(ub);
      var ed = h('button', { type: 'button', class: 'btn btn-ghost' }); label(ed, 'pencil', 'Edit');
      ed.addEventListener('click', function () {
        ed.disabled = true;
        api('GET', '/api/favorites/' + f.id + '/edit').then(function (res) {
          ed.disabled = false;
          if (!res.ok) { flash(res.d.error || 'Could not open this favourite'); return; }
          openSheet(res.d);
          if (res.d.dropped) flash(res.d.dropped + (res.d.dropped === 1 ? ' item is' : ' items are') + ' no longer on the menu and left out. Add something else, then save.');
        }).catch(function () { ed.disabled = false; flash('No connection. Check your internet and try again.'); });
      });
      row.appendChild(ed);
      var del = h('button', { type: 'button', class: 'btn btn-ghost px-danger' }); label(del, 'trash', 'Delete');
      del.addEventListener('click', function () {
        if (!window.confirm('Delete “' + f.name + '”?')) return;
        api('DELETE', '/api/favorites/' + f.id).then(function (res) { if (res.ok) { flash('Deleted'); load(); } else flash(res.d.error || 'Could not delete'); });
      });
      row.appendChild(del);
      c.appendChild(row);
      listEl.appendChild(c);
    });
  }
  function load() {
    return fetch('/api/favorites', { credentials: 'same-origin', cache: 'no-store' }).then(function (r) { return r.json(); }).then(render)
      .catch(function () { listEl.textContent = 'Could not load favourites. Please refresh.'; });
  }

  // ---------- new favourite ----------
  function renderDraft() {
    draftEl.textContent = '';
    if (!draft.length) { draftEl.appendChild(h('div', { class: 'muted', text: 'Nothing added yet – pick a drink or some food below.' })); return; }
    draft.forEach(function (l, i) {
      draftEl.appendChild(h('div', { class: 'line' }, [
        h('div', { class: 'line-txt oi-row' }, [rowPic(l), h('div', { class: 'oi-txt' }, [h('strong', { text: l.qty + ' × ' + l.name }), h('div', { class: 'muted', text: l.food ? '' : (l._desc != null ? l._desc : B.describe(l)) })]),
          typeof l.cents === 'number' ? h('div', { class: 'oi-price', text: B.fmt(l.cents) }) : null]),
        (function () { var rb = h('button', { type: 'button', class: 'btn btn-small btn-ghost px-danger', onclick: function () { draft.splice(i, 1); renderDraft(); } }); label(rb, 'x', 'Remove'); return rb; })()]));
    });
    var sum = 0, all = draft.every(function (l) { if (typeof l.cents !== 'number') return false; sum += l.cents; return true; });
    if (all) draftEl.appendChild(h('div', { class: 'order-total', text: 'Total ' + B.fmt(sum) }));
  }
  function openSheet(pre) {             // pre = a saved favourite to change (from the edit endpoint); none = a new one
    editId = pre ? pre.id : null;
    titleEl.textContent = pre ? 'Edit favourite' : 'New favourite';
    label(saveBtn, 'check', pre ? 'Save changes' : 'Save favourite');
    draft = pre ? pre.items.map(function (i) {
      var line = { name: i.name, qty: i.qty, food: !!i.food, section: i.section || '', photo: i.photo || null, cents: typeof i.cents === 'number' ? i.cents : undefined, _desc: i.desc };
      if (i.food) {                      // a food line is rebuilt like a new one, so adding more of it merges and the quantity follows
        line.foodId = i.payload.food_id;
        if (typeof i.cents === 'number') line.unit = i.cents / i.qty;
      } else line._payload = i.payload;  // a drink keeps exactly the choices it was saved with
      return line;
    }) : [];
    nameIn.value = pre ? pre.name : ''; renderDraft(); sheet.hidden = false; saveBtn.disabled = false;
    if (menuLoaded) { document.getElementById('favSearch').value = ''; if (applySearch) applySearch(); showDrinks(); return; }
    menuEl.textContent = 'Loading menu…';
    fetch('/api/menu', { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (menu) {
      menuEl.textContent = '';
      var cat = menu.categories[0]; if (!cat) return;
      cat.products.forEach(function (p) {
        menuEl.appendChild(B.card(p, menu, function (line) { draft.push(line); renderDraft(); flash('Added ' + line.qty + ' × ' + line.name); }));
      });
      applySearch = B.attachSearch(document.getElementById('favSearch'), menuEl);
      // the Food pill is greyed out until the shop has food, then it switches this list between drinks and food
      var foodPane = document.getElementById('favFood');
      B.foodSwitch({
        foods: menu.food || [], extra: menu.sections || [], order: menu.pill_order, pricesOn: !!menu.prices_on, tabC: document.getElementById('favTabCoffee'), tabF: document.getElementById('favTabFood'),
        list: foodPane, drinkEls: [menuEl, document.getElementById('favSearch')], addText: 'Add to favourite',
        onAdd: function (line) { B.addFoodLine(draft, line); renderDraft(); flash('Added ' + line.qty + ' × ' + line.name); }
      });
      showDrinks = function () { document.getElementById('favTabCoffee').click(); };
      menuLoaded = true;
    }).catch(function () { menuEl.textContent = 'Could not load the menu.'; });
  }
  function closeSheet() { sheet.hidden = true; }
  newBtn.addEventListener('click', function () { openSheet(); });
  document.getElementById('favCancel').addEventListener('click', closeSheet);
  sheet.addEventListener('click', function (e) { if (e.target === sheet) closeSheet(); });
  saveBtn.addEventListener('click', function () {
    if (!nameIn.value.trim()) { flash('Please give your favourite a name'); nameIn.focus(); return; }
    if (!draft.length) { flash('Add at least one item'); return; }
    saveBtn.disabled = true;
    var items = draft.map(function (l) { return l._payload || B.payload(l); });
    api(editId ? 'PUT' : 'POST', editId ? '/api/favorites/' + editId : '/api/favorites', { name: nameIn.value, items: items }).then(function (res) {
      saveBtn.disabled = false;
      if (!res.ok) { flash(res.d.error || 'Could not save'); return; }
      closeSheet(); flash((editId ? 'Updated “' : 'Saved “') + res.d.name + '”'); load();
    }).catch(function () { saveBtn.disabled = false; flash('No connection. Check your internet and try again.'); });
  });
  load();
})();
