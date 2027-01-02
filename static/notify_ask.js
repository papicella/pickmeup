(function () {
  /* Gentle one-tap offers for customers (never for staff), asked when the answer is obviously useful:
       1. right after they place an order: "Want a buzz the moment your order is ready?"
       2. on Home, once they have had an order and have a usual: "Remind me each morning to order my usual?"
     Nothing is switched on without a tap. "No thanks" is remembered on this phone for 30 days, and nothing is shown
     when the phone cannot do notifications or has blocked them (the Alerts page explains that case). */
  var DAYS30 = 30 * 24 * 3600 * 1000;
  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  var shop = (document.body.getAttribute('data-shop') || 'this app');

  function snoozed(key) { try { var t = parseInt(localStorage.getItem(key) || '0', 10); return t && Date.now() - t < DAYS30; } catch (e) { return false; } }
  function snooze(key) { try { localStorage.setItem(key, String(Date.now())); } catch (e) {} }
  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  function b64ToBytes(s) {
    var p = '='.repeat((4 - s.length % 4) % 4), b = (s + p).replace(/-/g, '+').replace(/_/g, '/'), raw = atob(b), out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  // Same steps as the Alerts page: ask the phone for permission (this runs from a tap), then save the phone's address.
  function setUpPhone() {
    return Notification.requestPermission().then(function (perm) {
      if (perm !== 'granted') throw new Error('not allowed');
      return api('GET', '/api/push/key').then(function (k) {
        if (!k.ok) throw new Error('no key');
        return navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {}).then(function () { return navigator.serviceWorker.ready; })
          .then(function (reg) {
            return reg.pushManager.getSubscription().then(function (old) {
              return old || reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(k.d.key) });
            });
          });
      });
    }).then(function (sub) { return api('POST', '/api/push/subscribe', sub.toJSON()); })
      .then(function (res) { if (!res.ok) throw new Error('not saved'); });
  }
  // Can this phone be asked right now? 'ask' = yes, 'ios-home' = iPhone in Safari (needs the Home Screen app first), '' = no
  function canAsk() {
    if (ios && !standalone) return 'ios-home';
    if (!supported || Notification.permission === 'denied') return '';
    return 'ask';
  }

  /* One offer: title, text, a yes button, a no button. onYes returns a promise; resolves to the "done" message. */
  function offer(o, host) {
    var box = h('div', o.cls);
    box.setAttribute('role', 'region'); box.setAttribute('aria-label', o.title);
    box.appendChild(h('strong', 'ask-title', o.title));
    var msg = h('p', 'ask-text', o.text); box.appendChild(msg);
    var row = h('div', 'ask-btns'), yes = h('button', 'btn btn-small', o.yes), no = h('button', 'btn btn-small btn-ghost', 'No thanks');
    yes.type = 'button'; no.type = 'button'; row.appendChild(yes); row.appendChild(no); box.appendChild(row);
    function close() { if (box.parentNode) box.parentNode.removeChild(box); }
    no.addEventListener('click', function () { snooze(o.key); close(); });
    yes.addEventListener('click', function () {
      yes.disabled = true; yes.textContent = 'Setting up…';
      o.onYes().then(function (done) {
        msg.textContent = done; row.hidden = true; setTimeout(close, 3500); paintPills();
      }).catch(function () {
        yes.disabled = false; yes.textContent = o.yes;
        msg.textContent = 'That did not go through. You can turn it on any time under Alerts in the menu.';
        snooze(o.key);
      });
    });
    host(box);
    return box;
  }

  // ---- the two status badges on Home: what is on right now (this phone must also allow notifications) ----
  function paintPills() {
    var pr = document.getElementById('pillReady'), pm = document.getElementById('pillRem');
    if (!pr || !pm) return;
    function paint(el, name, url) {
      var allowed = supported && Notification.permission === 'granted';
      return api('GET', url).then(function (r) {
        var on = !!(r.ok && r.d.on) && allowed;
        el.className = 'pill ' + (on ? 'on' : 'off');
        el.textContent = name + (on ? ' ON' : ' OFF');
      }).catch(function () { el.textContent = name; });
    }
    paint(pr, 'Order ready alert', '/api/ready-push');
    paint(pm, 'Morning reminder', '/api/reminders');
  }
  paintPills();

  // ---- 1. after an order is placed: the "order ready" buzz ----
  var readyShown = false;
  function askReady() {
    if (readyShown || snoozed('pregoAskReady')) return;
    var mode = canAsk(); if (!mode) return;
    api('GET', '/api/ready-push').then(function (r) {
      if (!r.ok || r.d.on || readyShown) return;
      readyShown = true;
      var iosMode = mode === 'ios-home';
      var box = offer({
        key: 'pregoAskReady', cls: 'ask-card',
        title: 'Want a buzz when your order is ready?',
        text: iosMode ? 'On an iPhone this works once ' + shop + ' is saved to your Home Screen. Tap below for the steps.'
                      : 'We can send a notification the moment it is ready, even if your phone is locked.',
        yes: iosMode ? 'Show me how' : 'Yes, buzz me',
        onYes: function () {
          if (iosMode) { var b = document.getElementById('installBtn'); if (b) b.click(); return Promise.resolve('Follow the steps, then turn on “Order ready alert” under Alerts.'); }
          return setUpPhone().then(function () { return api('POST', '/api/ready-push', { on: true }); })
            .then(function (res) { if (!res.ok) throw new Error('no'); return 'Done. We will buzz you the moment your order is ready.'; });
        }
      }, function (el) { document.body.appendChild(el); });
    }).catch(function () {});
  }
  // Ask after the customer taps Done on the Order sent box, so the two never fight for the screen.
  var placed = false;
  document.addEventListener('prego:order-placed', function () { placed = true; });
  document.addEventListener('prego:order-sheet-closed', function () { if (placed) { placed = false; setTimeout(askReady, 500); } });

  // ---- 2. on Home: the morning reminder, once they have had an order and have a usual ----
  var slot = document.getElementById('remAsk');
  if (slot && !snoozed('pregoAskRem') && canAsk() === 'ask') {
    api('GET', '/api/reminders').then(function (r) {
      if (!r.ok || r.d.on || !r.d.has_usual) return;
      var when = slot.getAttribute('data-when') || '';
      offer({
        key: 'pregoAskRem', cls: 'ask-inline',
        title: 'Skip the queue tomorrow?',
        text: 'Want a reminder ' + when + ' to order your usual? One a day at most, and none if you have already ordered.',
        yes: 'Yes, remind me',
        onYes: function () {
          return setUpPhone().then(function () { return api('POST', '/api/reminders', { on: true }); })
            .then(function (res) { if (!res.ok) throw new Error('no'); return 'Done. Your reminder is on. You can turn it off any time under Alerts.'; });
        }
      }, function (el) { slot.appendChild(el); slot.hidden = false; });
    }).catch(function () {});
  }
})();
