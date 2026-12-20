// Pago en línea: elegir la cita, revisar la tarjeta en el navegador (no se envía) y confirmar.
(function () {
  "use strict";
  var form = document.getElementById("form-pago");
  if (!form) return;
  var $ = function (id) { return document.getElementById(id); };
  var citas = form.querySelectorAll(".opcion");

  function dinero(v) { return "$" + Number(v).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function aviso(t) { var a = $("p-aviso"); a.hidden = !t; if (t) a.querySelector("span").textContent = t; }
  function mostrar(b) {
    citas.forEach(function (x) { var on = x === b; x.classList.toggle("opcion--elegida", on); x.setAttribute("aria-pressed", on ? "true" : "false"); });
    $("p-cita").value = b.dataset.id;
    $("p-servicio").textContent = b.dataset.servicio; $("p-estilo").textContent = b.dataset.estilo;
    $("p-fecha").textContent = b.dataset.fecha; $("p-barbero").textContent = b.dataset.barbero; $("p-duracion").textContent = b.dataset.duracion + " min";
    $("p-subtotal").textContent = dinero(b.dataset.monto); $("p-total").textContent = dinero(b.dataset.monto);
    $("p-pagar").lastChild.textContent = "Pagar " + dinero(b.dataset.monto);
    var img = $("p-img"); img.innerHTML = ""; if (b.dataset.img) { var i = document.createElement("img"); i.src = b.dataset.img; i.alt = ""; img.appendChild(i); }
    var r = $("p-retencion"); r.hidden = !b.dataset.retencion;
    if (b.dataset.retencion) r.textContent = "Horario retenido por alta demanda: quedan " + b.dataset.retencion + " min para pagar.";
    aviso("");
  }
  citas.forEach(function (b) { b.addEventListener("click", function () { mostrar(b); }); });
  mostrar(form.querySelector(".opcion--elegida") || citas[0]);

  $("t-numero").addEventListener("input", function (e) { e.target.value = e.target.value.replace(/\D/g, "").slice(0, 16).replace(/(.{4})/g, "$1 ").trim(); });
  $("t-venc").addEventListener("input", function (e) {
    var d = e.target.value.replace(/\D/g, "").slice(0, 4); e.target.value = d.length > 2 ? d.slice(0, 2) + "/" + d.slice(2) : d;
  });
  $("t-cvv").addEventListener("input", function (e) { e.target.value = e.target.value.replace(/\D/g, "").slice(0, 4); });

  function luhn(n) {
    var s = 0, alt = false;
    for (var i = n.length - 1; i >= 0; i--) { var d = +n[i]; if (alt) { d *= 2; if (d > 9) d -= 9; } s += d; alt = !alt; }
    return s % 10 === 0;
  }
  form.addEventListener("submit", function (e) {
    var num = $("t-numero").value.replace(/\D/g, ""), v = $("t-venc").value.match(/^(\d\d)\/(\d\d)$/), cvv = $("t-cvv").value, err = "";
    var hoy = new Date(), mm = v ? +v[1] : 0, aa = v ? 2000 + +v[2] : 0;
    if (($("t-titular").value || "").trim().length < 3) err = "Escriba el nombre del titular.";
    else if (num.length < 13 || !luhn(num)) err = "El número de tarjeta no es válido (para la demostración use 4242 4242 4242 4242).";
    else if (!v || mm < 1 || mm > 12 || aa < hoy.getFullYear() || (aa === hoy.getFullYear() && mm < hoy.getMonth() + 1)) err = "La fecha de vencimiento no es válida o ya pasó.";
    else if (cvv.length < 3) err = "Escriba el CVV de 3 o 4 dígitos.";
    if (err) { e.preventDefault(); aviso(err); return; }
    $("p-pagar").disabled = true;
    $("p-pagar").lastChild.textContent = "Procesando el pago…";
    ["t-titular", "t-numero", "t-venc", "t-cvv"].forEach(function (id) { $(id).value = ""; });
  });
})();
