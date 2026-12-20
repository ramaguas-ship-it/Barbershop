// Detalle de servicio: elegir un estilo actualiza el resumen y la reserva.
(function () {
  "use strict";
  var caja = document.getElementById("reserva");
  var resumen = document.getElementById("resumen");
  var campo = document.getElementById("campo-estilo");
  if (!caja) return;

  function dinero(v) {
    return "$" + Number(v).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  function mostrar(e) {
    var precio = e ? e.dataset.precio : caja.dataset.precio;
    resumen.textContent = caja.dataset.nombre + (e ? " · " + e.dataset.nombre : "") + " · " + caja.dataset.duracion + " min · " + dinero(precio);
    campo.value = e ? e.dataset.id : "";
    campo.disabled = !e;
  }
  var tarjetas = caja.querySelectorAll(".estilo");
  tarjetas.forEach(function (t) {
    t.addEventListener("click", function () {
      var ya = t.classList.contains("estilo--elegido");
      tarjetas.forEach(function (x) { x.classList.remove("estilo--elegido"); x.setAttribute("aria-pressed", "false"); });
      if (!ya) { t.classList.add("estilo--elegido"); t.setAttribute("aria-pressed", "true"); }
      mostrar(ya ? null : t);
    });
  });
})();
