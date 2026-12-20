// «Llegué sin cita»: servicio → barbero (con disponibilidad de hoy) → hora → nombre y celular.
(function () {
  "use strict";
  var form = document.getElementById("form-kiosco");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var servicio = null, barbero = null, pedido = 0;

  function dinero(v) { return "$" + Number(v).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function t(id, v) { $(id).textContent = v || "—"; }
  function aviso(texto, tipo) {
    var a = $("k-aviso"); a.hidden = !texto;
    a.className = "aviso aviso--margen" + (tipo ? " aviso--" + tipo : "");
    if (texto) a.querySelector("span").textContent = texto;
  }
  function resumir() {
    t("k-r-servicio", servicio && servicio.dataset.nombre);
    t("k-r-barbero", barbero && barbero.nombre);
    t("k-r-hora", $("k-hora").value ? "Hoy · " + $("k-hora").value : "");
    t("k-r-duracion", servicio ? servicio.dataset.duracion + " min" : "");
    $("k-r-total").textContent = servicio ? dinero(servicio.dataset.precio) : "—";
    $("k-confirmar").disabled = !(servicio && barbero && $("k-hora").value);
  }

  function pintarHoras(lista) {
    var caja = $("k-horas"); caja.innerHTML = ""; $("k-hora").value = "";
    lista.forEach(function (h) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "hora"; b.textContent = h; b.setAttribute("role", "radio"); b.setAttribute("aria-checked", "false");
      b.addEventListener("click", function () {
        caja.querySelectorAll(".hora").forEach(function (x) { x.classList.remove("hora--elegida"); x.setAttribute("aria-checked", "false"); });
        b.classList.add("hora--elegida"); b.setAttribute("aria-checked", "true"); $("k-hora").value = h; resumir();
      });
      caja.appendChild(b);
    });
  }

  function pintarBarberos(lista) {
    var cont = $("k-barberos"); cont.innerHTML = "";
    var hay = lista.some(function (b) { return b.libres.length && b.estado !== "pausa"; });
    if (!hay) aviso("Ya no quedan turnos libres hoy para este servicio (fuera del horario de atención o todo ocupado). Puedes reservar para otro día en «Reservar».", "warn");
    lista.forEach(function (b) {
      var apagado = !b.libres.length || b.estado === "pausa";
      var el = document.createElement("button");
      el.type = "button"; el.className = "opcion opcion--foto" + (apagado ? " opcion--apagada" : ""); el.disabled = apagado; el.setAttribute("aria-pressed", "false");
      var tipo = b.estado === "ocupado" ? "err" : (b.estado === "pausa" ? "neutro" : "ok");
      var foto = document.createElement("span"); foto.className = "opcion__img opcion__img--foto";
      var img = document.createElement("img"); img.src = b.foto; img.alt = ""; foto.appendChild(img);
      function span(clase, texto) { var s = document.createElement("span"); s.className = clase; s.textContent = texto; return s; }
      el.appendChild(foto); el.appendChild(span("opcion__nombre", b.nombre)); el.appendChild(span("opcion__sub", b.especialidad));
      el.appendChild(span("etq etq--" + tipo, b.etiqueta)); el.appendChild(span("opcion__texto", b.nota));
      var marca = document.createElement("span"); marca.className = "opcion__marca"; marca.innerHTML = '<svg class="ico" width="14" height="14" aria-hidden="true"><use href="' + $("k-servicios").dataset.sprite + '#ok"/></svg>'; el.appendChild(marca);
      el.addEventListener("click", function () {
        cont.querySelectorAll(".opcion").forEach(function (x) { x.classList.remove("opcion--elegida"); x.setAttribute("aria-pressed", "false"); });
        el.classList.add("opcion--elegida"); el.setAttribute("aria-pressed", "true");
        barbero = b; $("k-barbero").value = b.id; $("k-caja-horas").hidden = false; pintarHoras(b.libres); resumir();
      });
      cont.appendChild(el);
    });
  }

  document.querySelectorAll("#k-servicios .opcion").forEach(function (s) {
    s.addEventListener("click", function () {
      document.querySelectorAll("#k-servicios .opcion").forEach(function (x) { x.classList.toggle("opcion--elegida", x === s); x.setAttribute("aria-pressed", x === s ? "true" : "false"); });
      servicio = s; $("k-servicio").value = s.dataset.id; barbero = null; $("k-barbero").value = ""; $("k-hora").value = "";
      $("k-caja-horas").hidden = true; aviso("");
      var mio = ++pedido;
      fetch(form.dataset.urlDatos + "?servicio=" + encodeURIComponent(s.dataset.id), { headers: { "Accept": "application/json" }, credentials: "same-origin" })
        .then(function (r) { return r.json(); })
        .then(function (d) { if (mio === pedido) pintarBarberos(d.barberos || []); })
        .catch(function () { if (mio === pedido) aviso("No se pudo cargar la disponibilidad. Intenta de nuevo.", "error"); });
      resumir();
    });
  });
  form.addEventListener("submit", function (e) { if (!$("k-hora").value) { e.preventDefault(); aviso("Elige un horario antes de continuar.", "warn"); } });
  resumir();
})();
