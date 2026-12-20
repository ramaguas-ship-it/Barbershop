"""Administrador · Predicciones con datos reales de la base (RF-31 a RF-35, RF-38, RF-40) y el procedimiento SQL de Vera."""
import json
from collections import defaultdict
from math import sqrt

from django.contrib import messages
from django.views.decorators.http import require_http_methods

from apps.acceso.decoradores import rol_requerido
from apps.acceso.panel import render_panel
from apps.acceso.templatetags.ui import dinero
from servicios.repositorio import ErrorNegocio, obtener_repositorio

TIPOS = [("ventas", "Ventas", "RF-32"), ("citas", "Cantidad de citas", "RF-31"), ("servicios", "Servicios más solicitados", "RF-31"),
         ("horarios", "Demanda por horarios", "RF-31"), ("inasistencia", "Riesgo de inasistencia", "RF-33"),
         ("inventario", "Reposición de inventario", "RF-34"), ("estilos", "Estilos y retorno", "RF-38 · RF-40")]
PERIODOS = [("7", "Próxima semana"), ("14", "Próximas 2 semanas"), ("30", "Próximo mes")]
EQUIVALENTE = {"ventas": "ventas", "citas": "demanda", "servicios": "servicios", "horarios": "demanda"}
COLORES_DONA = ["#2a2d28", "#ce996d", "#8f8a7d", "#d9cbb8", "#e4ddd0"]


def _linea(etiquetas, series):
    return {"tipo": "linea", "etiquetas": etiquetas, "series": [{"nombre": n, "valores": v, "color": c, "disc": d} for n, v, c, d in series]}


def _barras(etiquetas, valores, color, nombre=""):
    return {"tipo": "barras", "etiquetas": etiquetas, "series": [{"nombre": nombre, "valores": valores, "color": color, "disc": False}]}


def _nivel(p):
    return "Alto" if p >= .3 else "Medio" if p >= .15 else "Bajo"


def _principal(D, tipo, h, b):
    """Devuelve (gráfico | None, nota, tabla | None) del cuadro principal según el tipo."""
    if tipo == "ventas":
        sem, real, prev, *_ = D.ventas(h, b)
        return _linea(sem, [("Ventas reales", real, "oscuro", False), ("Ventas estimadas", prev, "cobre", True)]), "", None
    if tipo == "citas":
        et, hist, prev = D.demanda(h, b)
        return _linea(et, [("Histórico", hist, "oscuro", False), ("Pronóstico", prev, "cobre", True)]), "", None
    if tipo == "servicios":
        *_, servicios, por_serv = D.ventas(h, b)
        return _barras(servicios, por_serv, "cobre", "Ventas previstas por servicio (USD)"), "", None
    if tipo == "horarios":
        horas, vals = D.demanda_por_hora(h, b)
        return (_barras(horas, vals, "oscuro", "Citas previstas por hora"),
                "Promedio de citas por hora en las últimas 8 semanas, escalado al período.", None)
    if tipo == "inasistencia":
        filas = [[c, cita, s, f"{p * 100:.0f} %", _nivel(p)] for c, cita, s, p, _ in D.inasistencia(b)]
        return (None, "Clientes con mayor probabilidad de no asistir. Sugerencia: confirmar por llamada o correo.",
                {"cab": ["Cliente", "Próxima cita", "Servicio", "Prob.", "Nivel"], "filas": filas, "nivel": 4})
    if tipo == "inventario":
        filas = [[p, str(s), c, cob, f, str(cant), n] for p, s, c, cob, f, cant, n in D.reposicion(h)]
        return (None, f"Cantidad sugerida para cubrir {h} días más el stock mínimo.",
                {"cab": ["Producto", "Stock", "Consumo/día", "Cobertura", "Reponer antes de", "Sugerido", "Estado"], "filas": filas, "nivel": 6})
    nombres, vals = D.estilos(b)
    filas = [[c, u, str(d), r, s] for c, u, d, r, s in D.retorno()]
    return (_barras(nombres, vals, "cobre", "Estilos más elegidos (90 días)"),
            "Recordatorio de retorno · la sugerencia es apoyo; el barbero decide siempre el corte.",
            {"cab": ["Cliente", "Último servicio", "Días", "Retorno sugerido", "Complementario"], "filas": filas, "nivel": None})


