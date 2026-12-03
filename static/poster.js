(function () {
  // paper size -> page rule used when printing (the poster is drawn in % of its width, so it scales)
  var SIZES = { A4: [210, 297], A5: [148, 210], A6: [105, 148] };
  var sel = document.getElementById('paperSize'), style = document.getElementById('printPageStyle');
  function apply() {
    var s = SIZES[sel.value] || SIZES.A5;
    style.textContent = '@page{size:' + s[0] + 'mm ' + s[1] + 'mm;margin:0}@media print{.poster{width:' + s[0] + 'mm!important;height:' + s[1] + 'mm!important}}';
  }
  sel.addEventListener('change', apply);
  document.getElementById('printPoster').addEventListener('click', function () { apply(); window.print(); });
  apply();
})();
