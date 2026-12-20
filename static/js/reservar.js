// Reservar y Reprogramar: selección con tarjetas, horarios libres (JSON del servidor) y resumen en vivo.
(function () {
  "use strict";
  var form = document.getElementById("form-reserva");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var fecha = $("f-fecha"), hora = $("f-hora"), horas = $("horas"), aviso = $("aviso-horas"), boton = $("b-confirmar");
  var reprogramar = !!form.dataset.cita;
  var estado = { servicio: null, estilo: null, barbero: null };   // objetos <button> elegidos
  var pedido = 0;

  function dinero(v) { return "$" + Number(v).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function marcar(boton_, on) { boton_.classList.toggle("opcion--elegida", on); boton_.setAttribute("aria-pressed", on ? "true" : "false"); }
  function texto(el, v) { if (el) el.textContent = v || "—"; }
  function mensaje(t, tipo) {
    aviso.className = "aviso aviso--margen" + (tipo ? " aviso--" + tipo : "");
    aviso.querySelector("span").textContent = t;
  }
  function fechaLarga(iso) { var p = iso.split("-"); return p.length === 3 ? p[2] + "/" + p[1] + "/" + p[0] : "—"; }

  function resumir() {
    if (reprogramar) { boton.disabled = !hora.value; return; }
    var s = estado.servicio, e = estado.estilo, b = estado.barbero;
    texto($("r-servicio"), s ? s.dataset.nombre : "Elige un servicio");
    texto($("r-estilo"), e && e.dataset.nombre);
    texto($("r-barbero"), b && b.dataset.nombre);
    texto($("r-fecha"), fecha.value ? fechaLarga(fecha.value) : "");
    texto($("r-hora"), hora.value);
    texto($("r-duracion"), s ? s.dataset.duracion + " min" : "");
    $("r-total").textContent = s ? dinero(s.dataset.precio) : "—";
    var img = (e || s) ? (e || s).dataset.img : "";
    $("r-img").innerHTML = "";
    if (img) { var i = document.createElement("img"); i.src = img; i.alt = ""; $("r-img").appendChild(i); }
    boton.disabled = !(s && b && hora.value && fecha.value);
  }

  function buscar() {
    hora.value = ""; horas.innerHTML = "";
    var servicio = reprogramar ? form.dataset.servicio : (estado.servicio && estado.servicio.dataset.id);
    var barbero = reprogramar ? form.dataset.barbero : (estado.barbero && estado.barbero.dataset.id);
    if (!servicio || !barbero) { mensaje("Elige servicio y barbero para ver los horarios libres.", ""); resumir(); return; }
    if (!fecha.value) { mensaje("Elige una fecha.", "warn"); resumir(); return; }
    var mio = ++pedido;
    var q = "?barbero=" + encodeURIComponent(barbero) + "&servicio=" + encodeURIComponent(servicio) + "&fecha=" + encodeURIComponent(fecha.value);
    if (reprogramar) q += "&cita=" + encodeURIComponent(form.dataset.cita);
    fetch(form.dataset.urlHorarios + q, { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (mio !== pedido) return;
        if (d.error) { mensaje(d.error, "warn"); resumir(); return; }
        d.horas.forEach(function (h) {
          var b = document.createElement("button");
          b.type = "button"; b.className = "hora"; b.textContent = h; b.setAttribute("role", "radio"); b.setAttribute("aria-checked", "false");
          b.addEventListener("click", function () {
            horas.querySelectorAll(".hora").forEach(function (x) { x.classList.remove("hora--elegida"); x.setAttribute("aria-checked", "false"); });
            b.classList.add("hora--elegida"); b.setAttribute("aria-checked", "true"); hora.value = h; resumir();
          });
          horas.appendChild(b);
        });
        mensaje(d.horas.length ? d.horas.length + (d.horas.length === 1 ? " horario libre. Elige uno." : " horarios libres. Elige uno.") : "No hay horarios libres ese día. Prueba otra fecha u otro barbero.", d.horas.length ? "ok" : "warn");
        resumir();
      })
      .catch(function () { if (mio === pedido) mensaje("No se pudieron cargar los horarios. Intenta de nuevo.", "error"); });
  }
  fecha.addEventListener("change", function () { buscar(); });

  if (!reprogramar) {
    var servicios = document.querySelectorAll("#op-servicios .opcion");
    var estilos = document.querySelectorAll("#op-estilos .opcion");
    var barberos = document.querySelectorAll("#op-barberos .opcion");
    var nombres = JSON.parse($("nombres-categoria").textContent);

    function mostrarEstilos() {
      var cat = estado.servicio ? estado.servicio.dataset.cat : "";
      $("paso-estilos").hidden = !cat;
      if (!cat) return;
      $("titulo-estilos").textContent = "2 · " + (nombres[cat] || "Estilo");
      estilos.forEach(function (b) { b.hidden = b.dataset.cat !== cat; });
      if (estado.estilo && estado.estilo.dataset.cat !== cat) { marcar(estado.estilo, false); estado.estilo = null; $("f-estilo").value = ""; }
    }
    servicios.forEach(function (b) {
      b.addEventListener("click", function () {
        servicios.forEach(function (x) { marcar(x, x === b); });
        estado.servicio = b; $("f-servicio").value = b.dataset.id;
        mostrarEstilos(); buscar();
      });
    });
    estilos.forEach(function (b) {
      b.addEventListener("click", function () {
        var ya = estado.estilo === b;
        estilos.forEach(function (x) { marcar(x, false); });
        estado.estilo = ya ? null : b; if (!ya) marcar(b, true);
        $("f-estilo").value = ya ? "" : b.dataset.id; resumir();
      });
    });
    barberos.forEach(function (b) {
      b.addEventListener("click", function () {
        barberos.forEach(function (x) { marcar(x, x === b); });
        estado.barbero = b; $("f-barbero").value = b.dataset.id; buscar();
      });
    });
    // Selección que viene del inicio o de un intento anterior.
    function previa(lista, id) { return Array.prototype.find.call(lista, function (b) { return id && b.dataset.id === id; }); }
    var s0 = previa(servicios, $("f-servicio").value); if (s0) { marcar(s0, true); estado.servicio = s0; }
    mostrarEstilos();
    var e0 = previa(estilos, $("f-estilo").value); if (e0 && !e0.hidden) { marcar(e0, true); estado.estilo = e0; } else { $("f-estilo").value = ""; }
    var b0 = previa(barberos, $("f-barbero").value); if (b0) { marcar(b0, true); estado.barbero = b0; }
  }
  form.addEventListener("submit", function (ev) { if (!hora.value) { ev.preventDefault(); mensaje("Elige un horario antes de confirmar.", "warn"); } });
  buscar();
})();
