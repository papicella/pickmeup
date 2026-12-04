(function () {
  /* Permanent "Add to Home Screen" button in the header. Shows the steps for the visitor's phone.
     It disappears by itself once Prego is opened from the Home Screen (already installed). */
  var btn = document.getElementById('installBtn'), sheet = document.getElementById('installSheet');
  if (!btn || !sheet) return;
  var installed = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  if (installed) return;

  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  var iosBox = document.getElementById('insIos'), andBox = document.getElementById('insAndroid'), now = document.getElementById('insInstall');
  if (ios) iosBox.hidden = false; else if (android) andBox.hidden = false; else { iosBox.hidden = false; andBox.hidden = false; }
  btn.hidden = false;

  function open() { sheet.hidden = false; }
  function close() { sheet.hidden = true; }
  btn.addEventListener('click', open);
  document.getElementById('insClose').addEventListener('click', close);
  sheet.addEventListener('click', function (e) { if (e.target === sheet) close(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') close(); });

  // Android Chrome can offer a real one-tap install when it decides the app is installable
  var deferred = null;
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; now.hidden = false; });
  now.addEventListener('click', function () {
    if (!deferred) return;
    deferred.prompt();
    deferred.userChoice.then(function (c) { if (c && c.outcome === 'accepted') close(); deferred = null; now.hidden = true; });
  });
  window.addEventListener('appinstalled', function () { close(); btn.hidden = true; });
})();
