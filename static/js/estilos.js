// Cortes y tintes: filtro por categoría y búsqueda en todo el catálogo.
(function () {
  "use strict";
  var chips = document.querySelectorAll("#est-chips .chip");
  var tarjetas = document.querySelectorAll("#est-rejilla .cat-tarjeta");
  var buscar = document.getElementById("est-buscar"), info = document.getElementById("est-info"), vacio = document.getElementById("est-vacio");
  var cat = "todas";

  function filtrar() {
    var t = (buscar.value || "").trim().toLowerCase(), n = 0;
    tarjetas.forEach(function (c) {
      var ok = t ? c.dataset.texto.indexOf(t) !== -1 : (cat === "todas" || c.dataset.cat === cat);
      c.hidden = !ok; if (ok) n++;
    });
    var nombre = document.querySelector("#est-chips .chip--activo").textContent.replace(/\s+\d+$/, "").trim();
    info.textContent = t ? n + " resultados en todo el catálogo para «" + buscar.value.trim() + "»" : n + " estilos · " + (cat === "todas" ? "todas las categorías" : nombre);
    vacio.hidden = n > 0;
  }
  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      chips.forEach(function (x) { x.classList.toggle("chip--activo", x === c); });
      cat = c.dataset.cat; buscar.value = ""; filtrar();
    });
  });
  buscar.addEventListener("input", filtrar);
})();
