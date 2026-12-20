// Mis citas: filtro en la tabla y diálogo de confirmación para cancelar.
(function () {
  "use strict";
  var buscar = document.getElementById("buscar");
  var estado = document.getElementById("filtro-estado");
  var filas = document.querySelectorAll("#tabla-citas tbody tr");
  var vacio = document.getElementById("sin-resultados");
  var conteo = document.getElementById("conteo");

  function filtrar() {
    var t = (buscar.value || "").trim().toLowerCase();
    var e = estado.value;
    var visibles = 0;
    filas.forEach(function (f) {
      var ok = (!t || f.dataset.texto.indexOf(t) !== -1) && (!e || f.dataset.estado === e);
      f.hidden = !ok;
      if (ok) visibles++;
    });
    vacio.hidden = visibles > 0;
    if (filas.length) vacio.querySelector("span").textContent = "No hay citas que coincidan.";
    conteo.textContent = visibles + " registro" + (visibles === 1 ? "" : "s");
  }
  buscar.addEventListener("input", filtrar);
  estado.addEventListener("change", filtrar);

  var dialogo = document.getElementById("dialogo-cancelar");
  var formulario = document.getElementById("form-cancelar");
  document.querySelectorAll(".js-cancelar").forEach(function (b) {
    b.addEventListener("click", function () {
      formulario.action = b.dataset.url;
      dialogo.showModal();
    });
  });
  document.getElementById("dlg-cerrar").addEventListener("click", function () { dialogo.close(); });
})();
