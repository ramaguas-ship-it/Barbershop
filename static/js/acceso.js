// Registro: reglas de contraseña en vivo (8+ caracteres, letras y números).
(function () {
  "use strict";
  var reglas = document.getElementById("reglas");
  var clave = document.getElementById("clave");
  if (!reglas || !clave) return;
  var textos = { len: "8+ caracteres", let: "letras", num: "números" };

  clave.addEventListener("input", function () {
    var v = clave.value;
    var ok = { len: v.length >= 8, let: /[A-Za-z]/.test(v), num: /[0-9]/.test(v) };
    Object.keys(ok).forEach(function (k) {
      var el = reglas.querySelector('[data-regla="' + k + '"]');
      el.textContent = (ok[k] ? "✓ " : "○ ") + textos[k];
      el.classList.toggle("cumple", ok[k]);
    });
  });
})();
