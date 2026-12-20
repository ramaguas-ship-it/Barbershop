# Barbershop · Sistema web de gestión de barbería

Barbershop es una aplicación web para administrar una barbería. Reemplaza el manejo manual de agendas, cobros e inventario por un sistema centralizado con una base de datos PostgreSQL, donde las reglas del negocio se validan en la propia base mediante funciones, procedimientos almacenados, triggers, vistas y cursores.

Objetivo: organizar la atención de la barbería, evitar cruces de horarios y llevar el control de pagos, caja y productos.

Usuarios del sistema:

* Público: consulta los servicios y estilos, y puede solicitar atención sin cita.
* Cliente: reserva, reprograma y cancela citas, y consulta sus pagos y reembolsos.
* Barbero: gestiona su agenda, registra asistencia y atiende citas.
* Administrador: gestiona citas, servicios, barberos, horarios, caja, inventario, proveedores y predicciones de demanda.

## Aplicación en producción

Enlace de ejecución:
https://barbershop-7xf2.onrender.com

La aplicación está desplegada mediante Render y permite acceder al sistema desde un navegador web.

## Prototipo de Figma

Prototipo actualizado:
[Consultar archivos del prototipo de Figma](https://github.com/ramaguas-ship-it/Barbershop/tree/main/diseno/figma/Barbershop_V3)

El prototipo contempla los flujos de:

* Público
* Cliente
* Barbero
* Administrador

## Tecnologías principales

* Python 3.12: lenguaje de programación en el que está escrita la lógica del servidor.
* Django: framework web que gestiona las rutas, las vistas, los permisos por rol y la conexión con la base de datos.
* PostgreSQL (Supabase): base de datos relacional que almacena la información y ejecuta las funciones, procedimientos, triggers, vistas y cursores; Supabase la aloja en la nube.
* HTML, CSS y JavaScript: construyen la interfaz (estructura, estilos e interacción en el navegador).
* Render para despliegue: plataforma que publica la aplicación en internet para acceder desde cualquier navegador.

## Despliegue

La aplicación Barbershop cuenta con una versión publicada en Render.

* URL: https://barbershop-7xf2.onrender.com
* Framework: Django.
* Servidor: Render.
* Base de datos: PostgreSQL alojada en Supabase.
* Servidor de aplicación: Gunicorn.
* Archivos estáticos: WhiteNoise.

La configuración de producción utiliza variables de entorno para proteger las credenciales y parámetros de conexión.
Para ejecutar localmente el proyecto, consultar la sección «Ejecutar (Windows)».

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

## Parte de Vera (módulos 1 y 8)

Esta sección indica qué le corresponde a Vera en el proyecto y qué se hizo en cada parte.

### Módulo 1. Base de datos
* Diseño e implementación del modelo relacional en PostgreSQL: tablas, claves, relaciones y restricciones.
* Funciones, procedimientos almacenados, triggers, vistas y cursores con las reglas del negocio.
* Los cambios en tablas o funciones se coordinan con Vera.

Archivos: `db/01_BarberShop.sql`, `db/02_extensiones_app.sql`, `db/04_telefono_10_digitos.sql`.

### Módulo 8. Predicciones
* Series diarias y funciones de pronóstico de demanda.
* Procedimiento `sp_generar_prediccion`.
* Riesgo de inasistencia, reposición de inventario, indicadores y servicios más vendidos.
* Vistas de predicciones y de citas en riesgo, y cursor de recordatorios.

Archivos: `db/03_predicciones_vera.sql`, `servicios/predicciones_bd.py`, `apps/administrador/predicciones.py`, `templates/administrador/predicciones.html`, `static/js/graficas.js`.

## Parte de Marcillo (módulos 2 y 9)

Esta sección indica qué le corresponde a Marcillo en el proyecto y qué se hizo en cada parte.

### Módulo 2. Puente base de datos ↔ app
* Conexión a PostgreSQL (Supabase) mediante Django, con pool de conexiones. psycopg se conserva únicamente como controlador de Django.
* Traducción de los errores de la base de datos a mensajes comprensibles para el usuario.
* Repositorio con todas las operaciones de datos que usa la aplicación. Ningún módulo consulta la base directamente: las consultas nuevas se solicitan a Marcillo.
* Configuración por archivo `.env` (plantilla `.env.ejemplo`) e instalador de la base de datos (`instalar_bd.py`), con `diagnostico_ingreso.py` para revisar problemas de ingreso.
* Rendimiento: cada lectura es una sola sentencia (antes BEGIN, consulta y COMMIT), los horarios de todos los barberos se piden en una consulta y la disponibilidad se guarda 3 segundos.
* Proyecto Django base: `manage.py`, `requirements.txt` y `barbershop/` (configuración, rutas y arranque). El servicio de recordatorios por correo arranca con `runserver` y con gunicorn.

Archivos: `servicios/conexion.py`, `servicios/config.py`, `servicios/repositorio.py`, `servicios/repositorio_pg.py`, `instalar_bd.py`, `diagnostico_ingreso.py`, `manage.py`, `requirements.txt`, `.env.ejemplo`, `barbershop/`.

### Módulo 9. Pruebas y documentación
* `pruebas/prueba_integracion.py`: 36 pasos sobre la base y el repositorio.
* `pruebas/prueba_web.py`: 201 pasos sobre la capa web (cliente, barbero y administración), con validaciones de entrada, permisos por rol y subida de imágenes.
* Cada integrante agrega a estas pruebas los pasos de su módulo y documenta su parte. Marcillo reúne el informe final.
* Todas las pruebas se ejecutan únicamente sobre una copia de la base de datos.

Archivos: `pruebas/`, `datos/demo.py`, `README.md`.

## Parte de Amagua (módulos 3 y 4)

Esta sección indica qué le corresponde a Amagua en el proyecto y qué se hizo en cada parte.

### Módulo 3. Diseño y estructura
* Sistema de diseño: paleta, tipografías, componentes, identidad gráfica y estructura adaptable.
* Navegación por rol: áreas, submódulos y presentación del panel de cada rol.
* Prototipo en Figma.

Archivos: `static/css/` (`tema.css`, `componentes.css`, `disposicion.css`), `static/fuentes/`, `static/img/`, `templates/base.html`, `templates/panel/`, `templates/componentes/`, `apps/acceso/templatetags/`, `apps/acceso/menus.py`, `apps/acceso/panel.py`, `static/js/ui.js`, `static/js/panel.js`, `diseno/figma/`.

### Módulo 4 (parte). Acceso, perfil y página pública
* Pantallas de ingreso, registro, recuperación de contraseña y perfiles de los tres roles.
* Página pública: inicio y detalle de servicio.
* Editor del sitio: portada, avisos, contacto, beneficios, secciones, textos e imágenes.

Archivos: `apps/acceso/` (`views.py`, `perfil.py`, `urls.py`), `templates/acceso/`, `apps/publico/`, `templates/publico/` (`base_sitio.html`, `inicio.html`, `servicio.html`), `apps/administrador/sitio.py`, `templates/administrador/sitio.html`, `static/css/` (`perfil.css`, `sitio.css`), `static/js/` (`acceso.js`, `inicio.js`, `servicio.js`, `sitio.js`).

## Parte de Barrionuevo (módulos 4 y 7)

Esta sección indica qué le corresponde a Barrionuevo en el proyecto y qué se hizo en cada parte.

### Módulo 4 (parte). Acceso, perfil y página pública
* Seguridad: contraseñas con pbkdf2_sha256, bloqueo por intentos fallidos, CSRF y permisos por rol.
* Servicio de correo y recordatorios.
* Almacenamiento de imágenes y archivos subidos.

Archivos: `servicios/seguridad.py`, `servicios/correo.py`, `servicios/almacenamiento.py`, `apps/acceso/decoradores.py`, `apps/acceso/middleware.py`, `apps/acceso/imagenes.py`.

### Módulo 7. Administración
* Agenda y citas del administrador.
* Catálogo de servicios y estilos, barberos, turnos y horarios.
* Caja, cobros y reembolsos.
* Proveedores e inventario.
* Reglas de `admin.css` compartidas con Amagua.

Archivos: `apps/administrador/` (`agenda.py`, `almacen.py`, `caja.py`, `catalogo.py`, `comun.py`, `inicio.py`, `organizacion.py`, `urls.py`), `templates/administrador/`, `static/css/admin.css`, `static/css/catalogo.css`, `static/js/admin.js`.

## Parte de Mesías (módulos 5 y 6)

Esta sección indica qué le corresponde a Mesías en el proyecto y qué se hizo en cada parte.

### Módulo 5. Cliente
* Reservar y reprogramar citas, y consultar Mis citas.
* Servicios, estilos y barberos.
* Pagos, pago en línea, reembolsos y domicilio.

Archivos: `apps/cliente/`, `templates/cliente/`, `static/css/` (`reserva.css`, `pagos.css`, `domicilio.css`), `static/js/` (`reservar.js`, `mis_citas.js`, `estilos.js`, `pago.js`, `pagos.js`, `domicilio.js`).

### Módulo 6. Barbero y kiosco
* Agenda, asistencia, clientes e historial del barbero.
* Cita rápida.
* «Llegué sin cita» (kiosco del local).

Archivos: `apps/barbero/`, `templates/barbero/`, `templates/publico/sin_cita.html`, `templates/publico/sin_cita_listo.html`, `static/css/barbero.css`, `static/js/barbero.js`, `static/js/kiosco.js`.
