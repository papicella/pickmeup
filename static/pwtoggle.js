(function () {
  /* Adds a Show / Hide button to every password box on the page, so a mistyped password on a small phone keyboard is easy to spot. */
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    if (input.readOnly) return;
    var wrap = document.createElement('span'); wrap.className = 'pw-wrap';
    input.parentNode.insertBefore(wrap, input); wrap.appendChild(input);
    var btn = document.createElement('button'); btn.type = 'button'; btn.className = 'pw-toggle';
    btn.textContent = 'Show'; btn.setAttribute('aria-pressed', 'false'); btn.setAttribute('aria-label', 'Show password');
    btn.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Hide' : 'Show';
      btn.setAttribute('aria-pressed', show ? 'true' : 'false'); btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      input.focus();
    });
    wrap.appendChild(btn);
  });
  // never leave a password showing when the form is sent
  document.querySelectorAll('form').forEach(function (f) {
    f.addEventListener('submit', function () { f.querySelectorAll('.pw-wrap input').forEach(function (i) { if (i.type === 'text' && i.name.indexOf('password') >= 0) i.type = 'password'; }); });
  });
})();
