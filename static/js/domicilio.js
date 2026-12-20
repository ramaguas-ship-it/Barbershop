// Mi domicilio: vista previa en vivo y confirmación al eliminar.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var form = document.querySelector(".dom__form");
  function previa() {
    var alias = (form.querySelector('input[name="alias"]:checked') || {}).value || "Casa";
    var v = function (id) { return ($(id).value || "").trim(); };
    $("pv-1").textContent = alias + " · " + (v("d-principal") || "Calle principal") + " " + v("d-numero") + " y " + (v("d-secundaria") || "secundaria");
    $("pv-2").textContent = (v("d-barrio") || "Barrio") + ", " + (v("d-ciudad") || "Ciudad") + " · " + (v("d-ref") || "Referencia");
  }
  form.addEventListener("input", previa); form.addEventListener("change", previa); previa();
  document.querySelectorAll(".js-eliminar").forEach(function (f) {
    f.addEventListener("submit", function (e) { if (!window.confirm("¿Eliminar domicilio? Se quitará esta dirección de su perfil.")) e.preventDefault(); });
  });
})();
