"""Ingreso, registro, recuperación de contraseña y salida (RF-01, RF-02). La verificación de la contraseña, el
bloqueo por intentos y el registro del acceso los hace el repositorio (servicios/repositorio_pg.py)."""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from servicios.repositorio import ErrorNegocio, obtener_repositorio

from .decoradores import rol_requerido
from .menus import INICIO_ROL, MENUS, url_modulo
from .panel import render_panel


def _destino(usuario, reserva=None):
    if usuario["rol"] == "cliente" and reserva and reserva.get("servicio_id"):
        return url_modulo("cliente", "reservar")          # eligió un servicio en la página pública antes de ingresar
    return url_modulo(usuario["rol"], INICIO_ROL[usuario["rol"]])


def _iniciar(request, usuario, mensaje=None):
    reserva = request.session.get("reserva")               # la selección de la página pública sobrevive al ingreso
    request.session.flush()
    request.session["uid"] = usuario["id"]
    if reserva:
        request.session["reserva"] = reserva
    if mensaje:
        messages.success(request, mensaje)


def ingresar(request):
    if request.usuario:
        return redirect(_destino(request.usuario))
    error, correo = None, ""
    siguiente = request.POST.get("next") or request.GET.get("next") or ""
    if request.method == "POST":
        correo = request.POST.get("correo", "")
        try:
            usuario = obtener_repositorio().autenticar(correo, request.POST.get("clave", ""))
        except ErrorNegocio as e:
            error = str(e)
        else:
            _iniciar(request, usuario)
            if siguiente and url_has_allowed_host_and_scheme(siguiente, allowed_hosts={request.get_host()}):
                return redirect(siguiente)
            return redirect(_destino(usuario, request.session.get("reserva")))
    return render(request, "acceso/ingresar.html", {"modo": "ingresar", "error": error, "correo": correo, "siguiente": siguiente})


def registro(request):
    if request.usuario:
        return redirect(_destino(request.usuario))
    error, datos = None, {}
    if request.method == "POST":
        datos = {k: request.POST.get(k, "").strip() for k in ("nombre", "telefono", "correo")}
        clave = request.POST.get("clave", "")
        try:
            if not request.POST.get("consentimiento"):
                raise ErrorNegocio("Debe aceptar el tratamiento de datos personales.")
            usuario = obtener_repositorio().registrar_cliente(datos["nombre"], datos["telefono"], datos["correo"], clave, consentimiento=True)
        except ErrorNegocio as e:
            error = str(e)
        else:
            _iniciar(request, usuario, "Cuenta creada. ¡Bienvenido a Barbershop!")
            return redirect(_destino(usuario, request.session.get("reserva")))
    return render(request, "acceso/ingresar.html", {"modo": "registro", "error": error, "datos": datos})


def recuperar(request):
    """Paso 1: correo → código. Paso 2: código + nueva contraseña."""
    if request.usuario:
        return redirect(_destino(request.usuario))
    repo = obtener_repositorio()
    if request.method == "GET" and request.GET.get("paso") != "2":
        request.session.pop("rec_correo", None)
    correo = request.session.get("rec_correo", "")
    error = None
    if request.method == "POST":
        if request.POST.get("accion") == "codigo":
            correo = request.POST.get("correo", "").strip()
            try:
                repo.solicitar_recuperacion(correo)
            except ErrorNegocio as e:
                error = str(e)
            else:
                request.session["rec_correo"] = correo
                messages.success(request, "Si el correo está registrado, enviamos un código. Revisa tu bandeja y la carpeta de spam.")
                return redirect("/recuperar/?paso=2")
        elif request.POST.get("accion") == "cambiar":
            nueva, repite = request.POST.get("clave", ""), request.POST.get("clave2", "")
            try:
                if nueva != repite:
                    raise ErrorNegocio("Las contraseñas no coinciden.")
                repo.restablecer_con_codigo(correo, request.POST.get("codigo", ""), nueva)
            except ErrorNegocio as e:
                error = str(e)
            else:
                request.session.pop("rec_correo", None)
                messages.success(request, "Contraseña actualizada. Ya puedes ingresar.")
                return redirect("acceso:ingresar")
    paso = 2 if correo and (request.GET.get("paso") == "2" or request.POST.get("accion") == "cambiar") else 1
    return render(request, "acceso/ingresar.html", {"modo": "recuperar", "paso": paso, "error": error, "correo": correo})


@require_POST
def salir(request):
    request.session.flush()
    messages.success(request, "Sesión cerrada correctamente.")
    return redirect("publico:inicio")


@rol_requerido("cliente", "barbero", "administrador")
def modulo(request, rol, modulo):
    """Módulos del panel que aún no se migraron: se muestran dentro del mismo marco."""
    if rol != request.usuario["rol"]:
        return render(request, "acceso/sin_permiso.html", status=403)
    nombre = next((n for _, _, _, mods in MENUS[rol] for k, n, _ in mods if k == modulo), None)
    if not nombre:
        raise Http404
    return render_panel(request, "panel/en_migracion.html", {"titulo": nombre}, modulo)
