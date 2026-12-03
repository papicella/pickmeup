(function () {
  /* "Save to your phone" tip on the welcome page: shows the right steps for the visitor's phone,
     and goes away once the app is saved/opened from the Home Screen or the visitor dismisses it. */
  var card = document.getElementById('a2hs'); if (!card) return;
  var KEY = 'pregoA2hsDone';
  function dismissed() { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
  var installed = (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
  if (installed || dismissed()) return;

  var ua = navigator.userAgent || '';
  var ios = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var android = /Android/.test(ua);
  var iosBox = document.getElementById('a2hsIos'), andBox = document.getElementById('a2hsAndroid');
  if (ios) iosBox.hidden = false; else if (android) andBox.hidden = false; else { iosBox.hidden = false; andBox.hidden = false; }
  card.hidden = false;

  function hide() { card.hidden = true; }
  document.getElementById('a2hsDone').addEventListener('click', function () {
    try { localStorage.setItem(KEY, '1'); } catch (e) {}
    hide();
  });

  // Android Chrome can offer a real "Add to Home screen" button when it decides the app is installable
  var deferred = null, btn = document.getElementById('a2hsInstall');
  window.addEventListener('beforeinstallprompt', function (e) { e.preventDefault(); deferred = e; btn.hidden = false; });
  btn.addEventListener('click', function () {
    if (!deferred) return;
    deferred.prompt();
    deferred.userChoice.then(function (c) { if (c && c.outcome === 'accepted') hide(); deferred = null; btn.hidden = true; });
  });
  window.addEventListener('appinstalled', hide);
})();
