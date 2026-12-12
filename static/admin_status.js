(function () {
  /* Read-only "where things stand" pill for ordering on the Orders page. The alerts pill is kept up to date by the alerts
     script in base.html; both link to Settings, where they are changed. */
  var el = document.getElementById('stOrdering');
  if (!el || !window.Prego) return;
  function paint() {
    var p = Prego.paused, c = Prego.closed;
    el.className = 'pill ' + (p ? 'off' : (c ? 'warn' : 'on'));
    var short = el.hasAttribute('data-short');      // the small version in the Home page corner
    el.textContent = p ? 'Ordering paused' : (c ? (short ? 'Closed' : 'Closed (outside hours)') : 'Ordering open');
  }
  document.addEventListener('prego:ordering', paint);
  paint();
})();