def _vera(repo, request, tipo, h, barbero_id):
    """Ejecuta el procedimiento de Vera (el cálculo siempre viene del SQL) y arma el resultado a mostrar."""
    if tipo not in EQUIVALENTE:
        return {"aviso": "El SQL de Vera no genera series guardadas para esta selección. Las gráficas existentes permanecen disponibles."}
    if h not in (7, 30):
        return {"aviso": "Vera solo admite día, semana, mes o trimestre. Seleccione 7 o 30 días para esta integración."}
    try:
        registros = repo.generar_prediccion_vera(EQUIVALENTE[tipo], "semana" if h == 7 else "mes", request.usuario, barbero_id)
    except ErrorNegocio as e:
        return {"error": f"No se generó la predicción SQL: {e}"}
    if not registros:
        return {"aviso": "La ejecución SQL finalizó sin resultados para los filtros seleccionados."}
    suma, var = defaultdict(float), defaultdict(float)
    dim = (lambda r: r["franja_hora"]) if tipo == "horarios" else (lambda r: r["id_servicio"]) if tipo == "servicios" else (lambda r: r["fecha_objetivo"])
    for r in registros:
        k = dim(r)
        suma[k] += max(0.0, float(r["valor_estimado"]))
        var[k] += float(r["margen_error"]) ** 2
    claves = sorted(suma)
    nombres = {s["id"]: s["nombre"] for s in repo.servicios()} if tipo == "servicios" else {}
    etq = lambda k: f"{k:02d}:00" if tipo == "horarios" else nombres.get(k, f"Servicio #{k}") if tipo == "servicios" else f"{k:%d/%m/%Y}"
    total = sum(suma.values())
    prueba = any(r["es_dato_prueba"] for r in registros)
    o = registros[0]
    grafico = (_barras([etq(k) for k in claves], [round(suma[k], 2) for k in claves], "cobre") if tipo in ("horarios", "servicios")
               else _linea([f"{k:%d/%m}" for k in claves], [("Estimado", [round(suma[k], 2) for k in claves], "cobre", False)]))
    return {"prueba": prueba, "total": dinero(total) if EQUIVALENTE[tipo] == "ventas" else f"{total:.1f}", "metodo": o["metodo"],
            "desde": f"{o['datos_desde']:%d/%m/%Y}", "hasta": f"{o['datos_hasta']:%d/%m/%Y}", "grafico": json.dumps(grafico),
            "filas": [[etq(k), f"{suma[k]:.2f}", f"{sqrt(var[k]):.2f}"] for k in claves[:30]]}


@rol_requerido("administrador")
@require_http_methods(["GET", "POST"])
def predicciones(request):
    repo = obtener_repositorio()
    D = repo.predicciones_bd()
    src = request.POST if request.method == "POST" else request.GET
    tipo = src.get("tipo", "ventas")
    if tipo not in {k for k, _, _ in TIPOS}:
        tipo = "ventas"
    periodo = src.get("periodo", "7")
    if periodo not in {k for k, _ in PERIODOS}:
        periodo = "7"
    barbero = src.get("barbero", "Todos")
    if barbero not in D.BARBEROS:
        barbero = "Todos"
    h = int(periodo)
    vera = _vera(repo, request, tipo, h, D.barberos.get(barbero)) if request.method == "POST" else None
    if vera and "grafico" in vera:
        messages.info(request, "Predicción SQL de Vera generada y guardada en PostgreSQL.")
    nombre, rf = next((n, r) for k, n, r in TIPOS if k == tipo)
    graf, nota, tabla = _principal(D, tipo, h, barbero)
    _, _, prev_c = D.demanda(h, barbero)
    citas = round(sum(v for v in prev_c[28:] if v))
    _, real, prev_v, servicios, por_serv = D.ventas(h, barbero)
    ultima, estimada = real[4] or 0, prev_v[5] or 0
    delta = f"{(estimada - ultima) / ultima * 100:+.1f} % vs semana actual".replace(".", ",") if ultima else "sin ventas previas"
    top = servicios[por_serv.index(max(por_serv))] if any(por_serv) else "—"
    horas, por_hora = D.demanda_por_hora(h, barbero)
    pico = horas[por_hora.index(max(por_hora))] if any(por_hora) else "—"
    ingresos = sum(por_serv)
    orden = sorted(zip(servicios, por_serv), key=lambda x: -x[1])
    g = [(n, v) for n, v in orden[:4]] + ([("Otros", sum(v for _, v in orden[4:]))] if len(orden) > 4 else [])
    suma = sum(v for _, v in g) or 1
    acum, partes, dona = 0, [], []
    for i, (n, v) in enumerate(g):
        ini, acum = acum, acum + v * 100 / suma
        partes.append(f"{COLORES_DONA[i]} {ini:.2f}% {acum:.2f}%")
        dona.append(dict(nombre=n, pct=round(v * 100 / suma), color=COLORES_DONA[i]))
    para = "la barbería" if barbero == "Todos" else barbero
    contexto = {"tipos": TIPOS, "periodos": PERIODOS, "barberos": D.BARBEROS, "tipo": tipo, "periodo": periodo, "barbero": barbero, "h": h,
                "nombre": nombre, "rf": rf, "grafico": json.dumps(graf) if graf else None, "nota": nota, "tabla": tabla, "vera": vera,
                "desde": f"{D.desde:%d/%m/%Y}", "hoy": f"{D.hoy:%d/%m/%Y}",
                "k_ingresos": dinero(ingresos), "k_delta": delta, "k_citas": citas, "k_top": top, "k_pico": pico,
                "dona": dona, "dona_css": f"conic-gradient({', '.join(partes)})" if partes else "none",
                "resumen": f"Para {para} se estiman {citas} citas en los próximos {h} días e ingresos de {dinero(ingresos)}. La hora con más movimiento es "
                           f"{pico} y «{top}» es el servicio que más ingresa. Las cifras se recalculan con cada cita y pago registrados."}
    return render_panel(request, "administrador/predicciones.html", contexto, "predicciones")
