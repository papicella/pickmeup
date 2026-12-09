(function () {
  /* Phone notifications for admins. Runs on every admin page: it registers the background script and
     quietly keeps this phone's address up to date. The buttons only exist on the Alerts page. */
  var $ = function (id) { return document.getElementById(id); };
  var statusEl = $('pushStatus'), onBtn = $('pushEnable'), testBtn = $('pushTest'), laterBtn = $('pushTestLater'), offBtn = $('pushOff'), helpEl = $('pushHelp');
  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var standalone = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  var android = /Android/.test(ua);
  var shopName = (statusEl && statusEl.getAttribute('data-shop')) || 'this site';
  // What to do when the browser says notifications are blocked (the steps differ by device)
  function blockedHelp() {
    if (ios) return 'Notifications are blocked for ' + shopName + ' on this phone. Open the iPhone Settings app → Notifications → ' + shopName + ' and turn Allow Notifications on, then come back here.';
    if (android) return 'Notifications are blocked for ' + shopName + ' on this phone. In Chrome tap the ⋮ menu → Settings → Site settings → Notifications (or tap the padlock next to the address, then Permissions) and allow this site, then reload this page. If you are in a private (Incognito) tab, open the site in a normal tab instead.';
    return 'Notifications are blocked for this site in this browser. Click the icon at the left of the address bar (a padlock or sliders), set Notifications to Allow, then reload this page. Private / Incognito windows never allow notifications, so use a normal window. Also check your computer’s notification settings for the browser.';
  }
  var supported = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;

  function say(msg) { if (statusEl) statusEl.textContent = msg; }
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
  function send(sub) {
    return api('POST', '/admin/api/push/subscribe', sub.toJSON()).then(function (res) {
      if (res.ok) { try { sessionStorage.setItem(SYNCED, sub.endpoint); } catch (e) {} }
      return res;
    });
  }
  var SYNCED = 'pregoPushSynced';   // the phone address the site already has, so pages do not keep re-sending it

  // register the background script only if it is not already registered (the browser re-checks it for updates itself)
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.getRegistration('/').then(function (reg) {
      if (!reg) return navigator.serviceWorker.register('/sw.js', { scope: '/' });
    }).catch(function () {});
  }
  if (!supported) {
    if (!statusEl) return;
    if (ios && !standalone) {
      say('To get notifications on an iPhone, first add this site to your Home Screen: tap the Share button, then “Add to Home Screen”. Open ' + shopName + ' from the new Home Screen icon, sign in, and come back to this page.');
    } else {
      say('This browser cannot show phone notifications. On an iPhone use Safari and add the site to the Home Screen (iOS 16.4 or newer).');
    }
    show(onBtn, false); show(testBtn, false); show(laterBtn, false); show(offBtn, false);
    return;
  }

  function current() { return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription().then(function (sub) { return { reg: reg, sub: sub }; }); }); }

  function paint() {
    if (!statusEl) return Promise.resolve();
    return current().then(function (c) {
      var perm = Notification.permission;
      if (perm === 'denied') {
        say(blockedHelp());
        show(onBtn, false); show(testBtn, false); show(laterBtn, false); show(offBtn, false); return;
      }
      var on = perm === 'granted' && !!c.sub;
      say(on ? 'On – this phone will get a notification (with the phone’s alert sound) for every new order, even when the screen is locked.'
             : 'Off – tap “Turn on phone notifications” to get an alert on this phone when an order comes in, even when it is locked.');
      show(onBtn, !on); show(testBtn, on); show(laterBtn, on); show(offBtn, on);
    });
  }

  function enable() {
    onBtn.disabled = true; say('Setting up…');
    // permission must be asked straight from the tap
    Notification.requestPermission().then(function (perm) {
      if (perm !== 'granted') { onBtn.disabled = false; return paint(); }
      return api('GET', '/admin/api/push/key').then(function (k) {
        if (!k.ok) throw new Error(k.d.error || 'Could not get the site key');
        return navigator.serviceWorker.ready.then(function (reg) {
          return reg.pushManager.getSubscription().then(function (old) {
            return old || reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(k.d.key) });
          });
        });
      }).then(function (sub) { return send(sub); }).then(function (res) {
        onBtn.disabled = false;
        if (!res.ok) throw new Error(res.d.error || 'The site could not save this phone');
        return paint();
      });
    }).catch(function (e) { onBtn.disabled = false; paint().then(function () { say('Could not turn notifications on: ' + (e && e.message ? e.message : e)); }); });
  }

  // The push service says this phone's saved address is dead (410): drop it, subscribe afresh, save the new one.
  function healPhone() {
    return api('GET', '/admin/api/push/key').then(function (k) {
      if (!k.ok) throw new Error('no key');
      return navigator.serviceWorker.ready.then(function (reg) {
        return reg.pushManager.getSubscription().then(function (old) {
          var drop = old ? api('POST', '/admin/api/push/unsubscribe', { endpoint: old.endpoint }).then(function () { return old.unsubscribe(); }) : Promise.resolve();
          return drop.then(function () { return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(k.d.key) }); });
        });
      });
    }).then(function (sub) { return send(sub); });
  }

  function test(retried) {
    testBtn.disabled = true; var old = testBtn.textContent; testBtn.textContent = 'Sending…';
    api('POST', '/admin/api/push/test').then(function (res) {
      testBtn.disabled = false; testBtn.textContent = old;
      if (res.ok && res.d.gone && !retried) {      // dead address: renew it once and try again
        say('This phone’s notification address had expired. Renewing it…');
        return healPhone().then(function () { test(true); }).catch(function () { say('Could not renew the notification address. Try “Turn off on this phone”, then turn it on again.'); });
      }
      if (!res.ok) { say(res.d.error || 'Test failed'); return; }
      say(res.d.sent ? 'Test sent – lock the phone and it should arrive in a few seconds. If nothing shows, check the Focus / silent settings.'
                     : 'The test could not be delivered (' + (res.d.error || 'unknown') + '). Try turning notifications off and on again.');
    }).catch(function () { testBtn.disabled = false; testBtn.textContent = old; say('Network error – please try again.'); });
  }

  function testLater() {
    laterBtn.disabled = true;
    api('POST', '/admin/api/push/test', { delay: 20 }).then(function (res) {
      if (!res.ok) { laterBtn.disabled = false; say(res.d.error || 'Test failed'); return; }
      say('Lock the phone now. A test notification will be sent in 20 seconds. If it appears on the locked screen, order notifications will too.');
      setTimeout(function () { laterBtn.disabled = false; }, 25000);
    }).catch(function () { laterBtn.disabled = false; say('Network error – please try again.'); });
  }

  function disable() {
    current().then(function (c) {
      if (!c.sub) return paint();
      var endpoint = c.sub.endpoint;
      try { sessionStorage.removeItem(SYNCED); } catch (e) {}
      return api('POST', '/admin/api/push/unsubscribe', { endpoint: endpoint }).then(function () { return c.sub.unsubscribe(); }).then(paint);
    });
  }

  if (onBtn) onBtn.addEventListener('click', enable);
  if (testBtn) testBtn.addEventListener('click', function () { test(false); });
  if (laterBtn) laterBtn.addEventListener('click', testLater);
  if (offBtn) offBtn.addEventListener('click', disable);

  // If this phone is already set up, tell the site its current address - once per app session, or when it changes.
  if (Notification.permission === 'granted') {
    current().then(function (c) {
      var known = null; try { known = sessionStorage.getItem(SYNCED); } catch (e) {}
      if (c.sub && known !== c.sub.endpoint) send(c.sub).catch(function () {});
    }).catch(function () {});
  }
  paint();
})();
