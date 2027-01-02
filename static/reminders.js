(function () {
  /* Customer phone notifications (both OFF until the customer turns them on):
       1. the morning reminder to order their usual
       2. "your order is ready"
     Turning either on asks the phone for permission and saves the phone's notification address once. */
  var card = document.getElementById('remCard');
  if (!card) return;
  var $ = function (id) { return document.getElementById(id); };
  var shop = card.getAttribute('data-shop') || 'this site';
  var timeText = card.getAttribute('data-time') || '', daysText = card.getAttribute('data-days') || '';
  var iosBox = $('remIos'), howBtn = $('remHow'), general = $('remGeneral');
  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

  function show(el, on) { if (el) el.hidden = !on; }
  function api(method, url, body) {
    return fetch(url, { method: method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); });
  }
  function b64ToBytes(s) {
    var p = '='.repeat((4 - s.length % 4) % 4), b = (s + p).replace(/-/g, '+').replace(/_/g, '/'), raw = atob(b), out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }
  function blockedHelp() {
    if (ios) return 'Notifications are blocked for ' + shop + ' on this phone. Open the iPhone Settings app → Notifications → ' + shop + ' and turn Allow Notifications on, then come back here.';
    if (android) return 'Notifications are blocked for ' + shop + ' on this phone. In Chrome tap the ⋮ menu → Settings → Site settings → Notifications (or tap the padlock next to the address, then Permissions) and allow this site, then reload this page. In a private (Incognito) tab, open the site in a normal tab instead.';
    return 'Notifications are blocked for this site in this browser. Click the icon at the left of the address bar (a padlock or sliders), set Notifications to Allow, then reload this page. Private / Incognito windows never allow notifications, so use a normal window.';
  }

  // Save this phone's notification address (asks permission first). Resolves when the phone is saved.
  function setUpPhone() {
    return Notification.requestPermission().then(function (perm) {
      if (perm !== 'granted') throw new Error(perm === 'denied' ? 'blocked' : 'You did not allow notifications.');
      return api('GET', '/api/push/key').then(function (k) {
        if (!k.ok) throw new Error(k.d.error || 'Could not get the site key');
        return navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {}).then(function () { return navigator.serviceWorker.ready; })
          .then(function (reg) {
            return reg.pushManager.getSubscription().then(function (old) {
              return old || reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(k.d.key) });
            });
          });
      });
    }).then(function (sub) { return api('POST', '/api/push/subscribe', sub.toJSON()); })
      .then(function (res) { if (!res.ok) throw new Error(res.d.error || 'The site could not save this phone'); });
  }

  // The push service says this phone's saved address is dead (410): drop it, subscribe afresh, save the new one.
  function healPhone() {
    return api('GET', '/api/push/key').then(function (k) {
      if (!k.ok) throw new Error('no key');
      return navigator.serviceWorker.ready.then(function (reg) {
        return reg.pushManager.getSubscription().then(function (old) {
          var drop = old ? api('POST', '/api/push/unsubscribe', { endpoint: old.endpoint }).then(function () { return old.unsubscribe(); }) : Promise.resolve();
          return drop.then(function () { return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(k.d.key) }); });
        });
      });
    }).then(function (sub) { return api('POST', '/api/push/subscribe', sub.toJSON()); });
  }

  // One switch (the reminder or the ready alert)
  function Feature(o) {
    var f = { state: null, row: $(o.row), toggle: $(o.toggle), label: $(o.label), status: $(o.status), test: $(o.test) };
    f.say = function (m) { f.status.textContent = m; };
    f.paint = function () {
      var on = !!(f.state && f.state.on) && Notification.permission === 'granted';
      f.toggle.checked = on;
      f.label.textContent = on ? o.onText : o.offText;
      show(f.test, on);
      f.say(on ? o.onStatus(f.state) : o.offStatus);
    };
    f.load = function () { return api('GET', o.url).then(function (r) { if (r.ok) f.state = r.d; f.paint(); }).catch(f.paint); };
    f.toggle.addEventListener('change', function () {
      if (f.toggle.checked) {
        f.say('Setting up…'); f.toggle.disabled = true;
        setUpPhone().then(function () { return api('POST', o.url, { on: true }); }).then(function (res) {
          if (!res.ok) throw new Error(res.d.error || 'Could not turn it on');
          f.state = res.d;
        }).catch(function (e) {
          f.toggle.checked = false; f.paint();
          if (e && e.message === 'blocked') { render(); } else { f.say('Could not turn it on: ' + (e && e.message ? e.message : e)); }
        }).then(function () { f.toggle.disabled = false; f.paint(); });
      } else {
        api('POST', o.url, { on: false }).then(function (res) { if (res.ok) f.state = res.d; f.paint(); });
      }
    });
    function runTest(retried) {
      f.test.disabled = true; var old = f.test.textContent; f.test.textContent = 'Sending…';
      api('POST', o.url + '/test').then(function (res) {
        f.test.disabled = false; f.test.textContent = old;
        if (res.ok && res.d.gone && !retried) {     // dead address: renew it once and try again
          f.say('Alerts on this phone needed refreshing. Doing that now…');
          return healPhone().then(function () { return api('POST', o.url, { on: true }); }).then(function () { runTest(true); })
            .catch(function () { f.say('We could not refresh alerts on this phone. Switch this off and on again.'); });
        }
        if (!res.ok) { f.say(res.d.error || 'The test did not work. Please try again.'); return; }
        f.say(res.d.sent ? 'Test sent. It should arrive in a few seconds (lock the phone to see it as a normal notification).'
                         : 'The test could not be delivered (' + (res.d.error || 'unknown') + '). Try switching it off and on again.');
      }).catch(function () { f.test.disabled = false; f.test.textContent = old; f.say('No connection. Check your internet and try again.'); });
    }
    f.test.addEventListener('click', function () { runTest(false); });
    return f;
  }

  var rem = Feature({
    row: 'remRow', toggle: 'remToggle', label: 'remLabel', status: 'remStatus', test: 'remTest', url: '/api/reminders',
    onText: 'Morning reminder is ON', offText: 'Morning reminder is OFF',
    offStatus: 'Off. Switch it on to get a reminder at ' + timeText + ' ' + daysText + '.',
    onStatus: function (st) {
      if (st && !st.has_usual) return 'On, but you have not chosen your usual yet, so no reminder can be sent. Open Favourites and mark one as “My usual”.';
      return 'On. You will get a reminder at ' + timeText + ' ' + daysText + (st && st.usual ? ' for your usual: ' + st.usual + '.' : '.') + ' None if you have already ordered.';
    }
  });
  var ready = Feature({
    row: 'readyRow', toggle: 'readyToggle', label: 'readyLabel', status: 'readyStatus', test: 'readyTest', url: '/api/ready-push',
    onText: 'Order ready alert is ON', offText: 'Order ready alert is OFF',
    offStatus: 'Off. Switch it on to be told when your order is ready.',
    onStatus: function () { return 'On. You will get a notification when staff mark your order as ready.'; }
  });

  // What to show for this phone / browser
  function render() {
    // iPhone / iPad in Safari (not the Home Screen app): notifications are not available, explain the way round it
    if (ios && !standalone) {
      show(iosBox, true); show(general, false); show(rem.row, false); show(ready.row, false); return;
    }
    show(iosBox, false);
    if (!supported) {
      show(rem.row, false); show(ready.row, false); show(general, true);
      general.textContent = ios ? 'This iPhone cannot show notifications from the Home Screen app. You need iOS 16.4 or newer: open Settings → General → Software Update.'
                                : 'This browser cannot show notifications. Try Chrome or Safari on your phone.';
      return;
    }
    if (Notification.permission === 'denied') {
      show(rem.row, false); show(ready.row, false); show(general, true); general.textContent = blockedHelp(); return;
    }
    show(general, false); show(rem.row, true); show(ready.row, true);
    rem.paint(); ready.paint();
  }

  // "Show me how" opens the same Add to Home Screen steps as the button in the header
  if (howBtn) howBtn.addEventListener('click', function () { var b = $('installBtn'); if (b) b.click(); });

  render();
  rem.load().then(render); ready.load().then(render);
})();
