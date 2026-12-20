// Área barbero: cobro, cancelación, búsqueda de clientes y formulario de cita rápida.
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var dinero = function (v) {
    return "$" + Number(v).toFixed(2).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  };

  // ---- cobro (diálogo compartido)
  var dc = $("dialogo-cobro");
  if (dc) {
    document.querySelectorAll(".js-cobrar").forEach(function (b) {
      b.addEventListener("click", function () {
        var pagada = !!b.dataset.pagada;
        $("form-cobro").action = b.dataset.url;
        $("cobro-servicio").textContent = b.dataset.servicio;
        $("cobro-cliente").textContent = b.dataset.cliente;
        $("cobro-total").textContent = dinero(b.dataset.monto || 0);
        $("cobro-sub").textContent = "";
        $("cobro-nota").textContent = pagada ? "Pagada en línea: solo se cierra la venta."
          : "El cobro entra a su caja abierta (se abre sola si no lo está).";
        $("cobro-metodos").hidden = pagada;
        $("cobro-ok").querySelector("span").textContent = pagada ? "Cerrar atención" : "Registrar cobro";
        dc.showModal();
      });
    });
    $("cobro-cerrar").addEventListener("click", function () { dc.close(); });
  }

  // ---- cancelar
  var dx = $("dialogo-cancelar");
  if (dx) {
    document.querySelectorAll(".js-cancelar").forEach(function (b) {
      b.addEventListener("click", function () { $("form-cancelar").action = b.dataset.url; dx.showModal(); });
    });
    $("dlg-cerrar").addEventListener("click", function () { dx.close(); });
  }

  // ---- mis clientes
  var bt = $("buscar-tarjetas");
  if (bt) {
    var tarjetas = document.querySelectorAll(".cliente-tarjeta");
    bt.addEventListener("input", function () {
      var t = bt.value.trim().toLowerCase(), n = 0;
      tarjetas.forEach(function (c) { var ok = !t || c.dataset.texto.indexOf(t) !== -1; c.hidden = !ok; if (ok) n++; });
      $("sin-clientes").hidden = n > 0;
    });
    var dh = $("dialogo-historial");
    document.querySelectorAll(".js-historial").forEach(function (b) {
      b.addEventListener("click", function () {
        $("h-titulo").textContent = b.dataset.nombre;
        $("h-cuerpo").innerHTML = $("hist-" + b.dataset.i).innerHTML;
        dh.showModal();
      });
    });
    $("h-cerrar").addEventListener("click", function () { dh.close(); });
  }

  // ---- cita rápida
  var f = $("form-rapida");
  if (!f) return;
  var cliente = $("f-cliente"), servicio = $("f-servicio"), nuevo = false, temporizador = null;
  var nombre = $("n-nombre"), tel = $("n-tel"), res = $("resultados"), caja = $("caja-nuevo");
  var elegido = null, svc = null;

  function resumir() {
    var nom = elegido ? elegido.nombre : (nuevo ? "Cliente nuevo" : "—");
    $("r-cliente").textContent = nom;
    $("r-servicio").textContent = svc ? svc.nombre : "—";
    $("r-total").textContent = svc ? svc.texto : "—";
    if (svc) {
      var p = f.dataset.ahora.split(":"), m = (+p[0]) * 60 + (+p[1]) + (+svc.duracion);
      $("r-fin").textContent = ("0" + Math.floor(m / 60) % 24).slice(-2) + ":" + ("0" + m % 60).slice(-2);
    } else { $("r-fin").textContent = "—"; }
    $("b-guardar").disabled = !(svc && (elegido || nuevo));
  }
  function pintar(lista, q) {
    res.innerHTML = "";
    if (!lista.length && q) { var s = document.createElement("span"); s.className = "sutil"; s.textContent = "Sin coincidencias. Use «Cliente nuevo»."; res.appendChild(s); return; }
    lista.forEach(function (c) {
      var b = document.createElement("button");
      b.type = "button"; b.className = "resultado"; b.textContent = c.nombre + " · " + c.telefono;
      b.addEventListener("click", function () {
        elegido = c; nuevo = false; caja.hidden = true; cliente.value = c.id;
        res.innerHTML = ""; b.className = "resultado resultado--elegido"; res.appendChild(b); resumir();
      });
      res.appendChild(b);
    });
  }
  $("buscar-cliente").addEventListener("input", function (e) {
    elegido = null; cliente.value = ""; resumir();
    var q = e.target.value.trim();
    clearTimeout(temporizador);
    if (q.length < 2) { res.innerHTML = ""; return; }
    temporizador = setTimeout(function () {
      fetch(f.dataset.urlBuscar + "?q=" + encodeURIComponent(q), { credentials: "same-origin" })
        .then(function (r) { return r.json(); }).then(function (d) { pintar(d.clientes, q); });
    }, 250);
  });
  $("b-nuevo").addEventListener("click", function () {
    nuevo = !nuevo; elegido = null; cliente.value = ""; caja.hidden = !nuevo; res.innerHTML = "";
    if (nuevo) nombre.focus(); resumir();
  });
  document.querySelectorAll("#op-servicios .opcion").forEach(function (o) {
    o.addEventListener("click", function () {
      if (o.disabled) return;
      document.querySelectorAll("#op-servicios .opcion").forEach(function (x) { x.classList.remove("opcion--elegida"); x.setAttribute("aria-pressed", "false"); });
      o.classList.add("opcion--elegida"); o.setAttribute("aria-pressed", "true");
      servicio.value = o.dataset.id; svc = o.dataset; resumir();
    });
  });
  f.addEventListener("submit", function (e) {
    if (nuevo && (!nombre.value.trim() || !/^\d{10}$/.test(tel.value.trim()))) {
      e.preventDefault(); tel.focus(); alert("Escriba el nombre y un teléfono de 10 dígitos.");
    }
  });
})();
