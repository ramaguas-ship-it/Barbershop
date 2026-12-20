// Gráficas SVG sin dependencias: líneas (con serie discontinua) y barras. Datos en data-grafica (JSON).
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  function css(n, def) { var v = getComputedStyle(document.documentElement).getPropertyValue("--" + n).trim(); return v || def; }
  function el(t, a, p) { var e = document.createElementNS(NS, t); for (var k in a) e.setAttribute(k, a[k]); if (p) p.appendChild(e); return e; }
  function color(n) { return n === "cobre" ? css("cobre", "#ce996d") : css("oscuro", "#2a2d28"); }

  function dibujar(host) {
    var d; try { d = JSON.parse(host.dataset.grafica); } catch (e) { return; }
    var W = 820, H = 300, L = 48, R = 30, T = 14, B = 34, iw = W - L - R, ih = H - T - B;
    var svg = el("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": host.dataset.titulo || "Gráfica" }, null);
    svg.style.width = "100%"; svg.style.height = "auto";
    var todos = []; d.series.forEach(function (s) { s.valores.forEach(function (v) { if (v !== null) todos.push(v); }); });
    var max = (Math.max.apply(null, todos.concat([0])) || 1) * 1.15, n = d.etiquetas.length;
    var paso = Math.max(1, Math.ceil(max / 4 / 5) * 5 > 0 && max > 8 ? Math.round(max / 4) : max / 4);
    for (var i = 0; i <= 4; i++) {
      var v = max * i / 4, y = T + ih - ih * i / 4;
      el("line", { x1: L, x2: W - R, y1: y, y2: y, stroke: css("linea", "#e4ddd0"), "stroke-dasharray": "4 4" }, svg);
      var t = el("text", { x: L - 8, y: y + 4, "text-anchor": "end", "font-size": 11, fill: css("gris", "#777") }, svg); t.textContent = v >= 10 ? Math.round(v) : v.toFixed(1);
    }
    var saltos = Math.max(1, Math.ceil(n / 9));
    function X(k) { return d.tipo === "barras" ? L + iw * (k + .5) / n : L + (n > 1 ? iw * k / (n - 1) : iw / 2); }
    function Y(v) { return T + ih - ih * v / max; }
    d.etiquetas.forEach(function (e, k) {
      if (k % saltos) return;
      var t = el("text", { x: X(k), y: H - 10, "text-anchor": "middle", "font-size": 11, fill: css("gris", "#777") }, svg); t.textContent = e;
    });
    d.series.forEach(function (s) {
      var c = color(s.color);
      if (d.tipo === "barras") {
        var bw = Math.min(30, iw / n * .6);
        s.valores.forEach(function (v, k) {
          if (v === null) return;
          var r = el("rect", { x: X(k) - bw / 2, y: Y(v), width: bw, height: Math.max(1, T + ih - Y(v)), rx: 4, fill: c }, svg);
          el("title", {}, r).textContent = d.etiquetas[k] + ": " + v;
        });
        return;
      }
      var pts = [], seg = [];
      s.valores.forEach(function (v, k) { if (v === null) { if (seg.length) pts.push(seg); seg = []; } else seg.push([X(k), Y(v), v, k]); });
      if (seg.length) pts.push(seg);
      pts.forEach(function (sg) {
        var dd = sg.map(function (p, j) { return (j ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join(" ");
        el("path", { d: dd, fill: "none", stroke: c, "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round", "stroke-dasharray": s.disc ? "7 5" : "none" }, svg);
        sg.forEach(function (p) { var ci = el("circle", { cx: p[0], cy: p[1], r: 3, fill: c }, svg); el("title", {}, ci).textContent = (s.nombre ? s.nombre + " · " : "") + d.etiquetas[p[3]] + ": " + p[2]; });
      });
    });
    host.textContent = ""; host.appendChild(svg);
    var ley = document.createElement("div"); ley.className = "leyenda";
    d.series.forEach(function (s) { if (!s.nombre) return; var i = document.createElement("span"); i.innerHTML = '<i style="background:' + color(s.color) + (s.disc ? ";opacity:.7" : "") + '"></i>'; i.appendChild(document.createTextNode(s.nombre)); ley.appendChild(i); });
    if (ley.children.length) host.insertBefore(ley, svg);
  }
  document.querySelectorAll("[data-grafica]").forEach(dibujar);
})();
