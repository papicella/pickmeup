(function () {
  /* "Change and order": load one of the customer's past orders into the cart, then open the review sheet on
     Place Order, where they can change how many of each, remove lines, add a note and send it.
     Used by the Home page ("Your last order") and View Orders. */
  var KEY = 'pregoCart', NOTE_KEY = 'pregoNote';
  function cartHasItems() { try { return JSON.parse(sessionStorage.getItem(KEY) || '[]').length > 0; } catch (e) { return false; } }
  window.PregoChangeOrder = function (orderId, button) {
    if (cartHasItems() && !window.confirm('Your cart already has items. Replace them with this order?')) return;
    var label = button ? button.textContent : '';
    if (button) { button.disabled = true; button.textContent = 'Loading…'; }
    function reset() { if (button) { button.disabled = false; button.textContent = label; } }
    fetch('/api/orders/' + orderId + '/cart', { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (res) {
        if (!res.ok) { reset(); window.alert(res.d.error || 'Could not load that order.'); return; }
        if (res.d.skipped) window.alert(res.d.skipped + (res.d.skipped === 1 ? ' item is' : ' items are') + ' no longer on the menu, so ' + (res.d.skipped === 1 ? 'it was' : 'they were') + ' left out.');
        try { sessionStorage.setItem(KEY, JSON.stringify(res.d.lines)); sessionStorage.setItem(NOTE_KEY, res.d.comments || ''); } catch (e) {}
        window.location.href = '/place-order?review=1';
      })
      .catch(function () { reset(); window.alert('No connection. Check your internet and try again.'); });
  };
})();
