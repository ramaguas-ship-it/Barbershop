# Barbershop · Sistema web de gestión de barbería (Django + PostgreSQL)

Aplicación web escrita en **HTML, CSS y JavaScript** (carpetas separadas) sobre **Django**, con la base de datos
**PostgreSQL alojada en Supabase** y conectada con el motor de Django (`django.db.backends.postgresql`, configurado en
`barbershop/settings.py`). La lógica de negocio (reservar, cancelar, retener horario, predicciones) vive en la base:
procedimientos, funciones, triggers y vistas, que se invocan con SQL parametrizado desde el cursor de Django.

## Estructura

```
Barbershop/
├── manage.py               arranque de Django
├── requirements.txt
├── .env.ejemplo            copiar como .env (nunca subirlo a git)
├── instalar_bd.py          aplica los scripts SQL y crea el administrador
├── respaldar_bd.py         respaldo y restauración (pg_dump / pg_restore)
├── barbershop/             configuración de Django (settings, urls, wsgi)
├── servicios/              acceso a datos sobre Django (Módulo 2, Marcillo)
│   ├── conexion.py         acceso a la base sobre django.db y traducción de errores
│   ├── repositorio_pg.py   todas las operaciones de datos
│   ├── predicciones_bd.py  llamadas a las funciones de Vera (sp_generar_prediccion)
│   ├── seguridad.py  correo.py  almacenamiento.py  config.py
├── datos/                  constantes del negocio (demo.py)
├── apps/                   una carpeta por rol: vistas y rutas (solo Python)
│   ├── acceso/             ingreso, registro, recuperar, marco del panel (menus.py, panel.py), iconos (templatetags)
│   ├── publico/            inicio, detalle de servicio, entrada a la reserva y «Llegué sin cita» (sin sesión)
│   ├── cliente/            todas las pantallas del cliente (migradas)
│   ├── barbero/            agenda, asistencia, cita rápida, clientes, historial (migradas)
│   └── administrador/      inicio, citas, servicios, catálogo, barberos, turnos, horarios, alta demanda, cobros, reembolsos, proveedores, inventario, página pública, predicciones (migradas)
├── templates/              SOLO HTML
│   ├── base.html  acceso/  panel/ (marco: barra, áreas, talonario)  cliente/  componentes/
├── static/
│   ├── css/                SOLO CSS  (tema, componentes, disposicion, sitio, reserva)
│   ├── js/                 SOLO JavaScript (.js)
│   ├── fuentes/  img/
├── db/                     01_BarberShop.sql · 02_extensiones_app.sql · 03_predicciones_vera.sql · 04_telefono_10_digitos.sql (opcional, con acuerdo del equipo)
└── pruebas/                prueba_integracion.py (41 pasos) · prueba_web.py (capa Django)
```

## Ejecutar (Windows)

```
py -3.12 -m pip install -r requirements.txt
copy .env.ejemplo .env          (completar BARBERSHOP_DB_URL; usar la base de PRUEBAS)
py -3.12 instalar_bd.py         (aplica extensiones y crea el administrador)
py -3.12 manage.py runserver
```
Abrir http://localhost:8000

## Reglas de trabajo

- Ninguna vista escribe SQL: todo pasa por `servicios/repositorio_pg.py` (las consultas nuevas se piden a Marcillo).
- HTML solo en `templates/`, CSS solo en `static/css/`, JavaScript solo en `static/js/`. Nada de `<style>` ni `<script>` con código dentro de las plantillas.
- Cada integrante edita los archivos de su módulo. Los cambios en tablas o funciones se coordinan con Vera.
- Probar en una copia de la base antes de integrar.

## Cómo migrar una pantalla (patrón)

1. **Vista** en `apps/<rol>/views.py`, protegida con `@rol_requerido("cliente")`; llama al repositorio y arma el contexto.
2. **Ruta** en `apps/<rol>/urls.py`.
3. **Plantilla** en `templates/<rol>/<pantalla>.html` que extiende `panel/base_panel.html`; la vista usa `render_panel(...)` de `apps/acceso/panel.py`.
4. **JavaScript** (si lo necesita) en `static/js/<pantalla>.js`.
5. Acciones que cambian datos: formulario `POST` con `{% csrf_token %}`; verificar en la vista que el registro es del usuario.
6. Añadir pasos a `pruebas/prueba_web.py`.
La pantalla de referencia es **Mis citas** (`apps/cliente/views.py`, `templates/cliente/mis_citas.html`, `static/js/mis_citas.js`).

## Estado de la migración

