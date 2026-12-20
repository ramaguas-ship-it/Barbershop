// Comportamientos comunes: avisos emergentes y mostrar/ocultar contraseña.
(function () {
  "use strict";
  document.querySelectorAll(".toast").forEach(function (t) {
    setTimeout(function () {
      t.classList.add("saliendo");
      setTimeout(function () { t.remove(); }, 350);
    }, 4500);
  });

  document.querySelectorAll(".js-ojo").forEach(function (boton) {
    boton.addEventListener("click", function () {
      var campo = boton.parentElement.querySelector("input");
      var visible = campo.type === "text";
      campo.type = visible ? "password" : "text";
      boton.setAttribute("aria-label", visible ? "Mostrar contraseña" : "Ocultar contraseña");
      var uso = boton.querySelector("use");
      if (uso) uso.setAttribute("href", uso.getAttribute("href").replace(/#.*$/, visible ? "#ojo" : "#ojo-no"));
    });
  });
})();
