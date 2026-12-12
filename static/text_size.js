(function () {
  /* Text size: Standard or Larger, saved on this device. The page already applies it before it paints (see base.html);
     this just lets the customer pick, and shows which one is in use. */
  var KEY = 'pregoText', opts = [].slice.call(document.querySelectorAll('.ts-opt')), status = document.getElementById('tsStatus');
  function current() { try { return localStorage.getItem(KEY) === 'large' ? 'large' : 'standard'; } catch (e) { return 'standard'; } }
  function paint(v) { opts.forEach(function (b) { var on = b.getAttribute('data-size') === v; b.setAttribute('aria-checked', on ? 'true' : 'false'); b.classList.toggle('is-on', on); }); }
  function choose(v) {
    var saved = true;
    try { localStorage.setItem(KEY, v); } catch (e) { saved = false; }
    document.documentElement.classList.toggle('text-large', v === 'large');
    paint(v);
    status.textContent = saved ? (v === 'large' ? 'Larger text is on.' : 'Standard text is on.') : 'Changed for now, but this browser would not remember it.';
  }
  opts.forEach(function (b) { b.addEventListener('click', function () { choose(b.getAttribute('data-size')); }); });
  paint(current());
})();
