// Sitio público: menú en pantallas angostas y aparición de tarjetas al desplazarse.
(function () {
  "use strict";
  var boton = document.getElementById("sitio-menu");
  var nav = document.getElementById("sitio-nav");
  if (boton && nav) {
    boton.addEventListener("click", function () {
      var abierto = nav.classList.toggle("abierto");
      boton.setAttribute("aria-expanded", abierto ? "true" : "false");
    });
    nav.addEventListener("click", function (e) {
      if (e.target.tagName === "A") { nav.classList.remove("abierto"); boton.setAttribute("aria-expanded", "false"); }
    });
  }

  var elementos = document.querySelectorAll(".revela");
  if (!("IntersectionObserver" in window)) {
    elementos.forEach(function (el) { el.classList.add("visible"); });
    return;
  }
  var obs = new IntersectionObserver(function (entradas) {
    entradas.forEach(function (en) {
      if (en.isIntersecting) { en.target.classList.add("visible"); obs.unobserve(en.target); }
    });
  }, { threshold: 0.12 });
  elementos.forEach(function (el, i) {
    el.style.transitionDelay = ((i % 4) * 70) + "ms";
    obs.observe(el);
  });
})();
