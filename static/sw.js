/* Prego Cafe background script. It lets an admin's phone show "New order" notifications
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
    icon: '/static/icons/icon-192.png',
    badge: '/static/icons/icon-192.png',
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
