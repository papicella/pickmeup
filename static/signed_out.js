/* If this page is left open after the sign-in has ended (the session runs out, or the password is changed),
   the server answers its background checks with "signed out". From then on this page stops asking the server
   anything (so a forgotten tab no longer keeps the site awake) and shows a bar to sign in again. */
(function () {
  var realFetch = window.fetch, out = false;
  if (!realFetch) return;
  function showBar() {
    if (document.getElementById('signedOutBar')) return;
    var a = document.createElement('a');
    a.id = 'signedOutBar'; a.className = 'signed-out-bar'; a.href = '/login';
    a.textContent = 'You have been signed out. Tap here to sign in again.';
    document.body.appendChild(a);
  }
  window.fetch = function () {
    if (out) return Promise.reject(new TypeError('Signed out'));
    return realFetch.apply(this, arguments).then(function (r) {
      if (r.status === 401) {
        r.clone().json().then(function (d) { if (d && d.signed_out) { out = true; showBar(); } }).catch(function () {});
      }
      return r;
    });
  };
})();
