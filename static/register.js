(function () {
  var form = document.getElementById('regForm');
  var user = document.getElementById('regUser'), userMsg = document.getElementById('userMsg');
  var mobile = document.getElementById('regMobile'), mobileMsg = document.getElementById('mobileMsg');
  var userOk = null, timer = null, seq = 0;      // userOk: null = unknown, true/false after a check

  function show(el, input, text, good) {
    el.textContent = text || ''; el.className = 'field-msg' + (text ? (good ? ' ok' : ' bad') : '');
    input.classList.toggle('invalid', !!text && !good);
  }

  // ---- username: ask the server as they type, so "taken" shows before they fill in the rest
  function checkUser(now) {
    var v = user.value.trim();
    clearTimeout(timer); userOk = null; show(userMsg, user, '', true);
    if (v.length < 1) return;
    timer = setTimeout(function () {
      var mine = ++seq;
      fetch('/api/username-available?username=' + encodeURIComponent(v), { cache: 'no-store' })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (mine !== seq) return;              // an older answer; ignore it
          userOk = d.available; show(userMsg, user, d.available ? '✓ ' + d.message : d.message, d.available);
        }).catch(function () {});
    }, now ? 0 : 350);
  }
  user.addEventListener('input', function () { checkUser(false); });
  user.addEventListener('blur', function () { checkUser(true); });

  // ---- mobile: same rules as the server
  function mobileProblem() {
    var v = mobile.value.replace(/\s+/g, ' ').trim();
    if (!v) return 'Please enter your mobile number.';
    if (!/^\+?[0-9 ()-]+$/.test(v)) return 'Your mobile number can only contain numbers, spaces and a leading +.';
    var n = v.replace(/\D/g, '').length;
    if (n < 8 || n > 15) return 'Please enter a valid mobile number (for example 0412 345 678).';
    return '';
  }
  mobile.addEventListener('blur', function () { show(mobileMsg, mobile, mobileProblem(), false); });
  mobile.addEventListener('input', function () { if (mobileMsg.textContent) show(mobileMsg, mobile, mobileProblem(), false); });

  form.addEventListener('submit', function (e) {
    var mp = mobileProblem();
    show(mobileMsg, mobile, mp, false);
    if (userOk === false) { e.preventDefault(); user.focus(); return; }
    if (mp) { e.preventDefault(); mobile.focus(); return; }
    if (!form.checkValidity()) { e.preventDefault(); form.reportValidity(); }
  });
  if (user.value) checkUser(true);                // page re-shown after an error: re-check what was typed
})();
