// Administración: formularios en diálogo (nuevo/editar), confirmaciones y filtros de tablas.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };

  // ---- abrir un formulario en diálogo, vacío o con los valores de un registro (data-valores = JSON)
  document.querySelectorAll(".js-abrir").forEach(function (b) {
    b.addEventListener("click", function () {
      var d = $(b.dataset.dialogo), f = d.querySelector("form");
      f.reset();
      var v = b.dataset.valores ? JSON.parse(b.dataset.valores) : {};
      f.querySelectorAll("[name]").forEach(function (c) {
        if (c.type === "hidden" && (c.name === "csrfmiddlewaretoken" || c.name === "next")) return;
        var x = v[c.name];
        if (c.type === "checkbox") {
          c.checked = Array.isArray(x) ? x.map(String).indexOf(c.value) !== -1 : !!x && (c.value === "on" || String(x) === c.value || x === true);
        } else if (c.type === "radio") {
          c.checked = x !== undefined && String(x) === c.value;
        } else if (c.type !== "file") {
          c.value = x === undefined || x === null ? (c.dataset.defecto || "") : x;
        }
      });
      // radios sin valor: marcar el primero marcado por defecto
      f.querySelectorAll("input[type=radio][data-defecto-marcado]").forEach(function (r) {
        if (!f.querySelector("input[type=radio][name='" + r.name + "']:checked")) r.checked = true;
      });
      if (b.dataset.accion) f.action = b.dataset.accion;
      var t = d.querySelector("[data-titulo]"); if (t && b.dataset.titulo) t.textContent = b.dataset.titulo;
      var s = d.querySelector("[data-boton]"); if (s && b.dataset.boton) s.textContent = b.dataset.boton;
      d.querySelectorAll("[data-solo-nuevo]").forEach(function (e) { e.hidden = !!b.dataset.valores; });
      d.querySelectorAll("[data-solo-editar]").forEach(function (e) { e.hidden = !b.dataset.valores; });
      d.dispatchEvent(new CustomEvent("abierto", { detail: v }));
      d.showModal();
    });
  });
  document.querySelectorAll("dialog [data-cerrar]").forEach(function (b) {
    b.addEventListener("click", function () { b.closest("dialog").close(); });
  });

  // ---- confirmación genérica
  var dc = $("dialogo-confirmar");
  if (dc) {
    document.querySelectorAll(".js-confirmar").forEach(function (b) {
      b.addEventListener("click", function () {
        $("form-confirmar").action = b.dataset.url;
        $("conf-titulo").textContent = b.dataset.titulo || "¿Confirmar?";
        $("conf-texto").textContent = b.dataset.texto || "";
        $("conf-ok").textContent = b.dataset.boton || "Confirmar";
        dc.showModal();
      });
    });
    $("conf-cerrar").addEventListener("click", function () { dc.close(); });
  }

  // ---- filtros de tabla: <input data-filtra="#tabla">, <select data-filtra-estado="#tabla">
  document.querySelectorAll("[data-filtra]").forEach(function (campo) {
    var tabla = document.querySelector(campo.dataset.filtra);
    var estado = document.querySelector("[data-filtra-estado='" + campo.dataset.filtra + "']");
    var filas = tabla.querySelectorAll("tbody tr");
    var vacio = tabla.closest(".tabla-caja").querySelector(".js-sin-resultados");
    function filtrar() {
      var t = (campo.value || "").trim().toLowerCase(), e = estado ? estado.value : "", n = 0;
      filas.forEach(function (f) {
        var ok = (!t || f.dataset.texto.indexOf(t) !== -1) && (!e || f.dataset.estado === e);
        f.hidden = !ok; if (ok) n++;
      });
      if (vacio) vacio.hidden = n > 0;
    }
    campo.addEventListener("input", filtrar);
    if (estado) estado.addEventListener("change", filtrar);
  });
})();
