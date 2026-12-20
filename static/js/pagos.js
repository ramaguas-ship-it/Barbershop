// Mis pagos: ventana del comprobante.
(function () {
  "use strict";
  document.querySelectorAll(".js-comprobante").forEach(function (b) {
    b.addEventListener("click", function () { var d = document.getElementById(b.dataset.dialogo); if (d) d.showModal(); });
  });
  document.querySelectorAll(".js-cerrar-dialogo").forEach(function (b) { b.addEventListener("click", function () { b.closest("dialog").close(); }); });
  document.querySelectorAll(".js-imprimir").forEach(function (b) { b.addEventListener("click", function () { window.print(); }); });
})();
