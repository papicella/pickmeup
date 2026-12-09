(function () {
  /* Morning order reminder (off until the customer turns it on). Turning it on asks the phone for
     permission, saves the phone's notification address, then switches the reminder on. */
  var card = document.getElementById('remCard');
  if (!card) return;
  var $ = function (id) { return document.getElementById(id); };
  var shop = card.getAttribute('data-shop') || 'this site';
  var timeText = card.getAttribute('data-time') || '', daysText = card.getAttribute('data-days') || '';
  var statusEl = $('remStatus'), toggle = $('remToggle'), labelEl = $('remLabel'), rowEl = $('remSwitchRow'),
      iosBox = $('remIos'), howBtn = $('remHow'), testBtn = $('remTest');
  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  var state = null;

  function say(msg) { statusEl.textContent = msg; }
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

  function paint() {
    // iPhone / iPad in Safari (not the Home Screen app): notifications are not available, explain the way round it
    if (ios && !standalone) {
      show(iosBox, true); show(rowEl, false); show(testBtn, false);
      say('Reminders are not on yet. Follow the steps above.');
      return;
    }
    show(iosBox, false);
    if (!supported) {
      show(rowEl, false); show(testBtn, false);
      say(ios ? 'This iPhone cannot show notifications from the Home Screen app. You need iOS 16.4 or newer: open Settings → General → Software Update.'
              : 'This browser cannot show notifications. Try Chrome or Safari on your phone.');
      return;
    }
    if (Notification.permission === 'denied') {
      show(rowEl, false); show(testBtn, false); say(blockedHelp()); return;
    }
    show(rowEl, true);
    var on = !!(state && state.on) && Notification.permission === 'granted';
    toggle.checked = on;
    labelEl.textContent = on ? 'Reminder is ON' : 'Reminder is OFF';
    show(testBtn, on);
    if (!on) { say('Off. Switch it on to get a reminder at ' + timeText + ' ' + daysText + '.'); return; }
    if (state && !state.has_usual) {
      say('On, but you have not chosen your usual yet, so no reminder can be sent. Open Favourites and mark one as “My usual”.');
    } else {
      say('On. You will get a reminder at ' + timeText + ' ' + daysText + (state && state.usual ? ' for your usual: ' + state.usual + '.' : '.') + ' None if you have already ordered.');
    }
  }

  function load() {
    return api('GET', '/api/reminders').then(function (res) { if (res.ok) state = res.d; paint(); }).catch(paint);
  }

  function turnOn() {
    say('Setting up…'); toggle.disabled = true;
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
    }).then(function (sub) {
      return api('POST', '/api/push/subscribe', sub.toJSON());
    }).then(function (res) {
      if (!res.ok) throw new Error(res.d.error || 'The site could not save this phone');
      return api('POST', '/api/reminders', { on: true });
    }).then(function (res) {
      if (!res.ok) throw new Error(res.d.error || 'Could not turn the reminder on');
      state = res.d;
    });
  }

  toggle.addEventListener('change', function () {
    if (toggle.checked) {
      turnOn().catch(function (e) {
        paint(); say(e && e.message === 'blocked' ? blockedHelp() : 'Could not turn the reminder on: ' + (e && e.message ? e.message : e));
        toggle.checked = false;
      }).then(function () { toggle.disabled = false; paint(); });
    } else {
      api('POST', '/api/reminders', { on: false }).then(function (res) { if (res.ok) state = res.d; paint(); });
    }
  });

  testBtn.addEventListener('click', function () {
    testBtn.disabled = true; var old = testBtn.textContent; testBtn.textContent = 'Sending…';
    api('POST', '/api/reminders/test').then(function (res) {
      testBtn.disabled = false; testBtn.textContent = old;
      if (!res.ok) { say(res.d.error || 'The test failed.'); return; }
      say(res.d.sent ? 'Test sent. It should arrive in a few seconds (lock the phone to see it as a normal notification).'
                     : 'The test could not be delivered (' + (res.d.error || 'unknown') + '). Try switching the reminder off and on again.');
    }).catch(function () { testBtn.disabled = false; testBtn.textContent = old; say('Network error – please try again.'); });
  });

  // "Show me how" opens the same Add to Home Screen steps as the button in the header
  if (howBtn) howBtn.addEventListener('click', function () { var b = $('installBtn'); if (b) b.click(); });

  paint();
  load();
})();
