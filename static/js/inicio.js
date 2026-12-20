// Inicio: pestañas de categorías del catálogo y elección de un estilo (se conserva al reservar).
(function () {
  "use strict";
  var chips = document.querySelectorAll(".chip");
  var paneles = document.querySelectorAll(".estilos__rejilla[data-panel]");
  var texto = document.getElementById("estilo-texto");
  var reservar = document.getElementById("estilo-reservar");
  if (!chips.length) return;

  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (c) { c.classList.toggle("chip--activo", c === chip); });
      paneles.forEach(function (p) { p.hidden = p.dataset.panel !== chip.dataset.cat; });
    });
  });

  function mostrar(elegido) {
    if (elegido) {
      texto.textContent = "✓ Elegido: " + elegido.dataset.nombre;
      texto.classList.add("estilos__elegido--ok");
      reservar.href = reservar.dataset.base + "?estilo=" + encodeURIComponent(elegido.dataset.id);
    } else {
      texto.textContent = texto.dataset.vacio;
      texto.classList.remove("estilos__elegido--ok");
      reservar.href = reservar.dataset.base;
    }
  }

  document.querySelectorAll(".estilos__rejilla[data-panel] .estilo").forEach(function (tarjeta) {
    tarjeta.addEventListener("click", function () {
      var ya = tarjeta.classList.contains("estilo--elegido");
      document.querySelectorAll(".estilo--elegido").forEach(function (t) { t.classList.remove("estilo--elegido"); t.setAttribute("aria-pressed", "false"); });
      if (!ya) { tarjeta.classList.add("estilo--elegido"); tarjeta.setAttribute("aria-pressed", "true"); }
      mostrar(ya ? null : tarjeta);
    });
  });
  mostrar(document.querySelector(".estilo--elegido"));
})();
