(function () {
  var form = document.getElementById('regForm');
  var user = document.getElementById('regUser'), userMsg = document.getElementById('userMsg');
  var mobile = document.getElementById('regMobile'), mobileMsg = document.getElementById('mobileMsg');
  var nameIn = document.getElementById('regName'), nameMsg = document.getElementById('nameMsg');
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

  // ---- name: required
  function nameProblem() { return nameIn.value.trim() ? '' : 'Please enter your name.'; }
  nameIn.addEventListener('blur', function () { show(nameMsg, nameIn, nameProblem(), false); });
  nameIn.addEventListener('input', function () { if (nameMsg.textContent) show(nameMsg, nameIn, nameProblem(), false); });

  // ---- mobile: Australian mobiles only (04.. or +61 4..), same rules as the server
  function mobileProblem() {
    var v = mobile.value.replace(/\s+/g, ' ').trim();
    if (!v) return '';                      // optional: blank is fine
    if (!/^\+?[0-9 ()-]+$/.test(v)) return 'Please enter an Australian mobile number, like 0412 345 678.';
    var d = v.replace(/[\s()-]/g, '');
    if (d.indexOf('+61') === 0) d = '0' + d.slice(3).replace(/^0+/, '');
    else if (d.indexOf('61') === 0 && d.length === 11) d = '0' + d.slice(2);
    return /^04\d{8}$/.test(d) ? '' : 'Please enter an Australian mobile number, like 0412 345 678.';
  }
  mobile.addEventListener('blur', function () { show(mobileMsg, mobile, mobileProblem(), false); });
  mobile.addEventListener('input', function () { if (mobileMsg.textContent) show(mobileMsg, mobile, mobileProblem(), false); });

  form.addEventListener('submit', function (e) {
    var mp = mobileProblem(), np = nameProblem();
    show(mobileMsg, mobile, mp, false); show(nameMsg, nameIn, np, false);
    if (userOk === false) { e.preventDefault(); user.focus(); return; }
    if (np) { e.preventDefault(); nameIn.focus(); return; }
    if (mp) { e.preventDefault(); mobile.focus(); return; }
    if (!form.checkValidity()) { e.preventDefault(); form.reportValidity(); }
  });
  if (user.value) checkUser(true);                // page re-shown after an error: re-check what was typed
})();
