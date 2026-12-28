/* Background script for order notifications. It lets an admin's phone show "New order" notifications
   even when the screen is locked and the site is closed. */
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });

self.addEventListener('push', function (e) {
  var d = {};
  try { d = e.data ? e.data.json() : {}; } catch (x) { d = { body: e.data ? e.data.text() : '' }; }
  // iPhones require every push to show a notification, so always show one.
  e.waitUntil(self.registration.showNotification(d.title || 'New order', {
    body: d.body || '',
    tag: d.tag || undefined,
    icon: d.icon || undefined,     // the shop's icon, sent with the message (this script cannot read the shop settings)
    badge: d.icon || undefined,
    vibrate: [300, 150, 300, 150, 300],   // buzz three times so a new order is hard to miss (Android)
    renotify: !!d.tag,                     // a repeat with the same tag (order still waiting) makes a sound and buzzes again, not a silent swap
    requireInteraction: true,              // stay on screen until tapped or dismissed (desktop browsers; Android keeps it in the shade anyway)
    data: { url: d.url || '/admin' }
  }));
});

self.addEventListener('notificationclick', function (e) {
  e.notification.close();
  var url = (e.notification.data && e.notification.data.url) || '/admin';
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (list) {
    for (var i = 0; i < list.length; i++) {
      if ('focus' in list[i]) { if ('navigate' in list[i]) { list[i].navigate(url).catch(function () {}); } return list[i].focus(); }
    }
    return self.clients.openWindow(url);
  }));
});
