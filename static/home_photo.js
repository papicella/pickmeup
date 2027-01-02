(function () {
  /* Settings > Home page photo (admins only). The photo is shrunk and turned into a JPEG here in the browser first,
     so a 10 MB phone photo uploads in a moment and the Home page stays fast. */
  var card = document.getElementById('homePhoto');
  if (!card) return;
  var file = document.getElementById('photoFile'), choose = document.getElementById('photoChoose'), remove = document.getElementById('photoRemove');
  var prev = document.getElementById('photoPrev'), status = document.getElementById('photoStatus');
  var MAX_WIDTH = 1200, MAX_BYTES = 500 * 1024;
  function say(t) { status.textContent = t; }
  function show(url) {
    prev.innerHTML = '';
    if (url) { var im = document.createElement('img'); im.alt = 'Your current Home page photo'; im.src = url; prev.appendChild(im); }
    prev.hidden = !url; remove.hidden = !url;
    choose.textContent = url ? 'Change photo' : 'Choose photo';
  }
  function shrink(f, done) {
    var url = URL.createObjectURL(f), img = new Image();
    img.onload = function () {
      URL.revokeObjectURL(url);
      var w = img.naturalWidth, h = img.naturalHeight;
      if (!w || !h) return done(null);
      var s = Math.min(1, MAX_WIDTH / w), cw = Math.round(w * s), ch = Math.round(h * s);
      var cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
      var cx = cv.getContext('2d'); cx.fillStyle = '#fff'; cx.fillRect(0, 0, cw, ch); cx.drawImage(img, 0, 0, cw, ch);
      var q = 0.82;
      (function tryQ() {
        cv.toBlob(function (b) {
          if (!b) return done(null);
          if (b.size > MAX_BYTES && q > 0.5) { q -= 0.1; return tryQ(); }
          done(b);
        }, 'image/jpeg', q);
      })();
    };
    img.onerror = function () { URL.revokeObjectURL(url); done(null); };
    img.src = url;
  }
  choose.addEventListener('click', function () { file.click(); });
  file.addEventListener('change', function () {
    var f = file.files && file.files[0];
    file.value = '';
    if (!f) return;
    say('Preparing your photo…'); choose.disabled = true;
    shrink(f, function (blob) {
      if (!blob) { choose.disabled = false; return say('We could not read that photo. Please try a JPEG or PNG picture.'); }
      say('Saving…');
      fetch('/admin/api/home-photo', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'image/jpeg' }, body: blob })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
        .then(function (res) {
          choose.disabled = false;
          if (!res.ok) return say(res.d.error || 'Could not save. Please try again.');
          show(res.d.photo); say('Saved. Customers see it on their Home page the next time it loads.');
        })
        .catch(function () { choose.disabled = false; say('No connection. Check your internet and try again.'); });
    });
  });
  remove.addEventListener('click', function () {
    say('Removing…');
    fetch('/admin/api/home-photo', { method: 'DELETE', credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw 0; show(null); say('Removed. The Home page is back to its plain look.'); })
      .catch(function () { say('Could not remove it. Please try again.'); });
  });
})();