| Pantalla | Estado |
|---|---|
| Ingreso / salida, control de roles | Hecho |
| Cliente: Mis citas (listar, filtrar, cancelar) | Hecho |
| Registro y recuperar contraseña | Hecho |
| Marco del panel (barra, áreas, talonario, «Ir a…», menú de usuario) | Hecho |
| Página pública: inicio, detalle de servicio, elección de estilo | Hecho |
| «Llegué sin cita» (kiosco del local) | Hecho |
| Cliente: Reservar y Reprogramar | Hecho |
| Perfil (los 3 roles: `apps/acceso/perfil.py`) | Hecho |
| Cliente: servicios, estilos, barberos, pagos, pago en línea, reembolsos, domicilio | Hecho |
| Barbero (agenda, mis citas, asistencia, cita rápida, clientes, historial, mi caja) | Hecho |
| Administración (agenda, catálogo, caja, almacén, página pública, configuración) | Hecho |
| Predicciones (gráficas en JavaScript, `static/js/graficas.js`; la generación con SQL de Vera exige `03_predicciones_vera.sql` y al menos 14 días de historial) | Hecho |

El código anterior hecho con Flet queda como referencia de qué hace cada pantalla.

## Pruebas (solo sobre una base de PRUEBAS)

```
py -3.12 pruebas/prueba_integracion.py correo_admin clave_admin     (41 pasos de base y repositorio)
py -3.12 pruebas/prueba_web.py                                       (ingreso, registro, permisos, CSRF, panel, Mis citas, cancelar, página pública, reservar, reprogramar, kiosco, pagos, reembolsos, domicilio, perfil y área del barbero; 192 pasos, incluye validaciones de entrada y toda el área de administración)
```
`prueba_web.py` usa `PRUEBA_ADMIN_CORREO` y `PRUEBA_ADMIN_CLAVE` si el administrador de prueba es otro.

## Despliegue

- Poner `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` y `DJANGO_CSRF_ORIGENES` en el entorno del hosting.
- Archivos estáticos: `py -3.12 manage.py collectstatic --noinput` (WhiteNoise los sirve).
- Servidor en Linux: `gunicorn barbershop.wsgi` (en Windows se usa `runserver` solo para desarrollo).
- Las sesiones van en una cookie firmada: no requieren tablas de Django en la base.
- Supabase: usar la cadena del **Session pooler** (funciona también en hostings con solo IPv4) con `?sslmode=require` en `BARBERSHOP_DB_URL`.
- El motor PostgreSQL de Django necesita un controlador instalado (`psycopg`, en `requirements.txt`); el código del proyecto no lo importa.
- No se ejecuta `manage.py migrate`: las tablas las crean los scripts de `db/` (así los triggers y procedimientos no se tocan).

## Seguridad

- Contraseñas con pbkdf2_sha256; bloqueo por intentos fallidos en la base.
- CSRF en todos los formularios; cookies de sesión HttpOnly (y Secure en producción).
- Permisos por rol comprobados en cada vista, no solo ocultando botones.
- Consultas parametrizadas (`%s`) por el cursor de Django. Nunca subir `.env` ni compartir sus claves.

## Parte de Marcillo (módulos 2 y 9)

Esta sección indica qué le corresponde a Marcillo en el proyecto y qué se hizo en cada parte.

### Módulo 2. Puente base de datos ↔ app
- Conexión a PostgreSQL (Supabase) mediante Django, con pool de conexiones. psycopg se conserva únicamente como controlador de Django.
- Traducción de los errores de la base de datos a mensajes comprensibles para el usuario.
- Repositorio con todas las operaciones de datos que usa la aplicación. Ningún módulo consulta la base directamente: las consultas nuevas se solicitan a Marcillo.
- Configuración por archivo `.env` (plantilla `.env.ejemplo`) e instalador de la base de datos (`instalar_bd.py`), con `diagnostico_ingreso.py` para revisar problemas de ingreso.
- Rendimiento: cada lectura es una sola sentencia (antes BEGIN, consulta y COMMIT), los horarios de todos los barberos se piden en una consulta y la disponibilidad se guarda 3 segundos.
- Proyecto Django base: `manage.py`, `requirements.txt` y `barbershop/` (configuración, rutas y arranque). El servicio de recordatorios por correo arranca con `runserver` y con gunicorn.

Archivos: `servicios/conexion.py`, `servicios/config.py`, `servicios/repositorio.py`, `servicios/repositorio_pg.py`, `instalar_bd.py`, `diagnostico_ingreso.py`, `manage.py`, `requirements.txt`, `.env.ejemplo`, `barbershop/`.

### Módulo 9. Pruebas y documentación
- `pruebas/prueba_integracion.py`: 36 pasos sobre la base y el repositorio.
- `pruebas/prueba_web.py`: 201 pasos sobre la capa web (cliente, barbero y administración), con validaciones de entrada, permisos por rol y subida de imágenes.
- Cada integrante agrega a estas pruebas los pasos de su módulo y documenta su parte. Marcillo reúne el informe final.
- Todas las pruebas se ejecutan únicamente sobre una copia de la base de datos.

Archivos: `pruebas/`, `datos/demo.py`, `README.md`.

### Pendientes de esta parte
- Despliegue en un servidor: recolección de estáticos, gunicorn, variables de entorno y HTTPS.
- Pruebas con el equipo e informe final.
