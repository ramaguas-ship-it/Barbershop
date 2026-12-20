"""Página pública: inicio (landing), detalle de servicio y entrada a la reserva. El contenido sale de repo.contenido(),
que edita el administrador. Ninguna vista escribe SQL: todo pasa por servicios/repositorio_pg.py."""
from django.contrib import messages
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from apps.acceso.menus import INICIO_ROL, url_modulo
from apps.acceso.templatetags.ui import imagen
from servicios.repositorio import ErrorNegocio, obtener_repositorio

NOMBRE_CATEGORIA = {"clasicos": "Estilo de corte", "barba": "Estilo de corte y barba", "infantil": "Estilo infantil", "tintes": "Tono de tinte"}
ICONOS_BENEFICIO = ["calendario", "tijeras", "reloj", "escudo", "estrella", "etiqueta"]


def _enlaces_navegacion(secciones):
    enlaces = [(k, t) for k, t in (("servicios", "Servicios"), ("estilos", "Catálogo"), ("equipo", "Barberos"), ("nosotros", "Nosotros"))
               if secciones.get(k, True)]
    return enlaces + [("contacto", "Contacto")]


def _sitio(request, extra):
    """Contexto común de la cabecera del sitio."""
    u = request.usuario
    return {"mi_panel": url_modulo(u["rol"], INICIO_ROL[u["rol"]]) if u else None, **extra}


def inicio(request):
    repo = obtener_repositorio()
    k = repo.contenido()
    sec = k["secciones"]
    cats = repo.categorias()
    turno = repo.proximo_turno()
    ctx = {
        "k": k, "sec": sec, "turno": turno,
        "beneficios": [dict(b, icono=ICONOS_BENEFICIO[i % len(ICONOS_BENEFICIO)], n=f"{i + 1:02d}")
                       for i, b in enumerate(x for x in k["beneficios"] if x["visible"])],
        "servicios": repo.servicios(solo_activos=True) if sec["servicios"] else [],
        "categorias": [{"clave": c, "nombre": n, "estilos": repo.estilos(c)} for c, n in cats] if sec["estilos"] else [],
        "barberos": repo.barberos(solo_activos=True) if sec.get("equipo", True) else [],
        "equipo": k.get("equipo", {"titulo": "Nuestro", "destacada": "equipo.", "texto": ""}),
        "enlaces": _enlaces_navegacion(sec),
        "estilo_elegido": (request.session.get("reserva") or {}).get("estilo"),
    }
    return render(request, "publico/inicio.html", _sitio(request, ctx))


def servicio(request, servicio_id):
    repo = obtener_repositorio()
    s = repo.servicio(servicio_id)
    if not s or not s["activo"]:
        raise Http404
    estilos = []
    if s["categoria"]:
        for e in repo.estilos(s["categoria"]):
            estilos.append(dict(e, precio_final=e["precio"] if e["precio"] is not None else s["precio"], especial=e["precio"] is not None))
    antes_despues = s["antes_despues"] if s["antes_despues"] else None
    ctx = {"s": s, "estilos": estilos, "nombre_categoria": NOMBRE_CATEGORIA.get(s["categoria"], "estilo").lower(),
           "antes_despues": antes_despues, "enlaces": []}
    return render(request, "publico/servicio.html", _sitio(request, ctx))


@require_GET
def reservar(request):
    """Entrada única a la reserva: guarda la selección (servicio y estilo) y lleva a ingresar o al módulo de reserva."""
    repo = obtener_repositorio()
    reserva = {}
    try:
        estilo_id = int(request.GET.get("estilo", "")) if request.GET.get("estilo") else None
        servicio_id = int(request.GET.get("servicio", "")) if request.GET.get("servicio") else None
        barbero_id = int(request.GET.get("barbero", "")) if request.GET.get("barbero") else None
    except ValueError:
        raise Http404
    if estilo_id:
        e = repo.estilo(estilo_id)
        if not e:
            raise Http404
        reserva["estilo"] = e["id"]
        if not servicio_id:       # el estilo define el servicio de su categoría
            s = next((x for x in repo.servicios(solo_activos=True) if x["categoria"] == e["categoria"]), None)
            servicio_id = s["id"] if s else None
    if servicio_id:
        s = repo.servicio(servicio_id)
        if not s or not s["activo"]:
            raise Http404
        reserva["servicio_id"] = s["id"]
    if barbero_id:
        if not any(b["id"] == barbero_id for b in repo.barberos(solo_activos=True)):
            raise Http404
        reserva["barbero_id"] = barbero_id
    if reserva:
        request.session["reserva"] = reserva
    u = request.usuario
    if not u:
        return redirect("acceso:ingresar")
    if u["rol"] == "cliente":
        return redirect(url_modulo("cliente", "reservar"))
    messages.info(request, "Las reservas en línea son para cuentas de cliente.")
    return redirect(reverse("publico:inicio"))


def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


@require_GET
def sin_cita_datos(request):
    """Barberos con su estado de hoy y los turnos libres del servicio elegido (JSON para la pantalla del local)."""
    repo = obtener_repositorio()
    servicio = repo.servicio(_entero(request.GET.get("servicio")) or 0)
    if not servicio or not servicio["activo"]:
        return JsonResponse({"barberos": [], "error": "Elija un servicio."})
    hoy = repo.ahora.date()
    salida = []
    for b in repo.barberos(solo_activos=True):
        estado, _ = repo.disponibilidad(b["id"])
        libres = [] if estado == "pausa" else repo.horarios_libres(b["id"], servicio["id"], hoy)
        etiqueta = {"ocupado": "Atendiendo ahora", "pausa": "En pausa"}.get(estado, "Disponible")
        salida.append({"id": b["id"], "nombre": b["nombre"], "especialidad": b["especialidad"] or "Barbero", "foto": imagen(b["foto"]),
                       "estado": estado, "etiqueta": etiqueta, "libres": libres,
                       "nota": f"Próximo turno: {libres[0]}" if libres else "Sin turnos libres hoy"})
    return JsonResponse({"barberos": salida})


def sin_cita(request):
    """«Llegué sin cita»: pantalla del local donde el propio cliente toma su turno de hoy (el pago es al terminar, en caja)."""
    repo = obtener_repositorio()
    if request.method == "POST":
        datos = dict(nombre=request.POST.get("nombre", ""), telefono=request.POST.get("telefono", "").strip(),
                     servicio_id=_entero(request.POST.get("servicio")), barbero_id=_entero(request.POST.get("barbero")),
                     hora=request.POST.get("hora", ""))
        if not (datos["servicio_id"] and datos["barbero_id"] and len(datos["hora"]) == 5):
            messages.error(request, "Elija servicio, barbero y una hora.")
            return redirect("publico:sin_cita")
        try:
            cid = repo.tomar_turno(datos)
        except ErrorNegocio as e:
            messages.error(request, str(e))
            return redirect("publico:sin_cita")
        request.session["turno_listo"] = cid
        return redirect("publico:sin_cita")
    cid = request.session.pop("turno_listo", None)
    if cid:
        c = next((x for x in repo.citas(fecha=repo.ahora.date()) if x["id"] == cid), None)
        if c:
            b = next((x for x in repo.barberos() if x["id"] == c["barbero_id"]), None)
            return render(request, "publico/sin_cita_listo.html", _sitio(request, {"enlaces": [], "c": c, "b": b, "codigo": f"A-{cid:03d}",
                                                                                   "primer_nombre": c["cliente"].split()[0]}))
    return render(request, "publico/sin_cita.html", _sitio(request, {"enlaces": [], "servicios": repo.servicios(solo_activos=True)}))
