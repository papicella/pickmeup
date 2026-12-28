/* Small flat drink icons for the menu rows (Place Order and Favourites).
   Every icon is drawn here as SVG, so there are no image files to load. A drink with no matching icon
   gets a plain cup, and food gets a plate (make(name, small, true)), except juices, smoothies, milkshakes and teas. The menu works the same without this file.
   window.PregoIcons.make(name) -> element */
(function () {
  var INK = (getComputedStyle(document.documentElement).getPropertyValue('--espresso').trim() || '#3b2a20'), n = 0;   // outline colour follows the theme
  var C = { shot: '#4a2c1a', crema: '#c98f56', milk: '#f6ecdc', foam: '#f4e6d1', choc: '#4a2a1a', chocMid: '#7a4a2e',
            chai: '#c9975b', dirty: '#9b6a3e', matcha: '#7fa04a', matchaMilk: '#c5d9a0', cream: '#fffaf0', coffee: '#6b4226', cup: '#ffffff' };
  function svg(inner) {
    return '<svg viewBox="0 0 48 48" width="34" height="34" fill="none" stroke="' + INK + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + inner + '</svg>';
  }
  var steam = '<path d="M17 8c-2 2.5 2 3.5 0 6M24 7c-2 2.5 2 3.5 0 6M31 8c-2 2.5 2 3.5 0 6" stroke-width="1.5" opacity=".6"/>';

  // a cup on a saucer (cappuccino, flat white)
  function cup(top, opts) {
    opts = opts || {};
    return svg((opts.steam === false ? '' : steam) +
      '<path d="M9 19h24v8a9 9 0 0 1-9 9h-6a9 9 0 0 1-9-9z" fill="' + C.cup + '"/>' +
      '<path d="M33 22h2.5a3.5 3.5 0 0 1 0 7H32"/>' +
      '<ellipse cx="21" cy="19" rx="12" ry="3" fill="' + top + '"/>' +
      (opts.heart ? '<path d="M21 18.2c-.9-1.2-2.6-.3-1.8.9l1.8 1.5 1.8-1.5c.8-1.2-.9-2.1-1.8-.9z" fill="#fff" stroke="none"/>' : '') +
      (opts.dust ? '<path d="M16 18.6h.1M20 19.4h.1M24 18.4h.1M27 19.2h.1" stroke="' + C.choc + '" stroke-width="2"/>' : '') +
      '<path d="M7 39h28"/>');
  }
  // a small espresso cup (short black, double, macchiato, piccolo-sized shots)
  function espresso(top, opts) {
    opts = opts || {};
    return svg('<path d="M17 11c-2 2.5 2 3.5 0 6M25 11c-2 2.5 2 3.5 0 6" stroke-width="1.5" opacity=".6"/>' +
      '<path d="M12 24h20v5a8 8 0 0 1-8 8h-4a8 8 0 0 1-8-8z" fill="' + C.cup + '"/>' +
      '<path d="M32 26h2a3 3 0 0 1 0 6h-2.5"/>' +
      '<ellipse cx="22" cy="24" rx="10" ry="2.6" fill="' + top + '"/>' +
      (opts.dollop ? '<ellipse cx="22" cy="22.6" rx="4.6" ry="2.4" fill="' + C.milk + '"/>' : '') +
      '<path d="M9 40h26"/>');
  }
  // a tall glass: layers go bottom to top (colours), optional ice, cream and straw
  function glass(layers, opts) {
    opts = opts || {}; var id = 'pg' + (++n);
    var tops = [], total = layers.length, h = 26, y0 = 38 - h, i, out = '';
    for (i = 0; i < total; i++) {
      var ly = 38 - (h * (i + 1) / total);
      tops.push('<rect x="10" y="' + ly + '" width="28" height="' + (h / total + .5) + '" fill="' + layers[i] + '" stroke="none"/>');
    }
    out += '<defs><clipPath id="' + id + '"><path d="M13 12h22l-2.6 26h-16.8z"/></clipPath></defs>';
    out += '<path d="M13 12h22l-2.6 26h-16.8z" fill="#fff" fill-opacity=".55"/>';
    out += '<g clip-path="url(#' + id + ')">' + tops.join('') + '</g>';
    if (opts.ice !== false) out += '<rect x="17" y="17" width="7" height="7" rx="1.6" fill="#fff" fill-opacity=".6" transform="rotate(-12 20 20)"/><rect x="25" y="22" width="6.5" height="6.5" rx="1.6" fill="#fff" fill-opacity=".5" transform="rotate(10 28 25)"/>';
    out += '<path d="M13 12h22l-2.6 26h-16.8z"/>';
    if (opts.cream) out += '<path d="M14 12c0-4 4-6 10-6s10 2 10 6" fill="' + C.cream + '"/><path d="M19 8.5c2-1.4 6-1.4 8 0" stroke-width="1.3"/>';
    if (opts.straw !== false) out += '<path d="M29 4l-3.5 24" stroke="' + (opts.straw || '#c24b3a') + '" stroke-width="2.2"/>';
    return svg(out);
  }
  // a short tumbler (magic, piccolo)
  function tumbler(layers) {
    var id = 'pg' + (++n), out = '', h = 18, i;
    out += '<defs><clipPath id="' + id + '"><path d="M14 20h20l-2 18H16z"/></clipPath></defs><path d="M14 20h20l-2 18H16z" fill="#fff" fill-opacity=".55"/><g clip-path="url(#' + id + ')">';
    for (i = 0; i < layers.length; i++) out += '<rect x="10" y="' + (38 - h * (i + 1) / layers.length) + '" width="28" height="' + (h / layers.length + .5) + '" fill="' + layers[i] + '" stroke="none"/>';
    out += '</g><path d="M14 20h20l-2 18H16z"/><path d="M19 12c-2 2.5 2 3.5 0 6M26 11c-2 2.5 2 3.5 0 6" stroke-width="1.5" opacity=".6"/>';
    return svg(out);
  }
  // a mug (hot chocolate, chai)
  function mug(liquid, opts) {
    opts = opts || {};
    return svg(steam +
      '<path d="M10 18h22v14a6 6 0 0 1-6 6H16a6 6 0 0 1-6-6z" fill="' + C.cup + '"/>' +
      '<path d="M32 22h3a4 4 0 0 1 0 8h-3"/>' +
      '<ellipse cx="21" cy="18" rx="11" ry="2.8" fill="' + liquid + '"/>' +
      (opts.marsh ? '<rect x="14" y="14.6" width="6" height="5" rx="1.6" fill="#fff"/><rect x="21.5" y="15.2" width="6" height="5" rx="1.6" fill="#ffe3ec"/>' : '') +
      (opts.spice ? '<path d="M15 17.5l12 .6" stroke="#8a4b22" stroke-width="2.2"/><path d="M24 15.5l1.4 1.3 1.8-.4-.7 1.7 1 1.5-1.8-.2-1.2 1.3-.2-1.8-1.7-.7 1.7-.8z" fill="#8a4b22" stroke="none" transform="translate(-4 -1) scale(.9)"/>' : ''));
  }

  // a plate with a fork and a knife: the one generic icon for every food item
  function food() {
    return svg('<circle cx="26" cy="25" r="12" fill="' + C.cup + '"/><circle cx="26" cy="25" r="7.4" stroke-width="1.3" opacity=".45"/>' +
      '<path d="M5 9v8a2.6 2.6 0 0 0 5.2 0V9M7.6 9v10M7.6 19.5V39"/>' +
      '<path d="M42 9c-3.2 2.6-3.6 9-2 14h2zM42 23v16"/>');
  }

  // Items in the shop's own sections are "food" and get the plate, unless the name says it is a drink:
  // a juice (coloured by its fruit), a smoothie or milkshake (a glass with a straw), or a tea (a mug). null = use the plate.
  function foodDrink(name, hint) {
    var s = (name || '').toLowerCase(), h = (hint || '').toLowerCase();
    if (/\bjuices?\b/.test(s) || /\bjuices?\b/.test(h)) {
      var c = s.indexOf('watermelon') >= 0 ? '#ef6f7e' : (s.indexOf('green') >= 0 || s.indexOf('kale') >= 0) ? '#7fb069' :
              /\bapple\b/.test(s) ? '#d8c35a' : '#f2a03d';                    // orange unless the name says otherwise
      return glass([c, c], { ice: false, straw: false });
    }
    if (/\b(smoothies?|milkshakes?|shakes?)\b/.test(s + ' ' + h)) {
      var m = /berry|strawberry|acai/.test(s) ? ['#b3478a', '#d97fb0'] : /mango|banana|bahamas|tropic|pineapple/.test(s) ? ['#f0b13c', '#f7d27a'] :
              /green|amazon|spinach|kale/.test(s) ? ['#7fb069', '#a9cf8f'] : ['#d98fb5', '#f2c4dc'];
      return glass(m, { ice: false, straw: '#c24b3a', cream: true });
    }
    if (/\btea\b/.test(s)) return mug('#b9783f');
    return null;
  }

  function pick(name) {
    var s = (name || '').toLowerCase();
    if (s.indexOf('matcha') >= 0) return glass([C.matchaMilk, C.matcha], { straw: '#6b8a3a' });
    if (s.indexOf('iced') >= 0 || s.indexOf('ice ') === 0) {
      if (s.indexOf('dirty') >= 0) return glass([C.milk, C.dirty, C.shot]);
      if (s.indexOf('chai') >= 0) return glass([C.milk, C.chai], { straw: s.indexOf('vanilla') >= 0 ? '#e3b24a' : '#c24b3a' });
      if (s.indexOf('mocha') >= 0) return glass([C.milk, C.chocMid, C.coffee], { cream: true });
      if (s.indexOf('chocolate') >= 0) return glass([C.milk, C.chocMid, C.choc], { cream: true });
      return glass([C.milk, C.coffee, C.crema], { cream: true });             // iced coffee
    }
    if (s.indexOf('hot chocolate') >= 0) return mug(C.choc, { marsh: true });
    if (s.indexOf('chai') >= 0) return mug(C.chai, { spice: true });
    if (s.indexOf('magic') >= 0) return tumbler([C.milk, C.coffee]);
    if (s.indexOf('piccolo') >= 0) return tumbler([C.milk, C.coffee, C.crema]);
    if (s.indexOf('macchiato') >= 0) return espresso(C.crema, { dollop: true });
    if (s.indexOf('short black') >= 0 || s.indexOf('double espresso') >= 0 || s.indexOf('espresso') >= 0) return espresso(C.shot);
    if (s.indexOf('long black') >= 0) return cup(C.shot);
    if (s.indexOf('flat white') >= 0) return cup(C.coffee, { heart: true });
    if (s.indexOf('cappuccino') >= 0) return cup(C.foam, { dust: true });
    if (s.indexOf('mocha') >= 0) return cup(C.chocMid);
    if (s.indexOf('latte') >= 0) return glass([C.milk, C.milk, C.coffee], { ice: false, straw: false });
    return cup(C.coffee);
  }
  window.PregoIcons = {
    // make(name) is the menu size; make(name, true) is the small one used in order lists
    make: function (name, small, isFood, hint) {      // isFood: a food item gets the plate, whatever it is called
      var s = document.createElement('span'); s.className = 'prod-ico' + (small ? ' sm' : ''); s.setAttribute('aria-hidden', 'true');
      try { s.innerHTML = isFood ? (foodDrink(name, hint) || food()) : pick(name); } catch (e) { s.innerHTML = cup(C.coffee); }
      return s;
    }
  };
})();
