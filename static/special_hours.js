(function () {
  /* Settings > Shop Hours > "Change hours for one day" (admins only): open at set times, or closed all day, for one date.
     It changes only that date; the normal weekly hours come back by themselves the next day. */
  var card = document.getElementById('specialCard');
  if (!card) return;
  var week = []; try { week = JSON.parse(card.getAttribute('data-week') || '[]'); } catch (e) { week = []; }
  var date = document.getElementById('spDate'), open = document.getElementById('spOpen'), times = document.getElementById('spTimes'), closed = document.getElementById('spClosed');
  var openT = document.getElementById('spOpenT'), closeT = document.getElementById('spCloseT');
  var save = document.getElementById('spSave'), status = document.getElementById('spStatus'), list = document.getElementById('spList'), none = document.getElementById('spNone');

  function setSel(sel, val) {
    for (var i = 0; i < sel.options.length; i++) if (sel.options[i].value === val) { sel.selectedIndex = i; return; }
  }
  function sync() { times.hidden = !open.checked; closed.hidden = open.checked; }
  function weekdayIndex(iso) {            // Monday = 0 ... Sunday = 6, like the server
    var p = iso.split('-'); var d = new Date(+p[0], +p[1] - 1, +p[2]); return (d.getDay() + 6) % 7;
  }
  function prefill() {
    // start from that date's one-day change if it has one, otherwise from the normal hours for that weekday
    var li = list.querySelector('li[data-date="' + date.value + '"]');
    if (li) {
      if (li.getAttribute('data-closed') === '1') { open.checked = false; }
      else { open.checked = true; var m = li.getAttribute('data-times'); if (m) { var t = m.split('|'); setSel(openT, t[0]); setSel(closeT, t[1]); } }
      sync(); return;
    }
    var w = date.value ? week[weekdayIndex(date.value)] : null;
    open.checked = true;
    if (w) { setSel(openT, w[0]); setSel(closeT, w[1]); } else { setSel(openT, '08:00'); setSel(closeT, '12:00'); }
    sync();
  }
  function render(items) {
    list.innerHTML = '';
    items.forEach(function (s) {
      var li = document.createElement('li');
      li.setAttribute('data-date', s.date); li.setAttribute('data-closed', s.closed ? '1' : '0'); li.setAttribute('data-text', s.text);
      if (s.times) li.setAttribute('data-times', s.times);
      var span = document.createElement('span'); var b = document.createElement('strong'); b.textContent = s.label; span.appendChild(b);
      if (s.today) { var em = document.createElement('em'); em.textContent = ' (today)'; span.appendChild(em); }
      span.appendChild(document.createElement('br'));
      var mu = document.createElement('span'); mu.className = 'muted'; mu.textContent = s.text; span.appendChild(mu);
      var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'btn btn-small btn-ghost sp-remove'; btn.textContent = 'Back to normal';
      li.appendChild(span); li.appendChild(btn); list.appendChild(li);
    });
    none.hidden = items.length > 0;
  }
  function post(body, done) {
    save.disabled = true;
    fetch('/admin/api/hours/special', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) { save.disabled = false; if (!res.ok) { status.textContent = res.d.error || 'Could not save. Please try again.'; return; } render(res.d.specials); done(res.d.specials); })
      .catch(function () { save.disabled = false; status.textContent = 'No connection. Check your internet and try again.'; });
  }
  function find(items, iso) { for (var i = 0; i < items.length; i++) if (items[i].date === iso) return items[i]; return null; }

  open.addEventListener('change', sync);
  date.addEventListener('change', function () { status.textContent = ''; prefill(); });
  save.addEventListener('click', function () {
    if (!date.value) { status.textContent = 'Please choose a date.'; return; }
    var body = { date: date.value };
    if (open.checked) { body.open = openT.value; body.close = closeT.value; } else { body.closed = true; }
    status.textContent = 'Saving…';
    post(body, function (items) { var s = find(items, date.value); status.textContent = s ? 'Saved. ' + s.label + ': ' + s.text + '. It applies straight away, for that day only.' : 'Saved.'; });
  });
  list.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.sp-remove') : null; if (!btn) return;
    var li = btn.parentNode; var iso = li.getAttribute('data-date');
    status.textContent = 'Saving…';
    post({ date: iso, remove: true }, function () { status.textContent = 'Back to normal hours for that day.'; if (date.value === iso) prefill(); });
  });
  prefill();
})();
