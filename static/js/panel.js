// Panel: buscador «Ir a…» y cierre del menú de usuario.
(function () {
  "use strict";
  var dialogo = document.getElementById("dialogo-ir-a");
  var buscar = document.getElementById("ir-a-buscar");
  var lista = document.getElementById("ir-a-lista");

  function abrir() {
    buscar.value = "";
    filtrar();
    dialogo.showModal();
    buscar.focus();
  }
  function filtrar() {
    var t = buscar.value.trim().toLowerCase();
    var titulo = null, hay = false;
    Array.prototype.forEach.call(lista.children, function (el) {
      if (el.tagName === "H3") {
        if (titulo) titulo.hidden = !hay;
        titulo = el; hay = false; return;
      }
      var ok = !t || el.dataset.nombre.indexOf(t) !== -1;
      el.hidden = !ok;
      if (ok) hay = true;
    });
    if (titulo) titulo.hidden = !hay;
  }

  document.getElementById("abrir-ir-a").addEventListener("click", abrir);
  document.getElementById("abrir-ir-a-movil").addEventListener("click", abrir);
  document.getElementById("ir-a-cerrar").addEventListener("click", function () { dialogo.close(); });
  buscar.addEventListener("input", filtrar);
  buscar.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      var primero = lista.querySelector("a:not([hidden])");
      if (primero) window.location = primero.href;
    }
  });

  document.addEventListener("click", function (e) {
    var menu = document.querySelector("details.usuario");
    if (menu && menu.open && !menu.contains(e.target)) menu.open = false;
  });
})();
