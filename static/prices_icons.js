(function () {
  /* Small icons on the buttons of Menu & Prices (Edit, Rename, Remove, Add, Save, Cancel and so on).
     The screen draws its buttons as it goes, so this watches for new ones and puts an icon in front of the words.
     The icon inherits the button's text colour, so it suits every look. Buttons with no entry below are left as they are. */
  var root = document.querySelector('.content');
  if (!root) return;
  var PATHS = {
    pencil: 'M4 20l1-4L16.5 4.5l3 3L8 19z M14 7l3 3',
    trash: 'M5 7h14 M9 7V5h6v2 M7 7l1 13h8l1-13 M10 11v6 M14 11v6',
    plus: 'M12 5v14 M5 12h14',
    x: 'M6 6l12 12 M18 6L6 18',
    check: 'M5 12.5l4.5 4.5L19 7',
    undo: 'M9 14L4 9l5-5 M4 9h10a6 6 0 0 1 0 12h-3',
    ban: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M5.6 5.6l12.8 12.8',
    camera: 'M4 8h3l1.6-2.5h6.8L17 8h3v11H4z M12 16.2a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z',
    sparkle: 'M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z M19 16l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z'
  };
  var BY_TEXT = {
    'Edit': 'pencil', 'Rename': 'pencil',
    'Remove': 'trash', 'Remove section': 'trash', 'Delete section': 'trash',
    'Add': 'plus', 'Add drink': 'plus', 'Add food': 'plus', 'Add section': 'plus',
    'Save': 'check', 'Save changes': 'check', 'Save prices': 'check',
    'Cancel': 'x',
    'Bring back': 'undo', 'Put back': 'undo',
    'Sold out': 'ban',
    'Fill empty': 'sparkle',
    'Photo': 'camera', 'Change photo': 'camera', 'Remove photo': 'trash'
  };
  var DANGER = { 'Remove': 1, 'Remove section': 1, 'Delete section': 1, 'Remove photo': 1 };
  function icon(name) {
    var s = document.createElement('span');
    s.className = 'bi'; s.setAttribute('aria-hidden', 'true');
    s.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="' + PATHS[name] + '"/></svg>';
    return s;
  }
  function decorate() {
    obs.disconnect();
    root.querySelectorAll('button, a.btn').forEach(function (b) {
      var txt = b.textContent.trim();
      if (DANGER[txt]) b.classList.add('px-danger');   // the buttons that lose work show in a soft red
      if (b.querySelector('.bi')) return;
      var name = BY_TEXT[txt];
      if (name) b.insertBefore(icon(name), b.firstChild);
    });
    obs.observe(root, { childList: true, subtree: true, characterData: true });
  }
  var timer = null, obs = new MutationObserver(function () { clearTimeout(timer); timer = setTimeout(decorate, 30); });
  decorate();
})();
